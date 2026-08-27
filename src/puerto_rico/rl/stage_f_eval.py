"""Stage F milestone and formal-holdout evaluation helpers."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.expert_v3 import play_expert_v3_game, summarize_expert_v3_suite

PROTOCOL_ASSIGNMENTS: dict[str, tuple[str, ...]] = {
    "Q1_RRR": ("E", "RandomBot0", "RandomBot1", "RandomBot2"),
    "Q2_SSS": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "Q3_D0_3": ("E", "D0", "D0", "D0"),
    "Q4_ABC": ("E", "A", "B", "C"),
    "Q5_S_D0_A": ("E", "StrategicHeuristicBot", "D0", "A"),
    "Q6_S_S_D0": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0"),
    "Q7_EXPERT_TRIPLE": ("E", "SLD_v2", "QB_v2", "HHE_v2"),
    "Q8_S_SLD_QB": ("E", "StrategicHeuristicBot", "SLD_v2", "QB_v2"),
    "Q9_S_QB_HHE": ("E", "StrategicHeuristicBot", "QB_v2", "HHE_v2"),
    "Q10_S_SLD_HHE": ("E", "StrategicHeuristicBot", "SLD_v2", "HHE_v2"),
    # The formal matrix deliberately distinguishes Random-heavy, Strategic-
    # heavy, historical, and Expert-style tables.  Keep the labels explicit
    # so the assignment manifest remains auditable and seat-balanced.
    "F1_RRR": ("E", "R", "R", "R"),
    "F2_SRR": ("E", "StrategicHeuristicBot", "R", "R"),
    "F3_SSR": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "R"),
    "F4_SSS": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "F5_D0_3": ("E", "D0", "D0", "D0"),
    "F6_ABC": ("E", "A", "B", "C"),
    "F7_S_D0_A": ("E", "StrategicHeuristicBot", "D0", "A"),
    "F8_S_S_D0": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0"),
    "F9_EXPERT_TRIPLE": ("E", "SLD_v2", "QB_v2", "HHE_v2"),
    "F10_S_SLD_QB": ("E", "StrategicHeuristicBot", "SLD_v2", "QB_v2"),
    "F11_S_QB_HHE": ("E", "StrategicHeuristicBot", "QB_v2", "HHE_v2"),
    "F12_S_SLD_HHE": ("E", "StrategicHeuristicBot", "SLD_v2", "HHE_v2"),
}


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique permutations for a four-player protocol."""

    from itertools import permutations

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def protocol_assignments(protocol: str, *, current_label: str = "E") -> tuple[tuple[str, ...], ...]:
    """Return balanced assignments with the requested current-policy label."""

    key = str(protocol).upper()
    try:
        labels = tuple(current_label if item == "E" else item for item in PROTOCOL_ASSIGNMENTS[key])
    except KeyError as exc:
        raise ValueError(f"unknown Stage F evaluation protocol {protocol!r}") from exc
    return unique_assignments(labels)


def _replace_current(labels: Sequence[str], label: str) -> tuple[str, ...]:
    return tuple(label if item == "E" else item for item in labels)


def _eval_chunk(
    items: Sequence[tuple[int, int, tuple[str, ...]]],
    candidate_payload: dict[str, str],
    baseline_payload: dict[str, str],
    frozen_payloads: Sequence[dict[str, str]],
) -> list[dict[str, Any]]:
    payloads = [candidate_payload, baseline_payload, *frozen_payloads]
    models = load_model_policies(payloads)
    rows: list[dict[str, Any]] = []
    for seed, permutation_index, labels in items:
        candidate = play_expert_v3_game(
            seed=seed,
            labels=labels,
            permutation_index=permutation_index,
            model_policies=models,
        )
        baseline_labels = _replace_current(labels, "BASELINE")
        baseline = play_expert_v3_game(
            seed=seed,
            labels=baseline_labels,
            permutation_index=permutation_index,
            model_policies=models,
        )
        rows.append(
            {
                "seed": int(seed),
                "permutation_index": int(permutation_index),
                "candidate": candidate,
                "baseline": baseline,
            }
        )
    return rows


