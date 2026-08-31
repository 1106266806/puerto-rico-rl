"""Stage F.4 paired table evaluation, gates, and candidate selection."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import load_model_policies, play_assigned_game
from puerto_rico.rl.stage_f2_eval import summarize_f2_table
from puerto_rico.rl.stage_f4 import (
    validate_f4_sample_floors,
)
from puerto_rico.rl.stage_f_eval import conversion_guard

F4_PROTOCOL_TEMPLATES: dict[str, tuple[str, ...]] = {
    "M1_RRR": ("E", "R", "R", "R"),
    "M2_SSS": ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
    "M3_D0_3": ("E", "D0", "D0", "D0"),
    "M4_ABC": ("E", "A", "B", "C"),
    "M5_S_OLD_D0_A": ("E", "StrategicHeuristicBotOld", "D0", "A"),
    "M6_S_NEW_D0_A": ("E", "StrategicHeuristicBot", "D0", "A"),
    "M7_S_OLD_SLD_QB": ("E", "StrategicHeuristicBotOld", "SLD_v3", "QB_v3"),
    "M8_S_NEW_SLD_QB": ("E", "StrategicHeuristicBot", "SLD_v3", "QB_v3"),
    "M9_S_OLD_QB_HHE": ("E", "StrategicHeuristicBotOld", "QB_v3", "HHE_v3"),
    "M10_S_NEW_QB_HHE": ("E", "StrategicHeuristicBot", "QB_v3", "HHE_v3"),
    "M11_S_OLD_SLD_HHE": ("E", "StrategicHeuristicBotOld", "SLD_v3", "HHE_v3"),
    "M12_S_NEW_SLD_HHE": ("E", "StrategicHeuristicBot", "SLD_v3", "HHE_v3"),
    "M13_EXPERT_TRIPLE": ("E", "SLD_v3", "QB_v3", "HHE_v3"),
}
F4_MILESTONE_PROTOCOLS: tuple[str, ...] = tuple(F4_PROTOCOL_TEMPLATES)
F4_FORMAL_PROTOCOLS: tuple[str, ...] = tuple(
    name.replace("M", "H", 1) for name in F4_MILESTONE_PROTOCOLS
)


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return all unique seat assignments in stable permutation order."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def protocol_assignments(protocol: str, *, current_label: str = "E") -> tuple[tuple[str, ...], ...]:
    key = str(protocol).upper()
    if key.startswith("H"):
        key = "M" + key[1:]
    try:
        template = F4_PROTOCOL_TEMPLATES[key]
    except KeyError as error:
        raise ValueError(f"unknown Stage F.4 protocol {protocol!r}") from error
    return unique_assignments(tuple(current_label if item == "E" else item for item in template))


def _replace_current(labels: Sequence[str], label: str) -> tuple[str, ...]:
    return tuple(label if item == "E" else item for item in labels)


def _eval_chunk(
    items: Sequence[tuple[str, int, int, tuple[str, ...]]],
    candidate_payloads: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Evaluate one chunk after loading the frozen pool exactly once."""

    models = load_model_policies([dict(item) for item in candidate_payloads])
    rows: list[dict[str, Any]] = []
    for protocol, seed, permutation_index, labels in items:
        row = play_assigned_game(
            seed=seed,
            permutation_index=permutation_index,
            labels=labels,
            model_policies=models,
        )
        row["_f4_protocol"] = protocol
        rows.append(row)
    return rows


def _run_items(
    items: Sequence[tuple[str, int, int, tuple[str, ...]]],
    payloads: Sequence[Mapping[str, str]],
    workers: int,
) -> list[dict[str, Any]]:
    """Run all protocols in one pool so each worker loads models once."""

    if not items:
        return []
    worker_count = min(max(1, workers), len(items))
    if worker_count == 1:
        return _eval_chunk(items, payloads)
    chunks = tuple(tuple(items[index::worker_count]) for index in range(worker_count))
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        for result in executor.map(_eval_chunk, chunks, (tuple(payloads),) * worker_count):
            rows.extend(result)
    return rows


