"""Resource waiting cannot weaken bounds, invent a cause or ignore the clock."""

from types import SimpleNamespace

import pytest
from scripts import generalist_resource_wait as op
from scripts import p2_native


def test_peak_requires_qualified_bound_and_preserves_runtime_reserve():
    assert op.start_headroom(5378531328) == int(11.25 * op.GIB)
    for peak in (0, 6 * op.GIB + 1):
        with pytest.raises(ValueError):
            op.start_headroom(peak)


def test_unqualified_admission_stops_before_any_process_probe(monkeypatch):
    monkeypatch.setattr(op, "actual_context", lambda: {})
    monkeypatch.setattr(op.ops, "get", lambda _: {"status": "PENDING"})
    monkeypatch.setattr(op, "snapshot", lambda: pytest.fail("unqualified process probe"))
    with pytest.raises(ValueError, match="not qualified"):
        op.admission()


def test_changed_execution_commit_stops_before_any_process_probe(monkeypatch):
    monkeypatch.setattr(op, "actual_context", lambda: {})
    monkeypatch.setattr(
        op.ops,
        "get",
        lambda _: {"status": "QUALIFIED_FOR_RESOURCE_WAIT", "execution_commit": "approved"},
    )
    monkeypatch.setattr(op.ops, "git", lambda *_: "changed")
    monkeypatch.setattr(op, "snapshot", lambda: pytest.fail("changed-commit process probe"))
    with pytest.raises(ValueError, match="commit changed"):
        op.admission()


@pytest.mark.parametrize(
    "free,c,d,f,want",
    [
        (11.24, 15, 30, 15, False),
        (11.25, 15, 30, 15, True),
        (12, 14.99, 30, 15, False),
        (12, 15, 29.99, 15, False),
        (12, 15, 30, 14.99, False),
    ],
)
def test_admission_preserves_all_reserves(free, c, d, f, want):
    disks = dict(zip("CDF", [int(x * op.GIB) for x in (c, d, f)], strict=True))
    assert op.ready(int(free * op.GIB), disks, int(11.25 * op.GIB)) is want


def test_final_extrema_classify_only_external_pressure():
    row = dict(
        status="FAIL",
        errors=["MemoryError('full native Job tree resource trip')"],
        maximum_tree_rss=5 * op.GIB,
        minimum_system_free=int(5.99 * op.GIB),
    )
    assert op.pressure_cause(row) == "external_system_memory_pressure"
    for changed in (
        {**row, "maximum_tree_rss": 6 * op.GIB + 1},
        {**row, "minimum_system_free": 6 * op.GIB},
        {**row, "errors": ["unknown"]},
        {**row, "status": "PASS"},
    ):
        with pytest.raises(ValueError):
            op.pressure_cause(changed)


def test_wait_requires_two_separated_healthy_samples(monkeypatch, tmp_path):
    samples = iter([10, 12, 10, 12, 12])
    sleeps = []
    monkeypatch.setattr(
        op.psutil, "virtual_memory", lambda: SimpleNamespace(available=next(samples) * op.GIB)
    )
    monkeypatch.setattr(op.psutil, "disk_usage", lambda _: SimpleNamespace(free=40 * op.GIB))
    monkeypatch.setattr(op.time, "sleep", sleeps.append)
    op.wait_for_resources(tmp_path, SimpleNamespace(check=lambda: None), int(11.25 * op.GIB))
    import json

    rows = [json.loads(line) for line in (tmp_path / "waits.jsonl").read_text().splitlines()]
    assert [r["healthy"] for r in rows] == [0, 1, 0, 1, 2]
    assert sleeps == [30, 30, 30, 30]


def test_wait_honors_monotonic_deadline_after_wall_clock_rollback(monkeypatch, tmp_path):
    clocks = [100.0, 10.0]
    monkeypatch.setattr(p2_native.time, "time", lambda: clocks[0])
    monkeypatch.setattr(p2_native.time, "monotonic", lambda: clocks[1])
    budget = p2_native.WindowBudget(120)
    monkeypatch.setattr(op.psutil, "virtual_memory", lambda: SimpleNamespace(available=8 * op.GIB))
    monkeypatch.setattr(op.psutil, "disk_usage", lambda _: SimpleNamespace(free=40 * op.GIB))
    monkeypatch.setattr(op.time, "sleep", lambda _: clocks.__setitem__(slice(None), [1, 31]))
    with pytest.raises(TimeoutError):
        op.wait_for_resources(tmp_path, budget, int(11.25 * op.GIB))
