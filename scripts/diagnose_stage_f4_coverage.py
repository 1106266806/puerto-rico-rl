"""Validate Coffee-specific Stage F.4 challenge coverage.

The first pass inspects the legal replay-prefix library collected by Stage F.3.
If that library has no focal Coffee production states, a small legal engine
rollout is used to construct replayable public states.  This is an evaluation
artifact only: it does not change the PPO curriculum or the rules engine.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.bots.cross_round_planning import (
    P06_PRODUCTION_WINDOW_CONTROL,
    P07_GOODS_SUPPLY_PRESSURE,
    production_timing_engine,
)
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    UseWharf,
)
from puerto_rico.core.engine import building_cost
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import (
    public_observation_digest,
    state_for_record,
    validate_challenge_records,
)

ROOT = Path(__file__).resolve().parents[1]
F3_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f3"
DEFAULT_OUTPUT = (
    ROOT
    / "runs"
    / "ppo_baseline"
    / "stage_f4_targeted_mixed_table"
    / "coffee_challenges"
    / "coverage.json"
)
COFFEE_SEED_START = 116_000_000
COFFEE_P06 = "P06_PRODUCTION_WINDOW"
COFFEE_P07 = "P07_SUPPLY_PRESSURE"
FORBIDDEN_PUBLIC_FIELDS = frozenset(
    {"secret_vp", "vp_chips", "plantation_deck", "hidden_deck", "rng", "rng_state"}
)


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_f3_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in F3_ROOT.glob("ablation_2x2/**/*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            records.extend(dict(record) for record in payload.get("challenge_records", []))
    return records


def _coffee_route(state: Any, actor: int) -> dict[str, int | bool]:
    player = state.players[actor]
    occupied_coffee_plantations = sum(
        tile.kind is PlantationType.COFFEE and tile.colonists > 0 for tile in player.plantations
    )
    occupied_coffee_roasters = sum(
        building.kind is BuildingKind.COFFEE_ROASTER and building.colonists > 0
        for building in player.buildings
    )
    return {
        "occupied_coffee_plantations": int(occupied_coffee_plantations),
        "occupied_coffee_roasters": int(occupied_coffee_roasters),
        "coffee_production_ready": bool(occupied_coffee_plantations and occupied_coffee_roasters),
    }


def _source_coffee_counts(records: list[dict[str, Any]]) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    checked = 0
    failures: list[str] = []
    seen: set[tuple[str, str]] = set()
    for record in records:
        tags = set(record.get("tags", [])) | {str(record.get("tag", ""))}
        for tag in (COFFEE_P06, COFFEE_P07):
            if tag not in tags:
                continue
            key = (str(record.get("record_id")), tag)
            if key in seen:
                continue
            seen.add(key)
            try:
                state = state_for_record(record)
                route = _coffee_route(state, int(record["actor"]))
                if route["coffee_production_ready"]:
                    counts[tag] += 1
                checked += 1
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                failures.append(f"{record.get('record_id')}: {error}")
    return {
        "records_available": len(records),
        "tagged_states_checked": checked,
        "p06_coffee_production_states": counts[COFFEE_P06],
        "p07_coffee_production_states": counts[COFFEE_P07],
        "replay_failures": failures,
        "source": "stage_f3_legal_replay_prefix_library",
    }


def _decoded_actions(env: PuertoRicoEnv, legal_ids: list[int]) -> dict[int, Any]:
    return {
        action_id: env.codec.decode(action_id, env.state)
        for action_id in legal_ids
        if action_id < 128
    }


def _coffee_focus_action(env: PuertoRicoEnv, actor: int, legal_ids: list[int]) -> int:
    """Choose simple legal actions that make a Coffee route reachable."""

    state = env.state
    if state is None or state.pending_decision is None:
        raise RuntimeError("Coffee challenge environment has no pending decision")
    decision = state.pending_decision
    actions = _decoded_actions(env, legal_ids)
    codec = ActionCodec()

    if decision.kind is DecisionKind.CHOOSE_ROLE:
        player = state.players[actor]
        has_coffee = any(tile.kind is PlantationType.COFFEE for tile in player.plantations)
        has_roaster = any(
            building.kind is BuildingKind.COFFEE_ROASTER for building in player.buildings
        )
        preferred = (
            Role.SETTLER if not has_coffee else Role.BUILDER if not has_roaster else Role.CRAFTSMAN
        )
        for role in (
            preferred,
            Role.TRADER,
            Role.CAPTAIN,
            Role.MAYOR,
            Role.SETTLER,
            Role.BUILDER,
            Role.CRAFTSMAN,
            Role.PROSPECTOR,
        ):
            action_id = codec.encode(ChooseRole(role))
            if action_id in legal_ids:
                return action_id

    if decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
        for action_id, action in actions.items():
            if (
                isinstance(action, ChoosePlantation)
                and action.market_index is not None
                and state.face_up_plantations[action.market_index] is PlantationType.COFFEE
            ):
                return action_id

    if decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS:
        for action_id, action in actions.items():
            if isinstance(action, BuildBuilding) and action.building is BuildingKind.COFFEE_ROASTER:
                return action_id
        affordable = [
            (building_cost(state, actor, action.building), action_id)
            for action_id, action in actions.items()
            if isinstance(action, BuildBuilding)
        ]
        if affordable:
            return min(affordable)[1]

    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
        if codec.encode(ProduceGoods()) in legal_ids:
            return codec.encode(ProduceGoods())

    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        action_id = codec.encode(ChooseCraftsmanBonusGood(Good.COFFEE))
        if action_id in legal_ids:
            return action_id

    if decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS:
        sells = [
            (action_id, action)
            for action_id, action in actions.items()
            if isinstance(action, SellGood)
        ]
        for action_id, action in sells:
            if action.good is Good.COFFEE:
                return action_id
        if sells:
            return sells[0][0]

    if decision.kind is DecisionKind.CHOOSE_SHIPMENT:
        shipments = [
            (action_id, action)
            for action_id, action in actions.items()
            if isinstance(action, (ShipGoods, UseWharf))
        ]
        for action_id, action in shipments:
            if action.good is Good.COFFEE:
                return action_id
        if shipments:
            return shipments[0][0]

    pass_id = codec.encode(PassOptionalAction())
    return pass_id if pass_id in legal_ids else min(legal_ids)


def _record_state(
    env: PuertoRicoEnv,
    *,
    seed: int,
    focal_seat: int,
    tag: str,
    observation: dict[str, Any],
    legal_ids: list[int],
    action_id: int,
    route: dict[str, int | bool],
) -> dict[str, Any]:
    state = env.state
    if state is None or state.pending_decision is None:
        raise RuntimeError("cannot record a state without a pending decision")
    prefix = [action_to_dict(action) for action in state.semantic_actions]
    digest = public_observation_digest(observation)
    return {
        "record_id": f"coffee:{seed}:{focal_seat}:{len(prefix)}:{tag}",
        "source": "constructed_reachable_legal_replay",
        "seed": int(seed),
        "focal_seat": int(focal_seat),
        "actor": int(state.pending_decision.actor),
        "round": int(state.round_index),
        "decision_kind": state.pending_decision.kind.value,
        "tag": tag,
        "prefix_actions": prefix,
        "action_id": int(action_id),
        "semantic_action": action_to_dict(env.codec.decode(action_id, state)),
        "legal_action_ids": [int(value) for value in legal_ids],
        "observation_digest": digest,
        "signals": {
            P06_PRODUCTION_WINDOW_CONTROL: float(
                production_timing_engine(observation)[P06_PRODUCTION_WINDOW_CONTROL]
            ),
            P07_GOODS_SUPPLY_PRESSURE: float(
                production_timing_engine(observation)[P07_GOODS_SUPPLY_PRESSURE]
            ),
        },
        "coffee_route": route,
        "public_info_safe": True,
        "replayable": True,
    }


def _collect_reachable(target: int, max_games: int) -> dict[str, Any]:
    records_by_tag: dict[str, list[dict[str, Any]]] = {COFFEE_P06: [], COFFEE_P07: []}
    game_count = 0
    focal_seats: Counter[str] = Counter()
    for offset in range(max_games):
        if all(len(records_by_tag[tag]) >= target for tag in records_by_tag):
            break
        seed = COFFEE_SEED_START + offset
        focal_seat = offset % 4
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        opponents = {
            seat: RandomBot(seed=seed + 10_000 + seat) for seat in range(4) if seat != focal_seat
        }
        per_game_records = 0
        while not env.done:
            if env.state is None or env.state.pending_decision is None:
                raise RuntimeError("Coffee challenge rollout has no pending decision")
            actor = env.agent_selection
            decision = env.state.pending_decision
            legal_ids = [index for index, legal in enumerate(env.action_mask(actor)) if legal]
            if not legal_ids:
                raise RuntimeError("Coffee challenge rollout encountered an empty mask")
            observation = env.observe(actor)
            action_id = (
                _coffee_focus_action(env, actor, legal_ids)
                if actor == focal_seat
                else opponents[actor].act(
                    observation,
                    decision,
                    tuple(index in legal_ids for index in range(env.codec.action_space_size)),
                )
            )
            if actor == focal_seat and decision.kind is DecisionKind.CHOOSE_ROLE:
                route = _coffee_route(env.state, actor)
                timing = production_timing_engine(observation)
                tags = []
                if route["coffee_production_ready"]:
                    if timing[P06_PRODUCTION_WINDOW_CONTROL] > 0:
                        tags.append(COFFEE_P06)
                    if timing[P07_GOODS_SUPPLY_PRESSURE] > 0:
                        tags.append(COFFEE_P07)
                for tag in tags:
                    if len(records_by_tag[tag]) < target:
                        records_by_tag[tag].append(
                            _record_state(
                                env,
                                seed=seed,
                                focal_seat=focal_seat,
                                tag=tag,
                                observation=observation,
                                legal_ids=legal_ids,
                                action_id=action_id,
                                route=route,
                            )
                        )
                        focal_seats[str(focal_seat)] += 1
                        per_game_records += 1
            env.step(action_id)
            if per_game_records >= 8 and all(
                len(records_by_tag[tag]) >= target for tag in records_by_tag
            ):
                break
        game_count += 1
    records = [*records_by_tag[COFFEE_P06], *records_by_tag[COFFEE_P07]]
    validation = validate_challenge_records(records)
    forbidden = [
        record["record_id"] for record in records if FORBIDDEN_PUBLIC_FIELDS.intersection(record)
    ]
    return {
        "seed_namespace": {"start": COFFEE_SEED_START, "games_used": game_count},
        "target_per_tag": target,
        "p06_states": len(records_by_tag[COFFEE_P06]),
        "p07_states": len(records_by_tag[COFFEE_P07]),
        "focal_seat_record_counts": dict(sorted(focal_seats.items())),
        "records": records,
        "validation": validation,
        "forbidden_public_fields": forbidden,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=50)
    parser.add_argument("--max-games", type=int, default=240)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.target <= 0 or args.max_games <= 0:
        raise ValueError("target and max-games must be positive")

    source_records = _load_f3_records()
    source = _source_coffee_counts(source_records)
    reachable = _collect_reachable(args.target, args.max_games)
    result = {
        "protocol": "stage_f4_coffee_coverage_diagnostic_v1",
        "source_library": source,
        "constructed_reachable": {
            key: value for key, value in reachable.items() if key != "records"
        },
        "records": reachable["records"],
        "conclusion": (
            "SUPPORTED"
            if reachable["p06_states"] >= args.target
            and reachable["p07_states"] >= args.target
            and reachable["validation"]["status"] == "PASS"
            and not reachable["forbidden_public_fields"]
            else "NOT_ESTABLISHED"
        ),
    }
    _write(args.output, result)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "source_p06": source["p06_coffee_production_states"],
                "source_p07": source["p07_coffee_production_states"],
                "reachable_p06": reachable["p06_states"],
                "reachable_p07": reachable["p07_states"],
                "validation": reachable["validation"]["status"],
                "conclusion": result["conclusion"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
