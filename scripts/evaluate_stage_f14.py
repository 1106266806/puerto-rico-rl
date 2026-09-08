"""Run the Stage F.14 milestone gates and conditional formal holdout."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f4 import validate_f4_sample_floors
from puerto_rico.rl.stage_f4_eval import F4_MILESTONE_PROTOCOLS, protocol_assignments
from puerto_rico.rl.stage_f11_eval import (
    fixed_prefix_diagnostics,
    make_model_payload,
    run_f11_protocols,
    summarize_f11_protocols,
)
from puerto_rico.rl.stage_f14 import (
    F14_BOOTSTRAP_REPLICATES,
    F14_FORMAL_GAMES_PER_MODEL,
    F14_MILESTONES,
    F14_PARENT_CHECKPOINT,
    F14_PARENT_SHA256,
    F14_SEED_NAMESPACES,
    f14_seed_for,
    make_f14_contract,
    validate_f14_contract,
)

RUN_ROOT = Path("runs/ppo_baseline/stage_f14_gradient_mitigation")
SOURCE_CONFIG = Path("configs/ppo_stage_f4_targeted_mixed_table.json")
MILESTONE_PAIRS: tuple[str, ...] = (
    "G1_vs_C11_VANILLA",
    "G1_vs_V2",
    "C11_VANILLA_vs_V2",
    "V2_vs_D0",
)
CONTROL_PROTOCOLS: tuple[str, ...] = (
    "M1_RRR",
    "M2_SSS",
    "M3_D0_3",
    "M4_ABC",
    "M13_EXPERT_TRIPLE",
)
MIXED_PROTOCOLS: tuple[str, ...] = (
    "M7_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE",
)
NEW_MIXED_PROTOCOLS: tuple[str, ...] = (
    "M8_S_NEW_SLD_QB",
    "M10_S_NEW_QB_HHE",
    "M12_S_NEW_SLD_HHE",
)


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def _absolute(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _frozen_payloads(root: Path, source_config: Mapping[str, Any]) -> list[dict[str, str]]:
    source = json.loads(json.dumps(source_config))
    base_config = _absolute(root, str(source["base_config"]))
    source["base_config"] = str(base_config)
    source["starting_champion"]["checkpoint"] = str(
        _absolute(root, str(source["starting_champion"]["checkpoint"]))
    )
    for item in source["frozen_candidates"]:
        item["checkpoint"] = str(_absolute(root, str(item["checkpoint"])))
        item["config"] = str(_absolute(root, str(item["config"])))
    pool = HistoricalPolicyPool.from_stage_config(source)
    pool.assert_integrity()
    return [
        {
            "id": item.snapshot_id,
            "checkpoint": str(_absolute(root, item.checkpoint)),
            "config": str(_absolute(root, item.config)),
            "representation": "formal-v2",
        }
        for item in pool.snapshots
    ]


def _checkpoint(root: Path, arm: str, step: int) -> Path:
    directory, prefix = {
        "A_V2": ("arm_a_v2", "A"),
        "B_C11_VANILLA": ("arm_b_c11_vanilla", "B_C11_VANILLA"),
        "C_C11_G1": ("arm_c_c11_g1", "C_C11_G1"),
    }[arm]
    path = root / RUN_ROOT / directory / "checkpoints" / f"{prefix}_step_{step:09d}.pt"
    if not path.is_file():
        raise FileNotFoundError(f"missing F14 checkpoint: {path}")
    return path


def _parent(root: Path) -> Path:
    path = _absolute(root, F14_PARENT_CHECKPOINT)
    if not path.is_file() or sha256_file(path) != F14_PARENT_SHA256:
        raise RuntimeError("F14 protected D0 parent hash mismatch")
    return path


def _seed_schedule(namespace: str, count: int) -> tuple[int, ...]:
    bounds = F14_SEED_NAMESPACES[namespace]
    if count <= 0 or count > int(bounds["count"]):
        raise ValueError(f"invalid F14 {namespace} seed count {count}")
    return tuple(f14_seed_for(namespace, index) for index in range(count))


def _schedule_manifest(protocols: Sequence[str], seeds: Sequence[int]) -> dict[str, Any]:
    assignments = {
        str(protocol): [list(item) for item in protocol_assignments(str(protocol))]
        for protocol in protocols
    }
    digest = (
        hashlib.sha256(
            json.dumps({"protocols": assignments, "seeds": list(seeds)}, sort_keys=True).encode(
                "utf-8"
            )
        )
        .hexdigest()
        .upper()
    )
    return {
        "protocols": list(protocols),
        "seeds": list(seeds),
        "assignments": assignments,
        "schedule_digest": digest,
        "paired_seed_and_seat_permutation": True,
    }


def _write_pair(
    output: Path,
    *,
    pair_name: str,
    candidate: Mapping[str, str],
    baseline: Mapping[str, str],
    frozen: Sequence[Mapping[str, str]],
    seeds: Sequence[int],
    protocols: Sequence[str],
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    started = time.perf_counter()
    print(
        f"F14 evaluate {pair_name}: protocols={len(protocols)} seeds={len(seeds)} "
        f"workers={workers}",
        flush=True,
    )
    raw = run_f11_protocols(
        seeds=seeds,
        protocols=protocols,
        candidate_checkpoint=candidate["checkpoint"],
        candidate_representation=candidate["representation"],
        baseline_checkpoint=baseline["checkpoint"],
        baseline_representation=baseline["representation"],
        base_config=candidate["config"],
        frozen_payloads=frozen,
        workers=workers,
    )
    summary = summarize_f11_protocols(
        raw,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    pair_dir = output / pair_name
    write_json(pair_dir / "raw.json", raw)
    write_json(
        pair_dir / "summary.json",
        {
            "pair": pair_name,
            "candidate": dict(candidate),
            "baseline": dict(baseline),
            "seed_count": len(seeds),
            "protocol_count": len(protocols),
            "games_per_side": sum(len(item["candidate_rows"]) for item in raw.values()),
            "summary": summary,
            "elapsed_seconds": time.perf_counter() - started,
        },
    )
    print(
        f"F14 evaluate {pair_name} complete in {time.perf_counter() - started:.1f}s",
        flush=True,
    )
    return summary


def _delta(value: Mapping[str, Any]) -> Mapping[str, Any]:
    raw = value.get("deltas", {})
    return raw if isinstance(raw, Mapping) else {}


def _non_regressed(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", -math.inf)) >= -0.03
        and float(delta.get("average_rank_improvement", -math.inf)) >= -0.10
        and float(delta.get("average_score_margin_delta", -math.inf)) >= -1.5
    )


def _improved(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", 0.0)) >= 0.03
        or float(delta.get("average_rank_improvement", 0.0)) >= 0.10
        or float(delta.get("average_score_margin_delta", 0.0)) >= 1.5
    )


def _aggregate(summary: Mapping[str, Mapping[str, Any]], names: Sequence[str]) -> dict[str, float]:
    values = [_delta(summary[name]) for name in names]
    return {
        "first_place_delta": statistics.fmean(
            float(item.get("first_place_delta", 0.0)) for item in values
        ),
        "average_rank_improvement": statistics.fmean(
            float(item.get("average_rank_improvement", 0.0)) for item in values
        ),
        "average_score_margin_delta": statistics.fmean(
            float(item.get("average_score_margin_delta", 0.0)) for item in values
        ),
    }


def _gate_a(g1_vs_v2: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    deltas = {name: dict(_delta(g1_vs_v2[name])) for name in CONTROL_PROTOCOLS}
    checks = {name: _non_regressed(value) for name, value in deltas.items()}
    return {
        "gate": "A_CONTROL_RETENTION_VS_V2",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "deltas": deltas,
        "aggregate": _aggregate(g1_vs_v2, CONTROL_PROTOCOLS),
    }


def _gate_b(g1_vs_v2: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    deltas = {name: dict(_delta(g1_vs_v2[name])) for name in MIXED_PROTOCOLS}
    improvements = {name: _improved(value) for name, value in deltas.items()}
    non_regression = {name: _non_regressed(value) for name, value in deltas.items()}
    new_improvements = {name: improvements[name] for name in NEW_MIXED_PROTOCOLS}
    checks = {
        "all_protocols_present": all(name in g1_vs_v2 for name in MIXED_PROTOCOLS),
        "mixed_improvement_count_ge_4": sum(improvements.values()) >= 4,
        "remaining_non_regressed": all(
            improvements[name] or non_regression[name] for name in MIXED_PROTOCOLS
        ),
        "new_mixed_improvement_count_ge_2": sum(new_improvements.values()) >= 2,
        "new_mixed_remaining_non_regressed": all(
            improvements[name] or non_regression[name] for name in NEW_MIXED_PROTOCOLS
        ),
    }
    return {
        "gate": "B_MIXED_PRESERVATION_VS_V2",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "deltas": deltas,
        "improvements": improvements,
        "non_regression": non_regression,
        "improvement_count": sum(improvements.values()),
        "new_mixed_improvements": new_improvements,
        "new_mixed_improvement_count": sum(new_improvements.values()),
        "aggregate": _aggregate(g1_vs_v2, MIXED_PROTOCOLS),
    }


def _gate_c(g1_vs_vanilla: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    control = {name: dict(_delta(g1_vs_vanilla[name])) for name in CONTROL_PROTOCOLS}
    mixed = {name: dict(_delta(g1_vs_vanilla[name])) for name in MIXED_PROTOCOLS}
    control_checks = {name: _non_regressed(value) for name, value in control.items()}
    mixed_checks = {name: _non_regressed(value) for name, value in mixed.items()}
    mixed_practical_regressions = {name: not check for name, check in mixed_checks.items()}
    aggregate_mixed = _aggregate(g1_vs_vanilla, MIXED_PROTOCOLS)
    checks = {
        "control_aggregate_non_regressed": _non_regressed(
            _aggregate(g1_vs_vanilla, CONTROL_PROTOCOLS)
        ),
        "m2_non_regressed": control_checks["M2_SSS"],
        "m3_non_regressed": control_checks["M3_D0_3"],
        "m13_non_regressed": control_checks["M13_EXPERT_TRIPLE"],
        "mixed_practical_regressions_le_1": sum(mixed_practical_regressions.values()) <= 1,
        "mixed_average_rank_regression_le_0_10": aggregate_mixed["average_rank_improvement"]
        >= -0.10,
    }
    return {
        "gate": "C_G1_VS_C11_VANILLA",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "control_deltas": control,
        "control_non_regression": control_checks,
        "mixed_deltas": mixed,
        "mixed_non_regression": mixed_checks,
        "mixed_practical_regressions": mixed_practical_regressions,
        "mixed_practical_regression_count": sum(mixed_practical_regressions.values()),
        "control_aggregate": _aggregate(g1_vs_vanilla, CONTROL_PROTOCOLS),
        "mixed_aggregate": aggregate_mixed,
    }


def _g1_runtime(root: Path, arm: str) -> dict[str, Any]:
    path = root / RUN_ROOT / arm / "diagnostics" / "g1_runtime.jsonl"
    if not path.is_file():
        return {"status": "NOT_APPLICABLE", "rows": 0}
    rows = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    numeric = (
        "cosine_before",
        "dot_before",
        "cosine_after",
        "dot_after",
        "projection_norm",
        "mixed_retention",
        "final_gradient_distortion",
    )
    stats: dict[str, Any] = {}
    for field in numeric:
        values = [
            float(row[field]) for row in rows if field in row and math.isfinite(float(row[field]))
        ]
        stats[field] = {
            "mean": statistics.fmean(values) if values else 0.0,
            "median": statistics.median(values) if values else 0.0,
            "p10": sorted(values)[max(0, int(0.10 * (len(values) - 1)))] if values else 0.0,
            "p90": sorted(values)[max(0, int(0.90 * (len(values) - 1)))] if values else 0.0,
            "min": min(values) if values else 0.0,
            "max": max(values) if values else 0.0,
        }
    projected = [row for row in rows if float(row.get("projection_applied", 0.0)) > 0.0]
    low_retention = sum(float(row.get("mixed_retention", 1.0)) < 0.25 for row in projected)
    high_distortion = sum(
        float(row.get("final_gradient_distortion", 0.0)) > 1.0 for row in projected
    )
    counters = {
        "conflict_update_count": sum(float(row.get("conflict", 0.0)) for row in rows),
        "projection_update_count": sum(float(row.get("projection_applied", 0.0)) for row in rows),
        "fallback_count": sum(float(row.get("fallback", 0.0)) for row in rows),
        "head_gradient_mismatch_count": sum(
            float(row.get("head_gradient_mismatch", 0.0)) for row in rows
        ),
    }
    checks = {
        "finite": all(
            math.isfinite(float(row[field])) for row in rows for field in numeric if field in row
        ),
        "head_gradient_mismatch_zero": counters["head_gradient_mismatch_count"] == 0,
        "mixed_signal_collapse_absent": not projected or low_retention / len(projected) <= 0.25,
        "aggressive_intervention_absent": not projected or high_distortion / len(projected) <= 0.25,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "rows": len(rows),
        "counters": counters,
        "low_retention_projection_rows": low_retention,
        "high_distortion_projection_rows": high_distortion,
        "projection_rows": len(projected),
        "checks": checks,
        "statistics": stats,
    }


def _training_quality(root: Path, preflight: Mapping[str, Any]) -> dict[str, Any]:
    qualities: dict[str, Any] = {}
    deterministic = _load_json(root / RUN_ROOT / "formal_determinism.json")
    preflight_pass = preflight.get("status") == "PASS"
    rule_gate = preflight.get("f11_carry_forward", {}).get("rule_gate_carry_forward", {})
    rules_pass = bool(
        preflight_pass
        and rule_gate.get("RULES_INTEGRITY_PASS") is True
        and rule_gate.get("PPO_RULE_GATE = CLEARED") is True
    )
    public_pass = bool(preflight_pass and preflight.get("action_observation_schema_pass") is True)
    for arm, directory in (
        ("A_V2", "arm_a_v2"),
        ("B_C11_VANILLA", "arm_b_c11_vanilla"),
        ("C_C11_G1", "arm_c_c11_g1"),
    ):
        summary = _load_json(root / RUN_ROOT / directory / "summary.json")
        health = summary.get("health", {})
        sample_check = validate_f4_sample_floors(
            summary.get("sample_shares", {}), require_target_deviation=False
        )
        qualities[arm] = {
            "health_pass": summary.get("training_status") == "COMPLETE"
            and not any(int(value) for value in health.values()),
            "accounting_pass": sample_check["status"] == "PASS"
            and summary.get("sample_accounting", {}).get("total_samples") == 100000,
            "recovery_pass": summary.get("recovery", {}).get("status") == "PASS",
            "determinism_pass": deterministic.get("status") == "PASS",
            "public_info_pass": public_pass,
            "rules_pass": rules_pass,
            "sample_floor_check": sample_check,
            "g1_runtime": _g1_runtime(root, directory),
            "checkpoint": summary.get("final_checkpoint", {}),
            "summary": summary,
        }
        qualities[arm]["mitigation_runtime_pass"] = qualities[arm]["g1_runtime"]["status"] in {
            "PASS",
            "NOT_APPLICABLE",
        }
    qualities["paired_seed_contract"] = {
        "status": "PASS",
        "basis": (
            "same F14_TRAIN namespace/base/stride, same scheduler protocol, "
            "same episode_id_mod_4 formula"
        ),
        "native_scheduler_is_state_dependent": True,
    }
    qualities["determinism"] = deterministic
    qualities["rules_pass"] = rules_pass
    qualities["public_info_pass"] = public_pass
    return qualities


def _model_payloads(root: Path, config: Path, step: int, arm: str) -> dict[str, str]:
    representation = "formal-v2" if arm == "A_V2" else "compact-c11"
    identifier = {"A_V2": "V2", "B_C11_VANILLA": "VANILLA", "C_C11_G1": "G1"}[arm]
    return make_model_payload(identifier, _checkpoint(root, arm, step), config, representation)


def _pair_gate_quality(quality: Mapping[str, Any], arm: str) -> dict[str, Any]:
    item = quality[arm]
    return {
        "health": item["health_pass"],
        "accounting": item["accounting_pass"],
        "recovery": item["recovery_pass"],
        "determinism": item["determinism_pass"],
        "public_info": item["public_info_pass"],
        "rules": item["rules_pass"],
        "mitigation_runtime": item["mitigation_runtime_pass"],
    }


def run_milestones(
    root: Path,
    config: Path,
    source_config: Mapping[str, Any],
    quality: Mapping[str, Any],
    workers: int,
    seed_count: int,
) -> dict[str, Any]:
    output = root / RUN_ROOT / "evaluations" / "milestones"
    frozen = _frozen_payloads(root, source_config)
    protocols = tuple(F4_MILESTONE_PROTOCOLS)
    seeds = _seed_schedule("F14_MILESTONE", seed_count)
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "schedule.json", _schedule_manifest(protocols, seeds))
    all_steps: dict[str, Any] = {}
    for step in F14_MILESTONES:
        v2 = _model_payloads(root, config, step, "A_V2")
        vanilla = _model_payloads(root, config, step, "B_C11_VANILLA")
        g1 = _model_payloads(root, config, step, "C_C11_G1")
        d0 = make_model_payload("D0", _parent(root), config, "formal-v2")
        pair_payloads = {
            "G1_vs_C11_VANILLA": (g1, vanilla),
            "G1_vs_V2": (g1, v2),
            "C11_VANILLA_vs_V2": (vanilla, v2),
            "V2_vs_D0": (v2, d0),
        }
        step_dir = output / f"step_{step:09d}"
        records: dict[str, Any] = {}
        for index, (name, (candidate, baseline)) in enumerate(pair_payloads.items()):
            records[name] = _write_pair(
                step_dir,
                pair_name=name,
                candidate=candidate,
                baseline=baseline,
                frozen=frozen,
                seeds=seeds,
                protocols=protocols,
                workers=workers,
                bootstrap_replicates=F14_BOOTSTRAP_REPLICATES,
                bootstrap_seed=f14_seed_for("F14_BOOTSTRAP", index * 1000 + step // 25000),
            )
        gates = {
            "A": _gate_a(records["G1_vs_V2"]),
            "B": _gate_b(records["G1_vs_V2"]),
            "C": _gate_c(records["G1_vs_C11_VANILLA"]),
        }
        gate_quality = _pair_gate_quality(quality, "C_C11_G1")
        admission_checks = {
            **{f"gate_{key}": value["status"] == "PASS" for key, value in gates.items()},
            **gate_quality,
        }
        admission = {
            "status": "MITIGATION_REPRESENTATION_PASS"
            if all(admission_checks.values())
            else "NOT_APPROVED",
            "checks": admission_checks,
        }
        write_json(step_dir / "gates.json", {"gates": gates, "admission": admission})
        all_steps[str(step)] = {
            "pairs": records,
            "gates": gates,
            "admission": admission,
        }
    write_json(output / "summary.json", all_steps)
    return all_steps


def _candidate_score(
    step: int, record: Mapping[str, Any]
) -> tuple[float, float, float, float, int]:
    gate_a = record["gates"]["A"]["aggregate"]
    gate_b = record["gates"]["B"]["aggregate"]
    gate_c = record["gates"]["C"]["mixed_aggregate"]
    return (
        float(gate_a["average_rank_improvement"]),
        float(gate_b["average_rank_improvement"]),
        float(gate_c["average_rank_improvement"]),
        float(gate_c["first_place_delta"]),
        int(step),
    )


def select_milestone(root: Path, milestone_results: Mapping[str, Any]) -> dict[str, Any]:
    eligible = [
        (int(step), record)
        for step, record in milestone_results.items()
        if record.get("admission", {}).get("status") == "MITIGATION_REPRESENTATION_PASS"
    ]
    if not eligible:
        return {
            "status": "NO_G1_CANDIDATE",
            "reason": "no milestone passed Gates A/B/C and all operational gates",
        }
    step, record = max(eligible, key=lambda item: _candidate_score(*item))
    checkpoint = _checkpoint(root, "C_C11_G1", step)
    return {
        "status": "SELECTED",
        "global_step": step,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "selection_score": list(_candidate_score(step, record)),
        "admission": record["admission"],
    }


def _formal_protocols() -> tuple[str, ...]:
    return tuple(name.replace("M", "H", 1) for name in F4_MILESTONE_PROTOCOLS)


def run_formal_holdout(
    root: Path,
    config: Path,
    source_config: Mapping[str, Any],
    selection: Mapping[str, Any],
    workers: int,
    seed_count: int,
) -> dict[str, Any]:
    output = root / RUN_ROOT / "evaluations" / "formal_holdout"
    output.mkdir(parents=True, exist_ok=True)
    if selection.get("status") != "SELECTED":
        result = {"status": "SKIPPED", "reason": "NO_G1_CANDIDATE"}
        write_json(output / "summary.json", result)
        return result
    frozen = _frozen_payloads(root, source_config)
    step = int(selection["global_step"])
    seeds = _seed_schedule("F14_HOLDOUT", seed_count)
    protocols = _formal_protocols()
    write_json(output / "schedule.json", _schedule_manifest(protocols, seeds))
    v2 = _model_payloads(root, config, step, "A_V2")
    vanilla = _model_payloads(root, config, step, "B_C11_VANILLA")
    g1 = _model_payloads(root, config, step, "C_C11_G1")
    d0 = make_model_payload("D0", _parent(root), config, "formal-v2")
    pairs = {
        "G1_vs_V2": (g1, v2),
        "G1_vs_C11_VANILLA": (g1, vanilla),
        "G1_vs_D0": (g1, d0),
    }
    records: dict[str, Any] = {}
    for index, (name, (candidate, baseline)) in enumerate(pairs.items()):
        records[name] = _write_pair(
            output,
            pair_name=name,
            candidate=candidate,
            baseline=baseline,
            frozen=frozen,
            seeds=seeds,
            protocols=protocols,
            workers=workers,
            bootstrap_replicates=F14_BOOTSTRAP_REPLICATES,
            bootstrap_seed=f14_seed_for("F14_BOOTSTRAP", 50_000 + index),
        )
    g1_v2 = records["G1_vs_V2"]
    g1_vanilla = records["G1_vs_C11_VANILLA"]
    g1_d0 = records["G1_vs_D0"]
    controls = tuple(name.replace("M", "H", 1) for name in CONTROL_PROTOCOLS)
    mixed = tuple(name.replace("M", "H", 1) for name in MIXED_PROTOCOLS)
    new_mixed = tuple(name.replace("M", "H", 1) for name in NEW_MIXED_PROTOCOLS)
    v2_deltas = {name: dict(_delta(g1_v2[name])) for name in mixed + controls}
    v2_improvements = {name: _improved(v2_deltas[name]) for name in mixed}
    v2_checks = {
        "mixed_improvement_count_ge_4": sum(v2_improvements.values()) >= 4,
        "mixed_remaining_non_regressed": all(
            v2_improvements[name] or _non_regressed(v2_deltas[name]) for name in mixed
        ),
        "new_mixed_improvement_count_ge_2": sum(v2_improvements[name] for name in new_mixed) >= 2,
        "controls_non_regressed": all(_non_regressed(v2_deltas[name]) for name in controls),
    }
    vanilla_deltas = {name: dict(_delta(g1_vanilla[name])) for name in mixed + controls}
    mitigation_checks = {
        "control_aggregate_non_regressed": _non_regressed(_aggregate(g1_vanilla, controls)),
        "mixed_aggregate_non_regressed": _non_regressed(_aggregate(g1_vanilla, mixed)),
        "major_dimension_practical_improvement": any(
            float(_aggregate(g1_vanilla, mixed)[field]) >= threshold
            for field, threshold in (
                ("first_place_delta", 0.03),
                ("average_rank_improvement", 0.10),
                ("average_score_margin_delta", 1.5),
            )
        ),
    }
    absolute = {
        "control_aggregate_non_regressed": _non_regressed(_aggregate(g1_d0, controls)),
        "mixed_aggregate_non_regressed": _non_regressed(_aggregate(g1_d0, mixed)),
        "status": "ABSOLUTE_STRENGTH_PASS"
        if _non_regressed(_aggregate(g1_d0, controls)) and _non_regressed(_aggregate(g1_d0, mixed))
        else "ABSOLUTE_STRENGTH_FAIL",
    }
    actual_games = sum(
        len(value["candidate_rows"])
        for value in records["G1_vs_V2"].values()
        if isinstance(value, Mapping) and "candidate_rows" in value
    )
    result = {
        "status": "COMPLETE",
        "games_per_model_requested": F14_FORMAL_GAMES_PER_MODEL,
        "games_per_model_actual": actual_games,
        "seed_count": len(seeds),
        "protocol_count": len(protocols),
        "global_step": step,
        "candidate_checkpoint": selection["checkpoint"],
        "candidate_checkpoint_sha256": selection["checkpoint_sha256"],
        "pairs": records,
        "formal_representation": {
            "status": "FORMAL_REPRESENTATION_PASS"
            if all(v2_checks.values())
            else "FORMAL_REPRESENTATION_FAIL",
            "checks": v2_checks,
            "deltas": v2_deltas,
        },
        "formal_mitigation": {
            "status": "MITIGATION_PASS"
            if all(mitigation_checks.values())
            else "MITIGATION_NO_GAIN",
            "checks": mitigation_checks,
            "deltas": vanilla_deltas,
        },
        "absolute_strength": absolute,
    }
    # Each H protocol has 4/12/24 balanced assignments; with the configured
    # seed count this is the auditable realized game count, not an estimate.
    write_json(output / "summary.json", result)
    return result


def run_fixed_prefix(root: Path, config: Path, selection: Mapping[str, Any]) -> dict[str, Any]:
    output = root / RUN_ROOT / "evaluations" / "fixed_prefix"
    output.mkdir(parents=True, exist_ok=True)
    if selection.get("status") != "SELECTED":
        result = {"status": "SKIPPED", "reason": "NO_G1_CANDIDATE"}
        write_json(output / "summary.json", result)
        return result
    step = int(selection["global_step"])
    parent = _parent(root)
    v2 = _model_payloads(root, config, step, "A_V2")
    records: dict[str, Any] = {}
    for arm, identifier in (("B_C11_VANILLA", "C11_VANILLA"), ("C_C11_G1", "C11_G1")):
        candidate = _model_payloads(root, config, step, arm)
        policies = [
            make_model_payload("D0", parent, config, "formal-v2"),
            {**v2, "id": "V2"},
            {**candidate, "id": "CANDIDATE"},
        ]
        result = fixed_prefix_diagnostics(
            seed=f14_seed_for("F14_FIXED_PREFIX", 0), policies=policies, max_states=50
        )
        write_json(output / f"{identifier}.json", result)
        records[identifier] = result
    summary = {
        "status": (
            "PASS" if all(item.get("status") == "PASS" for item in records.values()) else "FAIL"
        ),
        "selected_step": step,
        "models": ["D0", "V2", "C11_VANILLA", "C11_G1"],
        "comparisons": records,
    }
    write_json(output / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("milestones", "formal", "fixed-prefix", "all"), default="all"
    )
    parser.add_argument("--run-dir", type=Path, default=RUN_ROOT)
    parser.add_argument("--config", type=Path, default=SOURCE_CONFIG)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--milestone-seeds", type=int, default=2)
    parser.add_argument("--holdout-seeds", type=int, default=16)
    args = parser.parse_args()
    if args.run_dir != RUN_ROOT:
        raise ValueError("F14 evaluator uses the locked Stage F.14 run root")
    if args.workers <= 0:
        raise ValueError("workers must be positive")
    root = _root()
    contract_check = validate_f14_contract(make_f14_contract())
    if contract_check["status"] != "PASS":
        raise RuntimeError(f"F14 contract failed: {contract_check}")
    source_config = _load_json(_absolute(root, args.config))
    config = _absolute(root, str(source_config["base_config"]))
    preflight = _load_json(root / RUN_ROOT / "manifest.json").get("preflight", {})
    if not isinstance(preflight, Mapping) or preflight.get("status") != "PASS":
        raise RuntimeError("F14 training preflight is not PASS")
    quality = _training_quality(root, preflight)
    milestone_results = (
        run_milestones(root, config, source_config, quality, args.workers, args.milestone_seeds)
        if args.mode in {"milestones", "all"}
        else _load_json(root / RUN_ROOT / "evaluations/milestones/summary.json")
    )
    selection = select_milestone(root, milestone_results)
    write_json(root / RUN_ROOT / "evaluations/milestone_selection.json", selection)
    formal = (
        run_formal_holdout(root, config, source_config, selection, args.workers, args.holdout_seeds)
        if args.mode in {"formal", "all"}
        else {}
    )
    fixed = (
        run_fixed_prefix(root, config, selection) if args.mode in {"fixed-prefix", "all"} else {}
    )
    summary = {
        "protocol": "stage_f14_evaluation_summary_v1",
        "training_quality": quality,
        "milestones": milestone_results,
        "milestone_selection": selection,
        "formal_holdout": formal,
        "fixed_prefix": fixed,
        "no_auto_promotion": True,
    }
    write_json(root / RUN_ROOT / "evaluations/summary.json", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
