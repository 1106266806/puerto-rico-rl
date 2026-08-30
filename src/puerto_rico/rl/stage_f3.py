"""Stage F.3 mixed-table and cross-round diagnostic helpers.

This module is deliberately an evaluation-layer addition.  It does not alter
the rules engine, the PPO update loop, or the production policy observation.
All challenge states are collected from legal game prefixes and retain only
rules-visible observations plus semantic actions needed for replay audits.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Any, cast

from puerto_rico.bots.cross_round_planning import (
    P03_GOVERNOR_RESERVE,
    P04_CROSS_ROUND_SETUP,
    P05_PRODUCTION_HANDOFF_RISK,
    P06_PRODUCTION_WINDOW_CONTROL,
    P07_GOODS_SUPPLY_PRESSURE,
    TEMPORARY_PRODUCTION_MONOPOLY,
    cross_round_breakdown,
    next_round_position,
    production_profiles,
    score_cross_round_role,
)
from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBotV3,
    HaciendaHospiceExpansionBotV4,
    QuarryBuildingBotV3,
    QuarryBuildingBotV4,
    SingleLuxuryDiversifiedBotV3,
    SingleLuxuryDiversifiedBotV4,
)
from puerto_rico.bots.strategic_heuristic_bot import (
    LegacyStrategicHeuristicBot,
    StrategicHeuristicBot,
)
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind, EventType, Role
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.model import GameState
from puerto_rico.core.replay import action_from_dict, action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    PPOModelPolicy,
    _competition_ranks,
    _group_for_label,
    _player_behavior_metrics,
    summarize_groups,
)
from puerto_rico.rl.env import PuertoRicoEnv

STAGE_F3_PROTOCOL = "stage_f3_mixed_table_cross_round_diagnosis_v1"
STAGE_F3_SEED_START = 102_000_000
STAGE_F3_SEED_COUNT = 8
STAGE_F3_F9_SEED_START = 102_001_000

LEARNER_IDS: tuple[str, ...] = ("D0", "StageF_best", "StageF2_best")
STRATEGIC_LABELS: tuple[str, ...] = (
    "StrategicHeuristicBotOld",
    "StrategicHeuristicBot",
)
EXPERT_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("SLD_QB", "SLD_v2", "QB_v2"),
    ("QB_HHE", "QB_v2", "HHE_v2"),
    ("SLD_HHE", "SLD_v2", "HHE_v2"),
)
EXPERT_V3_BY_V2: dict[str, str] = {
    "SLD_v2": "SLD_v3",
    "QB_v2": "QB_v3",
    "HHE_v2": "HHE_v3",
}
AGREEMENT_LABELS: tuple[str, ...] = (
    "D0",
    "StageF_best",
    "StageF2_best",
    "Strategic_OLD",
    "Strategic_NEW",
    "SLD_v2",
    "SLD_v3",
    "QB_v2",
    "QB_v3",
    "HHE_v2",
    "HHE_v3",
)

_ROLE_ACTIONS: dict[int, Role] = {
    ActionCodec.encode(ChooseRole(role)): role for role in Role
}
_PUBLIC_OBSERVATION_FORBIDDEN_KEYS = frozenset(
    {
        "seed",
        "rng",
        "rng_state",
        "plantation_deck",
        "hidden_deck",
        "secret_vp",
        "vp_chips",
    }
)
_CHALLENGE_TAGS: tuple[str, ...] = (
    "P02_NEXT_ROUND_POSITION",
    "P03_AUDIT",
    "P03_MATCHED",
    "P04_MARKET_RESET",
    "P05_HANDOFF",
    "P06_PRODUCTION_WINDOW",
    "P07_SUPPLY_PRESSURE",
    "DIVERGENCE",
)
_RECORD_LIMITS: dict[str, int] = {
    "P02_NEXT_ROUND_POSITION": 96,
    "P03_AUDIT": 180,
    "P03_MATCHED": 120,
    "P04_MARKET_RESET": 96,
    "P05_HANDOFF": 96,
    "P06_PRODUCTION_WINDOW": 96,
    "P07_SUPPLY_PRESSURE": 96,
    "DIVERGENCE": 96,
}
_RECORD_PRIORITY: dict[str, int] = {
    "P03_MATCHED": 0,
    "DIVERGENCE": 1,
    "P02_NEXT_ROUND_POSITION": 2,
    "P03_AUDIT": 3,
    "P04_MARKET_RESET": 4,
    "P05_HANDOFF": 5,
    "P06_PRODUCTION_WINDOW": 6,
    "P07_SUPPLY_PRESSURE": 7,
}


@dataclass(frozen=True, slots=True)
class F3Ecology:
    """One cell in the Strategic-version × expert-pair ablation."""

    name: str
    strategic_label: str
    expert_v2: tuple[str, str]
    expert_v3: tuple[str, str]

    @property
    def pair(self) -> str:
        return self.name.split("_")[-1] if "_" in self.name else self.name

    def labels(self, *, learner_label: str = "E", expert_version: str = "v2") -> tuple[str, ...]:
        experts = self.expert_v3 if expert_version == "v3" else self.expert_v2
        return (learner_label, self.strategic_label, *experts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "strategic_label": self.strategic_label,
            "expert_v2": list(self.expert_v2),
            "expert_v3": list(self.expert_v3),
        }


def f3_ecologies() -> tuple[F3Ecology, ...]:
    """Return the twelve requested 2×2 ecology cells."""

    cells: list[F3Ecology] = []
    for strategic_label, strategic_name in (
        ("StrategicHeuristicBotOld", "Strategic_OLD"),
        ("StrategicHeuristicBot", "Strategic_NEW"),
    ):
        for pair_name, first, second in EXPERT_PAIRS:
            first_v3 = EXPERT_V3_BY_V2[first]
            second_v3 = EXPERT_V3_BY_V2[second]
            cells.append(
                F3Ecology(
                    name=f"{strategic_name}_{pair_name}",
                    strategic_label=strategic_label,
                    expert_v2=(first, second),
                    expert_v3=(first_v3, second_v3),
                )
            )
    return tuple(cells)


def f3_assignments(ecology: F3Ecology, *, expert_version: str) -> tuple[tuple[str, ...], ...]:
    """Return all 24 seat rotations for one ecology cell."""

    labels = ecology.labels(expert_version=expert_version)
    return tuple(permutations(labels))


def f3_seeds(start: int = STAGE_F3_SEED_START, count: int = STAGE_F3_SEED_COUNT) -> tuple[int, ...]:
    """Return a deterministic seed namespace for F3 tables."""

    if count <= 0:
        raise ValueError("F3 seed count must be positive")
    return tuple(range(int(start), int(start) + int(count)))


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


def public_observation_payload(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a policy observation and reject known hidden-information keys."""

    forbidden = _PUBLIC_OBSERVATION_FORBIDDEN_KEYS.intersection(observation)
    if forbidden:
        raise ValueError(f"public observation contains forbidden fields: {sorted(forbidden)}")
    payload = cast(dict[str, Any], _json_safe(observation))
    return payload


