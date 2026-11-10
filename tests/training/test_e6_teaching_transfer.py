"""Regression for the paired factorial estimand and dispatch scope."""

import numpy as np
import pytest
from scripts import e6_teaching_transfer as runner
from scripts.e6_teaching_transfer_score import KINDS, summarize


def test_factorial_contrasts_keep_root_and_continuation_separate():
    meta = [
        dict(uid=f"{p}:{kind}:{seat}:{j}", parent=p, kind=kind, seat=seat)
        for p in range(3)
        for kind in KINDS
        for seat in range(4)
        for j in range(2)
    ]
    raw = np.zeros((96, 4, 6, 3), dtype=int)
    # PP, EP, SP, PS, ES, SS in exact third-point units.
    raw[..., 0] = [0, 3, 2, -3, -3, 1]
    result = summarize(raw, meta, 42)
    assert result["effects"]["root_transfer"]["margin"] == pytest.approx(2 / 3)
    assert result["effects"]["student_after_e6"]["margin"] == pytest.approx(-2)
    assert result["effects"]["e6_interaction"]["margin"] == pytest.approx(-1)
    assert result["effects"]["student_after_self"]["margin"] == pytest.approx(-1 / 3)
    assert result["primary"]["root_transfer"]["coverage"] == pytest.approx(0.975)
    assert result["primary"]["root_transfer"]["practical_signal"] == "POSITIVE"
    assert result["primary"]["student_after_e6"]["practical_signal"] == "NEGATIVE"
    with pytest.raises(ValueError, match="Six cells"):
        summarize(raw[:, :3], meta, 42)


def test_transfer_scope_has_no_optimizer_or_collection_dispatch():
    for stage in ("collect", "train", "test"):
        with pytest.raises(ValueError, match="Unregistered"):
            runner.validity(stage, [])
    with pytest.raises(ValueError, match="Unregistered"):
        runner.validity("paired", [False, 1])
    runner.validity("paired", [95, 3])
