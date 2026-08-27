"""Stage E.2 behavior diagnostics for frozen PPO checkpoints.

This module is evaluation-only.  It deliberately has no PPO updater, rollout
collector, or checkpoint writer.  The three learner aliases are evaluated on
the same deterministic tables and the output is post-processed from public
replay events.  Human Expert Bots are not imported here so the Track A policy
set cannot accidentally include them.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.core.actions import SellGood, ShipGoods
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import DecisionKind, Good, PlantationType, Role
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    PPOModelPolicy,
    _competition_ranks,
    _policy_for_label,
    load_model_policies,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import (
    encode_policy_observation,
    masked_categorical,
    require_torch,
    write_json,
)
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_e1 import validate_seed_namespaces

LEARNER_ALIASES: tuple[str, ...] = ("P0", "P1", "P2")
ECOLOGIES: tuple[str, ...] = ("D0_cubed", "SSS", "ABC", "S_D0_A", "SS_D0")
ECOLOGY_LABELS: dict[str, tuple[str, ...]] = {
    "D0_cubed": ("D0", "D0", "D0"),
    "SSS": ("StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "ABC": ("A", "B", "C"),
    "S_D0_A": ("StrategicHeuristicBot", "D0", "A"),
    "SS_D0": ("StrategicHeuristicBot", "StrategicHeuristicBot", "D0"),
}
ROLE_BUCKETS: tuple[str, ...] = ("early", "mid", "late", "endgame")


@dataclass(frozen=True, slots=True)
class DiagnosticIdentity:
    """A frozen checkpoint identity used by the E.2 report."""

    identifier: str
    checkpoint: str
    config: str
    global_step: int
    sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.identifier,
            "checkpoint": self.checkpoint,
            "config": self.config,
            "global_step": self.global_step,
            "sha256": self.sha256,
        }


def unique_permutations(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique seat permutations when opponent labels repeat."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def ecology_assignments(ecology: str, learner: str) -> tuple[tuple[str, ...], ...]:
    """Create balanced learner-seat assignments for one diagnostic ecology."""

    if ecology not in ECOLOGY_LABELS:
        raise ValueError(f"unknown Stage E.2 ecology {ecology!r}")
    if learner not in LEARNER_ALIASES:
        raise ValueError(f"unknown Stage E.2 learner {learner!r}")
    return unique_permutations((learner, *ECOLOGY_LABELS[ecology]))


def assignment_balance(
    assignments: Sequence[Sequence[str]], learner: str
) -> dict[str, Any]:
    """Check that each seat receives the active learner equally often."""

    counts = {str(seat): 0 for seat in range(4)}
    for labels in assignments:
        if len(labels) != 4:
            raise ValueError("diagnostic assignment must contain four labels")
        seats = [seat for seat, label in enumerate(labels) if label == learner]
        if len(seats) != 1:
            raise ValueError("diagnostic assignment must identify one learner seat")
        counts[str(seats[0])] += 1
    values = tuple(counts.values())
    return {
        "learner": learner,
        "counts_by_seat": counts,
        "balanced": bool(values) and len(set(values)) == 1,
        "assignment_count": len(assignments),
    }


def load_config(path: str | Path) -> dict[str, Any]:
    """Load and minimally validate the immutable E.2 evaluation config."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("protocol") != (
        "ppo_stage_e2_behavior_diagnosis_v2"
    ):
        raise ValueError("unsupported Stage E.2 configuration protocol")
    seed_check = validate_seed_namespaces(payload.get("seed_sets", {}))
    if seed_check["status"] != "PASS":
        raise ValueError(f"Stage E.2 seed namespace overlap: {seed_check['overlap']}")
    return payload


def seed_set(config: Mapping[str, Any], name: str) -> tuple[int, ...]:
    """Expand one named ``start``/``count`` seed range."""

    raw = config.get("seed_sets", {}).get(name)
    if not isinstance(raw, Mapping):
        raise ValueError(f"unknown Stage E.2 seed set {name!r}")
    start = int(raw["start"])
    count = int(raw["count"])
    if start < 0 or count <= 0:
        raise ValueError(f"invalid Stage E.2 seed range {name!r}")
    return tuple(range(start, start + count))


def identities(config: Mapping[str, Any]) -> dict[str, DiagnosticIdentity]:
    """Verify candidate bytes and return the report identities."""

    raw_candidates = config.get("candidates")
    if not isinstance(raw_candidates, Sequence) or isinstance(raw_candidates, (str, bytes)):
        raise ValueError("Stage E.2 candidates must be a list")
    result: dict[str, DiagnosticIdentity] = {}
    for raw in raw_candidates:
        if not isinstance(raw, Mapping):
            raise ValueError("malformed Stage E.2 candidate")
        identifier = str(raw["id"])
        checkpoint = Path(str(raw["checkpoint"]))
        expected = str(raw["sha256"]).upper()
        if not checkpoint.is_file():
            raise FileNotFoundError(f"missing diagnostic checkpoint: {checkpoint}")
        actual = sha256_file(checkpoint)
        if actual != expected:
            raise ValueError(f"{identifier} checkpoint SHA-256 mismatch: {actual}")
        result[identifier] = DiagnosticIdentity(
            identifier=identifier,
            checkpoint=str(checkpoint),
            config=str(raw["config"]),
            global_step=int(raw["global_step"]),
            sha256=actual,
        )
    required = {"D0", "P1", "P2", "A", "B", "C"}
    missing = required - set(result)
    if missing:
        raise ValueError(f"Stage E.2 candidate registry is missing {sorted(missing)}")
    return result


def model_payloads(config: Mapping[str, Any]) -> list[dict[str, str]]:
    """Return the strict load list, excluding the P0 alias duplicate."""

    items = identities(config)
    return [
        {
            "id": identifier,
            "checkpoint": items[identifier].checkpoint,
            "config": items[identifier].config,
        }
        for identifier in ("D0", "P1", "P2", "A", "B", "C")
    ]


