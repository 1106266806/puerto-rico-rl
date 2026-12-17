from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as E

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from execute import order
from public_score import Delta, Score, project
from session import schedule
from statistics_check import assess


def test_dedup() -> None:
    s = Score()
    events = [Delta(1), Delta(2, 1, 10), Delta(3, 3, 1)]
    s.update(events + events, 89, 0)
    assert s.earned == [0, 10, 0, 1]
    np.testing.assert_allclose(s.inputs(3, "V")[1:5, 0], [0.01, 0, 0.1, 0])
    assert not s.inputs(1, "Z").any() and not s.inputs(1, "F").any()


def test_sequences() -> None:
    s = Score()
    for bad in [[Delta(2)], [Delta(1, 4, 1)], [Delta(1, 1, 0)], [Delta(1, 0, 5), Delta(1, 1, 5)]]:
        with pytest.raises(ValueError):
            s.update(bad, 95, 0)
    assert not s.ledger
    with pytest.raises(ValueError):
        s.update([Delta(1, 2, 1)], 100, 0)


def test_overflow_resume() -> None:
    s = Score()
    s.update([Delta(1, 0, 99)], 1, 0)
    b = Score.restore(json.loads(json.dumps(s.checkpoint())), 1, 0)
    for x in [s, b]:
        x.update([Delta(2, 0, 4), Delta(3, 2, 2)], 0, 5)
        assert np.isclose(x.inputs(0, "V")[1, 0], 1.03)
    assert b == s
    with pytest.raises(ValueError):
        s.update([], 0, 4)


def test_public_contract() -> None:
    events = [
        E(event_type=E(value="goods_shipped"), sequence=1, victory_points=7),
        E(event_type=E(value="victory_points_earned"), player=0, amount=7, sequence=2),
    ]
    expected = [Delta(1), Delta(2, 0, 7)]
    assert project(events, 0) == expected
    events[0].secret_vp = 387
    events[1].final_scores = [999] * 4
    assert project(events, 0) == expected


def test_synthetic_logits() -> None:
    import torch
    from network import ScoreNet, model

    torch.set_num_threads(1)
    torch.manual_seed(11)
    tensors = [
        torch.randn(2, 14, 128),
        torch.ones((2, 24), dtype=torch.long),
        torch.rand(2, 24, 32),
    ]
    for land in [False, True]:
        base = ScoreNet(land, False).eval()
        z = model(dict(model=base.state_dict()), land, "V").eval()
        h = torch.rand(2, 14, 5)
        with torch.no_grad():
            for a, b in zip(base(*tensors, h), z(*tensors, h), strict=True):
                torch.testing.assert_close(a, b, rtol=0, atol=1e-6)
        assert z.public_points.weight.numel() == 64


def test_schedule() -> None:
    plans = schedule(dict(train=[1, 2], dev=[3], test=[4]), [])
    assert (
        len(order()) == 768
        and sum(len(v) * (2 if k.startswith("TRAIN") else 3) for k, v in plans.items()) == 42240
    )
    with pytest.raises(ValueError):
        schedule(dict(train=[1, 2], dev=[3], test=[4]), [plans])


def test_stats() -> None:
    x = np.tile([0, 6, 12], (16, 1))
    r = assess(x, 2, 101, 140)
    assert r["V-F"]["lower"] == 1 and r["V-Z"]["adjusted"] == [0.5, 0.5]
