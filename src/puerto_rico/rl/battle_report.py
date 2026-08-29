"""Local, human-readable single-game reports for Stage E experiments.

Battle reports are intentionally an RL-layer/debug artifact.  They retain the
policy identity and complete semantic trace needed for manual inspection, but
are written below ``runs/game_reports/`` and are not part of the tracked
project reports.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from puerto_rico.bots.base import Policy
from puerto_rico.bots.cross_round_planning import cross_round_breakdown, next_round_position
from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBot,
    HaciendaHospiceExpansionBotV3,
    HaciendaHospiceExpansionBotV4,
    QuarryBuildingBot,
    QuarryBuildingBotV3,
    QuarryBuildingBotV4,
    SingleLuxuryDiversifiedBot,
    SingleLuxuryDiversifiedBotV3,
    SingleLuxuryDiversifiedBotV4,
)
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import (
    LegacyStrategicHeuristicBot,
    StrategicHeuristicBot,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import DecisionKind, Good
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.replay import Replay, action_to_dict
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.rl.env import PuertoRicoEnv


def _grouped_rank(ranking_groups: Sequence[Sequence[int]], seat: int) -> int:
    position = 1
    for group in ranking_groups:
        if seat in group:
            return position
        position += len(group)
    return position


def _policy_for_label(
    label: str,
    *,
    seed: int,
    permutation_index: int,
    seat: int,
    policies: Mapping[str, Policy],
) -> Policy:
    if label in policies:
        return policies[label]
    if label == "SLD_v3":
        return SingleLuxuryDiversifiedBotV4()
    if label == "SLD_v2":
        return SingleLuxuryDiversifiedBotV3()
    if label == "QB_v3":
        return QuarryBuildingBotV4()
    if label == "QB_v2":
        return QuarryBuildingBotV3()
    if label == "HHE_v3":
        return HaciendaHospiceExpansionBotV4()
    if label == "HHE_v2":
        return HaciendaHospiceExpansionBotV3()
    if label.startswith("StrategicHeuristicBot"):
        if "Legacy" in label or "Old" in label:
            return LegacyStrategicHeuristicBot()
        return StrategicHeuristicBot()
    if label.startswith(("SLD", "SingleLuxuryDiversifiedBot", "ExpertBot_01")):
        return SingleLuxuryDiversifiedBot()
    if label.startswith(("QB", "QuarryBuildingBot", "ExpertBot_02")):
        return QuarryBuildingBot()
    if label.startswith(("HHE", "HaciendaHospiceExpansionBot", "ExpertBot_03")):
        return HaciendaHospiceExpansionBot()
    if label in {"R", "Random"} or label.startswith("RandomBot"):
        random_seed = seed * 1_000_003 + (permutation_index + 1) * 10_007 + (seat + 1) * 97
        return RandomBot(seed=random_seed)
    raise ValueError(f"battle report has no policy for label {label!r}")


def _player_snapshot(player: Any, policy_label: str) -> dict[str, Any]:
    return {
        "player": player.seat,
        "seat": player.seat,
        "policy": policy_label,
        "money": player.doubloons,
        "doubloons": player.doubloons,
        "vp_chips": player.secret_vp,
        "vp_chips_acquired": player.vp_chips_acquired,
        "buildings": [
            {
                "building": building.kind.value,
                "occupied": building.occupied,
                "colonists": building.colonists,
                "capacity": building.colonist_slots,
            }
            for building in player.buildings
        ],
        "plantations": [
            {"tile": tile.kind.value, "occupied": tile.colonists > 0, "colonists": tile.colonists}
            for tile in player.plantations
        ],
        "quarries": [
            {"tile": tile.kind.value, "occupied": tile.colonists > 0, "colonists": tile.colonists}
            for tile in player.quarries
        ],
        "goods": {good.value: player.goods[good] for good in Good},
        "colonists": {
            "buildings": sum(building.colonists for building in player.buildings),
            "plantations_quarries": sum(
                tile.colonists for tile in (*player.plantations, *player.quarries)
            ),
            "san_juan": player.san_juan_colonists,
            "total_controlled": player.total_colonists,
        },
    }


def round_end_snapshot(
    env: PuertoRicoEnv, policy_labels: Sequence[str], round_number: int
) -> dict[str, Any]:
    """Serialize all four players at a round boundary."""

    if env.state is None:
        raise RuntimeError("cannot snapshot an uninitialized battle report environment")
    return {
        "round": round_number,
        "players": [
            _player_snapshot(player, policy_labels[player.seat]) for player in env.state.players
        ],
    }


def _final_summary(env: PuertoRicoEnv, policy_labels: Sequence[str]) -> dict[str, Any]:
    if env.state is None or not env.state.game_over:
        raise RuntimeError("cannot summarize a non-terminal battle report")
    return {
        "final_rank": {
            str(seat): _grouped_rank(env.state.ranking_groups, seat) for seat in range(4)
        },
        "final_scores": {str(seat): score for seat, score in env.final_scores.items()},
        "players": [
            {
                "seat": player.seat,
                "policy": policy_labels[player.seat],
                "final_total_vp": env.final_scores[player.seat],
                "vp_chips": player.secret_vp,
                "building_vp": sum(
                    BUILDING_CATALOG[building.kind].vp for building in player.buildings
                ),
                "large_building_bonus": large_building_bonus(player),
                "remaining_doubloons": player.doubloons,
                "final_goods": {good.value: player.goods[good] for good in Good},
            }
            for player in env.state.players
        ],
        "game_end_condition": sorted(env.state.triggered_end_conditions),
        "total_rounds": env.state.round_index,
        "winner_groups": [list(group) for group in env.state.ranking_groups],
        "exact_ties": [list(group) for group in env.state.ranking_groups if len(group) > 1],
    }


def play_battle(
    *,
    game_id: str,
    seed: int,
    labels: Sequence[str],
    policies: Mapping[str, Policy],
    permutation_index: int = 0,
) -> dict[str, Any]:
    """Play one game and return a replay-compatible report envelope."""

    if len(labels) != 4:
        raise ValueError("Stage E battle reports require four policy labels")
    policy_labels = tuple(str(label) for label in labels)
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    seat_policies = {
        seat: _policy_for_label(
            label,
            seed=seed,
            permutation_index=permutation_index,
            seat=seat,
            policies=policies,
        )
        for seat, label in enumerate(policy_labels)
    }
    decisions: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    last_round = env.state.round_index if env.state is not None else 1
    decision_index = 0
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("battle report environment has no pending decision")
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        legal_action_ids = [index for index, legal in enumerate(mask) if legal]
        if not legal_action_ids:
            raise RuntimeError("battle report encountered an empty action mask")
        before_action_count = len(env.state.semantic_actions)
        before_event_count = len(env.state.events)
        before_colonist_supply = env.state.colonist_supply
        before_colonist_ship = env.state.colonist_ship
        observation = env.observe(actor)
        cross_round_diagnostics = cross_round_breakdown(observation)
        cross_round_diagnostics["NEXT_ROUND_POSITION"] = float(next_round_position(observation))
        trading_house_before = [int(value) for value in observation["trading_house"]]
        action_id = seat_policies[actor].act(observation, decision, mask)
        if action_id not in legal_action_ids:
            raise RuntimeError("battle report policy returned an illegal action")
        explanation = getattr(seat_policies[actor], "last_explanation", None)
        if not isinstance(explanation, dict):
            explanation = None
        _observation, _reward, _terminated, _truncated, info = env.step(action_id)
        semantic_action = (
            action_to_dict(env.state.semantic_actions[-1])
            if len(env.state.semantic_actions) > before_action_count
            else None
        )
        events = [event_to_dict(event) for event in env.state.events[before_event_count:]]
        action_type = semantic_action.get("action_type") if semantic_action else None
        decisions.append(
            {
                "decision_index": decision_index,
                "round": decision.round_index,
                "seat": actor,
                "policy": policy_labels[actor],
                "decision_kind": decision.kind.value,
                "action_id": action_id,
                "legal_action_ids": legal_action_ids,
                "semantic_action": semantic_action,
                "micro_step": bool(info.get("micro_step", False)),
                "policy_explanation": explanation,
                "cross_round_diagnostics": {
                    key: round(float(value), 6) for key, value in cross_round_diagnostics.items()
                },
                "trading_house_before_count": sum(value > 0 for value in trading_house_before),
                "trading_house_after_count": len(env.state.trading_house),
                "trading_house_cleared": bool(trading_house_before and not env.state.trading_house),
                "events": events,
                "hacienda_extra_tile_event": bool(
                    decision.kind is DecisionKind.HACIENDA_OPTION
                    and action_type == "use_hacienda"
                    and any(event["event_type"] == "plantation_taken" for event in events)
                ),
                "hospice_applied": bool(
                    decision.kind is DecisionKind.HOSPICE_OPTION and action_type == "use_hospice"
                ),
                "hospice_colonist_source": (
                    "colonist_supply"
                    if decision.kind is DecisionKind.HOSPICE_OPTION
                    and action_type == "use_hospice"
                    and before_colonist_supply > 0
                    else (
                        "colonist_ship"
                        if decision.kind is DecisionKind.HOSPICE_OPTION
                        and action_type == "use_hospice"
                        and before_colonist_ship > 0
                        else None
                    )
                ),
            }
        )
        decision_index += 1
        current_round = env.state.round_index
        if current_round > last_round:
            for ended_round in range(last_round, current_round):
                snapshots.append(round_end_snapshot(env, policy_labels, ended_round))
            last_round = current_round
    if not snapshots or snapshots[-1]["round"] != last_round:
        snapshots.append(round_end_snapshot(env, policy_labels, last_round))
    if env.state is None:
        raise RuntimeError("battle report ended without a state")
    replay = Replay.from_state(env.state, env.state.semantic_actions)
    payload = replay.to_dict()
    payload.update(
        {
            "game_id": game_id,
            "policy_labels": list(policy_labels),
            "decision_trace": decisions,
            "round_end_snapshots": snapshots,
            "battle_summary": _final_summary(env, policy_labels),
        }
    )
    return payload


def render_markdown(payload: Mapping[str, Any]) -> str:
    """Render a stable human-readable report from the JSON envelope."""

    # JSON reports are written with sorted keys; normalize here as well so a
    # report rendered before and after a JSON round trip is byte-for-byte equal.
    payload = json.loads(json.dumps(dict(payload), ensure_ascii=False, sort_keys=True))
    lines = [
        f"# Stage E Battle Report — {payload['game_id']}",
        "",
        f"- Seed: `{payload['seed']}`",
        f"- Policies by seat: `{json.dumps(payload['policy_labels'], ensure_ascii=False)}`",
        f"- State hash: `{payload['state_hash']}`",
        "",
    ]
    actions = payload.get("decision_trace", [])
    snapshots = payload.get("round_end_snapshots", [])
    for round_number in sorted(
        {int(item["round"]) for item in actions} | {int(item["round"]) for item in snapshots}
    ):
        lines.extend([f"## Round {round_number}", "", "### Role Selection / Phase Actions", ""])
        for item in actions:
            if int(item["round"]) != round_number:
                continue
            semantic = item.get("semantic_action")
            semantic_text = (
                "micro-step (semantic action pending)"
                if semantic is None
                else json.dumps(semantic, ensure_ascii=False, sort_keys=True)
            )
            events = ", ".join(event["event_type"] for event in item.get("events", [])) or "none"
            lines.append(
                f"- Decision {item['decision_index']}: seat {item['seat']} "
                f"`{item['policy']}`; `{item['decision_kind']}`; action_id "
                f"`{item['action_id']}`; legal `{item['legal_action_ids']}`; "
                f"semantic `{semantic_text}`; events `{events}`"
            )
            explanation = item.get("policy_explanation")
            if isinstance(explanation, Mapping):
                lines.append(
                    "  - Rationale: active_tactics=`"
                    + json.dumps(explanation.get("active_tactics", []), ensure_ascii=False)
                    + "`; tactical_components=`"
                    + json.dumps(explanation.get("tactical_components", {}), ensure_ascii=False)
                    + "`; commitment=`"
                    + str(explanation.get("luxury_commitment"))
                    + "`"
                )
        for snapshot in snapshots:
            if int(snapshot["round"]) != round_number:
                continue
            lines.extend(["", "### Round-End Snapshot", ""])
            for player in snapshot["players"]:
                lines.append(
                    f"- Seat {player['seat']} `{player['policy']}` — money={player['money']}, "
                    f"VP chips={player['vp_chips']}, goods={player['goods']}, "
                    f"colonists={player['colonists']}"
                )
                lines.append(
                    f"  - Buildings: `{json.dumps(player['buildings'], ensure_ascii=False)}`"
                )
                lines.append(
                    "  - Plantations/Quarries: `"
                    + json.dumps(player["plantations"] + player["quarries"], ensure_ascii=False)
                    + "`"
                )
        lines.append("")
    summary = payload["battle_summary"]
    lines.extend(["## Final Summary", ""])
    lines.append(f"- Final rank: `{json.dumps(summary['final_rank'], ensure_ascii=False)}`")
    lines.append(f"- Final scores: `{json.dumps(summary['final_scores'], ensure_ascii=False)}`")
    lines.append(f"- Game end condition: `{summary['game_end_condition']}`")
    lines.append(f"- Total rounds: `{summary['total_rounds']}`")
    lines.append(f"- Winner groups: `{summary['winner_groups']}`")
    lines.append(f"- Exact ties: `{summary['exact_ties']}`")
    lines.append("")
    for player in summary["players"]:
        lines.append(
            f"- Seat {player['seat']} `{player['policy']}`: total VP={player['final_total_vp']}, "
            f"chips={player['vp_chips']}, building VP={player['building_vp']}, "
            f"large-building bonus={player['large_building_bonus']}, "
            f"money={player['remaining_doubloons']}, goods={player['final_goods']}"
        )
    return "\n".join(lines) + "\n"


def write_battle_report(payload: Mapping[str, Any], output_dir: str | Path) -> tuple[Path, Path]:
    """Write ``<game_id>.json`` and ``<game_id>.md`` below the local report path."""

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    game_id = str(payload["game_id"])
    json_path = directory / f"{game_id}.json"
    markdown_path = directory / f"{game_id}.md"
    canonical_payload = json.loads(json.dumps(dict(payload), ensure_ascii=False, sort_keys=True))
    json_path.write_text(
        json.dumps(canonical_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(render_markdown(canonical_payload), encoding="utf-8")
    return json_path, markdown_path


__all__ = ["play_battle", "render_markdown", "round_end_snapshot", "write_battle_report"]