def _empty_behavior() -> dict[str, Any]:
    return {
        "decision_count": 0,
        "role_choices": [],
        "building_purchases": [],
        "plantation_takes": [],
        "quarry_takes": 0,
        "colonist_placements": 0,
        "mayor_count": 0,
        "production_events": 0,
        "goods_produced": 0,
        "goods_by_type": {good.value: 0 for good in Good},
        "factory_income_events": 0,
        "factory_income_total": 0,
        "factory_activation_round": None,
        "harbor_activation_round": None,
        "first_production_round": None,
        "sales": 0,
        "sale_value_total": 0,
        "trade_lock_opportunities": 0,
        "trade_lock_captures": 0,
        "trade_lock_missed_opportunities": 0,
        "full_trading_house_denials": 0,
        "shipments": 0,
        "goods_shipped": 0,
        "shipping_vp": 0,
        "distinct_goods_shipped": [],
        "forced_shipments": 0,
        "goods_discarded": 0,
        "high_value_goods_lost": 0,
        "captain_denial_opportunities": 0,
        "captain_denial_captures": 0,
        "captain_denial_missed_opportunities": 0,
        "end_conditions": [],
        "round_snapshots": [],
        "initial_colonists": 0,
        "new_colonists_gained": 0,
    }


def _player_snapshot(state: Any, seat: int) -> dict[str, Any]:
    player = state.players[seat]
    return {
        "round": state.round_index,
        "money": player.doubloons,
        "vp_chips": player.secret_vp,
        "goods": {good.value: player.goods[good] for good in Good},
        "goods_total": player.total_goods,
        "occupied_building_slots": sum(item.colonists for item in player.buildings),
        "empty_building_slots": player.empty_building_slots,
        "occupied_plantations": sum(item.colonists > 0 for item in player.plantations),
        "occupied_quarries": sum(item.colonists > 0 for item in player.quarries),
        "plantation_count": len(player.plantations),
        "quarry_count": len(player.quarries),
        "colonists": player.total_colonists,
        "colonist_supply": state.colonist_supply,
        "colonist_ship": state.colonist_ship,
    }


def _role_bucket(round_index: int, final_round: int) -> str:
    progress = (round_index - 1) / max(1, final_round - 1)
    if progress <= 0.25:
        return "early"
    if progress <= 0.50:
        return "mid"
    if progress <= 0.75:
        return "late"
    return "endgame"


def _decode_label(action_id: int, state: Any) -> str:
    """Return a stable human label even for adapter micro-actions."""

    try:
        decoded = ActionCodec.decode(action_id, state)
        return json.dumps(action_to_dict(decoded), ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError, AttributeError):
        return f"micro_action:{action_id}"


def _event_owner(event: Mapping[str, Any]) -> int | None:
    for key in ("player", "actor"):
        value = event.get(key)
        if isinstance(value, int):
            return value
    return None


def _record_event(behavior: dict[str, Any], event: Mapping[str, Any], learner_seat: int) -> None:
    event_type = str(event.get("event_type"))
    owner = _event_owner(event)
    if event_type == "game_end_triggered":
        condition = str(event.get("condition"))
        if condition not in behavior["end_conditions"]:
            behavior["end_conditions"].append(condition)
        return
    if event_type == "role_chosen" and owner == learner_seat:
        behavior["role_choices"].append(
            {"round": int(event.get("round_index", 0)), "role": str(event.get("role"))}
        )
        if event.get("role") == "mayor":
            behavior["mayor_count"] += 1
    if owner != learner_seat:
        if event_type == "cargo_ship_cleared":
            return
        return
    if event_type == "building_built":
        kind = str(event["building"])
        spec = BUILDING_CATALOG[next(item for item in BUILDING_CATALOG if item.value == kind)]
        behavior["building_purchases"].append(
            {
                "round": int(event.get("round_index", 0)),
                "building": kind,
                "category": spec.category.value,
                "cost_paid": int(event["cost_paid"]),
                "printed_cost": spec.cost,
                "effective_quarry_discount": spec.cost - int(event["cost_paid"]),
                "large": spec.is_large,
            }
        )
    elif event_type == "plantation_taken":
        plantation = str(event["plantation"])
        behavior["plantation_takes"].append(
            {
                "round": int(event.get("round_index", 0)),
                "plantation": plantation,
                "from_market": bool(event.get("from_market", False)),
            }
        )
        if plantation == PlantationType.QUARRY.value:
            behavior["quarry_takes"] += 1
    elif event_type == "colonists_allocated":
        placements = event.get("placements", [])
        behavior["colonist_placements"] += sum(int(item[1]) for item in placements)
    elif event_type == "goods_produced":
        behavior["production_events"] += 1
        if behavior["first_production_round"] is None:
            behavior["first_production_round"] = int(event.get("round_index", 0))
        for good, amount in event.get("goods", []):
            good_key = str(good)
            behavior["goods_produced"] += int(amount)
            if good_key in behavior["goods_by_type"]:
                behavior["goods_by_type"][good_key] += int(amount)
    elif event_type == "good_sold":
        behavior["sales"] += 1
        behavior["sale_value_total"] += int(event.get("doubloons", 0))
    elif event_type == "goods_shipped":
        behavior["shipments"] += 1
        behavior["goods_shipped"] += int(event.get("quantity", 0))
        behavior["shipping_vp"] += int(event.get("victory_points", 0))
        good_key = str(event.get("good"))
        if good_key not in behavior["distinct_goods_shipped"]:
            behavior["distinct_goods_shipped"].append(good_key)
    elif event_type == "game_end_triggered":
        condition = str(event.get("condition"))
        if condition not in behavior["end_conditions"]:
            behavior["end_conditions"].append(condition)


