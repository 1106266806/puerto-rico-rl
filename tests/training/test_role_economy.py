"""Route, pairing, recovery and deadline contracts for the noon probe."""

import copy
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from experiment_ops.core import Refused, checked, publish
from experiment_ops.native import controller_lock
from f21_mixed_repair_continuation.native_bound import run
from scripts import role_economy_ops as ops
from scripts.role_economy_analysis import block_summary, metrics


@pytest.mark.parametrize("arm", ops.ARMS)
@pytest.mark.parametrize("role", [True, False])
@pytest.mark.parametrize("first", [True, False])
def test_route(arm, role, first):
    expected = {"B": False, "S": role and first, "R": role, "E": not role, "J": True}[arm]
    assert ops.routed(arm, "choose_role" if role else "storage_plan", first) == expected


def test_domain_seats_schedule_and_t5_dev():
    order = ops.schedule()
    assert len(order) == len(set(order)) == 48
    assert [i for _, i in order] == sorted(i for _, i in order)
    for t in ops.TABLES:
        rows = [ops.spec("P", t, i) for i in range(8)]
        assert [r["seat"] for r in rows] == [0, 1, 2, 3] * 2
        if t == "T5":
            assert set(x for r in rows for x in r["opponents"]) == {"E59", "E469"}
    with pytest.raises(ValueError):
        ops.spec("P", "T5", 8)
    with pytest.raises(ValueError):
        ops.routed("unknown", "choose_role", True)


def test_pairing_sign_and_exact_ties():
    g = dict(
        spec=dict(seat=0),
        scores={"0": 40, "1": 40, "2": 30, "3": 20},
        ranking_groups=[[0, 1], [2], [3]],
        rank=1,
        win=0.5,
        terminal_rank=1.0,
    )
    assert metrics(g)["win"] == Fraction(1, 2)
    for change in (dict(rank=2), dict(win=1), dict(scores={"0": True, "1": 40, "2": 30, "3": 20})):
        with pytest.raises(ValueError):
            metrics({**g, **change})
    rng = np.zeros((10000, 8), dtype=int)
    s = block_summary([Fraction(1, 4)] * 8, rng)
    assert s["mean"] == 0.25 and s["ci95"] == [0.25, 0.25] and s["positive_blocks"] == 8


def test_unit_budget_boundary():
    end = ops.cutoff("11:25")
    assert ops.dispatch_allowed(end - 1021)
    assert not ops.dispatch_allowed(end - 1020)
    assert not ops.dispatch_allowed(end - 1200, 1000)


def test_dual_publish_interruption_and_bad_sha(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    value = dict(payload="x", sha256="a" * 64)
    publish(a, value)
    publish(a, copy.deepcopy(value))
    publish(b, value)
    assert a.read_bytes() == b.read_bytes()
    with pytest.raises(Refused):
        publish(a, dict(payload="y"))
    with pytest.raises(Refused):
        checked(a, "0" * 64)


def test_real_native_exclusion_and_timeout(tmp_path):
    import sys

    with controller_lock(tmp_path / "lock"):
        with pytest.raises(Refused):
            with controller_lock(tmp_path / "lock"):
                pass
    with pytest.raises(Refused):
        run(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            Path.cwd(),
            tmp_path / "native",
            time.time() + 0.3,
            0.3,
        )
    closed = list((tmp_path / "native").rglob("closed.json"))
    assert closed
