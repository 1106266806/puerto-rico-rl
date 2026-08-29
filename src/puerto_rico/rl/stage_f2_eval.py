"""Fast Stage F.2 candidate evaluation, selection, and promotion gates.

The formal table uses the lightweight crossplay path for every game.  Full
decision traces are reserved for representative local battle reports, which
keeps the 6,000+ game holdout auditable without creating gigabytes of JSON.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import (
    play_assigned_game,
    summarize_groups,
)
from puerto_rico.rl.stage_f import BUCKET_FLOORS
from puerto_rico.rl.stage_f1 import validate_sample_floors
from puerto_rico.rl.stage_f_eval import conversion_guard

_DIAGNOSTIC_KEYS: tuple[str, ...] = (
    "RELATIVE_ADVANTAGE",
    "NEXT_ROUND_INITIATIVE",
    "GOVERNOR_RESERVE",
    "CROSS_ROUND_SETUP",
    "PRODUCTION_HANDOFF_RISK",
    "PRODUCTION_WINDOW_CONTROL",
    "GOODS_SUPPLY_PRESSURE",
)
_SUPPORTING_DIAGNOSTIC_KEYS: tuple[str, ...] = (
    "ONE_PRODUCTION_CYCLE_LEAD",
    "OPPONENT_ACTIVATION_THREAT",
    "PRODUCTION_ORDER_ADVANTAGE",
    "GOODS_TOKEN_DENIAL",
    "GOODS_EXIT_SAFETY",
)
_NEXT_ROUND_ROLES: tuple[str, ...] = ("craftsman", "trader", "captain")

F2_PROTOCOL_ASSIGNMENTS: dict[str, tuple[str, ...]] = {
    "Q1_RRR": ("E", "RandomBot0", "RandomBot1", "RandomBot2"),
    "Q2_SSS": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "Q3_D0_3": ("E", "D0", "D0", "D0"),
    "Q4_ABC": ("E", "A", "B", "C"),
    "Q5_S_D0_A": ("E", "StrategicHeuristicBot", "D0", "A"),
    "Q6_S_S_D0": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0"),
    "Q7_EXPERT_TRIPLE": ("E", "SLD_v3", "QB_v3", "HHE_v3"),
    "Q8_S_SLD_QB": ("E", "StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    "Q9_S_QB_HHE": ("E", "StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    "Q10_S_SLD_HHE": ("E", "StrategicHeuristicBot", "SLD_v3", "HHE_v3"),
    "F1_RRR": ("E", "R", "R", "R"),
    "F2_SRR": ("E", "StrategicHeuristicBot", "R", "R"),
    "F3_SSR": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "R"),
    "F4_SSS": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "F5_D0_3": ("E", "D0", "D0", "D0"),
    "F6_ABC": ("E", "A", "B", "C"),
    "F7_S_D0_A": ("E", "StrategicHeuristicBot", "D0", "A"),
    "F8_S_S_D0": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0"),
    "F9_EXPERT_TRIPLE": ("E", "SLD_v3", "QB_v3", "HHE_v3"),
    "F10_S_SLD_QB": ("E", "StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    "F11_S_QB_HHE": ("E", "StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    "F12_S_SLD_HHE": ("E", "StrategicHeuristicBot", "SLD_v3", "HHE_v3"),
}
F2_QUICK_PROTOCOLS: tuple[str, ...] = tuple(
    name for name in F2_PROTOCOL_ASSIGNMENTS if name.startswith("Q")
)
F2_FORMAL_PROTOCOLS: tuple[str, ...] = tuple(
    name for name in F2_PROTOCOL_ASSIGNMENTS if name.startswith("F")
)


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique four-seat assignments."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def protocol_assignments(protocol: str, *, current_label: str = "E") -> tuple[tuple[str, ...], ...]:
    """Return every unique, seat-balanced assignment for a protocol."""

    try:
        template = F2_PROTOCOL_ASSIGNMENTS[str(protocol).upper()]
    except KeyError as error:
        raise ValueError(f"unknown Stage F.2 protocol {protocol!r}") from error
    return unique_assignments(tuple(current_label if item == "E" else item for item in template))


def _replace_current(labels: Sequence[str], label: str) -> tuple[str, ...]:
    return tuple(label if item == "E" else item for item in labels)


def _absolute_payload(payload: Mapping[str, str], root: Path) -> dict[str, str]:
    result: dict[str, str] = {"id": str(payload["id"])}
    for key in ("checkpoint", "config"):
        value = Path(str(payload[key]))
        result[key] = str(value if value.is_absolute() else (root / value).resolve())
    return result


def _run_fast_one(
    *,
    seeds: Sequence[int],
    assignments: Sequence[tuple[str, ...]],
    payload: Mapping[str, str],
    frozen_payloads: Sequence[Mapping[str, str]],
    workers: int,
) -> list[dict[str, Any]]:
    all_payloads = tuple([dict(payload), *(dict(item) for item in frozen_payloads)])
    items = tuple(
        (int(seed), index, tuple(labels))
        for seed in seeds
        for index, labels in enumerate(assignments)
    )
    worker_count = min(max(1, workers), len(items))
    if worker_count == 1:
        return _fast_chunk(items, all_payloads)
    chunks = tuple(items[index::worker_count] for index in range(worker_count))
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        for result in executor.map(_fast_chunk, chunks, (all_payloads,) * worker_count):
            rows.extend(result)
    return rows


def _fast_chunk(
    items: Sequence[tuple[int, int, tuple[str, ...]]],
    candidate_payloads: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Worker entry point that loads frozen models once per assignment chunk."""

    from puerto_rico.rl.crossplay import load_model_policies

    models = load_model_policies([dict(item) for item in candidate_payloads])
    return [
        play_assigned_game(
            seed=seed,
            permutation_index=permutation_index,
            labels=labels,
            model_policies=models,
        )
        for seed, permutation_index, labels in items
    ]