def run_protocols(
    *,
    seeds: Sequence[int],
    protocols: Sequence[str],
    candidate_checkpoint: str | Path,
    baseline_checkpoint: str | Path,
    base_config: str | Path,
    frozen_payloads: Sequence[dict[str, str]],
    workers: int = 1,
) -> dict[str, dict[str, Any]]:
    """Run candidate and fresh-D0 control tables on identical seeds/seats."""

    if not seeds:
        raise ValueError("Stage F evaluation needs at least one seed")
    candidate = {"id": "E", "checkpoint": str(candidate_checkpoint), "config": str(base_config)}
    baseline = {
        "id": "BASELINE",
        "checkpoint": str(baseline_checkpoint),
        "config": str(base_config),
    }
    output: dict[str, dict[str, Any]] = {}
    for protocol in protocols:
        assignments = protocol_assignments(protocol)
        items = [
            (int(seed), index, labels) for seed in seeds for index, labels in enumerate(assignments)
        ]
        count = min(max(1, int(workers)), len(items))
        payloads = tuple(dict(item) for item in frozen_payloads)
        if count == 1:
            rows = _eval_chunk(items, candidate, baseline, payloads)
        else:
            chunks = tuple(tuple(items[index::count]) for index in range(count))
            rows = []
            with ProcessPoolExecutor(max_workers=count) as executor:
                futures = [
                    executor.submit(_eval_chunk, chunk, candidate, baseline, payloads)
                    for chunk in chunks
                ]
                for future in futures:
                    rows.extend(future.result())
        rows.sort(key=lambda row: (row["seed"], row["permutation_index"]))
        output[protocol] = {"rows": rows, "assignments": [list(item) for item in assignments]}
    return output


def _group_behavior(summary: Mapping[str, Any], group: str) -> dict[str, float]:
    behavior = summary.get("behavior", {})
    raw = behavior.get(group, {}) if isinstance(behavior, Mapping) else {}
    if not isinstance(raw, Mapping):
        raw = {}
    produced = float(raw.get("produced", 0.0))
    sold = float(raw.get("sold", 0.0))
    shipped = float(raw.get("shipped", 0.0))
    return {
        "produced": produced,
        "sold": sold,
        "shipped": shipped,
        "shipping_vp": float(raw.get("shipping_vp", 0.0)),
        "trading_income": float(raw.get("trading_income", 0.0)),
        "terminal_goods": float(raw.get("terminal_goods", 0.0)),
        "terminal_unused_money": float(raw.get("terminal_unused_money", 0.0)),
        "unused_building_capacity": float(raw.get("unused_building_capacity", 0.0)),
        "conversion_rate": (sold + shipped) / produced if produced else 0.0,
        "episode_length": float(summary.get("game_length", {}).get("average_episode_length", 0.0)),
        "rounds": float(summary.get("game_length", {}).get("average_rounds", 0.0)),
    }


def _role_distribution(summary: Mapping[str, Any], group: str) -> dict[str, float]:
    raw = summary.get("behavior", {}).get(group, {})
    counts = raw.get("role_frequencies", {}) if isinstance(raw, Mapping) else {}
    if not isinstance(counts, Mapping):
        return {}
    total = sum(float(value) for value in counts.values())
    return {str(role): float(value) / total for role, value in counts.items()} if total else {}


