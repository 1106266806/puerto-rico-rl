from __future__ import annotations

from scripts import diagnose_stage_f15 as diagnostics


def test_f15_runtime_reason_taxonomy_is_exhaustive() -> None:
    assert diagnostics._runtime_reason({"fallback": 1, "n_control": 0, "n_mixed": 0}) == (
        "FALLBACK_BOTH_EMPTY"
    )
    assert diagnostics._runtime_reason({"fallback": 1, "n_control": 0, "n_mixed": 1}) == (
        "FALLBACK_CONTROL_EMPTY"
    )
    assert diagnostics._runtime_reason({"fallback": 1, "n_control": 1, "n_mixed": 0}) == (
        "FALLBACK_MIXED_EMPTY"
    )
    assert diagnostics._runtime_reason({"fallback": 1, "n_control": 1, "n_mixed": 1}) == (
        "FALLBACK_OTHER"
    )
    assert diagnostics._runtime_reason({"projection_applied": 1}) == "PROJECTED_CONFLICT"
    assert diagnostics._runtime_reason({}) == "ALIGNED_NO_PROJECTION"


def test_f15_interval_boundaries_are_stable() -> None:
    assert diagnostics._interval(1_300_000) == "1.300M-1.325M"
    assert diagnostics._interval(1_325_000) == "1.325M-1.350M"
    assert diagnostics._interval(1_350_000) == "1.350M-1.375M"
    assert diagnostics._interval(1_400_000) == "1.375M-1.400M"
    assert diagnostics._interval(1_400_001) == "OUT_OF_FORMAL_WINDOW"


def test_f15_gate_c_practical_regression_thresholds() -> None:
    passing = {
        "first_place_delta": -0.03,
        "average_rank_improvement": -0.10,
        "average_score_margin_delta": -1.5,
    }
    assert diagnostics._non_regressed(passing)
    assert not diagnostics._non_regressed({**passing, "first_place_delta": -0.031})
    assert not diagnostics._non_regressed({**passing, "average_rank_improvement": -0.101})
    assert not diagnostics._non_regressed({**passing, "average_score_margin_delta": -1.501})


def test_f15_cluster_bootstrap_is_deterministic() -> None:
    clusters = {"a": [0.0, 1.0], "b": [2.0, 3.0]}
    first = diagnostics._cluster_ci(clusters, seed=123)
    second = diagnostics._cluster_ci(clusters, seed=123)
    assert first == second
    assert first is not None
    assert 0.0 <= first[0] <= first[1] <= 3.0


def test_f15_seed_namespaces_are_disjoint() -> None:
    m3 = diagnostics._seed_schedule("M3_GAMES", 3)
    gate_c = diagnostics._seed_schedule("GATE_C", 3)
    assert m3[1] - m3[0] == diagnostics.SEED_STRIDE
    assert set(m3).isdisjoint(gate_c)


def test_f15_pair_metrics_accepts_baseline_focal_label() -> None:
    left = [
        {
            "seed": 1,
            "permutation_index": 0,
            "players": [
                {"label": "E", "first_place": True, "rank": 1, "score_margin": 2, "score": 42}
            ],
        }
    ]
    right = [
        {
            "seed": 1,
            "permutation_index": 0,
            "players": [
                {
                    "label": "BASELINE",
                    "first_place": False,
                    "rank": 2,
                    "score_margin": 0,
                    "score": 40,
                }
            ],
        }
    ]
    result = diagnostics._pair_game_metrics(left, right)
    assert result["paired_games"] == 1
    assert result["metrics"]["first_place_delta"]["value"] == 1.0
    assert result["metrics"]["average_rank_improvement"]["value"] == 1.0


def test_f15_counterfactual_metrics_derives_first_place_from_rank() -> None:
    assert diagnostics._counterfactual_metrics({"rank": 1, "score": 42})["first_place"] == 1
    assert diagnostics._counterfactual_metrics({"rank": 2, "score": 40})["first_place"] == 0