def public_observation_digest(observation: Mapping[str, Any]) -> str:
    """Hash only the rules-visible policy observation."""

    payload = public_observation_payload(observation)
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _role_names(legal_action_ids: Sequence[int]) -> tuple[str, ...]:
    return tuple(
        role.value for action_id, role in _ROLE_ACTIONS.items() if action_id in legal_action_ids
    )


def _immediate_role_value(observation: Mapping[str, Any], role: Role) -> float:
    profiles = production_profiles(observation)
    own_profile = profiles[0]
    goods = int(observation["players"][0][5])
    if role is Role.CRAFTSMAN:
        return float(own_profile["supply_adjusted_value"])
    if role is Role.TRADER:
        return float(goods * 2.0)
    if role is Role.CAPTAIN:
        return float(goods * 2.5 + own_profile["supply_adjusted_quantity"])
    if role is Role.MAYOR:
        return float(max(0, 12 - sum(int(value) for value in observation["island"][0, :, 0])))
    if role is Role.BUILDER:
        return float(observation["players"][0][1])
    if role is Role.SETTLER:
        return float(max(0, 12 - sum(int(value) for value in observation["island"][0, :, 0])))
    return 0.0


def p03_state_classification(
    observation: Mapping[str, Any],
    *,
    decision_kind: str,
    legal_action_ids: Sequence[int],
    signals: Mapping[str, float],
) -> dict[str, Any]:
    """Classify the old broad P03 detector with an explicit rule-level proxy.

    This is not a human-labelled ground truth.  It separates obvious broad
    detector false positives from states where an immediate conversion and a
    next-round reserve are both visible, leaving borderline cases ambiguous.
    """

    position = int(signals.get("NEXT_ROUND_POSITION", 0.0))
    role_names = _role_names(legal_action_ids)
    future_roles = tuple(
        role for role in role_names if role in {"craftsman", "trader", "captain", "mayor"}
    )
    profiles = production_profiles(observation)
    immediate_conversion = float(observation["players"][0][5]) + float(
        profiles[0]["supply_adjusted_value"]
    )
    reserve_signal = float(signals.get(P03_GOVERNOR_RESERVE, 0.0))
    broad_detected = reserve_signal > 0.0
    if not broad_detected:
        category = "FALSE"
    elif decision_kind != DecisionKind.CHOOSE_ROLE.value:
        category = "FALSE"
    elif position != 1 or not future_roles:
        category = "FALSE"
    elif immediate_conversion <= 0.0:
        category = "WEAK"
    elif immediate_conversion > 1.0 and len(future_roles) >= 1:
        category = "AMBIGUOUS"
    elif len(future_roles) >= 2 and reserve_signal >= 3.0:
        category = "TRUE"
    else:
        category = "WEAK"
    immediate_roles = [
        role
        for role in _ROLE_ACTIONS.values()
        if _immediate_role_value(observation, role) > 0
    ]
    return {
        "old_detector_detected": broad_detected,
        "category": category,
        "next_round_position": position,
        "future_roles": list(future_roles),
        "immediate_conversion_value": round(immediate_conversion, 6),
        "reserve_signal": round(reserve_signal, 6),
        "immediate_roles": [role.value for role in immediate_roles],
        "matched_state": category in {"TRUE", "AMBIGUOUS"}
        and immediate_conversion > 0.0
        and position == 1
        and bool(future_roles),
    }


