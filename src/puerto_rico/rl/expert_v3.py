"""Human Expert Bot Pool v3 registry and isolated calibration helpers.

This module is deliberately an evaluation/diagnostic surface.  The registry
is suitable for future opponent sampling, but it is not imported by PPO
training code and it never places an Expert Bot in a Track A pool today.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
from itertools import permutations
from typing import Any

from puerto_rico.bots.base import Policy
from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBotV3,
    QuarryBuildingBotV3,
    SingleLuxuryDiversifiedBotV3,
)
from puerto_rico.rl.battle_report import play_battle
from puerto_rico.rl.crossplay import _group_for_label, summarize_groups

EXPERT_POOL_V3_VERSION: str = "expert_pool_v3"
EXPERT_BOT_VERSION: str = "v3"
EXPERT_BOT_LABELS: tuple[str, ...] = ("SLD_v2", "QB_v2", "HHE_v2")
EXPERT_POOL_SOURCE_COMMIT: str = "stage-e3-working-tree"


@dataclass(frozen=True, slots=True)
class ExpertBotSpec:
    """Immutable identity/configuration for one frozen expert policy."""

    label: str
    strategy_id: str
    version: str
    factory: Callable[[], Policy]
    primary_plan: str
    plan_b: str
    endgame_policy: str
    abort_conditions: tuple[str, ...]

    @property
    def config_hash(self) -> str:
        payload = {
            "label": self.label,
            "strategy_id": self.strategy_id,
            "version": self.version,
            "primary_plan": self.primary_plan,
            "plan_b": self.plan_b,
            "endgame_policy": self.endgame_policy,
            "abort_conditions": list(self.abort_conditions),
        }
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        return sha256(encoded).hexdigest().upper()

    def create(self) -> Policy:
        return self.factory()

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "strategy_id": self.strategy_id,
            "version": self.version,
            "class": self.factory.__name__,
            "primary_plan": self.primary_plan,
            "plan_b": self.plan_b,
            "endgame_policy": self.endgame_policy,
            "abort_conditions": list(self.abort_conditions),
            "config_hash": self.config_hash,
        }


EXPERT_POOL_V3: dict[str, ExpertBotSpec] = {
    "SLD_v2": ExpertBotSpec(
        label="SLD_v2",
        strategy_id="SLD_v2",
        version=EXPERT_BOT_VERSION,
        factory=SingleLuxuryDiversifiedBotV3,
        primary_plan=SingleLuxuryDiversifiedBotV3.primary_plan,
        plan_b=SingleLuxuryDiversifiedBotV3.plan_b,
        endgame_policy=SingleLuxuryDiversifiedBotV3.endgame_policy,
        abort_conditions=SingleLuxuryDiversifiedBotV3.abort_conditions,
    ),
    "QB_v2": ExpertBotSpec(
        label="QB_v2",
        strategy_id="QB_v2",
        version=EXPERT_BOT_VERSION,
        factory=QuarryBuildingBotV3,
        primary_plan=QuarryBuildingBotV3.primary_plan,
        plan_b=QuarryBuildingBotV3.plan_b,
        endgame_policy=QuarryBuildingBotV3.endgame_policy,
        abort_conditions=QuarryBuildingBotV3.abort_conditions,
    ),
    "HHE_v2": ExpertBotSpec(
        label="HHE_v2",
        strategy_id="HHE_v2",
        version=EXPERT_BOT_VERSION,
        factory=HaciendaHospiceExpansionBotV3,
        primary_plan=HaciendaHospiceExpansionBotV3.primary_plan,
        plan_b=HaciendaHospiceExpansionBotV3.plan_b,
        endgame_policy=HaciendaHospiceExpansionBotV3.endgame_policy,
        abort_conditions=HaciendaHospiceExpansionBotV3.abort_conditions,
    ),
}


def expert_pool_v3_manifest(*, source_commit: str = EXPERT_POOL_SOURCE_COMMIT) -> dict[str, Any]:
    """Return a reproducible registry manifest for reports and checkpoints."""

    bots = [EXPERT_POOL_V3[label].to_dict() for label in EXPERT_BOT_LABELS]
    payload = {
        "pool": EXPERT_POOL_V3_VERSION,
        "bot_version": EXPERT_BOT_VERSION,
        "source_commit": source_commit,
        "labels": list(EXPERT_BOT_LABELS),
        "formal_training_enabled": False,
        "track_a_opponent_pool_enabled": False,
        "bots": bots,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    payload["registry_hash"] = sha256(encoded).hexdigest().upper()
    return payload


def validate_expert_pool_v3_registry() -> dict[str, Any]:
    """Validate identity, version, config hashes, and policy isolation."""

    errors: list[str] = []
    seen_classes: set[str] = set()
    for label in EXPERT_BOT_LABELS:
        spec = EXPERT_POOL_V3.get(label)
        if spec is None:
            errors.append(f"missing registry entry: {label}")
            continue
        bot = spec.create()
        if getattr(bot, "strategy_id", None) != label:
            errors.append(f"{label} strategy_id mismatch")
        if getattr(bot, "version", None) != EXPERT_BOT_VERSION:
            errors.append(f"{label} version mismatch")
        if spec.factory.__name__ in seen_classes:
            errors.append(f"duplicate factory class: {spec.factory.__name__}")
        seen_classes.add(spec.factory.__name__)
        if not spec.config_hash or len(spec.config_hash) != 64:
            errors.append(f"{label} config hash invalid")
    manifest = expert_pool_v3_manifest()
    if manifest["formal_training_enabled"] or manifest["track_a_opponent_pool_enabled"]:
        errors.append("Expert Bot isolation flag is enabled")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "registry_hash": manifest["registry_hash"],
        "labels": list(EXPERT_BOT_LABELS),
        "formal_training_enabled": False,
        "track_a_opponent_pool_enabled": False,
    }


def expert_bot_for_label(label: str) -> Policy:
    """Create one exact v3 Expert Bot; reject ambiguous historical aliases."""

    try:
        return EXPERT_POOL_V3[label].create()
    except KeyError as exc:
        raise ValueError(f"unknown Expert Bot v3 label {label!r}") from exc


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique seat assignments for duplicate labels."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


CALIBRATION_SUITES: tuple[str, ...] = (
    "sld_vs_rrr",
    "sld_vs_sss",
    "qb_vs_rrr",
    "qb_vs_sss",
    "hhe_vs_rrr",
    "hhe_vs_sss",
    "sld_qb_hhe_r",
    "sld_qb_hhe_s",
    "sld_qb_hhe_d0",
)


def calibration_assignments(suite: str) -> tuple[tuple[str, ...], ...]:
    """Return seat-balanced assignments for each required v3 suite."""

    expert = {
        "sld_vs_rrr": "SLD_v2",
        "sld_vs_sss": "SLD_v2",
        "qb_vs_rrr": "QB_v2",
        "qb_vs_sss": "QB_v2",
        "hhe_vs_rrr": "HHE_v2",
        "hhe_vs_sss": "HHE_v2",
    }
    if suite in expert:
        opponents = (
            ("RandomBot0", "RandomBot1", "RandomBot2")
            if suite.endswith("rrr")
            else (
                "StrategicHeuristicBot",
                "StrategicHeuristicBot",
                "StrategicHeuristicBot",
            )
        )
        return unique_assignments((expert[suite], *opponents))
    mixed = {
        "sld_qb_hhe_r": ("SLD_v2", "QB_v2", "HHE_v2", "RandomBot"),
        "sld_qb_hhe_s": ("SLD_v2", "QB_v2", "HHE_v2", "StrategicHeuristicBot"),
        "sld_qb_hhe_d0": ("SLD_v2", "QB_v2", "HHE_v2", "D0"),
    }
    if suite in mixed:
        return unique_assignments(mixed[suite])
    raise ValueError(f"unknown Expert Bot v3 calibration suite {suite!r}")


def assignment_balance(
    assignments: Sequence[Sequence[str]], labels: Sequence[str]
) -> dict[str, Any]:
    """Check that every named group is rotated equally through all seats."""

    counts = {label: {str(seat): 0 for seat in range(4)} for label in labels}
    for assignment in assignments:
        if len(assignment) != 4:
            raise ValueError("assignment must contain four seats")
        for seat, label in enumerate(assignment):
            if label in counts:
                counts[label][str(seat)] += 1
    balanced = all(len(set(seats.values())) == 1 for seats in counts.values())
    return {"counts_by_label": counts, "balanced": balanced, "assignments": len(assignments)}


def _empty_behavior() -> dict[str, Any]:
    return {
        "role_frequencies": Counter(),
        "produced": 0,
        "sold": 0,
        "shipped": 0,
        "shipping_vp": 0,
        "trading_income": 0,
        "colonist_allocations": 0,
        "building_purchases": 0,
        "plan_phases": Counter(),
        "plan_b_counts": Counter(),
        "examples": [],
    }


def extract_behavior_metrics(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Extract public decision/event metrics from one local battle report."""

    labels = tuple(str(item) for item in payload["policy_labels"])
    by_label: dict[str, dict[str, Any]] = {label: _empty_behavior() for label in labels}
    examples: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in payload.get("decision_trace", []):
        seat = int(item["seat"])
        label = labels[seat]
        metrics = by_label[label]
        semantic = item.get("semantic_action") or {}
        action_type = semantic.get("action_type")
        if action_type == "choose_role":
            role = semantic.get("role")
            if role is not None:
                metrics["role_frequencies"][str(role)] += 1
        if action_type == "submit_colonist_allocation":
            metrics["colonist_allocations"] += 1
        if action_type == "build_building":
            metrics["building_purchases"] += 1
        for event in item.get("events", []):
            if int(event.get("player", -1)) != seat:
                continue
            event_type = event.get("event_type")
            if event_type == "goods_produced":
                metrics["produced"] += sum(int(amount) for _good, amount in event.get("goods", []))
            elif event_type == "good_sold":
                metrics["sold"] += 1
                metrics["trading_income"] += int(event.get("doubloons", 0))
            elif event_type == "goods_shipped":
                metrics["shipped"] += int(event.get("quantity", 0))
                metrics["shipping_vp"] += int(event.get("victory_points", 0))
        explanation = item.get("policy_explanation")
        if isinstance(explanation, Mapping) and len(examples[label]) < 8:
            plan = explanation.get("plan", {})
            phase = explanation.get("phase")
            active_plan = plan.get("active_plan") if isinstance(plan, Mapping) else None
            if phase:
                metrics["plan_phases"][str(phase)] += 1
            if active_plan:
                metrics["plan_b_counts"][str(active_plan)] += 1
            if len(examples[label]) < 8:
                examples[label].append(
                    {
                        "round": item.get("round"),
                        "decision_kind": item.get("decision_kind"),
                        "action_type": action_type,
                        "phase": phase,
                        "active_plan": active_plan,
                        "active_tactics": explanation.get("active_tactics", []),
                    }
                )
    final_players = payload["battle_summary"]["players"]
    snapshots = payload.get("round_end_snapshots", [])
    last_players = snapshots[-1]["players"] if snapshots else []
    last_by_seat = {int(item["seat"]): item for item in last_players}
    result: dict[str, Any] = {}
    for seat, label in enumerate(labels):
        metrics = by_label[label]
        final = final_players[seat]
        snapshot = last_by_seat.get(seat, {})
        buildings = snapshot.get("buildings", [])
        capacity = sum(int(item.get("capacity", 0)) for item in buildings)
        occupied = sum(int(item.get("colonists", 0)) for item in buildings)
        output = dict(metrics)
        output["role_frequencies"] = dict(metrics["role_frequencies"])
        output["plan_phases"] = dict(metrics["plan_phases"])
        output["plan_b_counts"] = dict(metrics["plan_b_counts"])
        output["examples"] = examples[label]
        output.update(
            {
                "seat": seat,
                "label": label,
                "group": _group_for_label(label),
                "terminal_unused_money": int(final["remaining_doubloons"]),
                "terminal_goods": sum(int(value) for value in final["final_goods"].values()),
                "terminal_goods_by_type": dict(final["final_goods"]),
                "unused_building_capacity": max(0, capacity - occupied),
                "total_building_capacity": capacity,
                "occupied_building_capacity": occupied,
            }
        )
        result[str(seat)] = output
    return result


