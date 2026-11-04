"""Resource pressure never permits a tree overflow, a stale restart, or weaker limits."""

import pytest
from scripts.resume_role_learn_after_resource import GIB, pressure_cause, ready


@pytest.mark.parametrize(
    "free,c,d,f,want",
    [
        (8.99, 15, 30, 15, False),
        (9, 15, 30, 15, True),
        (12, 14.99, 30, 15, False),
        (12, 15, 29.99, 15, False),
        (12, 15, 30, 14.99, False),
    ],
)
def test_start_headroom_retains_all_disk_reserves(free, c, d, f, want):
    assert ready(*(int(v * GIB) for v in (free, c, d, f))) is want


def test_external_pressure_requires_actual_runtime_witness():
    result = dict(
        status="FAIL",
        errors=["MemoryError('full native Job tree resource trip')"],
        maximum_tree_rss=5 * GIB,
    )
    sample = dict(tree_rss=2 * GIB, system_free=int(5.9 * GIB))
    assert pressure_cause(result, sample) == "external_system_memory_pressure"
    for changed in (
        {**result, "status": "PASS"},
        {**result, "maximum_tree_rss": 6 * GIB + 1},
        {**result, "errors": ["unknown failure"]},
    ):
        with pytest.raises(ValueError, match="not proven"):
            pressure_cause(changed, sample)
    with pytest.raises(ValueError, match="not proven"):
        pressure_cause(result, {**sample, "system_free": 6 * GIB})


def test_resource_wait_obeys_monotonic_deadline(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from scripts import p2_native as native
    from scripts import resume_role_learn_after_resource as op

    clock = [100.0, 10.0]
    monkeypatch.setattr(native.time, "time", lambda: clock[0])
    monkeypatch.setattr(native.time, "monotonic", lambda: clock[1])
    budget = native.WindowBudget(120)
    monkeypatch.setattr(op.psutil, "virtual_memory", lambda: SimpleNamespace(available=8 * GIB))
    monkeypatch.setattr(op.psutil, "disk_usage", lambda _: SimpleNamespace(free=40 * GIB))
    monkeypatch.setattr(op, "publish", lambda *_: None)

    def rollback(_):
        clock[:] = [1, 31]

    monkeypatch.setattr(op.time, "sleep", rollback)
    with pytest.raises(TimeoutError):
        op.wait_for_resources(tmp_path, budget)


def test_resource_wait_requires_two_separated_healthy_samples(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from scripts import resume_role_learn_after_resource as op

    rows, sleeps = [], []
    samples = iter([8, 10, 8, 10, 10])
    monkeypatch.setattr(
        op.psutil, "virtual_memory", lambda: SimpleNamespace(available=next(samples) * GIB)
    )
    monkeypatch.setattr(op.psutil, "disk_usage", lambda _: SimpleNamespace(free=40 * GIB))
    monkeypatch.setattr(op, "publish", lambda _, row: rows.append(row))
    monkeypatch.setattr(op.time, "sleep", sleeps.append)
    op.wait_for_resources(tmp_path, SimpleNamespace(check=lambda: None))
    assert [row["healthy"] for row in rows] == [0, 1, 0, 1, 2]
    assert sleeps == [30, 30, 30, 30]


def test_unqualified_recovery_never_checks_or_starts_scientific_work():
    from scripts.resume_role_learn_after_resource import check_recovery

    with pytest.raises(ValueError, match="engineering checks"):
        check_recovery(dict(status="PENDING"))
