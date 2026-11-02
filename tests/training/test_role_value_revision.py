"""The failing JSON dtype boundary must faithfully recover FP32, without rounding guesses."""

from __future__ import annotations

import numpy as np
import pytest
import torch
from scripts.role_value_revision import fp32_data


def data():
    h = np.random.default_rng(91).normal(size=128).astype(np.float32)
    return dict(
        rows=[dict(hidden=h.tolist(), logits=h[:7].tolist(), q=np.zeros(7, np.float32))],
        mean=np.zeros(128, np.float32),
        std=np.ones(128, np.float32),
    )


def test_original_failure_and_exact_fp32_recovery():
    source = data()
    original = torch.as_tensor(np.asarray([source["rows"][0]["hidden"]]))
    w = torch.zeros(7, 128, dtype=torch.float32)
    assert original.dtype == torch.float64
    with pytest.raises(RuntimeError, match="same dtype"):
        original @ w.T
    fixed = fp32_data(source)
    h = torch.as_tensor(np.asarray([fixed["rows"][0]["hidden"]]))
    assert h.dtype == torch.float32
    assert (h @ w.T).shape == (1, 7)
    assert isinstance(source["rows"][0]["hidden"], list)
    np.testing.assert_array_equal(h.numpy().astype(np.float64), original.numpy())
    assert np.asarray([fixed["rows"][0]["logits"]]).dtype == np.float32


def test_nonrepresentable_source_and_wrong_target_precision_rejected():
    source = data()
    source["rows"][0]["hidden"][0] = 0.1  # not exactly representable as FP32.
    with pytest.raises(ValueError, match="exact FP32"):
        fp32_data(source)
    source = data()
    source["rows"][0]["q"] = np.zeros(7, dtype=np.float64)
    with pytest.raises(ValueError, match="already be FP32"):
        fp32_data(source)