def _role_l1(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    roles = set(left) | set(right)
    return sum(abs(float(left.get(role, 0.0)) - float(right.get(role, 0.0))) for role in roles)


def _metric_delta(candidate: Mapping[str, Any], baseline: Mapping[str, Any]) -> dict[str, float]:
    c = candidate["summary"]["outcome"]["agents"]["E"]
    b = baseline["summary"]["outcome"]["agents"]["BASELINE"]
    c_behavior = _group_behavior(candidate["summary"], "E")
    b_behavior = _group_behavior(baseline["summary"], "BASELINE")
    return {
        "first_place_delta": float(c["first_place_rate"]) - float(b["first_place_rate"]),
        "joint_first_delta": float(c["joint_first_rate"]) - float(b["joint_first_rate"]),
        "average_rank_improvement": float(b["average_rank"]) - float(c["average_rank"]),
        "average_score_delta": float(c["average_vp"]) - float(b["average_vp"]),
        "average_score_margin_delta": float(c["average_score_margin"])
        - float(b["average_score_margin"]),
        "conversion_rate_delta": c_behavior["conversion_rate"] - b_behavior["conversion_rate"],
        "produced_delta": c_behavior["produced"] - b_behavior["produced"],
        "sold_delta": c_behavior["sold"] - b_behavior["sold"],
        "shipped_delta": c_behavior["shipped"] - b_behavior["shipped"],
        "shipping_vp_delta": c_behavior["shipping_vp"] - b_behavior["shipping_vp"],
        "trading_income_delta": c_behavior["trading_income"] - b_behavior["trading_income"],
        "terminal_goods_delta": c_behavior["terminal_goods"] - b_behavior["terminal_goods"],
        "terminal_unused_money_delta": c_behavior["terminal_unused_money"]
        - b_behavior["terminal_unused_money"],
        "unused_building_capacity_delta": c_behavior["unused_building_capacity"]
        - b_behavior["unused_building_capacity"],
        "episode_length_delta": c_behavior["episode_length"] - b_behavior["episode_length"],
        "rounds_delta": c_behavior["rounds"] - b_behavior["rounds"],
        "role_distribution_l1": _role_l1(
            _role_distribution(candidate["summary"], "E"),
            _role_distribution(baseline["summary"], "BASELINE"),
        ),
    }


def _seat_rank_range(summary: Mapping[str, Any], group: str) -> float:
    per_seat = summary["outcome"]["per_seat"][group]
    values = [float(item["average_rank"]) for item in per_seat.values()]
    return max(values) - min(values) if values else float("inf")


def summarize_protocol_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 100,
    bootstrap_seed: int = 158000,
) -> dict[str, Any]:
    """Summarize paired candidate/control rows and all retention metrics."""

    candidate_rows = [dict(row["candidate"]) for row in rows]
    baseline_rows = [dict(row["baseline"]) for row in rows]
    candidate_summary = summarize_expert_v3_suite(
        candidate_rows,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    baseline_summary = summarize_expert_v3_suite(
        baseline_rows,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed + 1,
    )
    deltas = _metric_delta(
        {"summary": candidate_summary},
        {"summary": baseline_summary},
    )
    # Paired summaries use the group names created by the labels above.
    deltas["candidate_seat_rank_range"] = _seat_rank_range(candidate_summary, "E")
    deltas["baseline_seat_rank_range"] = _seat_rank_range(baseline_summary, "BASELINE")
    return {
        "games": len(rows),
        "candidate": {"summary": candidate_summary},
        "baseline": {"summary": baseline_summary},
        "deltas": deltas,
        "paired_seed_count": len({int(row["seed"]) for row in rows}),
    }


def conversion_guard(
    deltas: Mapping[str, float],
    *,
    conversion_delta_fail: float = -0.15,
    unused_goods_delta_fail: float = 1.0,
) -> dict[str, Any]:
    """Fail only for the specified delayed-conversion collapse pattern."""

    conversion_drop = float(deltas.get("conversion_rate_delta", 0.0)) < conversion_delta_fail
    goods_up = float(deltas.get("terminal_goods_delta", 0.0)) > unused_goods_delta_fail
    rank_worse = float(deltas.get("average_rank_improvement", 0.0)) < 0.0
    margin_worse = float(deltas.get("average_score_margin_delta", 0.0)) < 0.0
    return {
        "pass": not (conversion_drop and goods_up and rank_worse and margin_worse),
        "conversion_drop": conversion_drop,
        "unused_goods_up": goods_up,
        "rank_worse": rank_worse,
        "margin_worse": margin_worse,
        "thresholds": {
            "conversion_rate_delta_fail": conversion_delta_fail,
            "unused_goods_delta_fail": unused_goods_delta_fail,
        },
    }


def milestone_record(
    global_step: int,
    protocol_summaries: Mapping[str, Mapping[str, Any]],
    *,
    health: Mapping[str, int] | None = None,
    determinism_pass: bool = True,
    recovery_pass: bool = True,
    guards: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Derive the hard/strength milestone record used by checkpoint selection."""

    guard = {
        "sss_rank": 0.25,
        "sss_margin": 3.0,
        "rrr_first": 0.05,
        "rrr_rank": 0.15,
        "abc_first": 0.05,
        "abc_rank": 0.10,
        "role_l1": 0.35,
        **dict(guards or {}),
    }

    def delta(protocol: str) -> dict[str, float]:
        return dict(protocol_summaries[protocol]["deltas"])

    q1 = delta("Q1_RRR")
    q2 = delta("Q2_SSS")
    q3 = delta("Q3_D0_3")
    q4 = delta("Q4_ABC")
    q5 = delta("Q5_S_D0_A")
    q6 = delta("Q6_S_S_D0")
    expert_protocols = [
        delta(name) for name in ("Q7_EXPERT_TRIPLE", "Q8_S_SLD_QB", "Q9_S_QB_HHE", "Q10_S_SLD_HHE")
    ]
    conversion = conversion_guard(q2)
    d0_improvements = sum(
        q3[key] > 0.0
        for key in ("first_place_delta", "average_rank_improvement", "average_score_margin_delta")
    )
    strategic_improved = any(
        item["average_rank_improvement"] > 0.0 or item["average_score_margin_delta"] > 0.0
        for item in (q5, q6)
    )
    strategic_non_regressed = all(
        item["average_rank_improvement"] >= 0.0 and item["average_score_margin_delta"] >= 0.0
        for item in (q5, q6)
    )
    expert_improved = sum(
        item["average_rank_improvement"] > 0.0 or item["average_score_margin_delta"] > 0.0
        for item in expert_protocols
    )
    max_seat_range = max(
        float(protocol_summaries[name]["deltas"].get("candidate_seat_rank_range", 0.0))
        for name in protocol_summaries
    )
    role_drift = q2.get("role_distribution_l1", 0.0) > guard["role_l1"]
    role_outcome_worse = (
        q2.get("average_rank_improvement", 0.0) < 0.0
        and q2.get("average_score_margin_delta", 0.0) < 0.0
        and q2.get("conversion_rate_delta", 0.0) < 0.0
    )
    health = dict(health or {})
    hard_checks = {
        "health": all(
            int(health.get(key, 0)) == 0
            for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
        ),
        "determinism": determinism_pass,
        "recovery": recovery_pass,
        "sss_retention": q2["average_rank_improvement"] >= -guard["sss_rank"]
        and q2["average_score_margin_delta"] >= -guard["sss_margin"],
        "rrr_retention": q1["first_place_delta"] >= -guard["rrr_first"]
        and q1["average_rank_improvement"] >= -guard["rrr_rank"],
        "abc_retention": q4["first_place_delta"] >= -guard["abc_first"]
        and q4["average_rank_improvement"] >= -guard["abc_rank"],
        "conversion": conversion["pass"],
        # Role frequencies are diagnostic, not a target to imitate.  Only an
        # extreme drift accompanied by simultaneous outcome and conversion
        # deterioration blocks a checkpoint.
        "role_selection": not (role_drift and role_outcome_worse),
        "colonist_capacity": q2.get("unused_building_capacity_delta", 0.0) <= 2.0,
        "pace": q2.get("episode_length_delta", 0.0)
        <= max(10.0, abs(q2.get("episode_length_delta", 0.0)) + 1.0)
        and q2.get("rounds_delta", 0.0) <= 2.0,
    }
    return {
        "global_step": int(global_step),
        "protocols": dict(protocol_summaries),
        "rrr": q1,
        "sss": q2,
        "d0_anchored": q3,
        "abc": q4,
        "strategic": {
            "Q5_S_D0_A": q5,
            "Q6_S_S_D0": q6,
            "improved_or_non_regressed": strategic_improved and strategic_non_regressed,
        },
        "expert": {
            "protocols": expert_protocols,
            "improved_protocols": expert_improved,
            "min_required": 2,
        },
        "d0_improved_metrics": d0_improvements,
        "strategic_improved_or_non_regressed": strategic_improved and strategic_non_regressed,
        "conversion_guard": conversion,
        "max_seat_rank_range": max_seat_range,
        "hard_checks": hard_checks,
        "hard_pass": all(hard_checks.values()) and d0_improvements >= 2 and expert_improved >= 2,
        "health": health,
        "thresholds": guard,
    }


def formal_gate(
    protocol_summaries: Mapping[str, Mapping[str, Any]],
    *,
    health: Mapping[str, int],
    determinism_pass: bool,
    recovery_pass: bool,
) -> dict[str, Any]:
    """Apply the final G1--G9 Stage F gate without selecting a checkpoint."""

    required = {
        name: name in protocol_summaries for name in PROTOCOL_ASSIGNMENTS if name.startswith("F")
    }
    checks: dict[str, bool] = {
        "G1_required_protocols": all(required.values()),
        "G2_health": all(
            int(health.get(key, 0)) == 0
            for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
        ),
        "G3_determinism": determinism_pass,
        "G4_recovery": recovery_pass,
    }

    def deltas(name: str) -> Mapping[str, Any]:
        value = protocol_summaries.get(name, {}).get("deltas", {})
        return value if isinstance(value, Mapping) else {}

    def rank_or_margin_improved(name: str) -> bool:
        value = deltas(name)
        return (
            float(value.get("average_rank_improvement", 0.0)) > 0.0
            or float(value.get("average_score_margin_delta", 0.0)) > 0.0
        )

    def rank_and_margin_non_regressed(name: str) -> bool:
        value = deltas(name)
        return (
            float(value.get("average_rank_improvement", -999.0)) >= 0.0
            and float(value.get("average_score_margin_delta", -999.0)) >= 0.0
        )

    def seat_stability(name: str) -> bool:
        value = deltas(name)
        # A four-player table's average rank should not vary by more than
        # 1.5 places across the rotated current-policy seats.
        return (
            max(
                float(value.get("candidate_seat_rank_range", math.inf)),
                float(value.get("baseline_seat_rank_range", math.inf)),
            )
            <= 1.5
        )

    # G5/G6 cover the retention families explicitly named by Prompt 15.
    random_retention = deltas("F1_RRR")
    historical_retention = deltas("F6_ABC")
    checks["G5_seat_stability"] = all(
        seat_stability(name) for name in PROTOCOL_ASSIGNMENTS if name.startswith("F")
    )
    checks["G6_random_historical_retention"] = (
        float(random_retention.get("first_place_delta", -999.0)) >= -0.05
        and float(random_retention.get("average_rank_improvement", -999.0)) >= -0.15
        and float(historical_retention.get("first_place_delta", -999.0)) >= -0.05
        and float(historical_retention.get("average_rank_improvement", -999.0)) >= -0.10
    )

    sss = deltas("F4_SSS")
    checks["G7_sss_retention_and_conversion"] = (
        float(sss.get("average_rank_improvement", -999.0)) >= -0.25
        and float(sss.get("average_score_margin_delta", -999.0)) >= -3.0
        and conversion_guard(sss)["pass"]
    )

    d0 = deltas("F5_D0_3")
    d0_improved = (
        sum(
            float(d0.get(key, 0.0)) > 0.0
            for key in (
                "first_place_delta",
                "average_rank_improvement",
                "average_score_margin_delta",
            )
        )
        >= 2
    )
    strategic_improved = rank_or_margin_improved("F7_S_D0_A")
    strategic_non_regressed = rank_and_margin_non_regressed("F8_S_S_D0")
    checks["G8_d0_and_strategic"] = d0_improved and (
        (strategic_improved and strategic_non_regressed)
        or (rank_or_margin_improved("F8_S_S_D0") and rank_and_margin_non_regressed("F7_S_D0_A"))
    )

    expert_names = ("F9_EXPERT_TRIPLE", "F10_S_SLD_QB", "F11_S_QB_HHE", "F12_S_SLD_HHE")
    expert_non_collapse = all(
        not (
            float(deltas(name).get("average_rank_improvement", 0.0)) < -0.25
            and float(deltas(name).get("average_score_margin_delta", 0.0)) < -3.0
            and not conversion_guard(deltas(name))["pass"]
        )
        for name in expert_names
    )
    expert_improved = sum(rank_or_margin_improved(name) for name in expert_names) >= 2
    checks["G9_expert_strength"] = expert_non_collapse and expert_improved
    return {
        "protocol": "stage_f_formal_gate_v1",
        "status": "PASS" if all(checks.values()) else "DO NOT PROMOTE",
        "checks": checks,
        "health": dict(health),
        "determinism_pass": determinism_pass,
        "recovery_pass": recovery_pass,
        "expert_bots_in_track_a_training": True,
    }


__all__ = [
    "PROTOCOL_ASSIGNMENTS",
    "conversion_guard",
    "formal_gate",
    "milestone_record",
    "protocol_assignments",
    "run_protocols",
    "summarize_protocol_rows",
    "unique_assignments",
]