def play_expert_v3_game(
    *,
    seed: int,
    labels: tuple[str, ...],
    permutation_index: int,
    model_policies: Mapping[str, Policy] | None = None,
) -> dict[str, Any]:
    """Play one isolated v3 table through the authoritative battle-report path."""

    if len(labels) != 4:
        raise ValueError("Expert Bot v3 tables require four labels")
    payload = play_battle(
        game_id=f"expert_v3_{seed}_{permutation_index:03d}",
        seed=int(seed),
        labels=labels,
        policies=dict(model_policies or {}),
        permutation_index=permutation_index,
    )
    summary = payload["battle_summary"]
    behavior = extract_behavior_metrics(payload)
    players = []
    for player in summary["players"]:
        seat = int(player["seat"])
        rank = int(summary["final_rank"][str(seat)])
        score = int(player["final_total_vp"])
        players.append(
            {
                "seat": seat,
                "label": labels[seat],
                "group": _group_for_label(labels[seat]),
                "score": score,
                "rank": rank,
                "first_place": rank == 1,
                "joint_first": rank == 1,
                "score_margin": score
                - max(int(value) for value in summary["final_scores"].values()),
                **behavior[str(seat)],
            }
        )
    return {
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "labels": list(labels),
        "players": players,
        "game_end_conditions": list(summary["game_end_condition"]),
        "total_rounds": int(summary["total_rounds"]),
        "episode_length": len(payload["semantic_actions"]),
        "state_hash": payload["state_hash"],
        "behavior_examples": {
            label: behavior[str(seat)]["examples"] for seat, label in enumerate(labels)
        },
        "behavior": behavior,
    }


