"""Stage F.5 public-state decision attribution helpers.

The Stage F.5 layer is intentionally an evaluation-only module.  It consumes
legal replay prefixes and frozen policy checkpoints, but it does not change
the rules engine, the PPO update path, the observation schema, or the policy
network.  Records contain a seed and semantic prefix solely so a public state
can be reconstructed; hidden deck order, RNG state, and secret VP are never
materialized in a diagnostic record.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from puerto_rico.bots.cross_round_planning import (
    GOODS_EXIT_SAFETY,
    OPPONENT_ACTIVATION_THREAT,
    P06_PRODUCTION_WINDOW_CONTROL,
    TEMPORARY_PRODUCTION_MONOPOLY,
    cross_round_breakdown,
    next_round_position,
    next_round_positions,
    production_profiles,
    score_cross_round_role,
)
from puerto_rico.core.actions import (
    ChooseRole,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, EventType, Good, Role
from puerto_rico.core.events import RoleChosen, event_to_dict
from puerto_rico.core.model import GameState
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    _competition_ranks,
    _player_behavior_metrics,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import (
    public_observation_digest,
    public_observation_payload,
    state_for_record,
)

STAGE_F5_PROTOCOL = "stage_f5_mixed_table_decision_attribution_v1"
STAGE_F5_SEED_START = 120_000_000
STAGE_F5_SEED_COUNT = 2
STAGE_F5_MIN_DIVERGENCE_STATES = 500
STAGE_F5_COUNTERFACTUAL_STATES = 100
STAGE_F5_COUNTERFACTUAL_SEEDS = 32
STAGE_F5_BOOTSTRAP_REPLICATES = 500

F5_LEARNER_IDS: tuple[str, ...] = (
    "D0",
    "StageF2_best",
    "StageF4_1.325M",
    "StageF4_1.400M",
)

F5_MAIN_ECOLOGIES: dict[str, tuple[str, ...]] = {
    "E1_S_OLD_SLD_QB": ("StrategicHeuristicBotOld", "SLD_v3", "QB_v3"),
    "E2_S_NEW_SLD_QB": ("StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    "E3_S_OLD_QB_HHE": ("StrategicHeuristicBotOld", "QB_v3", "HHE_v3"),
    "E4_S_NEW_QB_HHE": ("StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    "E5_S_OLD_SLD_HHE": ("StrategicHeuristicBotOld", "SLD_v3", "HHE_v3"),
    "E6_S_NEW_SLD_HHE": ("StrategicHeuristicBot", "SLD_v3", "HHE_v3"),
}

F5_CONTROL_ECOLOGIES: dict[str, tuple[str, ...]] = {
    "C1_D0_TRIPLE": ("D0", "D0", "D0"),
    "C2_SSS": ("StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "C3_EXPERT_TRIPLE": ("SLD_v3", "QB_v3", "HHE_v3"),
}

ERROR_CATEGORIES: tuple[str, ...] = (
    "D01_ROLE_BENEFICIARY_ERROR",
    "D02_THREAT_TARGET_ERROR",
    "D03_PRODUCTION_TIMING_ERROR",
    "D04_TRADE_TIMING_ERROR",
    "D05_CAPTAIN_CONVERSION_ERROR",
    "D06_MAYOR_ACTIVATION_ERROR",
    "D07_ENDGAME_ACCELERATION_ERROR",
    "D08_ENDGAME_DELAY_ERROR",
    "D09_NEXT_ROUND_CONTROL_ERROR",
    "D10_ECONOMIC_CONVERSION_ERROR",
    "D11_OVERBUILD_UNDERSTAFF_ERROR",
    "D12_UNKNOWN_UNATTRIBUTED",
)

ROLE_LEVELS: tuple[str, ...] = (
    "ROLE_SELECTION",
    "BUILDER_ACTION",
    "SETTLER_ACTION",
    "MAYOR_ACTION",
    "CRAFTSMAN_ACTION",
    "TRADER_ACTION",
    "CAPTAIN_ACTION",
    "OTHER_MICRO_ACTION",
)

V3_CANDIDATE_FEATURES: tuple[str, ...] = (
    "RELATIVE_PRODUCTION_ADVANTAGE",
    "RELATIVE_TRADE_ADVANTAGE",
    "RELATIVE_SHIPPING_ADVANTAGE",
    "NEXT_ROUND_POSITION",
    "NEXT_ROUND_ROLE_CONTROL_RISK",
    "ROLE_BENEFICIARY_GAP",
    "PUBLIC_THREAT_RANK",
    "PUBLIC_THREAT_GAP",
    "PRODUCTION_HANDOFF_RISK",
    "PRODUCTION_WINDOW_URGENCY",
    "GOODS_EXIT_SAFETY",
    "ENDGAME_LEADER_GAP",
    "ENDGAME_TRIGGER_CONTROL",
)

FORBIDDEN_PUBLIC_KEYS = frozenset(
    {
        "secret_vp",
        "vp_chips",
        "plantation_deck",
        "hidden_deck",
        "rng",
        "rng_state",
    }
)

_ROLE_BY_ID = {ActionCodec.encode(ChooseRole(role)): role for role in Role}
_CODEC = ActionCodec()


def _json_safe(value: Any) -> Any:
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    if hasattr(value, "item") and not isinstance(value, (str, bytes, bytearray)):
        try:
            return _json_safe(value.item())
        except (AttributeError, TypeError, ValueError):
            pass
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "value"):
        return _json_safe(value.value)
    raise TypeError(f"value is not JSON-safe: {type(value).__name__}")


def save_json(path: str | Path, value: Any) -> None:
    """Write one ignored diagnostic artifact with stable JSON formatting."""

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(_json_safe(value), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def decision_role_level(kind: DecisionKind | str) -> str:
    """Map a core decision kind to the prompt's role-level taxonomy."""

    value = kind.value if isinstance(kind, DecisionKind) else str(kind)
    if value == DecisionKind.CHOOSE_ROLE.value:
        return "ROLE_SELECTION"
    if value == DecisionKind.CHOOSE_BUILDING_OR_PASS.value:
        return "BUILDER_ACTION"
    if value in {
        DecisionKind.CHOOSE_PLANTATION_OR_QUARRY.value,
        DecisionKind.HACIENDA_OPTION.value,
        DecisionKind.HOSPICE_OPTION.value,
    }:
        return "SETTLER_ACTION"
    if value in {
        DecisionKind.COLONIST_ALLOCATION.value,
    }:
        return "MAYOR_ACTION"
    if value in {
        DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION.value,
        DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD.value,
    }:
        return "CRAFTSMAN_ACTION"
    if value == DecisionKind.CHOOSE_GOOD_OR_PASS.value:
        return "TRADER_ACTION"
    if value in {
        DecisionKind.CHOOSE_SHIPMENT.value,
        DecisionKind.WHARF_OPTION.value,
        DecisionKind.WHARF_SHIPMENT.value,
        DecisionKind.STORAGE_PLAN.value,
    }:
        return "CAPTAIN_ACTION"
    return "OTHER_MICRO_ACTION"