def _preferred_role_actions(
    observation: Mapping[str, Any], legal_action_ids: Sequence[int]
) -> dict[str, int | None]:
    legal_roles = [
        (action_id, role)
        for action_id, role in _ROLE_ACTIONS.items()
        if action_id in legal_action_ids
    ]
    if not legal_roles:
        return {"immediate": None, "reserve": None}
    immediate = max(
        legal_roles,
        key=lambda item: (_immediate_role_value(observation, item[1]), -item[0]),
    )[0]
    reserve = max(
        legal_roles,
        key=lambda item: (score_cross_round_role(observation, item[1]), -item[0]),
    )[0]
    return {"immediate": int(immediate), "reserve": int(reserve)}


def _signals(observation: Mapping[str, Any]) -> dict[str, float]:
    values = cross_round_breakdown(observation)
    return {str(key): round(float(value), 6) for key, value in values.items()}


def _state_prefix(state: GameState) -> list[dict[str, Any]]:
    return [action_to_dict(action) for action in state.semantic_actions]


def _policy_for_agreement(
    label: str,
    *,
    seed: int,
    permutation_index: int,
    seat: int,
    model_policies: Mapping[str, PPOModelPolicy],
) -> Any:
    if label in model_policies:
        return model_policies[label]
    if label == "Strategic_OLD":
        return LegacyStrategicHeuristicBot()
    if label == "Strategic_NEW":
        return StrategicHeuristicBot()
    if label == "SLD_v2":
        return SingleLuxuryDiversifiedBotV3()
    if label == "SLD_v3":
        return SingleLuxuryDiversifiedBotV4()
    if label == "QB_v2":
        return QuarryBuildingBotV3()
    if label == "QB_v3":
        return QuarryBuildingBotV4()
    if label == "HHE_v2":
        return HaciendaHospiceExpansionBotV3()
    if label == "HHE_v3":
        return HaciendaHospiceExpansionBotV4()
    raise ValueError(f"unknown F3 agreement policy {label!r}")


def _record_for_tag(
    *,
    tag: str,
    seed: int,
    permutation_index: int,
    learner_id: str,
    ecology: str,
    labels: Sequence[str],
    decision: Any,
    action_id: int,
    legal_action_ids: Sequence[int],
    semantic_action: Mapping[str, Any] | None,
    observation: Mapping[str, Any],
    signals: Mapping[str, float],
    prefix_actions: Sequence[Mapping[str, Any]],
    p03: Mapping[str, Any],
    action_agreement: Mapping[str, int],
) -> dict[str, Any]:
    preferred = _preferred_role_actions(observation, legal_action_ids)
    return {
        "record_id": (
            f"{ecology}:{learner_id}:{seed}:{permutation_index}:"
            f"{len(prefix_actions)}:{tag}"
        ),
        "source": "REAL_REPLAY",
        "reachable": True,
        "serializable": True,
        "replayable": True,
        "deterministic": True,
        "public_info_safe": True,
        "tag": tag,
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "learner_id": learner_id,
        "ecology": ecology,
        "labels": list(labels),
        "actor": int(decision.actor),
        "round": int(decision.round_index),
        "decision_kind": decision.kind.value,
        "action_id": int(action_id),
        "legal_action_ids": [int(value) for value in legal_action_ids],
        "semantic_action": dict(semantic_action) if semantic_action is not None else None,
        "observation_digest": public_observation_digest(observation),
        "signals": dict(signals),
        "next_round_position": int(signals.get("NEXT_ROUND_POSITION", 0.0)),
        "next_round_roles": list(p03.get("future_roles", [])),
        "p03": dict(p03),
        "preferred_actions": preferred,
        "action_agreement": {str(key): int(value) for key, value in action_agreement.items()},
        "prefix_actions": [dict(action) for action in prefix_actions],
    }