def _calibration_chunk(
    items: Sequence[tuple[int, int, tuple[str, ...]]],
    model_policies: Mapping[str, Policy] | None = None,
) -> list[dict[str, Any]]:
    return [
        play_expert_v3_game(
            seed=seed,
            labels=labels,
            permutation_index=index,
            model_policies=model_policies,
        )
        for seed, index, labels in items
    ]


def run_expert_v3_calibration(
    *,
    seeds: Sequence[int],
    suites: Sequence[str] = CALIBRATION_SUITES,
    workers: int = 1,
    model_policies: Mapping[str, Policy] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Run all requested calibration suites with deterministic ordering."""

    if not seeds:
        raise ValueError("v3 calibration requires at least one seed")
    if workers <= 0:
        raise ValueError("v3 calibration workers must be positive")
    if model_policies and workers != 1:
        raise ValueError("model-backed v3 calibration must run in one process")
    items_by_suite = {
        suite: [
            (int(seed), index, labels)
            for seed in seeds
            for index, labels in enumerate(calibration_assignments(suite))
        ]
        for suite in suites
    }
    if workers == 1:
        return {
            suite: _calibration_chunk(items, model_policies)
            for suite, items in items_by_suite.items()
        }
    all_items = [item for items in items_by_suite.values() for item in items]
    chunks = tuple(all_items[index::workers] for index in range(min(workers, len(all_items))))
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=len(chunks)) as executor:
        for result in executor.map(_calibration_chunk, chunks):
            rows.extend(result)
    by_key = {(row["seed"], row["permutation_index"], tuple(row["labels"])): row for row in rows}
    return {
        suite: [by_key[(seed, index, labels)] for seed, index, labels in items]
        for suite, items in items_by_suite.items()
    }


def summarize_expert_v3_suite(
    rows: Sequence[Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 400,
    bootstrap_seed: int = 143000,
) -> dict[str, Any]:
    """Summarize outcomes and retention-relevant behavior metrics for one suite."""

    groups = tuple(dict.fromkeys(str(player["group"]) for row in rows for player in row["players"]))
    outcome = summarize_groups(
        [dict(row) for row in rows],
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    players = [player for row in rows for player in row["players"]]
    by_group: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for player in players:
        by_group[str(player["group"])].append(player)
    behavior: dict[str, Any] = {}
    for group, values in by_group.items():
        behavior[group] = {
            "players": len(values),
            "terminal_unused_money": sum(float(item["terminal_unused_money"]) for item in values)
            / len(values),
            "terminal_goods": sum(float(item["terminal_goods"]) for item in values) / len(values),
            "unused_building_capacity": sum(
                float(item["unused_building_capacity"]) for item in values
            )
            / len(values),
            "shipping_vp": sum(float(item["shipping_vp"]) for item in values) / len(values),
            "trading_income": sum(float(item["trading_income"]) for item in values) / len(values),
            "building_purchases": sum(float(item["building_purchases"]) for item in values)
            / len(values),
            "produced": sum(float(item["produced"]) for item in values) / len(values),
            "shipped": sum(float(item["shipped"]) for item in values) / len(values),
            "role_frequencies": dict(
                Counter(
                    role
                    for item in values
                    for role, count in item["role_frequencies"].items()
                    for _ in range(int(count))
                )
            ),
            "plan_phases": dict(
                Counter(
                    phase
                    for item in values
                    for phase, count in item["plan_phases"].items()
                    for _ in range(int(count))
                )
            ),
            "plan_b_counts": dict(
                Counter(
                    plan
                    for item in values
                    for plan, count in item["plan_b_counts"].items()
                    for _ in range(int(count))
                )
            ),
            "representative_behaviors": [
                example for item in values for example in item.get("examples", [])
            ][:10],
        }
    return {
        "games": len(rows),
        "groups": list(groups),
        "outcome": outcome,
        "behavior": behavior,
        "game_length": {
            "average_rounds": sum(int(row["total_rounds"]) for row in rows) / len(rows),
            "average_episode_length": sum(int(row["episode_length"]) for row in rows) / len(rows),
            "end_conditions": dict(
                Counter(condition for row in rows for condition in row["game_end_conditions"])
            ),
        },
    }


def pairwise_outrank_matrix(
    rows: Sequence[Mapping[str, Any]],
    candidates: Sequence[str] = EXPERT_BOT_LABELS,
) -> dict[str, Any]:
    """Return a transparent pairwise first/rank comparison matrix."""

    matrix: dict[str, Any] = {}
    for left_index, left in enumerate(candidates):
        left_group = _group_for_label(left)
        for right in candidates[left_index + 1 :]:
            right_group = _group_for_label(right)
            comparisons: list[tuple[int, int]] = []
            for row in rows:
                left_players = [p for p in row["players"] if p["group"] == left_group]
                right_players = [p for p in row["players"] if p["group"] == right_group]
                for left_player in left_players:
                    for right_player in right_players:
                        comparisons.append((int(left_player["rank"]), int(right_player["rank"])))
            left_better = sum(left_rank < right_rank for left_rank, right_rank in comparisons)
            right_better = sum(right_rank < left_rank for left_rank, right_rank in comparisons)
            ties = len(comparisons) - left_better - right_better
            matrix[f"{left}_vs_{right}"] = {
                "left": left,
                "right": right,
                "comparisons": len(comparisons),
                "left_better": left_better,
                "right_better": right_better,
                "ties": ties,
                "left_better_rate": left_better / len(comparisons) if comparisons else None,
                "right_better_rate": right_better / len(comparisons) if comparisons else None,
            }
    return matrix


__all__ = [
    "CALIBRATION_SUITES",
    "EXPERT_BOT_LABELS",
    "EXPERT_BOT_VERSION",
    "EXPERT_POOL_V3",
    "EXPERT_POOL_SOURCE_COMMIT",
    "EXPERT_POOL_V3_VERSION",
    "ExpertBotSpec",
    "assignment_balance",
    "calibration_assignments",
    "expert_bot_for_label",
    "expert_pool_v3_manifest",
    "extract_behavior_metrics",
    "pairwise_outrank_matrix",
    "play_expert_v3_game",
    "run_expert_v3_calibration",
    "summarize_expert_v3_suite",
    "unique_assignments",
    "validate_expert_pool_v3_registry",
]