def run_f2_protocols(
    *,
    seeds: Sequence[int],
    protocols: Sequence[str],
    candidate_checkpoint: str | Path,
    baseline_checkpoint: str | Path,
    base_config: str | Path,
    frozen_payloads: Sequence[Mapping[str, str]],
    workers: int = 1,
) -> dict[str, dict[str, Any]]:
    """Run paired candidate/fresh-D0 tables with frozen v4 experts."""

    if not seeds or not protocols:
        raise ValueError("F.2 evaluation requires seeds and protocols")
    if workers <= 0:
        raise ValueError("F.2 evaluation workers must be positive")
    candidate = {"id": "E", "checkpoint": str(candidate_checkpoint), "config": str(base_config)}
    baseline = {
        "id": "BASELINE",
        "checkpoint": str(baseline_checkpoint),
        "config": str(base_config),
    }
    output: dict[str, dict[str, Any]] = {}
    for protocol in protocols:
        assignments = protocol_assignments(protocol)
        candidate_assignments = tuple(assignments)
        baseline_assignments = tuple(_replace_current(item, "BASELINE") for item in assignments)
        candidate_rows = _run_fast_one(
            seeds=seeds,
            assignments=candidate_assignments,
            payload=candidate,
            frozen_payloads=frozen_payloads,
            workers=workers,
        )
        baseline_rows = _run_fast_one(
            seeds=seeds,
            assignments=baseline_assignments,
            payload=baseline,
            frozen_payloads=frozen_payloads,
            workers=workers,
        )
        candidate_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        baseline_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        if len(candidate_rows) != len(baseline_rows):
            raise RuntimeError(f"paired table length mismatch for {protocol}")
        output[protocol] = {
            "assignments": [list(item) for item in assignments],
            "candidate_rows": candidate_rows,
            "baseline_rows": baseline_rows,
        }
    return output


def _summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize crossplay rows using only public outcome fields."""

    return summarize_groups(
        [dict(row) for row in rows],
        tuple(dict.fromkeys(str(player["group"]) for row in rows for player in row["players"])),
        bootstrap_replicates=500,
        bootstrap_seed=159001,
    )


_BEHAVIOR_FIELDS: tuple[str, ...] = (
    "produced",
    "sold",
    "shipped",
    "shipping_vp",
    "trading_income",
    "terminal_goods",
    "terminal_unused_money",
    "unused_building_capacity",
    "building_count",
    "total_colonists",
    "colonists_gained",
)


def _group_behavior(rows: Sequence[Mapping[str, Any]], group: str) -> dict[str, Any]:
    """Aggregate public event-derived behavior for one policy group."""

    selected: list[Mapping[str, Any]] = []
    for row in rows:
        players = row.get("players", [])
        if not isinstance(players, Sequence) or isinstance(players, (str, bytes)):
            continue
        for player in players:
            if not isinstance(player, Mapping) or str(player.get("group")) != group:
                continue
            behavior = player.get("behavior", {})
            selected.append(behavior if isinstance(behavior, Mapping) else {})
    count = len(selected)
    result: dict[str, Any] = {
        field: sum(float(item.get(field, 0.0)) for item in selected) / count if count else 0.0
        for field in _BEHAVIOR_FIELDS
    }
    role_counts: dict[str, float] = {}
    for item in selected:
        roles = item.get("role_frequencies", {})
        if not isinstance(roles, Mapping):
            continue
        for role, value in roles.items():
            role_counts[str(role)] = role_counts.get(str(role), 0.0) + float(value)
    result["role_frequencies"] = role_counts
    result["conversion_rate"] = (
        (result["sold"] + result["shipped"]) / result["produced"] if result["produced"] else 0.0
    )
    result["player_observations"] = count
    return result


def _game_length(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize public game length and terminal-condition frequencies."""

    if not rows:
        return {
            "average_episode_length": 0.0,
            "average_rounds": 0.0,
            "end_condition_distribution": {},
        }
    end_conditions: dict[str, int] = {}
    for row in rows:
        conditions = row.get("end_conditions", [])
        if not isinstance(conditions, Sequence) or isinstance(conditions, (str, bytes)):
            conditions = []
        for condition in conditions:
            key = str(condition)
            end_conditions[key] = end_conditions.get(key, 0) + 1
    return {
        "average_episode_length": sum(float(row.get("episode_length", 0)) for row in rows)
        / len(rows),
        "average_rounds": sum(float(row.get("rounds", 0)) for row in rows) / len(rows),
        "end_condition_distribution": {
            key: value / len(rows) for key, value in sorted(end_conditions.items())
        },
    }