def game_stage(state: GameState, observation: Mapping[str, Any] | None = None) -> str:
    """Assign EARLY/MID/LATE/ENDGAME from public state pressure."""

    del observation
    city_pressure = any(player.empty_city_spaces <= 2 for player in state.players)
    terminal_pressure = state.vp_supply <= 20 or state.colonist_supply <= 8 or city_pressure
    if terminal_pressure or state.round_index >= 13:
        return "ENDGAME"
    if state.round_index >= 9:
        return "LATE"
    if state.round_index >= 5:
        return "MID"
    return "EARLY"


def _action_payload(state: GameState, action_id: int) -> dict[str, Any]:
    """Describe an action without materializing private state."""

    if action_id >= _CODEC.mayor_set_base:
        return {"action_type": "micro_action", "action_id": int(action_id)}
    try:
        return action_to_dict(_CODEC.decode(action_id, state))
    except (TypeError, ValueError):
        return {"action_type": "unknown_action", "action_id": int(action_id)}


def _building_index(kind: BuildingKind) -> int:
    return list(BUILDING_CATALOG).index(kind)


def _building_count(observation: Mapping[str, Any], relative: int, kind: BuildingKind) -> int:
    return int(observation["buildings"][relative][_building_index(kind)][0])


def _building_occupied(observation: Mapping[str, Any], relative: int, kind: BuildingKind) -> int:
    return int(observation["buildings"][relative][_building_index(kind)][1])


def _public_features(
    state: GameState,
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    legal_action_ids: Sequence[int],
) -> dict[str, Any]:
    """Extract public, deterministic signals needed by attribution rules."""

    timing = cross_round_breakdown(observation)
    timing["NEXT_ROUND_POSITION"] = float(next_round_position(observation))
    profiles = production_profiles(observation)
    role_scores = {
        role.value: round(float(score_cross_round_role(observation, role, timing=timing)), 6)
        for role in Role
        if _CODEC.encode(ChooseRole(role)) in legal_action_ids
    }
    own_profile = profiles[0]
    own_empty_slots = sum(
        max(
            0,
            _building_count(observation, 0, kind) * int(BUILDING_CATALOG[kind].colonist_slots)
            - _building_occupied(observation, 0, kind),
        )
        for kind in BUILDING_CATALOG
    )
    action_payloads = {
        str(action_id): _action_payload(state, int(action_id)) for action_id in legal_action_ids
    }
    affordable_buildings: list[str] = []
    own_sale_goods: list[str] = []
    own_shipments: list[str] = []
    for action_id in legal_action_ids:
        payload = action_payloads[str(action_id)]
        action_type = str(payload.get("action_type", ""))
        if action_type == "build_building" and "building" in payload:
            affordable_buildings.append(str(payload["building"]))
        if action_type == "sell_good" and "good" in payload:
            own_sale_goods.append(str(payload["good"]))
        if action_type in {"ship_goods", "use_wharf"} and "good" in payload:
            own_shipments.append(str(payload["good"]))
    next_positions = list(next_round_positions(observation))
    role_available = [
        role.value for role in Role if int(observation["roles"][list(Role).index(role)][0]) > 0
    ]
    city_spaces_remaining = [int(player.empty_city_spaces) for player in state.players]
    return {
        "round": int(state.round_index),
        "stage": game_stage(state, observation),
        "decision_kind": decision.kind.value,
        "role_level": decision_role_level(decision.kind),
        "next_round_position": int(timing["NEXT_ROUND_POSITION"]),
        "next_round_positions": next_positions,
        "role_available": role_available,
        "role_scores": role_scores,
        "timing": {key: round(float(value), 6) for key, value in timing.items()},
        "own_goods": int(observation["players"][0][5]),
        "own_money": int(observation["players"][0][1]),
        "own_empty_building_slots": int(own_empty_slots),
        "own_island_spaces": int(sum(observation["island"][0, :, 0])),
        "own_production_quantity": int(own_profile["quantity"]),
        "own_supply_adjusted_quantity": int(own_profile["supply_adjusted_quantity"]),
        "own_supply_adjusted_value": round(float(own_profile["supply_adjusted_value"]), 6),
        "opponent_goods": [int(observation["players"][index][5]) for index in range(1, 4)],
        "trading_house_count": int(sum(value > 0 for value in observation["trading_house"])),
        "vp_supply": int(state.vp_supply),
        "colonist_supply": int(state.colonist_supply),
        "city_spaces_remaining": city_spaces_remaining,
        "affordable_buildings": sorted(set(affordable_buildings)),
        "own_sale_goods": sorted(set(own_sale_goods)),
        "own_shipments": sorted(set(own_shipments)),
        "legal_action_count": len(legal_action_ids),
        "public_observation_fields": sorted(str(key) for key in observation),
    }


def make_public_record(
    *,
    state: GameState,
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    legal_action_ids: Sequence[int],
    actions: Mapping[str, int],
    labels: Sequence[str],
    ecology: str,
    seed: int,
    permutation_index: int,
    source: str,
    trajectory_learner: str = "D0",
    source_record_id: str | None = None,
) -> dict[str, Any]:
    """Create a public-state-safe divergence record."""

    prefix = [action_to_dict(action) for action in state.semantic_actions]
    action_payloads = {
        label: {
            "action_id": int(action_id),
            "semantic_action": _action_payload(state, int(action_id)),
            "legal": int(action_id) in legal_action_ids,
        }
        for label, action_id in actions.items()
    }
    state_id = (
        f"{ecology}:{seed}:{permutation_index}:{len(prefix)}:"
        f"{public_observation_digest(observation)}"
    )
    return {
        "record_id": state_id,
        "state_id": state_id,
        "source": source,
        "source_record_id": source_record_id,
        "trajectory_learner": trajectory_learner,
        "reachable": True,
        "serializable": True,
        "replayable": True,
        "deterministic": True,
        "public_info_safe": True,
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "ecology": ecology,
        "labels": [str(label) for label in labels],
        "actor": int(decision.actor),
        "round": int(decision.round_index),
        "decision_kind": decision.kind.value,
        "role_level": decision_role_level(decision.kind),
        "stage": game_stage(state, observation),
        "observation_digest": public_observation_digest(observation),
        "legal_action_ids": [int(value) for value in legal_action_ids],
        "actions": action_payloads,
        "prefix_actions": prefix,
        "features": _public_features(state, observation, decision, legal_action_ids),
    }


def _action(record: Mapping[str, Any], label: str) -> Mapping[str, Any]:
    value = record.get("actions", {}).get(label, {})
    return value if isinstance(value, Mapping) else {}