def _finalize_behavior(behavior: dict[str, Any], state: Any, learner_seat: int) -> None:
    player = state.players[learner_seat]
    behavior["new_colonists_gained"] = max(
        0, player.total_colonists - int(behavior["initial_colonists"])
    )
    final_round = max(1, state.round_index)
    role_frequency: dict[str, dict[str, int]] = {
        bucket: {role.value: 0 for role in state.role_cards} for bucket in ROLE_BUCKETS
    }
    for choice in behavior["role_choices"]:
        role_frequency[_role_bucket(int(choice["round"]), final_round)][str(choice["role"])] += 1
    behavior["role_frequency"] = role_frequency
    building_purchases = behavior["building_purchases"]
    category_counts = Counter(item["category"] for item in building_purchases)
    behavior["building_summary"] = {
        "buildings_purchased_per_game": len(building_purchases),
        "average_build_cost": (
            sum(item["cost_paid"] for item in building_purchases) / len(building_purchases)
            if building_purchases
            else 0.0
        ),
        "effective_quarry_discount_total": sum(
            item["effective_quarry_discount"] for item in building_purchases
        ),
        "category_frequencies": dict(category_counts),
        "large_building_purchase_rate": (
            sum(bool(item["large"]) for item in building_purchases) / len(building_purchases)
            if building_purchases
            else 0.0
        ),
        "first_key_building_round": next(
            (
                item["round"]
                for item in building_purchases
                if item["building"]
                in {
                    "small_market",
                    "hacienda",
                    "hospice",
                    "factory",
                    "harbor",
                    "residence",
                    "fortress",
                }
            ),
            None,
        ),
    }
    plantation_counts = Counter(item["plantation"] for item in behavior["plantation_takes"])
    behavior["plantation_summary"] = {
        "plantations_acquired": sum(
            count for kind, count in plantation_counts.items() if kind != "quarry"
        ),
        "quarries_acquired": plantation_counts.get("quarry", 0),
        "by_type": dict(plantation_counts),
        "occupied_tile_rate": (
            (sum(item.colonists > 0 for item in (*player.plantations, *player.quarries)))
            / max(1, len(player.plantations) + len(player.quarries))
        ),
        "empty_tile_rate": (
            (sum(item.colonists == 0 for item in (*player.plantations, *player.quarries)))
            / max(1, len(player.plantations) + len(player.quarries))
        ),
    }
    goods = [player.goods[good] for good in Good]
    total_goods = sum(goods)
    shares = [amount / total_goods for amount in goods] if total_goods else []
    behavior["goods_summary"] = {
        "goods_total": total_goods,
        "goods_diversity": sum(amount > 0 for amount in goods),
        "goods_concentration_hhi": sum(share * share for share in shares),
    }
    total_slots = sum(item.colonist_slots for item in player.buildings)
    behavior["mayor_summary"] = {
        "mayor_frequency": behavior["mayor_count"],
        "new_colonists_gained": behavior["new_colonists_gained"],
        "san_juan_colonists": player.san_juan_colonists,
        "occupied_buildings": sum(item.colonists > 0 for item in player.buildings),
        "occupied_plantations_quarries": sum(
            item.colonists > 0 for item in (*player.plantations, *player.quarries)
        ),
        "valuable_empty_slots": max(0, player.empty_building_slots),
        "unoccupied_building_rate": (
            (total_slots - sum(item.colonists for item in player.buildings)) / max(1, total_slots)
        ),
        "factory_activation_round": behavior["factory_activation_round"],
        "harbor_activation_round": behavior["harbor_activation_round"],
    }
    behavior["production_summary"] = {
        "craftsman_frequency": sum(
            choice["role"] == "craftsman" for choice in behavior["role_choices"]
        ),
        "goods_produced_per_craftsman": behavior["goods_produced"]
        / max(1, sum(choice["role"] == "craftsman" for choice in behavior["role_choices"])),
        "unique_goods_produced": sum(amount > 0 for amount in behavior["goods_by_type"].values()),
        "production_per_game": behavior["goods_produced"],
        "first_production_round": behavior["first_production_round"],
        "production_by_good": dict(behavior["goods_by_type"]),
        "factory_income_events": behavior["factory_income_events"],
        "factory_income_total": behavior["factory_income_total"],
    }
    behavior["trader_summary"] = {
        "trader_frequency": sum(
            choice["role"] == "trader" for choice in behavior["role_choices"]
        ),
        "successful_sales": behavior["sales"],
        "average_sale_value": behavior["sale_value_total"] / max(1, behavior["sales"]),
        "total_trading_income": behavior["sale_value_total"],
        "trade_lock_opportunities": behavior["trade_lock_opportunities"],
        "trade_lock_captures": behavior["trade_lock_captures"],
        "trade_lock_missed_opportunities": behavior["trade_lock_missed_opportunities"],
        "opponents_denied_by_full_trading_house": behavior["full_trading_house_denials"],
    }
    behavior["captain_summary"] = {
        "captain_frequency": sum(
            choice["role"] == "captain" for choice in behavior["role_choices"]
        ),
        "goods_shipped": behavior["goods_shipped"],
        "vp_chips_from_shipping": behavior["shipping_vp"],
        "shipping_vp_per_captain": behavior["shipping_vp"]
        / max(1, sum(choice["role"] == "captain" for choice in behavior["role_choices"])),
        "distinct_goods_shipped": len(behavior["distinct_goods_shipped"]),
        "forced_shipment_events": behavior["forced_shipments"],
        "goods_discarded": behavior["goods_discarded"],
        "high_value_goods_lost": behavior["high_value_goods_lost"],
        "captain_denial_opportunities": behavior["captain_denial_opportunities"],
        "captain_denial_captures": behavior["captain_denial_captures"],
        "captain_denial_missed_opportunities": behavior["captain_denial_missed_opportunities"],
    }
    behavior["game_pace"] = {
        "total_rounds": state.round_index,
        "end_conditions": list(behavior["end_conditions"]),
        "colonist_supply_end": "colonist_supply" in behavior["end_conditions"],
        "vp_chip_end": "vp_supply" in behavior["end_conditions"],
        "city_building_slot_end": "twelfth_city_space" in behavior["end_conditions"],
        "colonist_supply_remaining": state.colonist_supply,
        "average_colonists_controlled_at_end": player.total_colonists,
        "money_at_end": player.doubloons,
        "unused_goods_at_end": player.total_goods,
        "unused_building_capacity_at_end": player.empty_building_slots,
    }