def _round_event_summary(state: GameState) -> list[dict[str, Any]]:
    by_round: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "role_choices": 0,
            "produced": 0,
            "sold": 0,
            "shipped": 0,
            "shipping_vp": 0,
            "trading_income": 0,
            "end_conditions": [],
        }
    )
    for event in state.events:
        payload = event_to_dict(event)
        item = by_round[int(payload["round_index"])]
        event_type = payload["event_type"]
        if event_type == EventType.ROLE_CHOSEN.value:
            item["role_choices"] += 1
        elif event_type == EventType.GOODS_PRODUCED.value:
            item["produced"] += sum(int(quantity) for _good, quantity in payload["goods"])
        elif event_type == EventType.GOOD_SOLD.value:
            item["sold"] += 1
            item["trading_income"] += int(payload["doubloons"])
        elif event_type == EventType.GOODS_SHIPPED.value:
            item["shipped"] += int(payload["quantity"])
            item["shipping_vp"] += int(payload["victory_points"])
        elif event_type == EventType.GAME_END_TRIGGERED.value:
            item["end_conditions"].append(str(payload["condition"]))
    return [
        {"round": round_number, **values}
        for round_number, values in sorted(by_round.items())
    ]


def _players_from_state(
    env: PuertoRicoEnv,
    labels: Sequence[str],
) -> list[dict[str, Any]]:
    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("F3 diagnostic game ended without terminal data")
    ranks = _competition_ranks(env.ranking_groups)
    top_group = set(env.ranking_groups[0])
    best_score = max(env.final_scores.values())
    return [
        {
            "seat": seat,
            "label": labels[seat],
            "group": _group_for_label(labels[seat]) if labels[seat] != "E" else "E",
            "score": int(env.final_scores[seat]),
            "rank": int(ranks[seat]),
            "first_place": ranks[seat] == 1,
            "joint_first": seat in top_group,
            "score_margin": int(env.final_scores[seat] - best_score),
            "behavior": _player_behavior_metrics(env.state, seat),
        }
        for seat in range(4)
    ]