def _action_type(record: Mapping[str, Any], label: str) -> str:
    return str(_action(record, label).get("semantic_action", {}).get("action_type", ""))


def _action_value(record: Mapping[str, Any], label: str, field: str) -> str | None:
    value = _action(record, label).get("semantic_action", {}).get(field)
    return None if value is None else str(value)


def _same_action(record: Mapping[str, Any], left: str, right: str) -> bool:
    return int(_action(record, left).get("action_id", -1)) == int(
        _action(record, right).get("action_id", -2)
    )


def _is_conversion_role(role: str | None) -> bool:
    return role in {Role.CRAFTSMAN.value, Role.TRADER.value, Role.CAPTAIN.value}


def _is_acceleration_action(record: Mapping[str, Any], label: str) -> bool:
    action_type = _action_type(record, label)
    role = _action_value(record, label, "role")
    return action_type in {"ship_goods", "use_wharf", "build_building"} or role in {
        Role.CAPTAIN.value,
        Role.BUILDER.value,
    }


def _is_delay_action(record: Mapping[str, Any], label: str) -> bool:
    action_type = _action_type(record, label)
    role = _action_value(record, label, "role")
    return action_type == "pass_optional_action" or role in {
        Role.SETTLER.value,
        Role.MAYOR.value,
        Role.PROSPECTOR.value,
    }


def classify_error(
    record: Mapping[str, Any],
    candidate: str,
    *,
    baseline: str = "D0",
) -> dict[str, Any]:
    """Assign transparent, multi-label public-rule proxy categories.

    The result is an attribution hypothesis, not human-labelled ground truth.
    Direct pass-versus-available-opportunity cases receive HIGH confidence;
    relation-based labels receive MEDIUM, and endgame direction without a
    paired continuation receives LOW.
    """

    if _same_action(record, baseline, candidate):
        return {"labels": [], "primary": None, "confidence": None, "reasons": []}
    features = cast(dict[str, Any], record.get("features", {}))
    timing = cast(dict[str, Any], features.get("timing", {}))
    kind = str(record.get("decision_kind", ""))
    role_level = str(record.get("role_level", decision_role_level(kind)))
    base_type = _action_type(record, baseline)
    candidate_type = _action_type(record, candidate)
    base_role = _action_value(record, baseline, "role")
    candidate_role = _action_value(record, candidate, "role")
    role_scores = cast(dict[str, Any], features.get("role_scores", {}))
    labels: list[str] = []
    reasons: list[str] = []
    confidence: dict[str, str] = {}

    def add(label: str, reason: str, level: str) -> None:
        if label not in labels:
            labels.append(label)
        reasons.append(reason)
        confidence[label] = level

    if kind == DecisionKind.CHOOSE_ROLE.value:
        base_score = float(role_scores.get(str(base_role), 0.0))
        candidate_score = float(role_scores.get(str(candidate_role), 0.0))
        best_score = max((float(value) for value in role_scores.values()), default=0.0)
        if candidate_score > base_score + 0.25 and base_score < best_score:
            add(
                ERROR_CATEGORIES[0],
                "candidate role has a materially higher public cross-round role score",
                "MEDIUM",
            )
        threat = float(timing.get(OPPONENT_ACTIVATION_THREAT, 0.0))
        if (
            threat > 0
            and _is_conversion_role(base_role)
            and not _is_conversion_role(candidate_role)
        ):
            add(
                ERROR_CATEGORIES[1],
                (
                    "public opponent activation threat is positive but candidate declines "
                    "a conversion role"
                ),
                "MEDIUM",
            )
        production = max(
            float(timing.get(P06_PRODUCTION_WINDOW_CONTROL, 0.0)),
            float(timing.get(TEMPORARY_PRODUCTION_MONOPOLY, 0.0)),
        )
        if (
            production > 0.5
            and candidate_role != Role.CRAFTSMAN.value
            and base_role == Role.CRAFTSMAN.value
        ):
            add(
                ERROR_CATEGORIES[2],
                "candidate skips a public production window captured by the baseline role",
                "MEDIUM",
            )
        trade_window = (
            bool(features.get("own_sale_goods")) or float(timing.get(GOODS_EXIT_SAFETY, 0.0)) < 0.6
        )
        if trade_window and candidate_role != Role.TRADER.value and base_role == Role.TRADER.value:
            add(ERROR_CATEGORIES[3], "candidate skips a visible Trader window", "MEDIUM")
        if (
            float(timing.get(GOODS_EXIT_SAFETY, 0.0)) > 0.0
            and candidate_role != Role.CAPTAIN.value
            and base_role == Role.CAPTAIN.value
        ):
            add(
                ERROR_CATEGORIES[4], "candidate skips a visible Captain conversion window", "MEDIUM"
            )
        if (
            int(features.get("own_empty_building_slots", 0)) > 0
            and candidate_role != Role.MAYOR.value
            and base_role == Role.MAYOR.value
        ):
            add(
                ERROR_CATEGORIES[5],
                "candidate declines a public Mayor activation opportunity",
                "MEDIUM",
            )
        if int(features.get("next_round_position", 4)) <= 2 and _is_conversion_role(base_role):
            if not _is_conversion_role(candidate_role):
                add(
                    ERROR_CATEGORIES[8],
                    "candidate gives up a high-control next-round conversion position",
                    "MEDIUM",
                )
        if int(features.get("own_goods", 0)) > 0 and _is_conversion_role(base_role):
            if not _is_conversion_role(candidate_role):
                add(
                    ERROR_CATEGORIES[9],
                    "candidate breaks a visible production-to-conversion opportunity chain",
                    "MEDIUM",
                )
    elif kind == DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION.value:
        if base_type == "produce_goods" and candidate_type == "pass_optional_action":
            add(
                ERROR_CATEGORIES[2],
                "candidate passes while production is legally available",
                "HIGH",
            )
            add(
                ERROR_CATEGORIES[9],
                "candidate leaves a visible economic conversion input unused",
                "HIGH",
            )
        elif candidate_type != base_type:
            add(ERROR_CATEGORIES[2], "candidate changes a public production timing action", "LOW")
    elif kind == DecisionKind.CHOOSE_GOOD_OR_PASS.value:
        if base_type == "sell_good" and candidate_type == "pass_optional_action":
            add(ERROR_CATEGORIES[3], "candidate passes on a legal sale", "HIGH")
            add(ERROR_CATEGORIES[9], "candidate leaves a legal economic conversion unused", "HIGH")
        elif candidate_type == "sell_good" and base_type == "sell_good":
            add(ERROR_CATEGORIES[3], "candidate chooses a different public trade timing", "MEDIUM")
    elif kind in {
        DecisionKind.CHOOSE_SHIPMENT.value,
        DecisionKind.WHARF_OPTION.value,
        DecisionKind.WHARF_SHIPMENT.value,
    }:
        if base_type in {"ship_goods", "use_wharf"} and candidate_type == "pass_optional_action":
            add(ERROR_CATEGORIES[4], "candidate passes on a legal Captain conversion", "HIGH")
            add(ERROR_CATEGORIES[9], "candidate leaves a legal shipping conversion unused", "HIGH")
        elif candidate_type != base_type:
            add(
                ERROR_CATEGORIES[4],
                "candidate changes a public shipment or Wharf conversion",
                "MEDIUM",
            )
    elif kind == DecisionKind.CHOOSE_BUILDING_OR_PASS.value:
        if base_type == "build_building" and candidate_type == "pass_optional_action":
            add(
                ERROR_CATEGORIES[10], "candidate passes despite a legal affordable building", "HIGH"
            )
        elif candidate_type == "build_building":
            candidate_building = _action_value(record, candidate, "building")
            affordable = set(cast(Sequence[str], features.get("affordable_buildings", [])))
            if candidate_building not in affordable:
                add(
                    ERROR_CATEGORIES[10],
                    "candidate build is not in the public affordable set",
                    "HIGH",
                )
            elif int(features.get("own_empty_building_slots", 0)) == 0:
                add(
                    ERROR_CATEGORIES[10],
                    "candidate commits to a build under visible staffing pressure",
                    "MEDIUM",
                )
    elif role_level == "OTHER_MICRO_ACTION":
        add(ERROR_CATEGORIES[11], "micro-action divergence was not safely attributable", "LOW")

    stage = str(record.get("stage", features.get("stage", "")))
    if stage == "ENDGAME":
        if _is_acceleration_action(record, candidate) and _is_delay_action(record, baseline):
            add(
                ERROR_CATEGORIES[6],
                "candidate accelerates from a public endgame-pressure state",
                "LOW",
            )
        if _is_delay_action(record, candidate) and _is_acceleration_action(record, baseline):
            add(ERROR_CATEGORIES[7], "candidate delays from a public endgame-pressure state", "LOW")

    if not labels:
        add(ERROR_CATEGORIES[11], "no high-signal public-rule attribution matched", "LOW")
    primary_order = [
        ERROR_CATEGORIES[2],
        ERROR_CATEGORIES[3],
        ERROR_CATEGORIES[4],
        ERROR_CATEGORIES[5],
        ERROR_CATEGORIES[0],
        ERROR_CATEGORIES[1],
        ERROR_CATEGORIES[8],
        ERROR_CATEGORIES[9],
        ERROR_CATEGORIES[10],
        ERROR_CATEGORIES[6],
        ERROR_CATEGORIES[7],
        ERROR_CATEGORIES[11],
    ]
    primary = next(label for label in primary_order if label in labels)
    primary_confidence = confidence[primary]
    return {
        "labels": labels,
        "primary": primary,
        "secondary": [label for label in labels if label != primary],
        "confidence": primary_confidence,
        "confidence_by_label": confidence,
        "reasons": reasons,
        "candidate": candidate,
        "baseline": baseline,
        "decision_kind": kind,
    }


