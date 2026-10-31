"""P2 resource waiting uses the authorized window, never a refreshed 900-second lease."""

from types import SimpleNamespace

import pytest
from scripts import p2_native


def test_long_budget_and_clock_rollback(monkeypatch):
    clock = {"wall": 100.0, "mono": 0.0}
    monkeypatch.setattr(
        p2_native,
        "time",
        SimpleNamespace(time=lambda: clock["wall"], monotonic=lambda: clock["mono"]),
    )
    lease = p2_native.WindowBudget(10100.0)
    clock.update(wall=1.0, mono=901.0)
    lease.check()
    clock.update(wall=1.0, mono=10000.0)
    with pytest.raises(TimeoutError):
        lease.check()


def test_forward_clock_and_command_cap(monkeypatch):
    clock = {"wall": 100.0, "mono": 0.0}
    monkeypatch.setattr(
        p2_native,
        "time",
        SimpleNamespace(time=lambda: clock["wall"], monotonic=lambda: clock["mono"]),
    )
    lease = p2_native.WindowBudget(10100.0, 2400)
    clock.update(wall=10101.0, mono=1.0)
    with pytest.raises(TimeoutError):
        lease.check()
    clock.update(wall=100.0, mono=0.0)
    lease = p2_native.WindowBudget(10100.0, 2400)
    clock.update(wall=101.0, mono=2400.0)
    with pytest.raises(TimeoutError):
        lease.check()