def _outcome_row(
    env: PuertoRicoEnv, labels: Sequence[str], learner: str, ecology: str, seed: int, index: int
) -> dict[str, Any]:
    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("diagnostic game ended without terminal data")
    ranks = _competition_ranks(env.ranking_groups)
    best_score = max(env.final_scores.values())
    learner_seat = next(seat for seat, label in enumerate(labels) if label == learner)
    players = [
        {
            "seat": seat,
            "label": labels[seat],
            "score": int(env.final_scores[seat]),
            "rank": ranks[seat],
            "first_place": ranks[seat] == 1,
            "joint_first": seat in set(env.ranking_groups[0]),
            "score_margin": int(env.final_scores[seat] - best_score),
        }
        for seat in range(4)
    ]
    return {
        "seed": seed,
        "assignment_index": index,
        "labels": list(labels),
        "learner": learner,
        "learner_seat": learner_seat,
        "ecology": ecology,
        "ranking_groups": [list(group) for group in env.ranking_groups],
        "episode_length": len(env.state.semantic_actions),
        "state_hash": env.replay_id,
        "players": players,
    }


def play_diagnostic_game(
    *,
    seed: int,
    learner: str,
    ecology: str,
    assignment_index: int,
    labels: tuple[str, ...],
    model_policies: dict[str, PPOModelPolicy],
) -> dict[str, Any]:
    """Play one frozen-policy table and retain post-processing evidence."""

    env = PuertoRicoEnv()
    env.reset(seed=seed)
    if env.state is None:
        raise RuntimeError("diagnostic environment failed to initialize")
    if len(labels) != 4 or labels.count(learner) != 1:
        raise ValueError("diagnostic labels must contain one active learner")
    policies = {
        seat: _policy_for_label(
            label,
            seed=seed,
            permutation_index=assignment_index,
            seat=seat,
            model_policies=model_policies,
        )
        for seat, label in enumerate(labels)
    }
    learner_seat = labels.index(learner)
    behavior = _empty_behavior()
    behavior["initial_colonists"] = env.state.players[learner_seat].total_colonists
    seen_rounds: set[int] = set()
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("diagnostic environment has no pending decision")
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        legal_ids = [action_id for action_id, legal in enumerate(mask) if legal]
        if not legal_ids:
            raise RuntimeError("diagnostic environment exposed an empty action mask")
        if env.state.round_index not in seen_rounds:
            behavior["round_snapshots"].append(_player_snapshot(env.state, learner_seat))
            seen_rounds.add(env.state.round_index)
        before_events = len(env.state.events)
        before_actions = len(env.state.semantic_actions)
        before_money = env.state.players[learner_seat].doubloons
        before_goods = dict(env.state.players[learner_seat].goods)
        before_house_len = len(env.state.trading_house)
        before_total_goods = sum(before_goods.values())
        action_id = policies[actor].act(env.observe(actor), decision, mask)
        if action_id not in legal_ids:
            raise RuntimeError("diagnostic policy returned an illegal action")
        decoded_label = _decode_label(action_id, env.state)
        is_trader_decision = (
            actor == learner_seat and decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS
        )
        is_captain_decision = actor == learner_seat and decision.kind in {
            DecisionKind.CHOOSE_SHIPMENT,
            DecisionKind.WHARF_SHIPMENT,
        }
        held_goods = {good for good, amount in before_goods.items() if amount > 0}
        locked_goods = held_goods & set(env.state.trading_house)
        candidate_action = None
        try:
            candidate_action = ActionCodec.decode(action_id, env.state)
        except (TypeError, ValueError):
            pass
        selected_sale = isinstance(candidate_action, SellGood)
        selected_ship = isinstance(candidate_action, ShipGoods)
        if is_trader_decision and len(env.state.trading_house) >= 3 and locked_goods:
            behavior["trade_lock_opportunities"] += 1
            if selected_sale:
                behavior["trade_lock_captures"] += 1
            else:
                behavior["trade_lock_missed_opportunities"] += 1
        if is_captain_decision:
            opponent_goods = any(
                env.state.players[seat].total_goods > 0
                for seat in range(4)
                if seat != learner_seat
            )
            if opponent_goods and len(env.state.cargo_ships) == 3:
                behavior["captain_denial_opportunities"] += 1
                if selected_ship:
                    behavior["captain_denial_captures"] += 1
                else:
                    behavior["captain_denial_missed_opportunities"] += 1
            if decision.kind is DecisionKind.CHOOSE_SHIPMENT:
                behavior["forced_shipments"] += 1
        env.step(action_id)
        for event in env.state.events[before_events:]:
            _record_event(behavior, event_to_dict(event), learner_seat)
        after_player = env.state.players[learner_seat]
        if (
            behavior["harbor_activation_round"] is None
            and any(
                item.kind.value == "harbor" and item.colonists > 0
                for item in after_player.buildings
            )
        ):
            behavior["harbor_activation_round"] = env.state.round_index
        after_total_goods = after_player.total_goods
        if decision.kind is DecisionKind.STORAGE_PLAN:
            discarded = max(0, before_total_goods - after_total_goods)
            behavior["goods_discarded"] += discarded
            behavior["high_value_goods_lost"] += sum(
                max(0, before_goods[good] - after_player.goods[good])
                for good in (Good.TOBACCO, Good.COFFEE)
            )
        if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
            income = max(0, after_player.doubloons - before_money)
            if any(
                item.kind.value == "factory" and item.colonists > 0
                for item in after_player.buildings
            ):
                behavior["factory_income_events"] += int(income > 0)
                behavior["factory_income_total"] += income
        behavior["decision_count"] += 1
        behavior.setdefault("decision_trace", []).append(
            {
                "round": decision.round_index,
                "actor": actor,
                "decision_kind": decision.kind.value,
                "action_id": action_id,
                "action": decoded_label,
                "legal_action_count": len(legal_ids),
                "semantic_action_count": len(env.state.semantic_actions) - before_actions,
                "trading_house_before": before_house_len,
            }
        )
        current_round = env.state.round_index
        if current_round not in seen_rounds and not env.done:
            behavior["round_snapshots"].append(_player_snapshot(env.state, learner_seat))
            seen_rounds.add(current_round)
    _finalize_behavior(behavior, env.state, learner_seat)
    outcome = _outcome_row(env, labels, learner, ecology, seed, assignment_index)
    outcome["behavior"] = behavior
    return outcome