def play_f3_diagnostic_game(
    *,
    seed: int,
    permutation_index: int,
    labels: tuple[str, ...],
    learner_id: str,
    ecology: str,
    model_policies: Mapping[str, PPOModelPolicy],
    collect_challenges: bool = True,
    collect_p04_only: bool = False,
) -> dict[str, Any]:
    """Play one legal game and collect compact public challenge-state records."""

    if len(labels) != 4:
        raise ValueError("F3 tables require four labels")
    if learner_id not in model_policies:
        raise ValueError(f"missing learner model {learner_id!r}")
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    seat_policies: dict[int, Any] = {}
    for seat, label in enumerate(labels):
        if label == "E":
            seat_policies[seat] = model_policies[learner_id]
        else:
            seat_policies[seat] = _policy_for_agreement(
                "Strategic_OLD" if label == "StrategicHeuristicBotOld" else (
                    "Strategic_NEW" if label == "StrategicHeuristicBot" else label
                ),
                seed=seed,
                permutation_index=permutation_index,
                seat=seat,
                model_policies=model_policies,
            )
    records_by_tag: dict[str, list[dict[str, Any]]] = defaultdict(list)
    challenge_counts: Counter[str] = Counter()
    p03_counts: Counter[str] = Counter()
    decision_count = 0
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("F3 diagnostic game has no pending decision")
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        legal_action_ids = [index for index, legal in enumerate(mask) if legal]
        if not legal_action_ids:
            raise RuntimeError("F3 diagnostic game encountered an empty action mask")
        observation = env.observe(actor)
        focal_actor = labels[actor] == "E"
        if focal_actor:
            timing = _signals(observation)
            timing["NEXT_ROUND_POSITION"] = float(next_round_position(observation))
            p03 = p03_state_classification(
                observation,
                decision_kind=decision.kind.value,
                legal_action_ids=legal_action_ids,
                signals=timing,
            )
        else:
            timing = {}
            p03 = {}
        action_id = int(seat_policies[actor].act(observation, decision, mask))
        if action_id not in legal_action_ids:
            raise RuntimeError("F3 diagnostic policy returned an illegal action")
        prefix_actions = _state_prefix(env.state)
        before_action_count = len(env.state.semantic_actions)
        agreement: dict[str, int] = {}
        if (
            labels[actor] == "E"
            and collect_challenges
            and decision.kind is DecisionKind.CHOOSE_ROLE
            and (
                not collect_p04_only
                or float(timing.get(P04_CROSS_ROUND_SETUP, 0.0)) > 0.0
            )
        ):
            for agreement_label in AGREEMENT_LABELS:
                agreement_policy = _policy_for_agreement(
                    agreement_label,
                    seed=seed,
                    permutation_index=permutation_index,
                    seat=actor,
                    model_policies=model_policies,
                )
                agreement[agreement_label] = int(
                    agreement_policy.act(observation, decision, mask)
                )
        if focal_actor and p03["old_detector_detected"]:
            challenge_counts["P03_AUDIT"] += 1
            p03_counts[str(p03["category"])] += 1
        env.step(action_id)
        if env.state is None:
            raise RuntimeError("F3 diagnostic environment lost state")
        semantic_action = (
            action_to_dict(env.state.semantic_actions[-1])
            if len(env.state.semantic_actions) > before_action_count
            else None
        )
        if focal_actor and collect_challenges:
            direct_role = decision.kind is DecisionKind.CHOOSE_ROLE and semantic_action is not None
            position = int(timing["NEXT_ROUND_POSITION"])
            if collect_p04_only:
                candidate_tags = (
                    ["P04_MARKET_RESET"]
                    if direct_role and float(timing.get(P04_CROSS_ROUND_SETUP, 0.0)) > 0.0
                    else []
                )
            else:
                candidate_tags = []
            if direct_role and not collect_p04_only:
                candidate_tags.append("P02_NEXT_ROUND_POSITION")
                if p03["old_detector_detected"]:
                    candidate_tags.append("P03_AUDIT")
                if bool(p03["matched_state"]):
                    candidate_tags.append("P03_MATCHED")
                if float(timing.get(P04_CROSS_ROUND_SETUP, 0.0)) > 0.0:
                    candidate_tags.append("P04_MARKET_RESET")
                if float(timing.get(P05_PRODUCTION_HANDOFF_RISK, 0.0)) > 0.0:
                    candidate_tags.append("P05_HANDOFF")
                if float(timing.get(P06_PRODUCTION_WINDOW_CONTROL, 0.0)) > 0.0 or float(
                    timing.get(TEMPORARY_PRODUCTION_MONOPOLY, 0.0)
                ) > 0.0:
                    candidate_tags.append("P06_PRODUCTION_WINDOW")
                if float(timing.get(P07_GOODS_SUPPLY_PRESSURE, 0.0)) > 0.0:
                    candidate_tags.append("P07_SUPPLY_PRESSURE")
                if p03["matched_state"]:
                    candidate_tags.append("DIVERGENCE")
            candidate_tags = list(dict.fromkeys(candidate_tags))
            for tag in candidate_tags:
                if tag != "P03_AUDIT":
                    challenge_counts[tag] += 1
            eligible_tags = [
                tag for tag in candidate_tags if len(records_by_tag[tag]) < _RECORD_LIMITS[tag]
            ]
            if eligible_tags:
                primary_tag = min(eligible_tags, key=lambda tag: _RECORD_PRIORITY[tag])
                record = _record_for_tag(
                    tag=primary_tag,
                    seed=seed,
                    permutation_index=permutation_index,
                    learner_id=learner_id,
                    ecology=ecology,
                    labels=labels,
                    decision=decision,
                    action_id=action_id,
                    legal_action_ids=legal_action_ids,
                    semantic_action=semantic_action,
                    observation=observation,
                    signals=timing,
                    prefix_actions=prefix_actions,
                    p03=p03,
                    action_agreement=agreement,
                )
                record["next_round_position"] = position
                record["tags"] = candidate_tags
                records_by_tag[primary_tag].append(record)
        decision_count += 1
    if env.state is None:
        raise RuntimeError("F3 diagnostic game ended without state")
    players = _players_from_state(env, labels)
    return {
        "protocol": STAGE_F3_PROTOCOL,
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "labels": list(labels),
        "learner_id": learner_id,
        "ecology": ecology,
        "episode_length": len(env.state.semantic_actions),
        "decision_count": decision_count,
        "rounds": int(env.state.round_index),
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "ranking_groups": [list(group) for group in env.ranking_groups],
        "players": players,
        "round_summaries": _round_event_summary(env.state),
        "last_three_rounds": _round_event_summary(env.state)[-3:],
        "challenge_counts": dict(sorted(challenge_counts.items())),
        "p03_counts": dict(sorted(p03_counts.items())),
        "challenge_records": [
            record
            for tag in _CHALLENGE_TAGS
            for record in records_by_tag.get(tag, [])
        ],
    }


