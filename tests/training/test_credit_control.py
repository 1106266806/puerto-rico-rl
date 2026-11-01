"""Control-plane safety checks; intentionally no model or Torch imports."""

from types import SimpleNamespace

import pytest
from experiment_ops.core import Refused, publish
from scripts import credit_ops as ops
from scripts import credit_supervisor as supervisor
from scripts.p2_native import WindowBudget


def test_resource_gate_needs_two_consecutive_samples(monkeypatch):
    samples = iter([11, 8, 11, 11])
    calls = []
    monkeypatch.setattr(
        supervisor.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(available=next(samples) * 2**30),
    )
    monkeypatch.setattr(
        supervisor.psutil, "disk_usage", lambda _: SimpleNamespace(free=100 * 2**30)
    )
    monkeypatch.setattr(supervisor.time, "sleep", lambda n: calls.append(n))
    checks = []
    supervisor.wait_resources(SimpleNamespace(check=lambda: checks.append(True)))
    assert len(checks) == 4 and calls == [30, 30, 30]


def test_resource_wait_keeps_original_deadline(monkeypatch):
    clock = {"wall": 100.0, "mono": 0.0}
    import scripts.p2_native as native

    monkeypatch.setattr(
        native, "time", SimpleNamespace(time=lambda: clock["wall"], monotonic=lambda: clock["mono"])
    )
    budget = WindowBudget(110.0)
    monkeypatch.setattr(
        supervisor.psutil, "virtual_memory", lambda: SimpleNamespace(available=5 * 2**30)
    )
    monkeypatch.setattr(
        supervisor.psutil, "disk_usage", lambda _: SimpleNamespace(free=100 * 2**30)
    )

    def wait(_):
        clock.update(wall=90.0, mono=11.0)

    monkeypatch.setattr(supervisor.time, "sleep", wait)
    with pytest.raises(TimeoutError):
        supervisor.wait_resources(budget)


def test_get_never_repairs_missing_duplicate(tmp_path, monkeypatch):
    m = dict(primary=str(tmp_path / "a"), backup=str(tmp_path / "b"))
    monkeypatch.setattr(ops, "manifest", lambda: m)
    publish(tmp_path / "a/item.json", {"identity": 7})
    with pytest.raises(Refused):
        ops.get("item.json")
    assert not (tmp_path / "b/item.json").exists()


def test_manual_heartbeat_cannot_admit(monkeypatch):
    monkeypatch.setattr(ops, "manifest", lambda: {"window": {"compute_end": 9999999999}})
    monkeypatch.setattr(ops, "check_freeze", lambda: {"commit": "test"})
    monkeypatch.setattr(ops, "sha", lambda _: "hash")
    monkeypatch.setattr(
        ops,
        "read",
        lambda p: (
            {"status": "PASS", "execution_sha256": "hash"}
            if p.name == "qualification_ready.json"
            else {
                "manifest_sha256": "hash",
                "model": "gpt-6.1-sol",
                "effort": "xhigh",
                "origin": "manual",
            }
        ),
    )
    with pytest.raises(ValueError, match="genuine"):
        ops.admit()


def test_closed_controller_is_not_restarted(tmp_path, monkeypatch):
    monkeypatch.setattr(supervisor, "CONTROL", tmp_path)
    monkeypatch.setattr(supervisor, "manifest", lambda: {})
    monkeypatch.setattr(supervisor, "check_freeze", lambda: None)
    monkeypatch.setattr(supervisor, "sha", lambda _: "hash")
    monkeypatch.setattr(supervisor, "read", lambda _: {"execution_sha256": "hash"})
    (tmp_path / "controller01").mkdir()
    (tmp_path / "controller01/closed.json").write_text("{}")
    with pytest.raises(ValueError, match="terminal"):
        supervisor.controller()