def _absolute_payload(payload: Mapping[str, str], root: Path) -> dict[str, str]:
    result = {"id": str(payload["id"])}
    for key in ("checkpoint", "config"):
        value = Path(str(payload[key]))
        result[key] = str(value if value.is_absolute() else (root / value).resolve())
    return result


def run_f4_protocols(
    *,
    seeds: Sequence[int],
    protocols: Sequence[str],
    candidate_checkpoint: str | Path,
    baseline_checkpoint: str | Path,
    base_config: str | Path,
    frozen_payloads: Sequence[Mapping[str, str]],
    workers: int = 1,
) -> dict[str, dict[str, Any]]:
    """Run paired candidate/fresh-D0 tables with identical seeds and seats."""

    if not seeds or not protocols:
        raise ValueError("Stage F.4 evaluation requires seeds and protocols")
    candidate = {
        "id": "E",
        "checkpoint": str(candidate_checkpoint),
        "config": str(base_config),
    }
    baseline = {
        "id": "BASELINE",
        "checkpoint": str(baseline_checkpoint),
        "config": str(base_config),
    }
    assignment_map: dict[str, tuple[tuple[str, ...], ...]] = {
        str(protocol): protocol_assignments(protocol) for protocol in protocols
    }
    candidate_items = tuple(
        (protocol, int(seed), permutation_index, labels)
        for protocol, assignments in assignment_map.items()
        for seed in seeds
        for permutation_index, labels in enumerate(assignments)
    )
    baseline_items = tuple(
        (protocol, seed, permutation_index, _replace_current(labels, "BASELINE"))
        for protocol, seed, permutation_index, labels in candidate_items
    )
    candidate_rows_all = _run_items(
        candidate_items,
        tuple([candidate, *(dict(item) for item in frozen_payloads)]),
        workers,
    )
    baseline_rows_all = _run_items(
        baseline_items,
        tuple([baseline, *(dict(item) for item in frozen_payloads)]),
        workers,
    )
    output: dict[str, dict[str, Any]] = {}
    for protocol, assignments in assignment_map.items():
        candidate_rows = [
            {key: value for key, value in row.items() if key != "_f4_protocol"}
            for row in candidate_rows_all
            if row.get("_f4_protocol") == protocol
        ]
        baseline_rows = [
            {key: value for key, value in row.items() if key != "_f4_protocol"}
            for row in baseline_rows_all
            if row.get("_f4_protocol") == protocol
        ]
        candidate_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        baseline_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        if len(candidate_rows) != len(baseline_rows):
            raise RuntimeError(f"paired Stage F.4 table length mismatch for {protocol}")
        output[str(protocol)] = {
            "assignments": [list(item) for item in assignments],
            "candidate_rows": candidate_rows,
            "baseline_rows": baseline_rows,
        }
    return output


