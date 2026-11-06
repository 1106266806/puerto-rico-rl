"""Resource recovery classification and original-limit admission checks."""

import pytest
from scripts import objective_resource_wait as waiter
from scripts.generalist_resource_wait import pressure_cause, ready, start_headroom

GIB = 2**30


def test_observed_peak_plus_original_reserve():
    assert start_headroom(int(4.96865 * GIB)) == 11 * GIB
    assert not ready(11 * GIB - 1, {"C": 20 * GIB, "D": 40 * GIB, "F": 20 * GIB}, 11 * GIB)
    assert ready(11 * GIB, {"C": 20 * GIB, "D": 40 * GIB, "F": 20 * GIB}, 11 * GIB)


def test_external_pressure_not_tree_overflow():
    failure = dict(
        status="FAIL",
        errors=["MemoryError('full native Job tree resource trip')"],
        maximum_tree_rss=5 * GIB,
        minimum_system_free=6 * GIB - 1,
    )
    assert pressure_cause(failure) == "external_system_memory_pressure"
    with pytest.raises(ValueError):
        pressure_cause({**failure, "maximum_tree_rss": 6 * GIB + 1})
    with pytest.raises(ValueError):
        pressure_cause({**failure, "minimum_system_free": 6 * GIB})


@pytest.mark.parametrize("value", [0, 11, True, "2", 2.0])
def test_attempt_identity_rejects_unbounded_or_ambiguous_values(value):
    with pytest.raises(ValueError, match="invalid resource wait attempt"):
        waiter.attempt_label(value)


@pytest.mark.parametrize(
    "counter,plan_counter,valid", [(9, 9, True), (8, 9, False), (11, 11, False)]
)
def test_repeat_admission_binds_inherited_pressure_counter(
    monkeypatch, counter, plan_counter, valid
):
    row = dict(
        status="QUALIFIED_FOR_RESOURCE_WAIT",
        execution_commit="approved",
        operational_source_sha256="source",
        evidence=[],
        monitor_failure="failure.json",
        minimum_start_free=11 * GIB,
        old_owners=[],
        plan="plan.json",
        plan_sha256="plan",
        external_pressure_counter=counter,
    )
    names = []

    def get(name):
        names.append(name)
        return row if "recovery" in name else dict(status="PASS", survivors=[], unknown=[])

    monkeypatch.setattr(waiter, "actual_context", lambda: {})
    monkeypatch.setattr(waiter.ops, "get", get)
    monkeypatch.setattr(waiter.ops, "git", lambda *_: "approved")
    monkeypatch.setattr(waiter.ops, "freeze_check", lambda: None)
    monkeypatch.setattr(waiter, "sha", lambda _: "source")
    monkeypatch.setattr(waiter, "checked", lambda path, _: path)
    monkeypatch.setattr(waiter, "snapshot", lambda: ({}, {}))
    monkeypatch.setattr(
        waiter,
        "read",
        lambda _: dict(
            status="FAIL",
            errors=["MemoryError('full native Job tree resource trip')"],
            maximum_tree_rss=5 * GIB,
            minimum_system_free=6 * GIB - 1,
        ),
    )
    monkeypatch.setattr(
        waiter,
        "load_plan",
        lambda _: dict(
            work_deadline=waiter.ops.cutoff("07:30"),
            hard_deadline=waiter.ops.cutoff("08:30"),
            inherited_attempts_by_issue=dict(external_system_memory_pressure=plan_counter),
        ),
    )
    if valid:
        assert waiter.admission(2) == row
    else:
        with pytest.raises(ValueError, match="history/window binding changed"):
            waiter.admission(2)
    assert names == ["control/resource_recovery02.json", "control/resource_exit02.json"]


def test_distinct_attempts_share_native_owner_lock(monkeypatch, tmp_path):
    from experiment_ops.core import Refused
    from experiment_ops.native import controller_lock

    monkeypatch.setattr(waiter.ops, "CONTROL", tmp_path)
    monkeypatch.setattr(waiter, "admission", lambda _: {})
    with controller_lock(tmp_path / "resource_wait_owner"):
        with pytest.raises(Refused, match="another revision controller"):
            waiter.main(2)
    assert not (tmp_path / "resource_wait02/identity.json").exists()


@pytest.mark.parametrize("rss,free", [(5 * GIB, 6 * GIB - 1), (6 * GIB + 1, 8 * GIB)])
def test_memory_trip_sample_is_durable_before_monitor_raises(monkeypatch, tmp_path, rss, free):
    import json

    from scripts import objective_monitor

    monkeypatch.setattr(objective_monitor.ops, "guard", lambda: None)
    journal = objective_monitor.Journal(tmp_path, dict(pid=1, created_ticks="1"), interval=1000)
    journal.append(rss, free)
    assert journal.pending == []
    rows = [json.loads(line) for line in (tmp_path / "samples.jsonl").read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["previous_sha256"] is None
    assert rows[0]["samples"][0]["tree_rss"] == rss
    assert rows[0]["samples"][0]["system_free"] == free