def _average(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def aggregate_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate outcomes and replay-derived behavior by learner/ecology."""

    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["learner"]), str(row["ecology"]))].append(row)
    output: dict[str, Any] = {}
    for (learner, ecology), group_rows in sorted(grouped.items()):
        learner_players = [
            next(player for player in row["players"] if player["label"] == learner)
            for row in group_rows
        ]
        behavior_rows = [row["behavior"] for row in group_rows]
        role_counts: dict[str, dict[str, int]] = {
            bucket: {role.value: 0 for role in Role}
            for bucket in ROLE_BUCKETS
        }
        for behavior in behavior_rows:
            for bucket, values in behavior["role_frequency"].items():
                for role, count in values.items():
                    role_counts[bucket][role] += int(count)
        role_frequency = {
            bucket: {
                role: count / max(1, sum(values.values()))
                for role, count in values.items()
            }
            for bucket, values in role_counts.items()
        }
        numeric = {
            "games": len(group_rows),
            "first_place_rate": _average([float(item["first_place"]) for item in learner_players]),
            "joint_first_rate": _average([float(item["joint_first"]) for item in learner_players]),
            "average_rank": _average([float(item["rank"]) for item in learner_players]),
            "average_vp": _average([float(item["score"]) for item in learner_players]),
            "average_score_margin": _average(
                [float(item["score_margin"]) for item in learner_players]
            ),
            "seat_rank_range": max(
                [
                    _average(
                        [
                            float(
                                next(
                                    item["rank"]
                                    for item in row["players"]
                                    if item["label"] == learner
                                )
                            )
                            for row in group_rows
                        ]
                    )
                    for seat in range(4)
                    if any(
                        item["label"] == learner and item["seat"] == seat
                        for row in group_rows
                        for item in row["players"]
                    )
                ],
                default=0.0,
            ),
            "average_game_length": _average(
                [float(row["episode_length"]) for row in group_rows]
            ),
        }
        behavior_summary = {
            "role_frequency": role_frequency,
            "role_choice_counts": role_counts,
            "buildings_purchased_per_game": _average(
                [len(item["building_purchases"]) for item in behavior_rows]
            ),
            "average_build_cost": _average(
                [float(item["building_summary"]["average_build_cost"]) for item in behavior_rows]
            ),
            "effective_quarry_discount_per_game": _average(
                [
                    float(item["building_summary"]["effective_quarry_discount_total"])
                    for item in behavior_rows
                ]
            ),
            "category_frequencies": dict(
                Counter(
                    purchase["category"]
                    for item in behavior_rows
                    for purchase in item["building_purchases"]
                )
            ),
            "large_building_purchase_rate": _average(
                [
                    float(item["building_summary"]["large_building_purchase_rate"])
                    for item in behavior_rows
                ]
            ),
            "plantations_acquired_per_game": _average(
                [
                    float(item["plantation_summary"]["plantations_acquired"])
                    for item in behavior_rows
                ]
            ),
            "quarries_acquired_per_game": _average(
                [float(item["plantation_summary"]["quarries_acquired"]) for item in behavior_rows]
            ),
            "plantation_types": dict(
                Counter(
                    take["plantation"]
                    for item in behavior_rows
                    for take in item["plantation_takes"]
                )
            ),
            "occupied_tile_rate": _average(
                [float(item["plantation_summary"]["occupied_tile_rate"]) for item in behavior_rows]
            ),
            "empty_tile_rate": _average(
                [float(item["plantation_summary"]["empty_tile_rate"]) for item in behavior_rows]
            ),
            "goods_concentration_hhi": _average(
                [float(item["goods_summary"]["goods_concentration_hhi"]) for item in behavior_rows]
            ),
            "goods_diversity": _average(
                [float(item["goods_summary"]["goods_diversity"]) for item in behavior_rows]
            ),
            "mayor_frequency_per_game": _average(
                [float(item["mayor_count"]) for item in behavior_rows]
            ),
            "new_colonists_gained_per_game": _average(
                [float(item["mayor_summary"]["new_colonists_gained"]) for item in behavior_rows]
            ),
            "valuable_empty_slots": _average(
                [float(item["mayor_summary"]["valuable_empty_slots"]) for item in behavior_rows]
            ),
            "unoccupied_building_rate": _average(
                [float(item["mayor_summary"]["unoccupied_building_rate"]) for item in behavior_rows]
            ),
            "craftsman_frequency_per_game": _average(
                [float(item["production_summary"]["craftsman_frequency"]) for item in behavior_rows]
            ),
            "goods_produced_per_game": _average(
                [float(item["production_summary"]["production_per_game"]) for item in behavior_rows]
            ),
            "goods_produced_per_craftsman": _average(
                [
                    float(item["production_summary"]["goods_produced_per_craftsman"])
                    for item in behavior_rows
                ]
            ),
            "production_by_good": dict(
                Counter(
                    good
                    for item in behavior_rows
                    for good, amount in item["production_summary"]["production_by_good"].items()
                    for _ in range(int(amount))
                )
            ),
            "factory_income_total_per_game": _average(
                [
                    float(item["production_summary"]["factory_income_total"])
                    for item in behavior_rows
                ]
            ),
            "trader_frequency_per_game": _average(
                [float(item["trader_summary"]["trader_frequency"]) for item in behavior_rows]
            ),
            "successful_sales_per_game": _average(
                [float(item["trader_summary"]["successful_sales"]) for item in behavior_rows]
            ),
            "average_sale_value": _average(
                [float(item["trader_summary"]["average_sale_value"]) for item in behavior_rows]
            ),
            "total_trading_income_per_game": _average(
                [float(item["trader_summary"]["total_trading_income"]) for item in behavior_rows]
            ),
            "trade_lock_opportunities": sum(
                int(item["trader_summary"]["trade_lock_opportunities"]) for item in behavior_rows
            ),
            "trade_lock_captures": sum(
                int(item["trader_summary"]["trade_lock_captures"]) for item in behavior_rows
            ),
            "trade_lock_missed_opportunities": sum(
                int(item["trader_summary"]["trade_lock_missed_opportunities"])
                for item in behavior_rows
            ),
            "opponents_denied_by_full_trading_house": sum(
                int(item["trader_summary"]["opponents_denied_by_full_trading_house"])
                for item in behavior_rows
            ),
            "captain_frequency_per_game": _average(
                [float(item["captain_summary"]["captain_frequency"]) for item in behavior_rows]
            ),
            "goods_shipped_per_game": _average(
                [float(item["captain_summary"]["goods_shipped"]) for item in behavior_rows]
            ),
            "shipping_vp_per_game": _average(
                [float(item["captain_summary"]["vp_chips_from_shipping"]) for item in behavior_rows]
            ),
            "forced_shipment_events": sum(
                int(item["captain_summary"]["forced_shipment_events"]) for item in behavior_rows
            ),
            "goods_discarded_per_game": _average(
                [float(item["captain_summary"]["goods_discarded"]) for item in behavior_rows]
            ),
            "high_value_goods_lost_per_game": _average(
                [float(item["captain_summary"]["high_value_goods_lost"]) for item in behavior_rows]
            ),
            "captain_denial_opportunities": sum(
                int(item["captain_summary"]["captain_denial_opportunities"])
                for item in behavior_rows
            ),
            "captain_denial_captures": sum(
                int(item["captain_summary"]["captain_denial_captures"]) for item in behavior_rows
            ),
            "captain_denial_missed_opportunities": sum(
                int(item["captain_summary"]["captain_denial_missed_opportunities"])
                for item in behavior_rows
            ),
            "game_pace": {
                "average_rounds": _average(
                    [float(item["game_pace"]["total_rounds"]) for item in behavior_rows]
                ),
                "end_condition_frequency": dict(
                    Counter(
                        condition
                        for item in behavior_rows
                        for condition in item["game_pace"]["end_conditions"]
                    )
                ),
                "colonist_supply_remaining": _average(
                    [
                        float(item["game_pace"]["colonist_supply_remaining"])
                        for item in behavior_rows
                    ]
                ),
                "money_at_end": _average(
                    [float(item["game_pace"]["money_at_end"]) for item in behavior_rows]
                ),
                "unused_goods_at_end": _average(
                    [float(item["game_pace"]["unused_goods_at_end"]) for item in behavior_rows]
                ),
                "unused_building_capacity_at_end": _average(
                    [
                        float(item["game_pace"]["unused_building_capacity_at_end"])
                        for item in behavior_rows
                    ]
                ),
            },
        }
        opponent_groups = sorted(
            {
                str(player["label"])
                for row in group_rows
                for player in row["players"]
                if player["label"] != learner
            }
        )
        pairwise_outrank: dict[str, Any] = {}
        for opponent in opponent_groups:
            samples = []
            for row in group_rows:
                learner_player = next(
                    player for player in row["players"] if player["label"] == learner
                )
                opponents = [
                    player for player in row["players"] if player["label"] == opponent
                ]
                if not opponents:
                    continue
                best_opponent_rank = min(int(player["rank"]) for player in opponents)
                samples.append(
                    {
                        "learner_better": int(int(learner_player["rank"]) < best_opponent_rank),
                        "tie": int(int(learner_player["rank"]) == best_opponent_rank),
                        "opponent_better": int(int(learner_player["rank"]) > best_opponent_rank),
                    }
                )
            if samples:
                pairwise_outrank[opponent] = {
                    "games": len(samples),
                    "learner_better_rate": _average(
                        [float(item["learner_better"]) for item in samples]
                    ),
                    "tie_rate": _average([float(item["tie"]) for item in samples]),
                    "opponent_better_rate": _average(
                        [float(item["opponent_better"]) for item in samples]
                    ),
                }
        behavior_summary["pairwise_outrank"] = pairwise_outrank
        output[f"{learner}/{ecology}"] = {
            "learner": learner,
            "ecology": ecology,
            "outcome": numeric,
            "behavior": behavior_summary,
        }
    return output


def bootstrap_outcome_metrics(
    rows: Sequence[Mapping[str, Any]], bootstrap_seeds: Sequence[int]
) -> dict[str, Any]:
    """Return deterministic game-level percentile intervals for key outcomes."""

    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["learner"]), str(row["ecology"]))].append(row)
    result: dict[str, Any] = {}
    for key, group_rows in sorted(grouped.items()):
        learner = key[0]
        players = [
            next(player for player in row["players"] if player["label"] == learner)
            for row in group_rows
        ]
        metrics = {
            "first_place_rate": [float(item["first_place"]) for item in players],
            "average_rank": [float(item["rank"]) for item in players],
            "average_vp": [float(item["score"]) for item in players],
            "average_score_margin": [float(item["score_margin"]) for item in players],
        }
        intervals: dict[str, list[float]] = {}
        if not bootstrap_seeds:
            raise ValueError("bootstrap requires at least one seed")
        for metric, values in metrics.items():
            estimates: list[float] = []
            for seed in bootstrap_seeds:
                rng = random.Random(int(seed))
                sample = [rng.choice(values) for _ in values]
                estimates.append(_average(sample))
            ordered = sorted(estimates)
            lower = ordered[int(0.025 * (len(ordered) - 1))]
            upper = ordered[int(0.975 * (len(ordered) - 1))]
            intervals[metric] = [lower, upper]
        result[f"{key[0]}/{key[1]}"] = {
            "games": len(group_rows),
            "bootstrap_seeds": list(bootstrap_seeds),
            "ci95": intervals,
        }
    return result


def _top_k(
    policy: PPOModelPolicy, observation: dict[str, Any], mask: Sequence[bool]
) -> dict[str, Any]:
    t = require_torch()
    encoded = encode_policy_observation(observation)
    tensor = t.as_tensor(encoded, dtype=t.float32, device=policy.device).unsqueeze(0)
    mask_tensor = t.as_tensor(mask, dtype=t.bool, device=policy.device).unsqueeze(0)
    with t.inference_mode():
        logits, _value = policy.model(tensor)
        distribution = masked_categorical(logits, mask_tensor)
        probs = distribution.probs[0]
    legal = [index for index, allowed in enumerate(mask) if allowed]
    ordered = sorted(legal, key=lambda index: (-float(probs[index].item()), index))[:5]
    return {
        "selected_action_id": int(ordered[0]) if ordered else None,
        "top_k": [
            {"action_id": index, "probability": round(float(probs[index].item()), 8)}
            for index in ordered
        ],
    }


def _public_state_summary(env: PuertoRicoEnv, viewer: int) -> dict[str, Any]:
    if env.state is None:
        raise RuntimeError("cannot summarize an uninitialized state")
    view = env.observe_structured(viewer)
    return {
        "round": view["round"],
        "phase": view["phase"],
        "current_role": view["current_role"],
        "current_actor": view["current_actor"],
        "visible_plantations": view["visible_plantations"],
        "role_availability": view["role_availability"],
        "role_doubloon_bonuses": view["role_doubloon_bonuses"],
        "quarry_supply": view["quarry_supply"],
        "colonist_supply": view["colonist_supply"],
        "colonist_ship": view["colonist_ship"],
        "vp_supply": view["vp_supply"],
        "trading_house": view["trading_house"],
        "cargo_ships": view["cargo_ships"],
        "players": [
            {
                "seat": item["seat"],
                "relative_seat": item.get("relative_seat"),
                "doubloons": item["doubloons"],
                "secret_vp": item["secret_vp"],
                "secret_vp_hidden": item["secret_vp_hidden"],
                "goods": item["goods"],
                "plantations": item["plantations"],
                "quarries": item["quarries"],
                "buildings": item["buildings"],
                "san_juan_colonists": item["san_juan_colonists"],
            }
            for item in view["players"]
        ],
    }


def _divergence_interpretation(decision_kind: str, actions: Mapping[str, str]) -> str:
    unique = set(actions.values())
    if decision_kind == DecisionKind.CHOOSE_ROLE.value:
        return "role-selection shift: frozen policies assign different phase priorities"
    if decision_kind == DecisionKind.CHOOSE_BUILDING_OR_PASS.value:
        if any("pass_optional_action" in value for value in unique):
            return "building-plan mismatch: build-versus-pass commitment differs"
        return "building-plan mismatch: candidate policies select different buildings"
    if decision_kind == DecisionKind.CHOOSE_PLANTATION_OR_QUARRY.value:
        return "plantation/quarry expansion mismatch: economic or production commitment differs"
    if decision_kind in {
        DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION.value,
        DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD.value,
    }:
        return "production-structure mismatch: production breadth or conversion timing differs"
    if decision_kind is DecisionKind.CHOOSE_GOOD_OR_PASS.value:
        return "trading behavior mismatch: sale timing or Trade Lock response differs"
    if decision_kind in {
        DecisionKind.CHOOSE_SHIPMENT.value,
        DecisionKind.WHARF_SHIPMENT.value,
    }:
        return "shipping timing mismatch: VP conversion or Captain denial differs"
    if decision_kind in {DecisionKind.COLONIST_ALLOCATION.value, DecisionKind.STORAGE_PLAN.value}:
        return "colonist/economy allocation mismatch: downstream conversion differs"
    return "action divergence requires replay-context inspection"


def collect_action_divergence(
    *,
    model_policies: dict[str, PPOModelPolicy],
    seeds: Sequence[int],
    max_cases: int = 24,
) -> list[dict[str, Any]]:
    """Compare P0/P1/P2 on identical P0-led replay prefixes."""

    cases: list[dict[str, Any]] = []
    seen_keys: set[tuple[int, str, tuple[int, ...]]] = set()
    for seed in seeds:
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        prefix: list[dict[str, Any]] = []
        while not env.done and len(cases) < max_cases:
            if env.state is None or env.state.pending_decision is None:
                break
            actor = env.agent_selection
            decision = env.state.pending_decision
            mask = env.action_mask(actor)
            observation = env.observe(actor)
            details = {
                identifier: _top_k(model_policies[identifier], observation, mask)
                for identifier in LEARNER_ALIASES
            }
            selected = {
                identifier: details[identifier]["selected_action_id"]
                for identifier in LEARNER_ALIASES
            }
            key = (
                seed,
                decision.kind.value,
                tuple(int(value) for value in selected.values()),
            )
            if len(set(selected.values())) > 1 and key not in seen_keys:
                seen_keys.add(key)
                action_labels = {
                    identifier: _decode_label(
                        int(details[identifier]["selected_action_id"]), env.state
                    )
                    for identifier in LEARNER_ALIASES
                }
                cases.append(
                    {
                        "case_id": f"divergence_{len(cases) + 1:02d}",
                        "seed": seed,
                        "prefix_length": len(prefix),
                        "actor": actor,
                        "decision_kind": decision.kind.value,
                        "role": env.state.current_role.value if env.state.current_role else None,
                        "phase": env.state.phase.value,
                        "legal_action_ids": [
                            index for index, allowed in enumerate(mask) if allowed
                        ],
                        "selected_actions": selected,
                        "action_labels": action_labels,
                        "top_k": details,
                        "state_summary": _public_state_summary(env, actor),
                        "replay_prefix": prefix[-12:],
                        "diagnostic_interpretation": _divergence_interpretation(
                            decision.kind.value, action_labels
                        ),
                    }
                )
            action_id = int(details["P0"]["selected_action_id"])
            if action_id is None:
                break
            prefix.append(
                {
                    "actor": actor,
                    "decision_kind": decision.kind.value,
                    "action_id": action_id,
                }
            )
            env.step(action_id)
        if len(cases) >= max_cases:
            break
    return cases


_DIAGNOSTIC_WORKER_POLICIES: dict[str, PPOModelPolicy] = {}


def _init_diagnostic_worker(payloads: tuple[dict[str, str], ...]) -> None:
    global _DIAGNOSTIC_WORKER_POLICIES
    _DIAGNOSTIC_WORKER_POLICIES = load_model_policies(payloads)
    _DIAGNOSTIC_WORKER_POLICIES["P0"] = _DIAGNOSTIC_WORKER_POLICIES["D0"]


def _diagnostic_chunk(
    seeds: tuple[int, ...],
    learner: str,
    ecology: str,
    assignments: tuple[tuple[str, ...], ...],
) -> list[dict[str, Any]]:
    policies = _DIAGNOSTIC_WORKER_POLICIES
    if not policies:
        raise RuntimeError("diagnostic worker policies were not initialized")
    return [
        play_diagnostic_game(
            seed=seed,
            learner=learner,
            ecology=ecology,
            assignment_index=assignment_index,
            labels=labels,
            model_policies=policies,
        )
        for seed in seeds
        for assignment_index, labels in enumerate(assignments)
    ]


def run_diagnostic_evaluation(
    config: Mapping[str, Any], output_dir: str | Path, *, workers: int = 1
) -> dict[str, Any]:
    """Run all configured Track A tables and write resumable local artifacts."""

    if workers <= 0:
        raise ValueError("diagnostic workers must be positive")
    identities_by_id = identities(config)
    payloads = tuple(model_payloads(config))
    policies = load_model_policies(payloads) if workers == 1 else {}
    if workers == 1:
        policies["P0"] = policies["D0"]
    seeds = seed_set(config, "diag_primary")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    progress: dict[str, Any] = {
        "completed": [],
        "games": 0,
        "status": "RUNNING",
        "workers": workers,
    }
    write_json(output / "progress.json", progress)
    executor: ProcessPoolExecutor | None = None
    if workers > 1:
        executor = ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_diagnostic_worker,
            initargs=(payloads,),
        )
    try:
        for learner in LEARNER_ALIASES:
            for ecology in ECOLOGIES:
                assignments = ecology_assignments(ecology, learner)
                balance = assignment_balance(assignments, learner)
                if not balance["balanced"]:
                    raise ValueError(f"unbalanced diagnostic assignments for {learner}/{ecology}")
                if executor is None:
                    ecology_rows = _diagnostic_chunk(
                        tuple(seeds), learner, ecology, assignments
                    )
                else:
                    seed_chunks = tuple(
                        tuple(seeds[index::workers])
                        for index in range(min(workers, len(seeds)))
                    )
                    futures = [
                        executor.submit(
                            _diagnostic_chunk,
                            chunk,
                            learner,
                            ecology,
                            assignments,
                        )
                        for chunk in seed_chunks
                    ]
                    ecology_rows = [
                        row for future in futures for row in future.result()
                    ]
                    ecology_rows.sort(
                        key=lambda row: (int(row["seed"]), int(row["assignment_index"]))
                    )
                rows.extend(ecology_rows)
                write_json(
                    output / "evaluations" / f"{learner}_{ecology}.json",
                    {
                        "learner": learner,
                        "ecology": ecology,
                        "seeds": list(seeds),
                        "assignments": len(assignments),
                        "assignment_balance": balance,
                        "rows": ecology_rows,
                    },
                )
                progress["completed"].append(f"{learner}/{ecology}")
                progress["games"] = len(rows)
                write_json(output / "progress.json", progress)
    finally:
        if executor is not None:
            executor.shutdown(wait=True)
    if workers > 1:
        policies = load_model_policies(payloads)
        policies["P0"] = policies["D0"]
    aggregate = aggregate_rows(rows)
    write_json(output / "raw_games.json", rows)
    write_json(output / "behavior_metrics" / "summary.json", aggregate)
    write_json(
        output / "behavior_metrics" / "role_frequency.json",
        {key: value["behavior"]["role_frequency"] for key, value in aggregate.items()},
    )
    divergence = collect_action_divergence(
        model_policies=policies,
        seeds=seed_set(config, "diag_replay"),
        max_cases=int(config.get("diagnosis", {}).get("max_divergence_cases", 24)),
    )
    write_json(output / "divergence_cases" / "cases.json", divergence)
    manifest = {
        "protocol": "ppo_stage_e2_behavior_diagnosis_v2",
        "trained": False,
        "expert_bots_in_track_a": False,
        "learners": list(LEARNER_ALIASES),
        "ecologies": list(ECOLOGIES),
        "seeds": {
            "diag_primary": list(seeds),
            "diag_replay": list(seed_set(config, "diag_replay")),
            "diag_bootstrap": list(seed_set(config, "diag_bootstrap")),
        },
        "candidates": {key: item.to_dict() for key, item in identities_by_id.items()},
        "assignments": {
            f"{learner}/{ecology}": {
                "count": len(ecology_assignments(ecology, learner)),
                "balance": assignment_balance(ecology_assignments(ecology, learner), learner),
            }
            for learner in LEARNER_ALIASES
            for ecology in ECOLOGIES
        },
        "game_count": len(rows),
        "divergence_case_count": len(divergence),
        "status": "COMPLETE",
    }
    write_json(output / "manifest.json", manifest)
    progress.update({"status": "COMPLETE", "game_count": len(rows)})
    write_json(output / "progress.json", progress)
    return {"manifest": manifest, "summary": aggregate, "divergence_cases": divergence}


__all__ = [
    "DiagnosticIdentity",
    "ECOLOGIES",
    "ECOLOGY_LABELS",
    "LEARNER_ALIASES",
    "aggregate_rows",
    "assignment_balance",
    "collect_action_divergence",
    "ecology_assignments",
    "identities",
    "load_config",
    "model_payloads",
    "play_diagnostic_game",
    "run_diagnostic_evaluation",
    "seed_set",
    "unique_permutations",
    "validate_seed_namespaces",
]
