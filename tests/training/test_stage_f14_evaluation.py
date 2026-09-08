from __future__ import annotations

from scripts import evaluate_stage_f14 as evaluation


def _summary(names: tuple[str, ...], *, first: float = 0.0, rank: float = 0.0, margin: float = 0.0):
    return {
        name: {
            "deltas": {
                "first_place_delta": first,
                "average_rank_improvement": rank,
                "average_score_margin_delta": margin,
            }
        }
        for name in names
    }


def test_f14_seed_namespace_is_deterministic_and_disjoint() -> None:
    seeds = evaluation._seed_schedule("F14_MILESTONE", 3)
    assert seeds[0] == 802_000_000
    assert seeds[1] - seeds[0] == 1_000_003
    assert len(set(seeds)) == 3
    assert set(seeds).isdisjoint(evaluation._seed_schedule("F14_TRAIN", 3))


def test_f14_gate_a_requires_all_control_cells() -> None:
    passed = _summary(evaluation.CONTROL_PROTOCOLS, first=0.0, rank=0.0, margin=0.0)
    assert evaluation._gate_a(passed)["status"] == "PASS"
    failed = dict(passed)
    failed["M3_D0_3"] = {
        "deltas": {
            "first_place_delta": -0.04,
            "average_rank_improvement": 0.0,
            "average_score_margin_delta": 0.0,
        }
    }
    assert evaluation._gate_a(failed)["status"] == "FAIL"


def test_f14_gate_b_counts_mixed_improvements_and_new_subset() -> None:
    passed = {
        name: {
            "deltas": {
                "first_place_delta": 0.03,
                "average_rank_improvement": 0.0,
                "average_score_margin_delta": 0.0,
            }
        }
        for name in evaluation.MIXED_PROTOCOLS
    }
    assert evaluation._gate_b(passed)["status"] == "PASS"
    failed = dict(passed)
    failed["M8_S_NEW_SLD_QB"] = {
        "deltas": {
            "first_place_delta": 0.0,
            "average_rank_improvement": 0.0,
            "average_score_margin_delta": 0.0,
        }
    }
    failed["M10_S_NEW_QB_HHE"] = failed["M8_S_NEW_SLD_QB"]
    assert evaluation._gate_b(failed)["status"] == "FAIL"


def test_f14_gate_c_allows_at_most_one_mixed_regression() -> None:
    names = evaluation.CONTROL_PROTOCOLS + evaluation.MIXED_PROTOCOLS
    values = _summary(names)
    values["M7_S_OLD_SLD_QB"] = {
        "deltas": {
            "first_place_delta": -0.04,
            "average_rank_improvement": 0.0,
            "average_score_margin_delta": 0.0,
        }
    }
    assert evaluation._gate_c(values)["status"] == "PASS"
    values["M8_S_NEW_SLD_QB"] = {
        "deltas": {
            "first_place_delta": -0.04,
            "average_rank_improvement": 0.0,
            "average_score_margin_delta": 0.0,
        }
    }
    assert evaluation._gate_c(values)["status"] == "FAIL"
