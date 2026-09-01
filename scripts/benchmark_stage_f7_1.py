"""Profile and validate the Stage F.7.1 R2/R3/R4 encoder path.

The script keeps all generated evidence under ``runs/strategy_diagnostics``
(which is ignored by Git).  It freezes the current encoder outputs before a
performance patch, profiles the batch-size-four path, compares later output
to that frozen baseline, and runs paired B1/B2/B3 stability benchmarks.
"""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import io
import json
import os
import platform
import pstats
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import puerto_rico.rl.observation_v3_candidate as candidate_module
from puerto_rico.rl.observation_v3_candidate import (
    V3_CANDIDATE_INPUT_DIMENSION,
    build_candidate_relational_features,
    encode_candidate_observation,
    encode_candidate_observations,
    validate_candidate_input,
)
from puerto_rico.rl.observation_v3_prototype import build_feature_vector
from puerto_rico.rl.ppo import current_git_commit, encode_policy_observation
from validate_stage_f7_preflight import (  # type: ignore[import-not-found]
    F5_RECORDS,
    _load_json,
    _reset_observation,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "runs/strategy_diagnostics/stage_f7_1"
BASELINE_ARRAYS = "baseline/encoder_outputs.npz"
BASELINE_MANIFEST = "baseline/manifest.json"
BATCH_SIZE = 4
WARMUP_CALLS = 200
REPETITIONS = 7
RELATIONAL_GROUP_SLICES = {
    "R2_NEXT_ROUND_CONTROL": slice(0, 4),
    "R3_ROLE_BENEFICIARY": slice(4, 11),
    "R4_PUBLIC_THREAT": slice(11, 17),
}


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _array_digest(array: np.ndarray[Any, Any]) -> str:
    contiguous = np.ascontiguousarray(array)
    return _sha256_bytes(contiguous.tobytes(order="C"))


def _file_digest(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _load_observations() -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    records = _load_json(F5_RECORDS)
    if not isinstance(records, list):
        raise RuntimeError("F5 records archive is not a list")
    observations: list[dict[str, Any]] = []
    state_ids: list[str] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise RuntimeError("F5 record is not an object")
        _env, observation = _reset_observation(record)
        observations.append(observation)
        state_ids.append(str(record["state_id"]))
    return observations, state_ids, [dict(record) for record in records]


def _v2_batch(items: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return np.stack([encode_policy_observation(item) for item in items], axis=0)


def _v3_scalar_batch(items: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return np.stack(
        [encode_candidate_observation(item, validate=False) for item in items], axis=0
    )


def _v3_batch(items: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return encode_candidate_observations(items, validate=False)


def _relational_scalar_batch(items: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return np.stack(
        [build_candidate_relational_features(item, validate=False) for item in items], axis=0
    )


def _relational_batch(items: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    return candidate_module._build_relational_batch(items)


def _chunked(
    items: Sequence[Mapping[str, Any]],
    function: Callable[[Sequence[Mapping[str, Any]]], np.ndarray[Any, Any]],
    *,
    chunk_size: int = BATCH_SIZE,
) -> np.ndarray[Any, Any]:
    chunks = [
        function(items[start : start + chunk_size])
        for start in range(0, len(items), chunk_size)
    ]
    return np.concatenate(chunks, axis=0)


def _collect_outputs(
    observations: Sequence[Mapping[str, Any]],
) -> dict[str, np.ndarray[Any, Any]]:
    v2 = _chunked(observations, _v2_batch)
    relational = _chunked(observations, _relational_scalar_batch)
    v3 = _chunked(observations, _v3_batch)
    return {"v2": v2, "relational": relational, "v3": v3}


def _environment_audit() -> dict[str, Any]:
    python_process_count: int | None = None
    cpu_physical: int | None = None
    available_memory: int | None = None
    cpu_percent: float | None = None
    try:
        import psutil  # type: ignore[import-untyped]

        python_process_count = sum(
            1
            for process in psutil.process_iter(["name"])
            if str(process.info.get("name") or "").lower()
            in {"python.exe", "pythonw.exe", "python", "python3"}
        )
        cpu_physical = psutil.cpu_count(logical=False)
        memory = psutil.virtual_memory()
        available_memory = int(memory.available)
        cpu_percent = float(psutil.cpu_percent(interval=None))
    except ImportError:
        try:
            output = subprocess.check_output(
                ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.STDOUT,
            )
            python_process_count = len(
                [line for line in output.splitlines() if line.strip()]
            )
        except (OSError, subprocess.CalledProcessError):
            pass
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "platform": platform.platform(),
        "cpu_logical": os.cpu_count(),
        "cpu_physical": cpu_physical,
        "available_memory_bytes": available_memory,
        "cpu_utilization_percent": cpu_percent,
        "python_process_count": python_process_count,
        "git_commit": current_git_commit(),
    }


def _freeze_baseline(
    output: Path,
    observations: Sequence[Mapping[str, Any]],
    state_ids: Sequence[str],
) -> dict[str, Any]:
    arrays = _collect_outputs(observations)
    baseline_path = output / BASELINE_ARRAYS
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(baseline_path, **arrays)  # type: ignore[arg-type]
    manifest = {
        "protocol": "stage_f7_1_encoder_baseline_v1",
        "state_count": len(observations),
        "v2_shape": list(arrays["v2"].shape),
        "relational_shape": list(arrays["relational"].shape),
        "v3_shape": list(arrays["v3"].shape),
        "array_digests": {name: _array_digest(value) for name, value in arrays.items()},
        "state_id_digest": _sha256_bytes("\n".join(state_ids).encode("utf-8")),
        "environment": _environment_audit(),
    }
    _write_json(output / BASELINE_MANIFEST, manifest)
    manifest["arrays_file_sha256"] = _file_digest(baseline_path)
    _write_json(output / BASELINE_MANIFEST, manifest)
    return manifest


def _diff_summary(
    expected: np.ndarray[Any, Any], actual: np.ndarray[Any, Any]
) -> dict[str, Any]:
    if expected.shape != actual.shape:
        return {
            "shape_expected": list(expected.shape),
            "shape_actual": list(actual.shape),
            "exact": False,
            "max_abs_diff": None,
            "differing_count": None,
            "status": "FAIL",
        }
    difference = np.abs(expected.astype(np.float64) - actual.astype(np.float64))
    max_abs = float(np.max(difference)) if difference.size else 0.0
    differing = int(np.count_nonzero(difference > 1.0e-7))
    return {
        "shape": list(actual.shape),
        "dtype_expected": str(expected.dtype),
        "dtype_actual": str(actual.dtype),
        "exact": bool(np.array_equal(expected, actual)),
        "max_abs_diff": max_abs,
        "differing_count_at_1e-7": differing,
        "status": "PASS" if differing == 0 else "FAIL",
    }


def _public_info_audit(observation: Mapping[str, Any]) -> dict[str, Any]:
    forbidden = (
        "secret_vp",
        "vp_chips",
        "plantation_deck",
        "hidden_deck",
        "rng",
        "rng_state",
        "future_rng",
        "future_action",
        "future_role_controller",
    )
    forbidden_pass = True
    for field in forbidden:
        try:
            validate_candidate_input({**observation, field: np.asarray([1], dtype=np.int32)})
        except ValueError:
            continue
        forbidden_pass = False
    terminal = {key: value.copy() for key, value in observation.items()}
    terminal["final_scores"] = np.asarray([1, -1, -1, -1], dtype=np.int32)
    terminal_rejected = False
    try:
        validate_candidate_input(terminal)
    except ValueError:
        terminal_rejected = True
    return {
        "forbidden_fields_rejected": forbidden_pass,
        "terminal_fields_rejected": terminal_rejected,
        "status": "PASS" if forbidden_pass and terminal_rejected else "FAIL",
    }


def _seat_rotation_audit(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    checked = 0
    failures: list[str] = []
    for record in records[:128]:
        env, _observation = _reset_observation(record)
        for seat in range(4):
            checked += 1
            candidate = encode_candidate_observation(env.observe(seat))
            if (
                candidate.shape != (V3_CANDIDATE_INPUT_DIMENSION,)
                or candidate.dtype != np.float32
                or not np.isfinite(candidate).all()
                or np.any(candidate < -1.000001)
                or np.any(candidate > 1.000001)
            ):
                failures.append(str(record["state_id"]))
    return {
        "states": min(len(records), 128),
        "viewers_per_state": 4,
        "checked": checked,
        "failures": failures,
        "status": "PASS" if not failures else "FAIL",
    }


def _compare_baseline(
    output: Path,
    observations: Sequence[Mapping[str, Any]],
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    baseline_path = output / BASELINE_ARRAYS
    if not baseline_path.is_file():
        raise RuntimeError(f"baseline is missing: {baseline_path}")
    with np.load(baseline_path) as saved:
        baseline = {name: np.asarray(saved[name]) for name in ("v2", "relational", "v3")}
    current = _collect_outputs(observations)
    semantic = {name: _diff_summary(baseline[name], current[name]) for name in baseline}
    for group, group_slice in RELATIONAL_GROUP_SLICES.items():
        semantic[group] = _diff_summary(
            baseline["relational"][:, group_slice], current["relational"][:, group_slice]
        )
    batch_relational = _chunked(observations, _relational_batch)
    scalar_relational = current["relational"]
    batch_v3 = current["v3"]
    scalar_v3 = _chunked(observations, _v3_scalar_batch)
    batch_scalar = {
        "relational": _diff_summary(scalar_relational, batch_relational),
        "v3": _diff_summary(scalar_v3, batch_v3),
    }
    finite_bounds = {
        "relational": {
            "shape": list(batch_relational.shape),
            "dtype": str(batch_relational.dtype),
            "finite": bool(np.isfinite(batch_relational).all()),
            "within_minus_one_one": bool(
                np.all((batch_relational >= -1.000001) & (batch_relational <= 1.000001))
            ),
        },
        "v3": {
            "shape": list(batch_v3.shape),
            "dtype": str(batch_v3.dtype),
            "finite": bool(np.isfinite(batch_v3).all()),
            "within_minus_one_one": None,
        },
    }
    public_info = _public_info_audit(observations[0])
    rotation = _seat_rotation_audit(records)
    status = (
        all(item["status"] == "PASS" for item in semantic.values())
        and all(item["status"] == "PASS" for item in batch_scalar.values())
        and finite_bounds["relational"]["finite"]
        and finite_bounds["relational"]["within_minus_one_one"]
        and finite_bounds["v3"]["finite"]
        and public_info["status"] == "PASS"
        and rotation["status"] == "PASS"
    )
    result = {
        "protocol": "stage_f7_1_semantic_equivalence_v1",
        "state_count": len(observations),
        "semantic_equivalence": semantic,
        "batch_vs_scalar": batch_scalar,
        "dtype_bounds": finite_bounds,
        "public_info": public_info,
        "seat_rotation": rotation,
        "status": "PASS" if status else "FAIL",
    }
    _write_json(output / "semantic_equivalence/summary.json", result)
    return result


def _median_us(function: Callable[[], Any], repeats: int = 31) -> float:
    for _ in range(WARMUP_CALLS):
        function()
    samples: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        function()
        samples.append((time.perf_counter_ns() - started) / 1_000.0)
    return float(np.median(np.asarray(samples, dtype=np.float64)))


def _profile(
    output: Path, observations: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    batch = tuple(observations[:BATCH_SIZE])
    component_functions: dict[str, Callable[[], Any]] = {
        "v2_batch": lambda: _v2_batch(batch),
        "v3_batch": lambda: _v3_batch(batch),
        "v2_scalar": lambda: encode_policy_observation(batch[0]),
        "v3_scalar": lambda: encode_candidate_observation(batch[0], validate=False),
        "shared_public_summary": lambda: candidate_module._public_summaries(batch[0]),
        "relational_batch": lambda: _relational_batch(batch),
        "relational_scalar": lambda: _relational_scalar_batch(batch),
        "f6_prototype_relational": lambda: build_feature_vector(
            batch[0], groups=("R2_NEXT_ROUND_CONTROL", "R3_ROLE_BENEFICIARY", "R4_PUBLIC_THREAT")
        ),
    }
    timings = {name: _median_us(function) for name, function in component_functions.items()}

    profiler = cProfile.Profile()
    profiler.enable()
    for _ in range(1_000):
        _v3_batch(batch)
    profiler.disable()
    profile_text = io.StringIO()
    stats = pstats.Stats(profiler, stream=profile_text).strip_dirs().sort_stats("cumulative")
    stats.print_stats(40)
    profile_path = output / "profiles/v3_batch_cprofile.txt"
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(profile_text.getvalue(), encoding="utf-8")

    ranked = sorted(timings.items(), key=lambda item: item[1], reverse=True)
    result = {
        "protocol": "stage_f7_1_profile_v1",
        "batch_size": BATCH_SIZE,
        "warmup_calls": WARMUP_CALLS,
        "component_median_us": timings,
        "hotspot_ranking": [
            {"rank": index, "component": name, "median_us": value}
            for index, (name, value) in enumerate(ranked[:3], start=1)
        ],
        "cprofile": str(profile_path),
        "environment": _environment_audit(),
    }
    _write_json(output / "profiles/summary.json", result)
    return result


def _subset_indices(state_ids: Sequence[str]) -> dict[str, list[int]]:
    order = sorted(
        range(len(state_ids)),
        key=lambda index: hashlib.sha256(state_ids[index].encode("utf-8")).hexdigest(),
    )
    return {"B1": order[:500], "B2": order[:2_000], "B3": order}


def _batches(
    observations: Sequence[Mapping[str, Any]], indices: Sequence[int]
) -> list[tuple[Mapping[str, Any], ...]]:
    selected = [observations[index] for index in indices]
    if not selected:
        return []
    batches: list[tuple[Mapping[str, Any], ...]] = []
    for start in range(0, len(selected), BATCH_SIZE):
        batch = selected[start : start + BATCH_SIZE]
        if len(batch) < BATCH_SIZE:
            batch = batch + selected[: BATCH_SIZE - len(batch)]
        batches.append(tuple(batch))
    return batches


def _latency_stats(values: Sequence[float]) -> dict[str, float]:
    array = np.asarray(values, dtype=np.float64)
    return {
        "median_us": float(np.median(array)),
        "p25_us": float(np.percentile(array, 25)),
        "p75_us": float(np.percentile(array, 75)),
        "p95_us": float(np.percentile(array, 95)),
        "min_us": float(np.min(array)),
        "max_us": float(np.max(array)),
    }


def _timing_order(repetition: int) -> str:
    return "V2->V3" if repetition % 2 == 0 else "V3->V2"


def _evaluate_performance_gates(
    subsets: Mapping[str, Mapping[str, Any]], all_ratios: Sequence[float]
) -> dict[str, Any]:
    subset_medians = [float(item["median_ratio"]) for item in subsets.values()]
    aggregate_median = float(np.median(np.asarray(all_ratios, dtype=np.float64)))
    hard_gate = all(
        float(item["median_ratio"]) <= 2.0 and int(item["ratios_over_2x"]) < 2
        for item in subsets.values()
    )
    stability_gate = aggregate_median <= 1.90
    tail_gate = all(
        float(item["p95_ratio_stats"]["median_us"]) <= 2.0
        for item in subsets.values()
    )
    return {
        "subset_median_ratios": subset_medians,
        "median_ratio": aggregate_median,
        "preferred_1_80x": aggregate_median <= 1.80,
        "stability_1_90x": stability_gate,
        "hard_2_00x": hard_gate,
        "tail_p95_ratio_2_00x": tail_gate,
        "status": "PASS" if hard_gate and stability_gate and tail_gate else "FAIL",
    }


def _compare_to_baseline(
    output: Path, result: Mapping[str, Any]
) -> dict[str, Any] | None:
    baseline_path = output / "benchmark/baseline.json"
    if not baseline_path.is_file():
        return None
    baseline = _load_json(baseline_path)
    comparisons: dict[str, Any] = {}
    for subset_name, current_item in result["subsets"].items():
        baseline_item = baseline["subsets"][subset_name]
        before_v2 = float(baseline_item["v2_mean_us_per_batch"]["median_us"])
        after_v2 = float(current_item["v2_mean_us_per_batch"]["median_us"])
        before_v3 = float(baseline_item["v3_mean_us_per_batch"]["median_us"])
        after_v3 = float(current_item["v3_mean_us_per_batch"]["median_us"])
        comparisons[subset_name] = {
            "v2_before_median_us_per_batch": before_v2,
            "v2_after_median_us_per_batch": after_v2,
            "v2_regression_percent": (after_v2 / before_v2 - 1.0) * 100.0,
            "v3_before_median_us_per_batch": before_v3,
            "v3_after_median_us_per_batch": after_v3,
            "v3_improvement_percent": (1.0 - after_v3 / before_v3) * 100.0,
        }
    v2_guard = all(
        item["v2_regression_percent"] <= 10.0 for item in comparisons.values()
    )
    v3_improved = all(
        item["v3_improvement_percent"] >= 10.0 for item in comparisons.values()
    )
    return {
        "baseline_path": str(baseline_path),
        "subsets": comparisons,
        "v2_slowdown_guard": "PASS" if v2_guard else "FAIL",
        "v3_absolute_improvement_target": "PASS" if v3_improved else "FAIL",
    }


def _measure(
    function: Callable[[Sequence[Mapping[str, Any]]], np.ndarray[Any, Any]],
    batches: Sequence[Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    for _ in range(WARMUP_CALLS):
        function(batches[0])
    latencies: list[float] = []
    started_total = time.perf_counter_ns()
    for batch in batches:
        started = time.perf_counter_ns()
        function(batch)
        latencies.append((time.perf_counter_ns() - started) / 1_000.0)
    total_us = (time.perf_counter_ns() - started_total) / 1_000.0
    return {
        "batch_count": len(batches),
        "total_us": total_us,
        "mean_us": total_us / len(batches),
        "latency": _latency_stats(latencies),
    }


def _benchmark(
    output: Path,
    observations: Sequence[Mapping[str, Any]],
    state_ids: Sequence[str],
) -> dict[str, Any]:
    subsets = _subset_indices(state_ids)
    subset_manifest = {
        "protocol": "stage_f7_1_benchmark_subsets_v1",
        "state_count": len(state_ids),
        "selection": "sha256(state_id) ascending; B1=first500; B2=first2000; B3=all",
        "state_id_order_digest": _sha256_bytes("\n".join(state_ids).encode("utf-8")),
        "subsets": subsets,
    }
    _write_json(output / "benchmark/subsets.json", subset_manifest)
    result: dict[str, Any] = {
        "protocol": "stage_f7_1_stable_benchmark_v1",
        "environment": _environment_audit(),
        "batch_size": BATCH_SIZE,
        "warmup_calls_per_block": WARMUP_CALLS,
        "repetitions": REPETITIONS,
        "timing_order": "V2->V3 on even repetitions, V3->V2 on odd repetitions",
        "subsets": {},
    }
    all_ratios: list[float] = []
    for subset_name, indices in subsets.items():
        batches = _batches(observations, indices)
        repetitions: list[dict[str, Any]] = []
        for repetition in range(REPETITIONS):
            if repetition % 2 == 0:
                v2 = _measure(_v2_batch, batches)
                v3 = _measure(_v3_batch, batches)
            else:
                v3 = _measure(_v3_batch, batches)
                v2 = _measure(_v2_batch, batches)
            ratio = float(v3["total_us"] / max(v2["total_us"], 1.0e-9))
            p95_ratio = float(
                v3["latency"]["p95_us"] / max(v2["latency"]["p95_us"], 1.0e-9)
            )
            all_ratios.append(ratio)
            repetitions.append(
                {
                    "repetition": repetition + 1,
                    "order": _timing_order(repetition),
                    "v2": v2,
                    "v3": v3,
                    "ratio": ratio,
                    "p95_ratio": p95_ratio,
                }
            )
        ratios = [float(item["ratio"]) for item in repetitions]
        p95_ratios = [float(item["p95_ratio"]) for item in repetitions]
        v2_per_batch = [float(item["v2"]["mean_us"]) for item in repetitions]
        v3_per_batch = [float(item["v3"]["mean_us"]) for item in repetitions]
        result["subsets"][subset_name] = {
            "state_count": len(indices),
            "batch_count": len(batches),
            "padded_lanes": len(batches) * BATCH_SIZE - len(indices),
            "repetitions": repetitions,
            "v2_mean_us_per_batch": _latency_stats(v2_per_batch),
            "v3_mean_us_per_batch": _latency_stats(v3_per_batch),
            "ratio_stats": _latency_stats(ratios),
            "p95_ratio_stats": _latency_stats(p95_ratios),
            "ratios_over_2x": int(sum(ratio > 2.0 for ratio in ratios)),
            "median_ratio": float(np.median(np.asarray(ratios, dtype=np.float64))),
        }
    result["aggregate"] = _evaluate_performance_gates(result["subsets"], all_ratios)
    baseline_comparison = _compare_to_baseline(output, result)
    if baseline_comparison is not None:
        result["baseline_comparison"] = baseline_comparison
        result["v2_slowdown_guard"] = baseline_comparison["v2_slowdown_guard"]
        result["v3_absolute_improvement_target"] = baseline_comparison[
            "v3_absolute_improvement_target"
        ]
    result["final_decision"] = (
        "F7_PERFORMANCE_READY"
        if result["aggregate"]["status"] == "PASS"
        and result.get("v2_slowdown_guard", "PASS") == "PASS"
        and result.get("v3_absolute_improvement_target", "PASS") == "PASS"
        else "PERF_NOT_STABLE"
    )
    _write_json(output / "benchmark/current.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("freeze", "profile", "compare", "benchmark"), required=True
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    observations, state_ids, records = _load_observations()
    if args.mode == "freeze":
        result = _freeze_baseline(output, observations, state_ids)
    elif args.mode == "profile":
        result = _profile(output, observations)
    elif args.mode == "compare":
        result = _compare_baseline(output, observations, records)
    else:
        result = _benchmark(output, observations, state_ids)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    status = result.get("final_decision", result.get("status", "PASS"))
    return 0 if status in {"PASS", "F7_PERFORMANCE_READY"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