def summarize_f4_protocols(
    raw: Mapping[str, Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 100,
    bootstrap_seed: int = 194000,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, (name, value) in enumerate(raw.items()):
        result[name] = summarize_f2_table(
            value["candidate_rows"],
            value["baseline_rows"],
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed + index * 31,
        )
    return result


def _delta(summary: Mapping[str, Any]) -> Mapping[str, Any]:
    value = summary.get("deltas", {})
    return value if isinstance(value, Mapping) else {}


def _improved(delta: Mapping[str, Any], *, margin_threshold: float = 1.0) -> bool:
    return (
        float(delta.get("first_place_delta", 0.0)) >= 0.03
        or float(delta.get("average_rank_improvement", 0.0)) >= 0.10
        or float(delta.get("average_score_margin_delta", 0.0)) >= margin_threshold
    )


def _non_regressed(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", -math.inf)) >= -0.03
        and float(delta.get("average_rank_improvement", -math.inf)) >= -0.10
        and float(delta.get("average_score_margin_delta", -math.inf)) >= -1.5
    )


def _operational_guard(delta: Mapping[str, Any]) -> dict[str, Any]:
    conversion = conversion_guard(delta)
    return {
        "conversion": conversion,
        "role": float(delta.get("role_distribution_l1", 0.0)) <= 0.35,
        "capacity": float(delta.get("unused_building_capacity_delta", 0.0)) <= 2.0,
        "pace": float(delta.get("rounds_delta", 0.0)) <= 2.0,
        "endgame": float(delta.get("terminal_goods_delta", 0.0)) <= 3.0
        and float(delta.get("terminal_unused_money_delta", 0.0)) <= 3.0,
    }


def _health_pass(health: Mapping[str, Any]) -> bool:
    return all(
        int(health.get(key, 0)) == 0
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )


def f4_milestone_record(
    global_step: int,
    summaries: Mapping[str, Mapping[str, Any]],
    *,
    sample_shares: Mapping[str, float],
    health: Mapping[str, Any],
    determinism_pass: bool = True,
    recovery_pass: bool = True,
) -> dict[str, Any]:
    """Apply provisional Layer 1/Layer 2 rules to one quick-eval milestone."""

    deltas = {name: _delta(summaries.get(name, {})) for name in F4_MILESTONE_PROTOCOLS}
    present = all(name in summaries for name in F4_MILESTONE_PROTOCOLS)
    q1 = deltas["M1_RRR"]
    q2 = deltas["M2_SSS"]
    q3 = deltas["M3_D0_3"]
    q4 = deltas["M4_ABC"]
    d0_count = sum(
        float(q3.get(key, -math.inf)) >= threshold
        for key, threshold in (
            ("first_place_delta", 0.03),
            ("average_rank_improvement", 0.10),
            ("average_score_margin_delta", 1.0),
        )
    )
    mixed_names = tuple(
        f"M{index}_{suffix}"
        for index, suffix in (
            (7, "S_OLD_SLD_QB"),
            (8, "S_NEW_SLD_QB"),
            (9, "S_OLD_QB_HHE"),
            (10, "S_NEW_QB_HHE"),
            (11, "S_OLD_SLD_HHE"),
            (12, "S_NEW_SLD_HHE"),
        )
    )
    mixed_practical = {name: _improved(deltas[name], margin_threshold=1.5) for name in mixed_names}
    mixed_non_regression = {name: _non_regressed(deltas[name]) for name in mixed_names}
    mixed_practical_count = sum(mixed_practical.values())
    new_names = ("M8_S_NEW_SLD_QB", "M10_S_NEW_QB_HHE", "M12_S_NEW_SLD_HHE")
    new_practical_count = sum(mixed_practical[name] for name in new_names)
    strategic_dual = (
        _improved(deltas["M5_S_OLD_D0_A"]) and _non_regressed(deltas["M6_S_NEW_D0_A"])
    ) or (_improved(deltas["M6_S_NEW_D0_A"]) and _non_regressed(deltas["M5_S_OLD_D0_A"]))
    op = _operational_guard(q2)
    sample_check = validate_f4_sample_floors(sample_shares, require_target_deviation=False)
    checks = {
        "required_protocols": present,
        "health": _health_pass(health),
        "determinism": determinism_pass,
        "recovery": recovery_pass,
        "sample_floors": sample_check["status"] == "PASS",
        "rrr_retention": float(q1.get("first_place_delta", -math.inf)) >= -0.05
        and float(q1.get("average_rank_improvement", -math.inf)) >= -0.15,
        "abc_retention": float(q4.get("first_place_delta", -math.inf)) >= -0.05
        and float(q4.get("average_rank_improvement", -math.inf)) >= -0.10,
        "sss_retention": float(q2.get("average_rank_improvement", -math.inf)) >= -0.25
        and float(q2.get("average_score_margin_delta", -math.inf)) >= -3.0
        and bool(op["conversion"]["pass"])
        and bool(op["role"])
        and bool(op["capacity"])
        and bool(op["pace"]),
        "conversion": bool(op["conversion"]["pass"]),
        "role_guard": bool(op["role"]),
        "colonist_capacity": bool(op["capacity"]),
        "game_pace": bool(op["pace"]),
        "d0_practical": d0_count >= 2,
        "strategic_dual": strategic_dual,
        "mixed_core": mixed_practical_count >= 4
        and all(mixed_practical[name] or mixed_non_regression[name] for name in mixed_names),
        "new_mixed_core": new_practical_count >= 2
        and all(mixed_practical[name] or mixed_non_regression[name] for name in new_names),
        "expert_control": _non_regressed(deltas["M13_EXPERT_TRIPLE"]),
    }
    layer1_keys = (
        "required_protocols",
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
        "strategic_dual",
        "mixed_core",
        "new_mixed_core",
        "expert_control",
    )
    strength = {
        "d0_practical_improvement_count": d0_count,
        "strategic_dual": strategic_dual,
        "mixed_practical_improvement_count": mixed_practical_count,
        "new_mixed_practical_improvement_count": new_practical_count,
        "expert_control_non_regressed": checks["expert_control"],
        "average_rank_improvement": float(q3.get("average_rank_improvement", 0.0)),
        "average_score_margin_delta": float(q3.get("average_score_margin_delta", 0.0)),
    }
    return {
        "global_step": int(global_step),
        "protocols": {name: dict(value) for name, value in summaries.items()},
        "deltas": {name: dict(value) for name, value in deltas.items()},
        "sample_shares": dict(sample_shares),
        "sample_floor_check": sample_check,
        "operational_guard": op,
        "checks": checks,
        "layer1_checks": {key: checks[key] for key in layer1_keys},
        "strength_checks": {key: checks[key] for key in strength_keys},
        "layer1_pass": all(checks[key] for key in layer1_keys),
        "strength_pass": all(checks[key] for key in strength_keys),
        "hard_pass": all(checks.values()),
        "d0_practical_improvement_count": d0_count,
        "mixed_practical_improvement_count": mixed_practical_count,
        "new_mixed_practical_improvement_count": new_practical_count,
        "strength": strength,
        "layer": "milestone_quick_eval",
    }


def f4_formal_gate(
    summaries: Mapping[str, Mapping[str, Any]],
    *,
    sample_shares: Mapping[str, float],
    health: Mapping[str, Any],
    determinism_pass: bool,
    recovery_pass: bool,
) -> dict[str, Any]:
    """Apply Prompt 19's G1--G11 holdout gates."""

    deltas = {name: _delta(summaries.get(name, {})) for name in F4_FORMAL_PROTOCOLS}
    present = all(name in summaries for name in F4_FORMAL_PROTOCOLS)
    m = {name.replace("H", "M", 1): value for name, value in deltas.items()}
    q3 = m["M3_D0_3"]
    d0_count = sum(
        float(q3.get(key, -math.inf)) >= threshold
        for key, threshold in (
            ("first_place_delta", 0.03),
            ("average_rank_improvement", 0.10),
            ("average_score_margin_delta", 1.0),
        )
    )
    mixed = (
        "M7_S_OLD_SLD_QB",
        "M8_S_NEW_SLD_QB",
        "M9_S_OLD_QB_HHE",
        "M10_S_NEW_QB_HHE",
        "M11_S_OLD_SLD_HHE",
        "M12_S_NEW_SLD_HHE",
    )
    mixed_improved = {name: _improved(m[name], margin_threshold=1.5) for name in mixed}
    mixed_nonregressed = {name: _non_regressed(m[name]) for name in mixed}
    new_names = ("M8_S_NEW_SLD_QB", "M10_S_NEW_QB_HHE", "M12_S_NEW_SLD_HHE")
    op_sss = _operational_guard(m["M2_SSS"])
    op_mixed = [_operational_guard(m[name]) for name in mixed]
    op_expert = _operational_guard(m["M13_EXPERT_TRIPLE"])
    strategic_dual = (_improved(m["M5_S_OLD_D0_A"]) and _non_regressed(m["M6_S_NEW_D0_A"])) or (
        _improved(m["M6_S_NEW_D0_A"]) and _non_regressed(m["M5_S_OLD_D0_A"])
    )
    checks = {
        "G1_health_determinism_recovery_floor": _health_pass(health)
        and determinism_pass
        and recovery_pass
        and validate_f4_sample_floors(sample_shares)["status"] == "PASS",
        "G2_rrr_retention": float(m["M1_RRR"].get("first_place_delta", -math.inf)) >= -0.05
        and float(m["M1_RRR"].get("average_rank_improvement", -math.inf)) >= -0.15,
        "G3_abc_retention": float(m["M4_ABC"].get("first_place_delta", -math.inf)) >= -0.05
        and float(m["M4_ABC"].get("average_rank_improvement", -math.inf)) >= -0.10,
        "G4_sss_conversion_role_capacity_pace": float(
            m["M2_SSS"].get("average_rank_improvement", -math.inf)
        )
        >= -0.25
        and float(m["M2_SSS"].get("average_score_margin_delta", -math.inf)) >= -3.0
        and bool(op_sss["conversion"]["pass"])
        and bool(op_sss["role"])
        and bool(op_sss["capacity"])
        and bool(op_sss["pace"]),
        "G5_d0_practical": d0_count >= 2,
        "G6_strategic_dual": strategic_dual,
        "G7_mixed_core": sum(mixed_improved.values()) >= 4
        and all(mixed_improved[name] or mixed_nonregressed[name] for name in mixed),
        "G8_new_strategic_mixed": sum(mixed_improved[name] for name in new_names) >= 2
        and all(mixed_improved[name] or mixed_nonregressed[name] for name in new_names),
        "G9_expert_control": _non_regressed(m["M13_EXPERT_TRIPLE"]),
        "G10_mixed_conversion_endgame": sum(mixed_improved.values()) >= 4
        and all(bool(item["conversion"]["pass"]) and bool(item["endgame"]) for item in op_mixed),
        "G11_expert_control_conversion_endgame": _non_regressed(m["M13_EXPERT_TRIPLE"])
        and bool(op_expert["conversion"]["pass"])
        and bool(op_expert["endgame"]),
    }
    return {
        "status": "PASS" if present and all(checks.values()) else "DO_NOT_PROMOTE",
        "protocols_present": present,
        "checks": checks,
        "deltas": {name: dict(value) for name, value in deltas.items()},
        "sample_floor_check": validate_f4_sample_floors(
            sample_shares, require_target_deviation=False
        ),
        "health": dict(health),
        "d0_practical_improvement_count": d0_count,
        "mixed_practical_improvement_count": sum(mixed_improved.values()),
        "new_mixed_practical_improvement_count": sum(mixed_improved[name] for name in new_names),
        "decision": "PROMOTE" if present and all(checks.values()) else "DO NOT PROMOTE",
    }


def select_stage_f4_best(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Select an eligible checkpoint without giving the latest step a bonus."""

    eligible = [
        dict(record)
        for record in records
        if bool(record.get("layer1_pass")) and bool(record.get("strength_pass"))
    ]
    if not eligible:
        return {
            "status": "NO_PROMOTION_CANDIDATE",
            "reason": "no milestone satisfied both Layer 1 and Layer 2",
            "eligible": [],
        }
    eligible.sort(key=lambda record: int(record.get("global_step", 0)))
    selected = max(
        eligible,
        key=lambda record: (
            int(record.get("mixed_practical_improvement_count", 0)),
            int(record.get("new_mixed_practical_improvement_count", 0)),
            int(record.get("d0_practical_improvement_count", 0)),
            float(record.get("strength", {}).get("average_rank_improvement", 0.0)),
            float(record.get("strength", {}).get("average_score_margin_delta", 0.0)),
        ),
    )
    return {
        "status": "PASS",
        "selected": selected,
        "eligible": eligible,
        "selection_rule": "Layer1_and_Layer2_then_strength; no_latest_step_bonus",
    }


def save_json(path: str | Path, value: Any) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


__all__ = [
    "F4_FORMAL_PROTOCOLS",
    "F4_MILESTONE_PROTOCOLS",
    "F4_PROTOCOL_TEMPLATES",
    "f4_formal_gate",
    "f4_milestone_record",
    "protocol_assignments",
    "run_f4_protocols",
    "select_stage_f4_best",
    "summarize_f4_protocols",
    "unique_assignments",
]
