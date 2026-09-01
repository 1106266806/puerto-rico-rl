"""Tests for the bounded Stage F.7.1 benchmark and gate helpers."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.benchmark_stage_f7_1 import (
    _batches,
    _compare_to_baseline,
    _evaluate_performance_gates,
    _subset_indices,
    _timing_order,
)


def _subset_result(
    median_ratio: float = 1.5,
    p95_ratio: float = 1.6,
    ratios_over_2x: int = 0,
) -> dict[str, object]:
    return {
        "median_ratio": median_ratio,
        "ratios_over_2x": ratios_over_2x,
        "p95_ratio_stats": {"median_us": p95_ratio},
    }


def test_benchmark_subsets_are_deterministic_and_preregistered() -> None:
    state_ids = [f"state-{index:04d}" for index in range(2_100)]
    first = _subset_indices(state_ids)
    second = _subset_indices(state_ids)
    assert first == second
    assert len(first["B1"]) == 500
    assert len(first["B2"]) == 2_000
    assert len(first["B3"]) == 2_100
    assert len(set(first["B1"])) == 500
    assert set(first["B1"]).issubset(first["B2"])
    assert set(first["B2"]).issubset(first["B3"])


def test_batch_schedule_uses_fixed_size_four_with_deterministic_padding() -> None:
    observations = [{"id": index} for index in range(5)]
    batches = _batches(observations, [0, 1, 2, 3, 4])
    assert [len(batch) for batch in batches] == [4, 4]
    assert [item["id"] for item in batches[-1]] == [4, 0, 1, 2]


def test_benchmark_interleaving_and_stable_gate_logic() -> None:
    assert [_timing_order(index) for index in range(7)] == [
        "V2->V3",
        "V3->V2",
        "V2->V3",
        "V3->V2",
        "V2->V3",
        "V3->V2",
        "V2->V3",
    ]
    passing = {name: _subset_result() for name in ("B1", "B2", "B3")}
    assert _evaluate_performance_gates(passing, [1.5] * 21)["status"] == "PASS"

    hard_failure = dict(passing)
    hard_failure["B2"] = _subset_result(median_ratio=2.01)
    assert _evaluate_performance_gates(hard_failure, [1.5] * 21)["status"] == "FAIL"

    tail_failure = dict(passing)
    tail_failure["B3"] = _subset_result(p95_ratio=2.01)
    assert _evaluate_performance_gates(tail_failure, [1.5] * 21)["status"] == "FAIL"


def test_v2_slowdown_guard_and_v3_absolute_target(tmp_path: Path) -> None:
    baseline_path = tmp_path / "benchmark" / "baseline.json"
    baseline_path.parent.mkdir()
    baseline = {
        "subsets": {
            name: {
                "v2_mean_us_per_batch": {"median_us": 200.0},
                "v3_mean_us_per_batch": {"median_us": 400.0},
            }
            for name in ("B1", "B2", "B3")
        }
    }
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    result = {
        "subsets": {
            name: {
                "v2_mean_us_per_batch": {"median_us": 210.0},
                "v3_mean_us_per_batch": {"median_us": 350.0},
            }
            for name in ("B1", "B2", "B3")
        }
    }
    comparison = _compare_to_baseline(tmp_path, result)
    assert comparison is not None
    assert comparison["v2_slowdown_guard"] == "PASS"
    assert comparison["v3_absolute_improvement_target"] == "PASS"