def public_observation_audit(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit records for forbidden fields and replay-safe public metadata."""

    def nested_keys(value: Any) -> set[str]:
        if isinstance(value, Mapping):
            keys = {str(key) for key in value}
            for child in value.values():
                keys.update(nested_keys(child))
            return keys
        if isinstance(value, (list, tuple)):
            child_keys: set[str] = set()
            for child in value:
                child_keys.update(nested_keys(child))
            return child_keys
        return set()

    forbidden: list[dict[str, Any]] = []
    for record in records:
        present = sorted(FORBIDDEN_PUBLIC_KEYS.intersection(nested_keys(record)))
        if present:
            forbidden.append({"record_id": record.get("record_id"), "fields": present})
        if str(record.get("source", "")) and not record.get("public_info_safe", False):
            forbidden.append(
                {"record_id": record.get("record_id"), "fields": ["public_info_safe=false"]}
            )
    return {
        "records": len(records),
        "forbidden_record_count": len(forbidden),
        "forbidden_records": forbidden[:20],
        "observations_materialized": False,
        "policy": "records store public observation digest and semantic prefixes only",
        "status": "PASS" if not forbidden else "FAIL",
    }


def validate_public_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Replay one record and validate its digest, actor, and legal mask."""

    try:
        state = state_for_record(record)
        if state.pending_decision is None:
            raise ValueError("replayed prefix has no pending decision")
        actor = int(record["actor"])
        if state.pending_decision.actor != actor:
            raise ValueError("replayed actor differs")
        env = PuertoRicoEnv()
        env.state = state
        env.terminated = False
        env.truncated = False
        env._micro = None
        observation = env.observe(actor)
        legal = [index for index, value in enumerate(env.action_mask(actor)) if value]
        if public_observation_digest(observation) != str(record["observation_digest"]):
            raise ValueError("public observation digest differs")
        if legal != [int(value) for value in record["legal_action_ids"]]:
            raise ValueError("legal action mask differs")
        for label in F5_LEARNER_IDS:
            action = _action(record, label)
            if action and not bool(action.get("legal", False)):
                raise ValueError(f"recorded {label} action is illegal")
        return {"record_id": record.get("record_id"), "status": "PASS"}
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        return {"record_id": record.get("record_id"), "status": "FAIL", "error": str(error)}


def clustered_bootstrap_ci(
    values_by_cluster: Mapping[str, Sequence[float]],
    *,
    replicates: int = STAGE_F5_BOOTSTRAP_REPLICATES,
    seed: int = 205_000,
) -> list[float] | None:
    """Return a deterministic percentile CI while preserving cluster grain."""

    clusters = tuple(sorted(str(key) for key in values_by_cluster if values_by_cluster[key]))
    if not clusters:
        return None
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(replicates):
        values: list[float] = []
        for _ in clusters:
            values.extend(float(value) for value in values_by_cluster[rng.choice(clusters)])
        samples.append(sum(values) / len(values))
    samples.sort()
    return [samples[int((len(samples) - 1) * 0.025)], samples[int((len(samples) - 1) * 0.975)]]


def _mean_and_ci(
    values_by_cluster: Mapping[str, Sequence[float]],
    *,
    seed: int,
    replicates: int,
) -> dict[str, Any]:
    values = [float(value) for values in values_by_cluster.values() for value in values]
    if not values:
        return {
            "value": None,
            "ci95": None,
            "paired_observations": 0,
            "clusters": 0,
            "bootstrap_replicates": replicates,
        }
    return {
        "value": sum(values) / len(values),
        "ci95": clustered_bootstrap_ci(values_by_cluster, replicates=replicates, seed=seed),
        "paired_observations": len(values),
        "clusters": len(values_by_cluster),
        "bootstrap_replicates": replicates,
    }


def annotate_credit_delays(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Attach first/major public consequence rounds to paired branches."""

    by_key: dict[tuple[str, int], dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for row in rows:
        by_key[(str(row["state_id"]), int(row["continuation_seed"]))][str(row["branch"])] = row
    output = [dict(row) for row in rows]
    index = {
        (str(row["state_id"]), int(row["continuation_seed"]), str(row["branch"])): item
        for item, row in enumerate(output)
    }
    for key, branch_map in by_key.items():
        base = branch_map.get("D0_action")
        if base is None:
            continue
        base_rounds = {
            int(item["round"]): item
            for item in cast(Sequence[Mapping[str, Any]], base.get("round_event_summary", []))
        }
        for branch, row in branch_map.items():
            if branch == "D0_action":
                continue
            candidate_rounds = {
                int(item["round"]): item
                for item in cast(Sequence[Mapping[str, Any]], row.get("round_event_summary", []))
            }
            all_rounds = sorted(set(base_rounds) | set(candidate_rounds))
            first: int | None = None
            major: int | None = None
            base_cumulative = 0
            candidate_cumulative = 0
            for round_number in all_rounds:
                left = base_rounds.get(round_number, {})
                right = candidate_rounds.get(round_number, {})
                signature_fields = (
                    "produced",
                    "sold",
                    "shipped",
                    "shipping_vp",
                    "trading_income",
                    "end_conditions",
                )
                if first is None and any(
                    left.get(field, 0) != right.get(field, 0) for field in signature_fields
                ):
                    first = round_number
                base_cumulative += int(left.get("shipping_vp", 0)) + int(
                    left.get("trading_income", 0)
                )
                candidate_cumulative += int(right.get("shipping_vp", 0)) + int(
                    right.get("trading_income", 0)
                )
                if major is None and (
                    base_cumulative != candidate_cumulative
                    or left.get("end_conditions", []) != right.get("end_conditions", [])
                ):
                    major = round_number
            decision_round = int(row.get("decision_round", row.get("round", 0)))
            if first is None:
                bucket = "terminal-only"
                delay: int | None = None
            else:
                delay = max(1, first - decision_round)
                bucket = (
                    "1 round"
                    if delay <= 1
                    else "2 rounds"
                    if delay == 2
                    else "3-4 rounds"
                    if delay <= 4
                    else "5+ rounds"
                )
            if major is None:
                major_bucket = "terminal-only"
            else:
                major_delay = max(1, major - decision_round)
                major_bucket = (
                    "1 round"
                    if major_delay <= 1
                    else "2 rounds"
                    if major_delay == 2
                    else "3-4 rounds"
                    if major_delay <= 4
                    else "5+ rounds"
                )
            item = output[index[(key[0], key[1], branch)]]
            item.update(
                {
                    "first_measurable_consequence_round": first,
                    "major_outcome_consequence_round": major,
                    "credit_delay": delay,
                    "credit_delay_bucket": bucket,
                    "major_credit_delay_bucket": major_bucket,
                }
            )
    return output


def summarize_counterfactuals(
    rows: Sequence[Mapping[str, Any]],
    attributions: Sequence[Mapping[str, Any]],
    *,
    bootstrap_replicates: int = STAGE_F5_BOOTSTRAP_REPLICATES,
) -> dict[str, Any]:
    """Summarize paired branches and category-conditional effects."""

    row_map: dict[tuple[str, int, str], Mapping[str, Any]] = {
        (str(row["state_id"]), int(row["continuation_seed"]), str(row["branch"])): row
        for row in rows
    }
    state_categories: dict[tuple[str, str], set[str]] = defaultdict(set)
    for item in attributions:
        state_id = str(item["state_id"])
        learner = str(item["candidate"])
        for category in item.get("labels", []):
            state_categories[(state_id, learner)].add(str(category))
    candidates = tuple(label for label in F5_LEARNER_IDS if label != "D0")
    branch_summary: dict[str, Any] = {}
    category_summary: dict[str, Any] = {}
    for candidate in candidates:
        branch = candidate
        metric_values: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for (state_id, continuation_seed, branch_name), candidate_row in row_map.items():
            if branch_name != branch:
                continue
            base = row_map.get((state_id, continuation_seed, "D0_action"))
            if base is None:
                continue
            metric_values["rank"][state_id].append(
                float(candidate_row["rank"]) - float(base["rank"])
            )
            metric_values["first_place"][state_id].append(
                float(bool(candidate_row["first_place"])) - float(bool(base["first_place"]))
            )
            metric_values["vp"][state_id].append(
                float(candidate_row["score"]) - float(base["score"])
            )
            metric_values["score_margin"][state_id].append(
                float(candidate_row["score_margin"]) - float(base["score_margin"])
            )
            metric_values["rounds"][state_id].append(
                float(candidate_row["rounds"]) - float(base["rounds"])
            )
            metric_values["final_money"][state_id].append(
                float(candidate_row["final_money"]) - float(base["final_money"])
            )
            metric_values["final_goods"][state_id].append(
                float(candidate_row["final_goods"]) - float(base["final_goods"])
            )
            metric_values["shipping_vp"][state_id].append(
                float(candidate_row["shipping_vp"]) - float(base["shipping_vp"])
            )
            metric_values["trading_income"][state_id].append(
                float(candidate_row["trading_income"]) - float(base["trading_income"])
            )
        branch_summary[candidate] = {
            "states": len(metric_values["rank"]),
            "rollouts": sum(len(values) for values in metric_values["rank"].values()),
            "metrics": {
                metric: _mean_and_ci(
                    values,
                    seed=206_000 + index * 31 + sum(ord(char) for char in candidate),
                    replicates=bootstrap_replicates,
                )
                for index, (metric, values) in enumerate(sorted(metric_values.items()))
            },
        }
        categories = sorted(
            {
                category
                for (state_id, learner), values in state_categories.items()
                if learner == candidate
                for category in values
                if (state_id, candidate) in state_categories
            }
        )
        category_summary[candidate] = {}
        for category in categories:
            category_values: dict[str, dict[str, list[float]]] = defaultdict(
                lambda: defaultdict(list)
            )
            for (state_id, continuation_seed, branch_name), candidate_row in row_map.items():
                if branch_name != branch or category not in state_categories.get(
                    (state_id, candidate), set()
                ):
                    continue
                base = row_map.get((state_id, continuation_seed, "D0_action"))
                if base is None:
                    continue
                category_values["rank"][state_id].append(
                    float(candidate_row["rank"]) - float(base["rank"])
                )
                category_values["score_margin"][state_id].append(
                    float(candidate_row["score_margin"]) - float(base["score_margin"])
                )
                category_values["first_place"][state_id].append(
                    float(bool(candidate_row["first_place"])) - float(bool(base["first_place"]))
                )
            category_summary[candidate][category] = {
                "states": len(category_values["rank"]),
                "metrics": {
                    metric: _mean_and_ci(
                        values,
                        seed=207_000 + index * 37 + sum(ord(char) for char in category),
                        replicates=bootstrap_replicates,
                    )
                    for index, (metric, values) in enumerate(sorted(category_values.items()))
                },
            }
    return {
        "protocol": "stage_f5_counterfactual_summary_v1",
        "branches": branch_summary,
        "category_effects": category_summary,
        "interpretation": (
            "effects are paired forced-action continuation evidence; they do not establish "
            "a global causal effect or replace whole-table evaluation"
        ),
    }


def summarize_credit_assignment(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate first measurable consequence delay by branch and category."""

    buckets = ("1 round", "2 rounds", "3-4 rounds", "5+ rounds", "terminal-only")
    branch_counts: dict[str, Counter[str]] = defaultdict(Counter)
    by_category: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        branch = str(row["branch"])
        if branch == "D0_action":
            continue
        bucket = str(row.get("credit_delay_bucket", "terminal-only"))
        if bucket not in buckets:
            bucket = "terminal-only"
        branch_counts[branch][bucket] += 1
        categories = row.get("error_categories", [])
        for category in categories if isinstance(categories, Sequence) else []:
            by_category[str(category)][bucket] += 1
    return {
        "buckets": list(buckets),
        "by_branch": {key: dict(counter) for key, counter in sorted(branch_counts.items())},
        "by_category": {key: dict(counter) for key, counter in sorted(by_category.items())},
        "terminal_only_share_by_branch": {
            key: counter.get("terminal-only", 0) / max(1, sum(counter.values()))
            for key, counter in sorted(branch_counts.items())
        },
        "definition": (
            "first measurable consequence is the first post-decision round with a differing "
            "public production/trade/shipping/end-condition signature"
        ),
        "status": "PASS" if branch_counts else "INSUFFICIENT_EVIDENCE",
    }


def error_frequency_summary(
    records: Sequence[Mapping[str, Any]],
    *,
    denominators: Mapping[str, int] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return per-candidate category frequencies and detailed attributions."""

    attributions: list[dict[str, Any]] = []
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        for candidate in F5_LEARNER_IDS:
            if candidate == "D0" or _same_action(record, "D0", candidate):
                continue
            result = classify_error(record, candidate)
            item = {
                "state_id": str(record["state_id"]),
                "candidate": candidate,
                "ecology": str(record.get("ecology", "")),
                "decision_kind": str(record.get("decision_kind", "")),
                "role_level": str(record.get("role_level", "")),
                "stage": str(record.get("stage", "")),
                "labels": list(result["labels"]),
                "primary": result["primary"],
                "secondary": list(result.get("secondary", [])),
                "confidence": result["confidence"],
                "reasons": list(result.get("reasons", [])),
                "frequency_weight": 1.0,
                "signal_score": _record_signal_score(record),
            }
            attributions.append(item)
            for label in result["labels"]:
                counts[candidate][str(label)] += 1
    rows: list[dict[str, Any]] = []
    denominator_map = dict(denominators or {})
    compared = len(records)
    for candidate in F5_LEARNER_IDS:
        if candidate == "D0":
            continue
        denom = int(denominator_map.get(candidate, compared))
        for category in ERROR_CATEGORIES:
            count = counts[candidate][category]
            rows.append(
                {
                    "candidate": candidate,
                    "category": category,
                    "count": count,
                    "denominator": denom,
                    "frequency": count / max(1, denom),
                    "compared_states": compared,
                    "label_semantics": "multi-label public-rule proxy; not human ground truth",
                }
            )
    return rows, attributions


def _record_signal_score(record: Mapping[str, Any]) -> float:
    features = cast(dict[str, Any], record.get("features", {}))
    timing = cast(dict[str, Any], features.get("timing", {}))
    role_scores = cast(dict[str, Any], features.get("role_scores", {}))
    role_values = [float(value) for value in role_scores.values()]
    role_gap = max(role_values, default=0.0) - min(role_values, default=0.0)
    return round(
        max(
            role_gap,
            float(timing.get(OPPONENT_ACTIVATION_THREAT, 0.0)),
            float(timing.get(P06_PRODUCTION_WINDOW_CONTROL, 0.0)),
            float(timing.get(GOODS_EXIT_SAFETY, 0.0)),
        ),
        6,
    )


def observation_sufficiency_matrix() -> list[dict[str, Any]]:
    """Return the required D01-D11 Observation v2 audit matrix."""

    return [
        {
            "error": "D01 Role Beneficiary",
            "required_public_information": (
                "role availability; public money/goods/production; seat order"
            ),
            "observation_v2_fields": (
                "roles, players, player_goods, island, buildings, global_features"
            ),
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": (
                "all inputs exist; strongest-beneficiary ranking and gap require "
                "cross-player comparison"
            ),
        },
        {
            "error": "D02 Threat Target",
            "required_public_information": (
                "opponent production readiness, seat order, role windows, public goods"
            ),
            "observation_v2_fields": (
                "players, player_goods, island, buildings, roles, global_features"
            ),
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": "v2 has signals but no explicit threat rank or target gap",
        },
        {
            "error": "D03 Production Timing",
            "required_public_information": (
                "occupied production, public goods supply, role availability and order"
            ),
            "observation_v2_fields": (
                "global_features, roles, players, island, buildings, player_goods"
            ),
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": "own production is explicit; scarcity and handoff are cross-player relations",
        },
        {
            "error": "D04 Trade Timing",
            "required_public_information": (
                "Trading House, own goods, Office/Market, role availability"
            ),
            "observation_v2_fields": "trading_house, player_goods, buildings, roles",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": (
                "legal current sale is visible; future reset and luxury window need "
                "relational inference"
            ),
        },
        {
            "error": "D05 Captain Conversion",
            "required_public_information": (
                "goods, ship capacities/types/load, Wharf/Warehouse, role order"
            ),
            "observation_v2_fields": "player_goods, ships, buildings, roles, global_features",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": "ship legality is explicit; denial and best conversion require comparison",
        },
        {
            "error": "D06 Mayor Activation",
            "required_public_information": (
                "empty circles, colonist supply/ship, own and opponent occupancy"
            ),
            "observation_v2_fields": "players, island, buildings, global_features",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": "activation opportunity is visible but beneficiary ranking is not explicit",
        },
        {
            "error": "D07 Endgame Acceleration",
            "required_public_information": (
                "public trigger pressure, city spaces, VP/colonist supply, round"
            ),
            "observation_v2_fields": "global_features, buildings, players",
            "sufficiency": "OBS_SUFFICIENT_EXPLICIT",
            "notes": (
                "trigger pressure is directly encoded; correct direction still depends "
                "on public relative position"
            ),
        },
        {
            "error": "D08 Endgame Delay",
            "required_public_information": (
                "public trigger pressure and remaining conversion opportunities"
            ),
            "observation_v2_fields": "global_features, buildings, players, player_goods, ships",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": (
                "inputs exist; deciding whether delay helps requires comparing public "
                "conversion paths"
            ),
        },
        {
            "error": "D09 Next-Round Control",
            "required_public_information": (
                "next Governor, role availability, seat order, current position"
            ),
            "observation_v2_fields": "global_features, roles, players",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": (
                "position is explicit; future role-control risk and transitions are not "
                "explicit features"
            ),
        },
        {
            "error": "D10 Economic Conversion",
            "required_public_information": (
                "production-to-goods-to-trade/shipping sequence and leftovers"
            ),
            "observation_v2_fields": (
                "player_goods, trading_house, ships, buildings, roles, global_features"
            ),
            "sufficiency": "OBS_MISSING_SIGNAL",
            "notes": (
                "current inventory is present, but public event history and provenance "
                "of the conversion chain are not in v2"
            ),
        },
        {
            "error": "D11 Overbuild / Understaff",
            "required_public_information": (
                "building cost/space/capacity, occupancy, colonist supply and production "
                "need"
            ),
            "observation_v2_fields": "players, buildings, island, global_features",
            "sufficiency": "OBS_SUFFICIENT_BUT_RELATIONAL",
            "notes": (
                "catalog supplies static costs; useful-build and staffing tradeoffs "
                "require relations"
            ),
        },
    ]


def representation_difficulty(sufficiency: str, error: str) -> str:
    """Map an audit row to the prompt's LOW/MEDIUM/HIGH burden label."""

    if sufficiency == "OBS_MISSING_SIGNAL":
        return "HIGH"
    if error in {
        "D01 Role Beneficiary",
        "D02 Threat Target",
        "D09 Next-Round Control",
        "D10 Economic Conversion",
    }:
        return "HIGH"
    if sufficiency == "OBS_SUFFICIENT_EXPLICIT":
        return "LOW"
    return "MEDIUM"


def role_transition_summary(games: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize public role transitions and conversion behavior."""

    transitions: Counter[str] = Counter()
    focused: Counter[str] = Counter()
    role_counts: dict[str, Counter[str]] = defaultdict(Counter)
    behavior_fields = (
        "produced",
        "sold",
        "shipped",
        "shipping_vp",
        "trading_income",
        "terminal_goods",
        "terminal_unused_money",
    )
    behavior: dict[str, list[float]] = defaultdict(list)
    for game in games:
        sequence = cast(Sequence[Mapping[str, Any]], game.get("role_sequence", []))
        previous: str | None = None
        for item in sequence:
            role = str(item.get("role", ""))
            role_counts[str(game.get("focal_policy", "D0"))][role] += 1
            if previous is not None:
                key = f"{previous}->{role}"
                transitions[key] += 1
                if key in {
                    "mayor->craftsman",
                    "craftsman->trader",
                    "craftsman->captain",
                    "trader->builder",
                    "captain->builder",
                }:
                    focused[key] += 1
            previous = role
        for player in game.get("players", []):
            if str(player.get("group")) != "E":
                continue
            values = cast(Mapping[str, Any], player.get("behavior", {}))
            for field in behavior_fields:
                behavior[field].append(float(values.get(field, 0.0)))
    return {
        "games": len(games),
        "transitions": dict(sorted(transitions.items())),
        "focused_transitions": dict(sorted(focused.items())),
        "role_counts": {
            key: dict(sorted(value.items())) for key, value in sorted(role_counts.items())
        },
        "focal_behavior_means": {
            field: sum(values) / len(values) if values else 0.0
            for field, values in sorted(behavior.items())
        },
        "conversion_sequence": {
            "production_event": "public GOODS_PRODUCED event",
            "goods_created": "event quantity",
            "trader_opportunity": "legal sell action at a recorded public state",
            "captain_opportunity": "legal ship/Wharf action at a recorded public state",
            "actual_conversion": "GOOD_SOLD or GOODS_SHIPPED event",
            "leftovers": "terminal goods count",
        },
    }


def paired_branch_metric(
    rows: Sequence[Mapping[str, Any]],
    left_branch: str,
    right_branch: str,
    metric: str,
    *,
    bootstrap_replicates: int = STAGE_F5_BOOTSTRAP_REPLICATES,
) -> dict[str, Any]:
    """Compare two branches on identical state/continuation pairs."""

    values: dict[str, list[float]] = defaultdict(list)
    row_map = {
        (str(row["state_id"]), int(row["continuation_seed"]), str(row["branch"])): row
        for row in rows
    }
    for (state_id, seed, branch), left in row_map.items():
        if branch != left_branch:
            continue
        right = row_map.get((state_id, seed, right_branch))
        if right is None:
            continue
        values[state_id].append(float(right[metric]) - float(left[metric]))
    return {
        "left": left_branch,
        "right": right_branch,
        "metric": metric,
        "direction": "right_minus_left",
        **_mean_and_ci(
            values,
            seed=209_000 + sum(ord(char) for char in metric),
            replicates=bootstrap_replicates,
        ),
    }


def _event_round_summary(events: Sequence[Any]) -> list[dict[str, Any]]:
    """Aggregate public conversion events by round for credit-delay checks."""

    grouped: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "produced": 0,
            "sold": 0,
            "shipped": 0,
            "shipping_vp": 0,
            "trading_income": 0,
            "end_conditions": [],
        }
    )
    for event in events:
        payload = event_to_dict(event) if hasattr(event, "event_type") else dict(event)
        round_number = int(payload.get("round_index", 0))
        event_type = str(payload.get("event_type", ""))
        item = grouped[round_number]
        if event_type == EventType.GOODS_PRODUCED.value:
            item["produced"] += sum(int(quantity) for _good, quantity in payload.get("goods", []))
        elif event_type == EventType.GOOD_SOLD.value:
            item["sold"] += 1
            item["trading_income"] += int(payload.get("doubloons", 0))
        elif event_type == EventType.GOODS_SHIPPED.value:
            item["shipped"] += int(payload.get("quantity", 0))
            item["shipping_vp"] += int(payload.get("victory_points", 0))
        elif event_type == EventType.GAME_END_TRIGGERED.value:
            item["end_conditions"].append(str(payload.get("condition", "")))
    return [{"round": key, **value} for key, value in sorted(grouped.items())]


def public_round_event_summary(events: Sequence[Any]) -> list[dict[str, Any]]:
    """Public wrapper used by counterfactual workers."""

    return _event_round_summary(events)


def terminal_public_result(
    env: PuertoRicoEnv,
    *,
    actor: int,
    base_event_count: int,
    decision_round: int,
) -> dict[str, Any]:
    """Extract required terminal outcomes without exposing opponent VP."""

    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("terminal result requested before game end")
    ranks = _competition_ranks(env.ranking_groups)
    score = int(env.final_scores[actor])
    best_score = max(env.final_scores.values())
    player = env.state.players[actor]
    behavior = _player_behavior_metrics(env.state, actor)
    role_controllers: dict[str, int] = {}
    next_round_first_role: dict[str, Any] | None = None
    for event in env.state.events[base_event_count:]:
        if event.event_type is not EventType.ROLE_CHOSEN:
            continue
        role_event = cast(RoleChosen, event)
        role = str(role_event.role.value)
        role_controllers.setdefault(
            role, int(role_event.actor if role_event.actor is not None else -1)
        )
        if int(role_event.round_index) > decision_round and next_round_first_role is None:
            next_round_first_role = {
                "round": int(role_event.round_index),
                "actor": int(role_event.actor if role_event.actor is not None else -1),
                "role": role,
            }
    return {
        "rank": int(ranks[actor]),
        "first_place": int(ranks[actor] == 1),
        "score": score,
        "score_margin": score - int(best_score),
        "rounds": int(env.state.round_index),
        "rounds_from_state": max(0, int(env.state.round_index) - decision_round),
        "decision_round": decision_round,
        "final_money": int(player.doubloons),
        "final_goods": int(player.total_goods),
        "final_goods_by_type": {good.value: int(player.goods[good]) for good in Good},
        "shipping_vp": int(behavior["shipping_vp"]),
        "trading_income": int(behavior["trading_income"]),
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "round_event_summary": _event_round_summary(env.state.events[base_event_count:]),
        "next_controllers": {
            "next_trader_controller": role_controllers.get(Role.TRADER.value),
            "next_captain_controller": role_controllers.get(Role.CAPTAIN.value),
            "next_mayor_controller": role_controllers.get(Role.MAYOR.value),
            "next_craftsman_controller": role_controllers.get(Role.CRAFTSMAN.value),
        },
        "next_governor_first_role": next_round_first_role,
    }


def action_disagreement_counts(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Count unique public states where each learner differs from D0."""

    return {
        candidate: sum(
            not _same_action(record, "D0", candidate)
            for record in records
            if candidate in record.get("actions", {}) and "D0" in record.get("actions", {})
        )
        for candidate in F5_LEARNER_IDS
        if candidate != "D0"
    }


def _unique_records(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    for record in records:
        key = str(record.get("state_id", record.get("record_id", "")))
        if not key:
            continue
        previous = selected.get(key)
        if previous is None:
            selected[key] = dict(record)
            continue
        # Prefer a full non-role trace over an older compact F3 role record.
        previous_kind = str(previous.get("decision_kind", ""))
        current_kind = str(record.get("decision_kind", ""))
        if previous_kind == DecisionKind.CHOOSE_ROLE.value and current_kind != previous_kind:
            selected[key] = dict(record)
    return list(selected.values())


def deduplicate_records(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Stable public API for state-library compaction."""

    return _unique_records(records)


def build_root_cause_ranking(
    frequency_rows: Sequence[Mapping[str, Any]],
    counterfactual_summary: Mapping[str, Any],
    ecology_lift: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Rank error categories using frequency times paired expected loss."""

    lift_by_key = {
        (str(item["candidate"]), str(item["category"])): float(item.get("error_lift", 0.0))
        for item in ecology_lift
    }
    ranking: list[dict[str, Any]] = []
    for row in frequency_rows:
        candidate = str(row["candidate"])
        category = str(row["category"])
        category_data = cast(
            Mapping[str, Any],
            cast(Mapping[str, Any], counterfactual_summary.get("category_effects", {})).get(
                candidate, {}
            ),
        ).get(category, {})
        metrics = cast(Mapping[str, Any], category_data).get("metrics", {})
        margin = cast(Mapping[str, Any], metrics).get("score_margin", {})
        rank = cast(Mapping[str, Any], metrics).get("rank", {})
        margin_value = float(margin.get("value", 0.0) or 0.0)
        rank_value = float(rank.get("value", 0.0) or 0.0)
        expected_loss = max(0.0, -margin_value) + 0.5 * max(0.0, rank_value)
        frequency = float(row.get("frequency", 0.0))
        impact = frequency * expected_loss
        ci = margin.get("ci95")
        ci_supports = isinstance(ci, Sequence) and len(ci) == 2 and float(ci[1]) < 0.0
        elevated = frequency >= 0.05 or lift_by_key.get((candidate, category), 0.0) >= 0.02
        confidence = (
            "HIGH"
            if elevated
            and expected_loss > 0.0
            and ci_supports
            and lift_by_key.get((candidate, category), 0.0) > 0.0
            else "MEDIUM"
            if expected_loss > 0.0 and (elevated or ci_supports)
            else "LOW"
        )
        ranking.append(
            {
                "candidate": candidate,
                "category": category,
                "frequency": frequency,
                "impact": impact,
                "expected_outcome_loss": expected_loss,
                "mean_margin_effect": margin_value,
                "mean_rank_effect": rank_value,
                "margin_ci95": ci,
                "ecology_error_lift": lift_by_key.get((candidate, category), 0.0),
                "confidence": confidence,
                "observation_sufficiency": next(
                    (
                        item["sufficiency"]
                        for item in observation_sufficiency_matrix()
                        if str(item["error"]).startswith(category.split("_", 1)[0] + " ")
                    ),
                    "OBS_AMBIGUOUS",
                ),
            }
        )
    ranking.sort(
        key=lambda item: (-float(item["impact"]), -float(item["frequency"]), str(item["category"]))
    )
    for index, item in enumerate(ranking, start=1):
        item["rank"] = index
    return ranking


__all__ = [
    "ERROR_CATEGORIES",
    "F5_CONTROL_ECOLOGIES",
    "F5_LEARNER_IDS",
    "F5_MAIN_ECOLOGIES",
    "FORBIDDEN_PUBLIC_KEYS",
    "ROLE_LEVELS",
    "STAGE_F5_BOOTSTRAP_REPLICATES",
    "STAGE_F5_COUNTERFACTUAL_SEEDS",
    "STAGE_F5_COUNTERFACTUAL_STATES",
    "STAGE_F5_MIN_DIVERGENCE_STATES",
    "STAGE_F5_PROTOCOL",
    "STAGE_F5_SEED_COUNT",
    "STAGE_F5_SEED_START",
    "V3_CANDIDATE_FEATURES",
    "action_disagreement_counts",
    "annotate_credit_delays",
    "build_root_cause_ranking",
    "classify_error",
    "clustered_bootstrap_ci",
    "decision_role_level",
    "deduplicate_records",
    "error_frequency_summary",
    "game_stage",
    "make_public_record",
    "observation_sufficiency_matrix",
    "paired_branch_metric",
    "public_observation_audit",
    "public_observation_payload",
    "public_round_event_summary",
    "representation_difficulty",
    "role_transition_summary",
    "save_json",
    "summarize_counterfactuals",
    "summarize_credit_assignment",
    "terminal_public_result",
    "validate_public_record",
]
