"""A valid GPU comparison must reject numerical drift rather than relabel it."""

import copy

import pytest
from scripts.expert_pool_performance import compare_fixed


def sample():
    return {"s0M_1": {"first_logits": [0.0] * 3393, "all_rows_same": True}}


def test_identical_logits_pass():
    assert compare_fixed(sample(), sample())[0]["max_abs_error"] == 0


def test_drift_cannot_be_hidden_as_near_tie():
    a = sample()
    b = copy.deepcopy(a)
    b["s0M_1"]["first_logits"][0] = 1
    with pytest.raises(FloatingPointError, match="tolerance"):
        compare_fixed(a, b)


def test_batch_drift_rejected():
    a = sample()
    b = copy.deepcopy(a)
    b["s0M_1"]["all_rows_same"] = False
    with pytest.raises(ValueError, match="batch"):
        compare_fixed(a, b)