def _role_distribution(behavior: Mapping[str, Any]) -> dict[str, float]:
    raw = behavior.get("role_frequencies", {})
    if not isinstance(raw, Mapping):
        return {}
    total = sum(float(value) for value in raw.values())
    return {str(role): float(value) / total for role, value in raw.items()} if total else {}


def _role_l1(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    roles = set(left) | set(right)
    return sum(abs(float(left.get(role, 0.0)) - float(right.get(role, 0.0))) for role in roles)


def summarize_f2_table(
    candidate_rows: Sequence[Mapping[str, Any]],
    baseline_rows: Sequence[Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 500,
    bootstrap_seed: int = 159000,
) -> dict[str, Any]:
    """Create the common summary shape used by milestone and formal gates."""

    candidate = summarize_groups(
        [dict(row) for row in candidate_rows],
        tuple(
            dict.fromkeys(
                str(player["group"]) for row in candidate_rows for player in row["players"]
            )
        ),
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    baseline = summarize_groups(
        [dict(row) for row in baseline_rows],
        tuple(
            dict.fromkeys(
                str(player["group"]) for row in baseline_rows for player in row["players"]
            )
        ),
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed + 1,
    )
    c = candidate["agents"]["E"]
    b = baseline["agents"]["BASELINE"]
    c_seat = candidate["per_seat"]["E"]
    b_seat = baseline["per_seat"]["BASELINE"]
    c_ranks = [float(value["average_rank"]) for value in c_seat.values()]
    b_ranks = [float(value["average_rank"]) for value in b_seat.values()]
    candidate_behavior = _group_behavior(candidate_rows, "E")
    baseline_behavior = _group_behavior(baseline_rows, "BASELINE")
    candidate_length = _game_length(candidate_rows)
    baseline_length = _game_length(baseline_rows)
    deltas = {
        "first_place_delta": float(c["first_place_rate"]) - float(b["first_place_rate"]),
        "joint_first_delta": float(c["joint_first_rate"]) - float(b["joint_first_rate"]),
        "average_rank_improvement": float(b["average_rank"]) - float(c["average_rank"]),
        "average_score_delta": float(c["average_vp"]) - float(b["average_vp"]),
        "average_score_margin_delta": float(c["average_score_margin"])
        - float(b["average_score_margin"]),
        "conversion_rate_delta": float(candidate_behavior["conversion_rate"])
        - float(baseline_behavior["conversion_rate"]),
        "produced_delta": float(candidate_behavior["produced"])
        - float(baseline_behavior["produced"]),
        "sold_delta": float(candidate_behavior["sold"]) - float(baseline_behavior["sold"]),
        "shipped_delta": float(candidate_behavior["shipped"]) - float(baseline_behavior["shipped"]),
        "shipping_vp_delta": float(candidate_behavior["shipping_vp"])
        - float(baseline_behavior["shipping_vp"]),
        "trading_income_delta": float(candidate_behavior["trading_income"])
        - float(baseline_behavior["trading_income"]),
        "terminal_goods_delta": float(candidate_behavior["terminal_goods"])
        - float(baseline_behavior["terminal_goods"]),
        "terminal_unused_money_delta": float(candidate_behavior["terminal_unused_money"])
        - float(baseline_behavior["terminal_unused_money"]),
        "unused_building_capacity_delta": float(candidate_behavior["unused_building_capacity"])
        - float(baseline_behavior["unused_building_capacity"]),
        "episode_length_delta": float(
            candidate_length["average_episode_length"] - baseline_length["average_episode_length"]
        ),
        "rounds_delta": float(candidate_length["average_rounds"])
        - float(baseline_length["average_rounds"]),
        "role_distribution_l1": _role_l1(
            _role_distribution(candidate_behavior), _role_distribution(baseline_behavior)
        ),
        "candidate_seat_rank_range": max(c_ranks) - min(c_ranks) if c_ranks else math.inf,
        "baseline_seat_rank_range": max(b_ranks) - min(b_ranks) if b_ranks else math.inf,
    }
    return {
        "games": len(candidate_rows),
        "candidate": {
            "summary": {
                "outcome": candidate,
                "behavior": {"E": candidate_behavior},
                "game_length": candidate_length,
            }
        },
        "baseline": {
            "summary": {
                "outcome": baseline,
                "behavior": {"BASELINE": baseline_behavior},
                "game_length": baseline_length,
            }
        },
        "deltas": deltas,
        "paired_seed_count": len({int(row["seed"]) for row in candidate_rows}),
        "evaluation_mode": "public_outcome_and_event_behavior_table",
    }


def _delta(summary: Mapping[str, Any]) -> Mapping[str, Any]:
    value = summary.get("deltas", {})
    return value if isinstance(value, Mapping) else {}


def _improved(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", 0.0)) >= 0.03
        or float(delta.get("average_rank_improvement", 0.0)) >= 0.10
        or float(delta.get("average_score_margin_delta", 0.0)) >= 1.0
    )


def _non_regressed(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", -math.inf)) >= -0.03
        and float(delta.get("average_rank_improvement", -math.inf)) >= -0.10
        and float(delta.get("average_score_margin_delta", -math.inf)) >= -1.5
    )


def f2_milestone_record(
    global_step: int,
    summaries: Mapping[str, Mapping[str, Any]],
    *,
    sample_shares: Mapping[str, float],
    health: Mapping[str, int],
    determinism_pass: bool = True,
    recovery_pass: bool = True,
) -> dict[str, Any]:
    """Return a provisional candidate record for one quick-eval milestone."""

    q1 = _delta(summaries.get("Q1_RRR", {}))
    q2 = _delta(summaries.get("Q2_SSS", {}))
    q3 = _delta(summaries.get("Q3_D0_3", {}))
    q4 = _delta(summaries.get("Q4_ABC", {}))
    q5 = _delta(summaries.get("Q5_S_D0_A", {}))
    q6 = _delta(summaries.get("Q6_S_S_D0", {}))
    experts = [_delta(summaries.get(name, {})) for name in F2_QUICK_PROTOCOLS[6:]]
    required_present = all(name in summaries for name in F2_QUICK_PROTOCOLS)
    d0_count = sum(
        float(q3.get(key, -math.inf)) >= threshold
        for key, threshold in (
            ("first_place_delta", 0.03),
            ("average_rank_improvement", 0.10),
            ("average_score_margin_delta", 1.0),
        )
    )
    sample_check = validate_sample_floors(sample_shares)
    health_pass = all(
        int(health.get(key, 0)) == 0
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )
    conversion = conversion_guard(q2)
    role_guard = not (
        float(q2.get("role_distribution_l1", 0.0)) > 0.35
        and float(q2.get("average_rank_improvement", 0.0)) < 0.0
        and float(q2.get("conversion_rate_delta", 0.0)) < 0.0
    )
    capacity_guard = float(q2.get("unused_building_capacity_delta", 0.0)) <= 2.0
    pace_guard = float(q2.get("rounds_delta", 0.0)) <= 2.0
    checks = {
        "required_protocols": required_present,
        "health": health_pass,
        "determinism": determinism_pass,
        "recovery": recovery_pass,
        "sample_floors": sample_check["status"] == "PASS",
        "rrr_retention": float(q1.get("first_place_delta", -math.inf)) >= -0.05
        and float(q1.get("average_rank_improvement", -math.inf)) >= -0.15,
        "abc_retention": float(q4.get("first_place_delta", -math.inf)) >= -0.05
        and float(q4.get("average_rank_improvement", -math.inf)) >= -0.10,
        "sss_retention": float(q2.get("average_rank_improvement", -math.inf)) >= -0.25
        and float(q2.get("average_score_margin_delta", -math.inf)) >= -3.0
        and conversion["pass"]
        and role_guard
        and capacity_guard
        and pace_guard,
        "d0_practical": d0_count >= 2,
        "mixed_strategic": (_improved(q5) and _non_regressed(q6))
        or (_improved(q6) and _non_regressed(q5)),
        "expert_non_collapse": all(
            not (
                float(item.get("average_rank_improvement", 0.0)) < -0.35
                and float(item.get("average_score_margin_delta", 0.0)) < -5.0
            )
            for item in experts
        ),
        "conversion": conversion["pass"],
        "role_guard": role_guard,
        "colonist_capacity": capacity_guard,
        "game_pace": pace_guard,
    }
    layer1_keys = (
        "health",
        "determinism",
        "recovery",
        "sample_floors",
        "rrr_retention",
        "abc_retention",
        "sss_retention",
        "conversion",
        "role_guard",
        "colonist_capacity",
        "game_pace",
    )
    strength_keys = (
        "d0_practical",
        "mixed_strategic",
        "expert_non_collapse",
    )
    return {
        "global_step": int(global_step),
        "protocols": {name: dict(value) for name, value in summaries.items()},
        "sample_shares": dict(sample_shares),
        "sample_floor_check": sample_check,
        "checks": checks,
        "hard_pass": all(checks.values()),
        "layer1_pass": all(checks[key] for key in layer1_keys),
        "strength_pass": all(checks[key] for key in strength_keys),
        "layer1_checks": {key: checks[key] for key in layer1_keys},
        "strength_checks": {key: checks[key] for key in strength_keys},
        "d0_practical_improvement_count": d0_count,
        "expert_practical_improvement_count": sum(_improved(item) for item in experts),
        "strength": {
            "d0_practical_improvement_count": d0_count,
            "mixed_practical_improvement_count": int(_improved(q5)) + int(_improved(q6)),
            "expert_practical_improvement_count": sum(_improved(item) for item in experts),
            "average_rank_improvement": float(q3.get("average_rank_improvement", 0.0)),
            "average_score_margin_delta": float(q3.get("average_score_margin_delta", 0.0)),
        },
        "layer": "milestone_quick_eval",
    }


def stage_f2_formal_gate(
    summaries: Mapping[str, Mapping[str, Any]],
    *,
    sample_shares: Mapping[str, float],
    health: Mapping[str, int],
    determinism_pass: bool,
    recovery_pass: bool,
) -> dict[str, Any]:
    """Apply the predeclared G1--G10 gate without modifying any checkpoint."""

    present = {name: name in summaries for name in F2_FORMAL_PROTOCOLS}
    d = {name: _delta(summaries.get(name, {})) for name in F2_FORMAL_PROTOCOLS}
    q1, q2, q3, q4 = (d[name] for name in ("F1_RRR", "F4_SSS", "F5_D0_3", "F6_ABC"))
    d0_count = sum(
        float(q3.get(key, -math.inf)) >= threshold
        for key, threshold in (
            ("first_place_delta", 0.03),
            ("average_rank_improvement", 0.10),
            ("average_score_margin_delta", 1.0),
        )
    )
    f7, f8 = d["F7_S_D0_A"], d["F8_S_S_D0"]
    expert_names = ("F9_EXPERT_TRIPLE", "F10_S_SLD_QB", "F11_S_QB_HHE", "F12_S_SLD_HHE")
    expert = [d[name] for name in expert_names]
    health_pass = all(
        int(health.get(key, 0)) == 0
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )
    seat_ranges = [
        max(
            float(d[name].get("candidate_seat_rank_range", math.inf)),
            float(d[name].get("baseline_seat_rank_range", math.inf)),
        )
        for name in F2_FORMAL_PROTOCOLS
    ]
    sample_check = validate_sample_floors(sample_shares, BUCKET_FLOORS, max_target_deviation=0.03)
    conversion = conversion_guard(q2)
    role_guard = not (
        float(q2.get("role_distribution_l1", 0.0)) > 0.35
        and float(q2.get("average_rank_improvement", 0.0)) < 0.0
        and float(q2.get("conversion_rate_delta", 0.0)) < 0.0
    )
    capacity_guard = float(q2.get("unused_building_capacity_delta", 0.0)) <= 2.0
    pace_guard = float(q2.get("rounds_delta", 0.0)) <= 2.0
    checks = {
        "G1_required_protocols": all(present.values()),
        "G2_health": health_pass,
        "G3_determinism": determinism_pass,
        "G4_recovery": recovery_pass,
        "G5_seat_stability": bool(seat_ranges) and max(seat_ranges) <= 1.5,
        "G6_rrr_abc_retention": float(q1.get("first_place_delta", -math.inf)) >= -0.05
        and float(q1.get("average_rank_improvement", -math.inf)) >= -0.15
        and float(q4.get("first_place_delta", -math.inf)) >= -0.05
        and float(q4.get("average_rank_improvement", -math.inf)) >= -0.10,
        "G7_sss_retention_conversion": float(q2.get("average_rank_improvement", -math.inf)) >= -0.25
        and float(q2.get("average_score_margin_delta", -math.inf)) >= -3.0
        and conversion["pass"]
        and role_guard
        and capacity_guard
        and pace_guard,
        "G8_d0_mixed_strategic": d0_count >= 2
        and ((_improved(f7) and _non_regressed(f8)) or (_improved(f8) and _non_regressed(f7))),
        "G9_expert_strength": sum(_improved(item) for item in expert) >= 2
        and all(
            not (
                float(item.get("average_rank_improvement", 0.0)) < -0.35
                and float(item.get("average_score_margin_delta", 0.0)) < -5.0
            )
            for item in expert
        ),
        "G10_sample_weighted_compliance": sample_check["status"] == "PASS",
    }
    return {
        "protocol": "stage_f2_formal_gate_v1",
        "status": "PASS" if all(checks.values()) else "DO NOT PROMOTE",
        "checks": checks,
        "health": dict(health),
        "determinism_pass": determinism_pass,
        "recovery_pass": recovery_pass,
        "sample_floor_check": sample_check,
        "d0_practical_improvement_count": d0_count,
        "expert_practical_improvement_count": sum(_improved(item) for item in expert),
        "guard_details": {
            "conversion": conversion,
            "role_guard": role_guard,
            "colonist_capacity": capacity_guard,
            "game_pace": pace_guard,
        },
        "candidate_games": sum(
            int(summaries[name].get("games", 0)) for name in F2_FORMAL_PROTOCOLS
        ),
        "protocol_games": {
            name: int(summaries.get(name, {}).get("games", 0)) for name in F2_FORMAL_PROTOCOLS
        },
    }


def select_stage_f2_best(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Select a provisional best by gate-qualified strength, not by step."""

    eligible = [
        dict(record)
        for record in records
        if bool(record.get("layer1_pass", record.get("hard_pass", False)))
    ]
    if not eligible:
        return {"status": "NO_PROMOTION_CANDIDATE", "selected": None, "candidates": []}

    def score(record: Mapping[str, Any]) -> float:
        metrics = record.get("strength", record.get("metrics", {}))
        if not isinstance(metrics, Mapping):
            metrics = {}
        return sum(
            float(metrics.get(key, 0.0)) * weight
            for key, weight in (
                ("d0_practical_improvement_count", 3.0),
                ("mixed_practical_improvement_count", 2.0),
                ("expert_practical_improvement_count", 2.0),
                ("average_rank_improvement", 1.0),
                ("average_score_margin_delta", 0.25),
            )
        )

    ranked = sorted(eligible, key=lambda item: (-score(item), int(item.get("global_step", 0))))
    selected = dict(ranked[0])
    selected["selection_score"] = score(selected)
    return {
        "status": "PASS",
        "selected": selected,
        "candidates": [{**dict(item), "selection_score": score(item)} for item in ranked],
        "latest_not_privileged": True,
        "latest_not_rejected": True,
        "selection_reason": (
            "highest predeclared Layer-2 strength score among Layer-1 passes; step is not a bonus"
        ),
    }


def _policy_rank(payload: Mapping[str, Any], policy_label: str) -> float | None:
    labels = [str(value) for value in payload.get("policy_labels", [])]
    ranks = [
        float(payload["battle_summary"]["final_rank"][str(player["seat"])])
        for player in payload.get("battle_summary", {}).get("players", [])
        if int(player.get("seat", -1)) < len(labels) and labels[int(player["seat"])] == policy_label
    ]
    return sum(ranks) / len(ranks) if ranks else None


def _trace_for_policy(payload: Mapping[str, Any], policy_label: str) -> list[Mapping[str, Any]]:
    return [
        item
        for item in payload.get("decision_trace", [])
        if isinstance(item, Mapping) and str(item.get("policy")) == policy_label
    ]


def _is_pass(item: Mapping[str, Any]) -> bool:
    action = item.get("semantic_action")
    return isinstance(action, Mapping) and str(action.get("action_type")) == "pass_optional_action"


def _action_type(item: Mapping[str, Any]) -> str:
    action = item.get("semantic_action")
    return str(action.get("action_type")) if isinstance(action, Mapping) else ""


def _signal_stats(items: Sequence[Mapping[str, Any]], key: str) -> dict[str, Any]:
    values = [
        float(item["cross_round_diagnostics"][key])
        for item in items
        if isinstance(item.get("cross_round_diagnostics"), Mapping)
        and key in item["cross_round_diagnostics"]
    ]
    positive_items = [
        item
        for item in items
        if isinstance(item.get("cross_round_diagnostics"), Mapping)
        and float(item["cross_round_diagnostics"].get(key, 0.0)) > 0
    ]
    negative_items = [
        item
        for item in items
        if isinstance(item.get("cross_round_diagnostics"), Mapping)
        and float(item["cross_round_diagnostics"].get(key, 0.0)) < 0
    ]
    return {
        "observations": len(values),
        "mean": sum(values) / len(values) if values else None,
        "positive_opportunities": len(positive_items),
        "negative_opportunities": len(negative_items),
        "positive_selected": sum(not _is_pass(item) for item in positive_items),
        "positive_skipped": sum(_is_pass(item) for item in positive_items),
        "negative_selected": sum(not _is_pass(item) for item in negative_items),
        "negative_skipped": sum(_is_pass(item) for item in negative_items),
    }


def _selection_outcomes(
    payloads: Sequence[Mapping[str, Any]], policy_label: str, key: str
) -> dict[str, Any]:
    selected_ranks: list[float] = []
    skipped_ranks: list[float] = []
    opportunity_games = 0
    for payload in payloads:
        rank = _policy_rank(payload, policy_label)
        if rank is None:
            continue
        positive = [
            item
            for item in _trace_for_policy(payload, policy_label)
            if isinstance(item.get("cross_round_diagnostics"), Mapping)
            and float(item["cross_round_diagnostics"].get(key, 0.0)) > 0
        ]
        if not positive:
            continue
        opportunity_games += 1
        if any(not _is_pass(item) for item in positive):
            selected_ranks.append(rank)
        else:
            skipped_ranks.append(rank)

    def outcome(ranks: Sequence[float]) -> dict[str, Any]:
        return {
            "games": len(ranks),
            "average_rank": sum(ranks) / len(ranks) if ranks else None,
            "first_place_rate": sum(rank == 1.0 for rank in ranks) / len(ranks) if ranks else None,
        }

    return {
        "opportunity_games": opportunity_games,
        "selected_games": len(selected_ranks),
        "skipped_games": len(skipped_ranks),
        "selected_outcome": outcome(selected_ranks),
        "skipped_outcome": outcome(skipped_ranks),
    }


def _role_frequency_by_next_position(
    payloads: Sequence[Mapping[str, Any]], policy_label: str
) -> dict[str, Any]:
    counts = {str(position): {role: 0 for role in _NEXT_ROUND_ROLES} for position in range(1, 5)}
    for payload in payloads:
        for item in _trace_for_policy(payload, policy_label):
            action = item.get("semantic_action")
            raw = item.get("cross_round_diagnostics")
            if item.get("decision_kind") != "choose_role" or not isinstance(action, Mapping):
                continue
            if not isinstance(raw, Mapping):
                continue
            role = str(action.get("role"))
            position = int(raw.get("NEXT_ROUND_POSITION", 0))
            if role in _NEXT_ROUND_ROLES and str(position) in counts:
                counts[str(position)][role] += 1
    totals = {position: sum(roles.values()) for position, roles in counts.items()}
    rates = {
        position: {
            role: count / totals[position] if totals[position] else None
            for role, count in roles.items()
        }
        for position, roles in counts.items()
    }
    return {"counts": counts, "rates": rates, "totals": totals}


def _next_round_conversion(
    payloads: Sequence[Mapping[str, Any]], policy_label: str
) -> dict[str, Any]:
    opportunities = 0
    converted = 0
    for payload in payloads:
        trace = _trace_for_policy(payload, policy_label)
        for item in trace:
            raw = item.get("cross_round_diagnostics")
            if not isinstance(raw, Mapping) or float(raw.get("GOVERNOR_RESERVE", 0.0)) <= 0:
                continue
            opportunities += 1
            next_round = int(item.get("round", 0)) + 1
            if any(
                int(future.get("round", 0)) == next_round
                and future.get("decision_kind") == "choose_role"
                and isinstance(future.get("semantic_action"), Mapping)
                and str(future["semantic_action"].get("role")) in _NEXT_ROUND_ROLES
                for future in trace
            ):
                converted += 1
    return {
        "opportunities": opportunities,
        "captured": converted,
        "missed": opportunities - converted,
        "conversion_rate": converted / opportunities if opportunities else None,
        "definition": "next-round role choice is craftsman, trader, or captain",
    }


def _market_reset_metrics(
    payloads: Sequence[Mapping[str, Any]], policy_label: str
) -> dict[str, Any]:
    opportunities = 0
    setup_chosen = 0
    induced_response = 0
    market_cleared = 0
    next_round_ranks: list[float] = []
    for payload in payloads:
        trace = _trace_for_policy(payload, policy_label)
        all_trace = [
            item for item in payload.get("decision_trace", []) if isinstance(item, Mapping)
        ]
        rank = _policy_rank(payload, policy_label)
        for item in trace:
            raw = item.get("cross_round_diagnostics")
            if not isinstance(raw, Mapping) or float(raw.get("CROSS_ROUND_SETUP", 0.0)) <= 0:
                continue
            opportunities += 1
            action = item.get("semantic_action")
            if isinstance(action, Mapping) and (
                str(action.get("role")) == "trader" or str(action.get("action_type")) == "sell_good"
            ):
                setup_chosen += 1
            index = int(item.get("decision_index", -1))
            future = [
                candidate
                for candidate in all_trace
                if int(candidate.get("decision_index", -1)) > index
                and int(candidate.get("round", 0)) <= int(item.get("round", 0)) + 1
            ]
            if any(
                str(candidate.get("policy")) != policy_label
                and any(
                    event.get("event_type") == "good_sold" for event in candidate.get("events", [])
                )
                for candidate in future
            ):
                induced_response += 1
            if any(bool(candidate.get("trading_house_cleared", False)) for candidate in future):
                market_cleared += 1
            if rank is not None and any(
                int(candidate.get("round", 0)) == int(item.get("round", 0)) + 1
                for candidate in future
            ):
                next_round_ranks.append(rank)
    return {
        "opportunities": opportunities,
        "setup_chosen": setup_chosen,
        "setup_skipped": opportunities - setup_chosen,
        "induced_response_success": induced_response,
        "market_cleared": market_cleared,
        "next_round_payoff_games": len(next_round_ranks),
        "next_round_payoff_average_rank": (
            sum(next_round_ranks) / len(next_round_ranks) if next_round_ranks else None
        ),
        "definition": "setup is a Trader role or sale; payoff is the next-round learner rank",
    }


def _production_window_metrics(
    payloads: Sequence[Mapping[str, Any]], policy_label: str
) -> dict[str, Any]:
    windows = 0
    captured = 0
    activated = 0
    one_cycle_leads = 0
    for payload in payloads:
        trace = _trace_for_policy(payload, policy_label)
        for item in trace:
            raw = item.get("cross_round_diagnostics")
            if (
                not isinstance(raw, Mapping)
                or float(raw.get("PRODUCTION_WINDOW_CONTROL", 0.0)) <= 0
            ):
                continue
            windows += 1
            if float(raw.get("ONE_PRODUCTION_CYCLE_LEAD", 0.0)) > 0:
                one_cycle_leads += 1
            if float(raw.get("OPPONENT_ACTIVATION_THREAT", 0.0)) > 0:
                activated += 1
            if any(
                future.get("decision_kind") == "choose_role"
                and isinstance(future.get("semantic_action"), Mapping)
                and str(future["semantic_action"].get("role")) == "craftsman"
                for future in trace
                if int(future.get("decision_index", -1)) >= int(item.get("decision_index", -1))
                and int(future.get("round", 0)) <= int(item.get("round", 0)) + 1
            ) or any(
                _action_type(future) == "produce_goods"
                for future in trace
                if int(future.get("decision_index", -1)) >= int(item.get("decision_index", -1))
                and int(future.get("round", 0)) <= int(item.get("round", 0)) + 1
            ):
                captured += 1
    return {
        "temporary_monopoly_windows": windows,
        "captured": captured,
        "missed": windows - captured,
        "one_cycle_lead_observed": one_cycle_leads,
        "opponent_activation_observed": activated,
    }


def _diagnostic_observations(
    payloads: Sequence[Mapping[str, Any]], policy_label: str
) -> dict[str, Any]:
    ranks = [
        rank for payload in payloads if (rank := _policy_rank(payload, policy_label)) is not None
    ]
    traces = [item for payload in payloads for item in _trace_for_policy(payload, policy_label)]
    return {
        "games": len(payloads),
        "decisions": len(traces),
        "average_rank": sum(ranks) / len(ranks) if ranks else None,
        "signals": {key: _signal_stats(traces, key) for key in _DIAGNOSTIC_KEYS},
        "supporting_signals": {
            key: _signal_stats(traces, key) for key in _SUPPORTING_DIAGNOSTIC_KEYS
        },
        "selection_outcomes": {
            key: _selection_outcomes(payloads, policy_label, key) for key in _DIAGNOSTIC_KEYS
        },
        "role_frequency_by_next_round_position": _role_frequency_by_next_position(
            payloads, policy_label
        ),
        "governor_reserve": _next_round_conversion(payloads, policy_label),
        "market_reset": _market_reset_metrics(payloads, policy_label),
        "production_window": _production_window_metrics(payloads, policy_label),
    }


def summarize_cross_round_diagnostics(
    candidate_payloads: Sequence[Mapping[str, Any]],
    baseline_payloads: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Classify P01--P07 conservatively from public battle-report traces."""

    candidate = _diagnostic_observations(candidate_payloads, "E")
    baseline = _diagnostic_observations(baseline_payloads, "D0")
    candidate_rank = candidate.get("average_rank")
    baseline_rank = baseline.get("average_rank")
    rank_improved = (
        candidate_rank is not None
        and baseline_rank is not None
        and float(candidate_rank) < float(baseline_rank)
    )
    findings: dict[str, Any] = {}
    for key in _DIAGNOSTIC_KEYS:
        c_signal = candidate["signals"][key]
        b_signal = baseline["signals"][key]
        enough = min(int(c_signal["observations"]), int(b_signal["observations"])) >= 4
        changed = (
            c_signal["mean"] is not None
            and b_signal["mean"] is not None
            and abs(float(c_signal["mean"]) - float(b_signal["mean"])) > 1.0e-6
        )
        if not enough:
            status = "NOT ESTABLISHED"
        elif rank_improved and changed:
            status = "HUMAN HYPOTHESIS CHALLENGED"
        elif c_signal["positive_opportunities"] and c_signal["negative_opportunities"]:
            status = "MIXED"
        else:
            status = "NOT ESTABLISHED"
        findings[key] = {
            "status": status,
            "candidate": c_signal,
            "baseline": b_signal,
            "rank_improved": rank_improved,
        }
    return {
        "protocol": "stage_f2_cross_round_diagnostics_v1",
        "candidate": candidate,
        "baseline": baseline,
        "findings": findings,
        "allowed_statuses": [
            "SUPPORTED",
            "MIXED",
            "NOT ESTABLISHED",
            "HUMAN HYPOTHESIS CHALLENGED",
        ],
    }


__all__ = [
    "F2_FORMAL_PROTOCOLS",
    "F2_PROTOCOL_ASSIGNMENTS",
    "F2_QUICK_PROTOCOLS",
    "f2_milestone_record",
    "protocol_assignments",
    "run_f2_protocols",
    "select_stage_f2_best",
    "stage_f2_formal_gate",
    "summarize_cross_round_diagnostics",
    "summarize_f2_table",
    "unique_assignments",
]