def summarize_f3_rows(
    rows: Sequence[dict[str, Any]],
    *,
    bootstrap_replicates: int = 500,
    bootstrap_seed: int = 163000,
) -> dict[str, Any]:
    """Summarize outcome, seat stability, behavior, pace, and end conditions."""

    groups = tuple(dict.fromkeys(str(player["group"]) for row in rows for player in row["players"]))
    outcome = summarize_groups(
        [dict(row) for row in rows],
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    selected = [
        player
        for row in rows
        for player in row["players"]
        if str(player.get("group")) == "E"
    ]
    behavior_fields = (
        "produced",
        "sold",
        "shipped",
        "trading_income",
        "shipping_vp",
        "terminal_goods",
        "terminal_unused_money",
        "unused_building_capacity",
        "building_count",
        "colonists_gained",
    )
    behavior: dict[str, Any] = {
        field: sum(float(player["behavior"].get(field, 0.0)) for player in selected) / len(selected)
        if selected
        else 0.0
        for field in behavior_fields
    }
    roles: Counter[str] = Counter()
    for player in selected:
        roles.update(
            {
                str(key): int(value)
                for key, value in player["behavior"].get("role_frequencies", {}).items()
            }
        )
    behavior["role_frequencies"] = dict(sorted(roles.items()))
    end_conditions: Counter[str] = Counter(
        condition for row in rows for condition in row.get("end_conditions", [])
    )
    round_values = [float(row["rounds"]) for row in rows]
    episode_values = [float(row["episode_length"]) for row in rows]
    return {
        "protocol": "stage_f3_cell_summary_v1",
        "games": len(rows),
        "outcome": outcome,
        "learner_behavior": behavior,
        "seat_stability": outcome.get("per_seat", {}).get("E", {}),
        "pace": {
            "average_rounds": sum(round_values) / len(round_values) if round_values else 0.0,
            "average_episode_length": sum(episode_values) / len(episode_values)
            if episode_values
            else 0.0,
        },
        "end_condition_distribution": {
            key: value / len(rows) for key, value in sorted(end_conditions.items())
        },
        "bootstrap": {
            "method": "seed_clustered_percentile",
            "replicates": bootstrap_replicates,
            "seed": bootstrap_seed,
        },
    }


def _learner_value(row: Mapping[str, Any], metric: str) -> float:
    for player in row.get("players", []):
        if str(player.get("group")) == "E":
            if metric == "rank":
                return float(player["rank"])
            if metric == "first_place":
                return float(bool(player["first_place"]))
            if metric == "joint_first":
                return float(bool(player["joint_first"]))
            if metric == "vp":
                return float(player["score"])
            if metric == "score_margin":
                return float(player["score_margin"])
    raise KeyError(f"learner player missing from row for metric {metric!r}")


def paired_effect(
    left_rows: Sequence[Mapping[str, Any]],
    right_rows: Sequence[Mapping[str, Any]],
    *,
    metric: str,
    bootstrap_replicates: int = 500,
    bootstrap_seed: int = 164000,
) -> dict[str, Any]:
    """Calculate right-minus-left paired effects with seed-clustered CIs."""

    left = {(int(row["seed"]), int(row["permutation_index"])): row for row in left_rows}
    right = {(int(row["seed"]), int(row["permutation_index"])): row for row in right_rows}
    keys = sorted(set(left) & set(right))
    if not keys:
        raise ValueError("paired effect has no matching seed/permutation keys")
    values = [
        _learner_value(right[key], metric) - _learner_value(left[key], metric) for key in keys
    ]
    by_seed: dict[int, list[float]] = defaultdict(list)
    for key, value in zip(keys, values, strict=True):
        by_seed[key[0]].append(value)
    seed_means = {seed: sum(items) / len(items) for seed, items in by_seed.items()}
    rng = random.Random(bootstrap_seed)
    bootstrap_values: list[float] = []
    seed_ids = tuple(sorted(seed_means))
    for _ in range(bootstrap_replicates):
        bootstrap_values.append(
            sum(seed_means[rng.choice(seed_ids)] for _ in seed_ids) / len(seed_ids)
        )
    ordered = sorted(bootstrap_values)
    low_index = int((len(ordered) - 1) * 0.025)
    high_index = int((len(ordered) - 1) * 0.975)
    return {
        "metric": metric,
        "direction": "right_minus_left",
        "value": sum(values) / len(values),
        "ci95": [ordered[low_index], ordered[high_index]],
        "paired_observations": len(values),
        "seed_clusters": len(seed_ids),
        "bootstrap_replicates": bootstrap_replicates,
        "bootstrap_seed": bootstrap_seed,
    }


def summarize_action_agreement(
    records: Sequence[Mapping[str, Any]],
    labels: Sequence[str] = AGREEMENT_LABELS,
) -> dict[str, Any]:
    """Summarize same-state action agreement for the requested policy set."""

    usable = [record for record in records if record.get("action_agreement")]
    counts: dict[str, dict[str, int]] = {
        left: {right: 0 for right in labels} for left in labels
    }
    totals: dict[str, dict[str, int]] = {
        left: {right: 0 for right in labels} for left in labels
    }
    for record in usable:
        actions = record["action_agreement"]
        for left in labels:
            for right in labels:
                if left not in actions or right not in actions:
                    continue
                totals[left][right] += 1
                counts[left][right] += int(actions[left] == actions[right])
    rates = {
        left: {
            right: counts[left][right] / totals[left][right] if totals[left][right] else None
            for right in labels
        }
        for left in labels
    }
    return {
        "records": len(usable),
        "labels": list(labels),
        "same_action_counts": counts,
        "comparisons": totals,
        "same_action_rates": rates,
    }


def summarize_challenges(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate P02/P03/P04/P05/P06/P07 challenge coverage."""

    def has_tag(record: Mapping[str, Any], tag: str) -> bool:
        tags = record.get("tags", [])
        return str(record.get("tag")) == tag or (
            isinstance(tags, Sequence) and not isinstance(tags, (str, bytes)) and tag in tags
        )

    by_tag: Counter[str] = Counter(
        tag for record in records for tag in _CHALLENGE_TAGS if has_tag(record, tag)
    )
    by_learner: Counter[str] = Counter(str(record["learner_id"]) for record in records)
    by_position: Counter[str] = Counter(
        str(record["next_round_position"])
        for record in records
        if has_tag(record, "P02_NEXT_ROUND_POSITION")
    )
    p03_categories: Counter[str] = Counter(
        str(record.get("p03", {}).get("category", "UNKNOWN"))
        for record in records
        if has_tag(record, "P03_AUDIT")
    )
    matched = [record for record in records if has_tag(record, "P03_MATCHED")]
    detected = sum(p03_categories.values())
    definite = p03_categories.get("TRUE", 0)
    false_positive = p03_categories.get("FALSE", 0)
    return {
        "records": len(records),
        "by_tag": dict(sorted(by_tag.items())),
        "by_learner": dict(sorted(by_learner.items())),
        "p02_next_round_position": dict(sorted(by_position.items())),
        "p03_old_detector": {
            "detected_records_in_sample": detected,
            "categories": dict(sorted(p03_categories.items())),
            "rule_proxy_precision": definite / (definite + false_positive)
            if definite + false_positive
            else None,
            "rule_proxy_false_positive_rate": false_positive / (definite + false_positive)
            if definite + false_positive
            else None,
            "ambiguous_rate": p03_categories.get("AMBIGUOUS", 0) / detected if detected else None,
            "definition": (
                "TRUE/WEAK/FALSE/AMBIGUOUS are explicit public-rule proxy labels, "
                "not human ground truth"
            ),
        },
        "p03_matched_states": len(matched),
        "action_agreement": summarize_action_agreement(records),
    }


def validate_challenge_records(
    records: Sequence[Mapping[str, Any]],
    *,
    max_records: int | None = None,
) -> dict[str, Any]:
    """Replay selected legal prefixes and verify public digest and masks."""

    selected = list(records if max_records is None else records[:max_records])
    failures: list[dict[str, Any]] = []
    checked = 0
    for record in selected:
        try:
            state = new_game(seed=int(record["seed"]))
            for payload in record["prefix_actions"]:
                apply_action(state, action_from_dict(payload))
            if state.pending_decision is None:
                raise ValueError("prefix has no pending decision")
            env = PuertoRicoEnv()
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            actor = int(record["actor"])
            if state.pending_decision.actor != actor:
                raise ValueError("replayed actor differs")
            observation = env.observe(actor)
            if public_observation_digest(observation) != record["observation_digest"]:
                raise ValueError("public observation digest differs")
            legal = [index for index, value in enumerate(env.action_mask(actor)) if value]
            if legal != [int(value) for value in record["legal_action_ids"]]:
                raise ValueError("legal action mask differs")
            if int(record["action_id"]) not in legal:
                raise ValueError("recorded action is not legal")
            checked += 1
        except (KeyError, TypeError, ValueError, RuntimeError) as error:
            failures.append({"record_id": record.get("record_id"), "error": str(error)})
    return {
        "checked": checked,
        "requested": len(selected),
        "failures": failures,
        "status": "PASS" if not failures else "FAIL",
        "public_information_policy": (
            "only policy_observation fields and semantic prefix actions were checked"
        ),
    }


def classify_p03_detector(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return a detector audit from sampled P03 records."""

    categories: Counter[str] = Counter(
        str(record.get("p03", {}).get("category", "UNKNOWN")) for record in records
    )
    detected = sum(categories.values())
    return {
        "sampled_records": len(records),
        "detected": detected,
        "categories": dict(sorted(categories.items())),
        "precision_proxy": categories.get("TRUE", 0)
        / max(1, categories.get("TRUE", 0) + categories.get("FALSE", 0)),
        "false_positive_rate_proxy": categories.get("FALSE", 0)
        / max(1, categories.get("TRUE", 0) + categories.get("FALSE", 0)),
        "ambiguous_rate": categories.get("AMBIGUOUS", 0) / detected if detected else None,
    }


def state_for_record(record: Mapping[str, Any]) -> GameState:
    """Reconstruct a legal state from a recorded semantic prefix."""

    state = new_game(seed=int(record["seed"]))
    for payload in record["prefix_actions"]:
        apply_action(state, action_from_dict(payload))
    return state


def terminal_result(env: PuertoRicoEnv, seat: int) -> dict[str, Any]:
    """Extract public terminal metrics for one seat."""

    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("terminal result requested before game end")
    ranks = _competition_ranks(env.ranking_groups)
    score = int(env.final_scores[seat])
    best = max(env.final_scores.values())
    return {
        "rank": int(ranks[seat]),
        "score": score,
        "score_margin": score - int(best),
        "rounds": int(env.state.round_index),
        "end_conditions": sorted(env.state.triggered_end_conditions),
    }


def policy_for_label(
    label: str,
    *,
    seed: int,
    permutation_index: int,
    seat: int,
    learner_id: str,
    model_policies: Mapping[str, PPOModelPolicy],
) -> Any:
    """Build a policy for continuation rollouts using the F3 label grammar."""

    if label == "E":
        return model_policies[learner_id]
    normalized = {
        "StrategicHeuristicBotOld": "Strategic_OLD",
        "StrategicHeuristicBot": "Strategic_NEW",
    }.get(label, label)
    return _policy_for_agreement(
        normalized,
        seed=seed,
        permutation_index=permutation_index,
        seat=seat,
        model_policies=model_policies,
    )


__all__ = [
    "AGREEMENT_LABELS",
    "EXPERT_PAIRS",
    "F3Ecology",
    "LEARNER_IDS",
    "STAGE_F3_F9_SEED_START",
    "STAGE_F3_PROTOCOL",
    "STAGE_F3_SEED_COUNT",
    "STAGE_F3_SEED_START",
    "classify_p03_detector",
    "f3_assignments",
    "f3_ecologies",
    "f3_seeds",
    "paired_effect",
    "p03_state_classification",
    "play_f3_diagnostic_game",
    "policy_for_label",
    "public_observation_digest",
    "public_observation_payload",
    "state_for_record",
    "summarize_challenges",
    "summarize_f3_rows",
    "summarize_action_agreement",
    "terminal_result",
    "validate_challenge_records",
]
