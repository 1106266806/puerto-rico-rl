"""Synthetic timing, failure, durability and closure checks; no science worker."""

import json
import threading
import time

import pytest
from scripts import e6_advice_selection_monitor as monitoring


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class Ops:
    def __init__(self, root):
        self.PRIMARY = root / "primary"
        self.BACKUP = root / "backup"
        self.CONTROL = root / "control"
        for path in (self.PRIMARY, self.BACKUP, self.CONTROL):
            path.mkdir()
        self.charges = []

    def guard(self):
        pass

    def check_capacity(self, size=0):
        self.charges.append(size)


def snapshot():
    return dict(logical_bytes=[0, 0], file_counts=[0, 0], inventory_attempts=1)


def test_readonly_scan_counts_primary_control_and_backup_without_touching_cache(tmp_path):
    ops = Ops(tmp_path)
    ops._sizes = [987, 654]
    (ops.PRIMARY / "a").write_bytes(b"123")
    (ops.CONTROL / "b").write_bytes(b"4567")
    (ops.BACKUP / "a").write_bytes(b"123")
    result = monitoring.readonly_capacity(ops)
    assert result["logical_bytes"] == [7, 3]
    assert result["file_counts"] == [2, 1]
    assert ops._sizes == [987, 654] and ops.charges == []


def test_normal_capacity_startup_and_bounded_thread_exit():
    watch = monitoring.CapacityWatch(snapshot)
    watch.start()
    watch.wait_ready()
    watch.ensure_healthy()
    watch.close()
    proof = watch.summary()
    assert proof["status"] == "PASS" and not proof["thread_alive"]
    assert proof["attempts"][0]["status"] == "PASS"
    assert proof["maximum_snapshot_age"] == 30 and proof["scan_timeout"] == 10


def test_initial_scan_failure_never_dispatches_native_child(tmp_path, monkeypatch):
    ops = Ops(tmp_path)
    called = []

    def failure():
        raise OSError("synthetic first-inventory failure")

    monkeypatch.setattr(monitoring, "_native_run", lambda *_args: called.append(True))
    adapter = monitoring.make_monitor(ops, readonly_capacity=failure)
    root = tmp_path / "unit"
    with pytest.raises(RuntimeError, match="failed closed"):
        adapter.run(["synthetic"], root, time.time() + 30, 10)
    proof = json.loads((root / monitoring.PROOF).read_text())
    assert not called
    assert proof["capacity"]["fault"]["kind"] == "SCANNER_EXCEPTION"
    assert proof["capacity"]["fault"]["exception_type"] == "OSError"
    assert not proof["capacity"]["thread_alive"]


def test_pending_second_scan_timeout_is_not_misclassified_as_generic_failure():
    clock, entered, release = Clock(), threading.Event(), threading.Event()
    calls = 0

    def scanner():
        nonlocal calls
        calls += 1
        if calls == 2:
            entered.set()
            release.wait(1)
        return snapshot()

    watch = monitoring.CapacityWatch(scanner, clock=clock, refresh_after=0.005)
    watch.start()
    try:
        watch.wait_ready()
        assert entered.wait(1)
        clock.now = 10.01
        with pytest.raises(TimeoutError, match="still pending"):
            watch.ensure_healthy()
    finally:
        release.set()
        watch.close()
    proof = watch.summary()
    assert proof["status"] == "FAIL" and not proof["thread_alive"]
    assert proof["fault"]["kind"] == "SCAN_TIMEOUT" and proof["fault"]["attempt"] == 2
    assert proof["fault"]["scan_elapsed"] > 10
    assert proof["attempts"][1]["status"] == "FAIL"


def test_stale_success_and_unexpected_thread_exit_both_fail_closed():
    clock = Clock()
    watch = monitoring.CapacityWatch(snapshot, clock=clock)
    watch.start()
    watch.wait_ready()
    clock.now = 30.01
    with pytest.raises(TimeoutError, match="became stale"):
        watch.ensure_healthy()
    watch.close()
    assert watch.summary()["fault"]["kind"] == "STALE_SNAPSHOT"
    watch = monitoring.CapacityWatch(snapshot)
    watch.start()
    watch.wait_ready()
    watch.stop.set()
    watch.thread.join(1)
    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        watch.ensure_healthy()
    watch.close()
    assert watch.summary()["fault"]["kind"] == "THREAD_EXIT"


def test_logical_capacity_cap_is_unchanged():
    watch = monitoring.CapacityWatch(lambda: dict(logical_bytes=[monitoring.CAPACITY_CAP + 1, 0]))
    watch.start()
    with pytest.raises(RuntimeError, match="logical cap"):
        watch.wait_ready()
    watch.close()
    assert watch.summary()["status"] == "FAIL"


def test_slow_readonly_inventory_does_not_block_resource_samples(tmp_path):
    ops = Ops(tmp_path)
    entered, release = threading.Event(), threading.Event()
    calls = 0

    def scanner():
        nonlocal calls
        calls += 1
        if calls > 1:
            entered.set()
            release.wait(1)
        return snapshot()

    watch = monitoring.CapacityWatch(scanner, refresh_after=0.005)
    watch.start()
    watch.wait_ready()
    journal = monitoring.AsyncJournal(tmp_path / "monitor", {}, ops, watch)
    try:
        assert entered.wait(1)
        start = time.monotonic()
        for _ in range(20):
            journal.append(1024, 10 * 2**30)
            time.sleep(0.002)
        assert journal.sequence == 20 and time.monotonic() - start < 0.5
    finally:
        release.set()
        journal.close()
        watch.close()
    assert journal.summary()["status"] == "PASS"
    assert not journal.summary()["thread_alive"]
    assert ops.charges and all(charge > 0 for charge in ops.charges)


def test_journal_writer_failure_and_resource_staleness_are_visible(tmp_path, monkeypatch):
    ops = Ops(tmp_path)
    watch = monitoring.CapacityWatch(snapshot)
    watch.start()
    watch.wait_ready()
    journal = monitoring.AsyncJournal(tmp_path / "monitor", {}, ops, watch)
    journal.append(1024, 10 * 2**30)
    journal._last_sample = time.monotonic() - 2.01
    with pytest.raises(TimeoutError, match="original two-second"):
        journal.ensure_healthy()
    journal.close()
    watch.close()
    assert journal.summary()["status"] == "FAIL"
    assert not journal.summary()["thread_alive"]


def test_slow_writer_is_independent_of_sampling_but_still_has_a_bound(tmp_path, monkeypatch):
    clock, entered, release = Clock(), threading.Event(), threading.Event()
    monkeypatch.setattr(monitoring.time, "monotonic", clock)
    ops = Ops(tmp_path)
    original_charge = ops.check_capacity

    def charge(size=0):
        entered.set()
        release.wait(1)
        original_charge(size)

    ops.check_capacity = charge
    watch = monitoring.CapacityWatch(snapshot, clock=clock)
    watch.start()
    watch.wait_ready()
    journal = monitoring.AsyncJournal(tmp_path / "monitor", {}, ops, watch)
    try:
        journal.append(1024, 10 * 2**30)
        journal.flush()
        assert entered.wait(1)
        clock.now = 1.0
        journal.append(1024, 10 * 2**30)
        assert journal.sequence == 2
        clock.now = 2.01
        with pytest.raises(TimeoutError, match="journal write"):
            journal.ensure_healthy()
    finally:
        release.set()
        journal.close()
        watch.close()
    assert journal.summary()["status"] == "FAIL" and not journal.summary()["thread_alive"]


def test_existing_native_backend_and_unchanged_audit_are_composed(tmp_path, monkeypatch):
    ops = Ops(tmp_path)
    budget_before = monitoring.native_monitor.p2_native.WindowBudget

    def native(command, root, cutoff, maximum, factory, writer):
        assert command == ["synthetic"] and maximum == 10
        journal = factory(root / "monitor", dict(pid=123, created_ticks="456"))
        for _ in range(5):
            journal.append(1024, 10 * 2**30)
        writer(root / "monitor_result.json", dict(status="PASS", synthetic=True))
        return dict(exit_code=0, synthetic=True)

    monkeypatch.setattr(monitoring, "_native_run", native)
    adapter = monitoring.make_monitor(ops, readonly_capacity=snapshot)
    root = tmp_path / "unit"
    result = adapter.run(["synthetic"], root, time.time() + 30, 10)
    assert result["exit_code"] == 0
    assert monitoring.native_monitor.p2_native.WindowBudget is budget_before
    accepted = adapter.audit(root)
    assert accepted["samples"] == 5 and accepted["backend_threads_exited"]
    proof = json.loads((root / monitoring.PROOF).read_text())
    assert proof["capacity"]["updates_original_size_cache"] is False
    assert proof["journal"]["pending_segments"] == 0
    proof["capacity"]["maximum_success_age"] = 30.01
    (root / monitoring.PROOF).write_text(json.dumps(proof))
    with pytest.raises(ValueError, match="freshness"):
        adapter.audit(root)


def test_second_scan_exception_has_precise_fault_identity():
    calls = 0

    def scanner():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("synthetic second scan marker")
        return snapshot()

    watch = monitoring.CapacityWatch(scanner, refresh_after=0.005)
    watch.start()
    watch.wait_ready()
    assert watch.thread.join(1) is None
    with pytest.raises(RuntimeError, match="synthetic second scan marker"):
        watch.ensure_healthy()
    watch.close()
    proof = watch.summary()
    assert proof["fault"]["kind"] == "SCANNER_EXCEPTION"
    assert proof["fault"]["exception_type"] == "OSError" and proof["fault"]["attempt"] == 2
    assert not proof["thread_alive"]


def test_capacity_trip_reaches_the_existing_native_window_budget(tmp_path, monkeypatch):
    ops = Ops(tmp_path)
    checked = []

    def native(command, root, cutoff, maximum, factory, writer):
        journal = factory(root / "monitor", {})
        journal.append(1024, 10 * 2**30)
        lease = monitoring.p2_native.WindowBudget(cutoff, maximum)
        journal.capacity._fail("synthetic native-budget trip", exception_type="OSError")
        with pytest.raises(RuntimeError, match="native-budget trip"):
            lease.check()
        checked.append(True)
        return dict(exit_code=0)

    monkeypatch.setattr(monitoring, "_native_run", native)
    adapter = monitoring.make_monitor(ops, readonly_capacity=snapshot)
    with pytest.raises(RuntimeError, match="failed closed"):
        adapter.run(["synthetic"], tmp_path / "unit", time.time() + 30, 10)
    assert checked == [True]
    with pytest.raises(FileExistsError, match="unrecorded unit root"):
        adapter.run(["synthetic"], tmp_path / "unit", time.time() + 30, 10)


@pytest.mark.parametrize("boundary", ["capacity", "disk_free", "ample"])
def test_shared_write_reservation_covers_capacity_check_and_actual_write(boundary):
    class RacingOps:
        used = 0
        free = 100 if boundary == "ample" else 10
        active = 0
        maximum_active = 0
        writes = 0

        def guard(self):
            pass

        def check_capacity(self, size):
            used, free = self.used, self.free
            # Match disk queries releasing the GIL before the cache is charged.
            time.sleep(0.02)
            if boundary == "capacity" and used + size > 10:
                raise OSError("synthetic combined capacity cap")
            if boundary == "disk_free" and free < size:
                raise OSError("synthetic projected disk reserve")
            self.used = used + size

        def write(self):
            self.active += 1
            self.maximum_active = max(self.maximum_active, self.active)
            try:
                free = self.free
                # A precheck-only lock lets the other writer reuse this free space.
                time.sleep(0.02)
                self.free = free - 6
                self.writes += 1
                return "committed"
            finally:
                self.active -= 1

    ops, barrier, outcomes = RacingOps(), threading.Barrier(3), []
    reserve = monitoring.WriteReservation(ops)

    def writer():
        barrier.wait()
        try:
            outcomes.append(reserve.write(6, ops.write))
        except OSError:
            outcomes.append("refused")

    threads = [threading.Thread(target=writer) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join(1)
        assert not thread.is_alive()
    expected_writes = 2 if boundary == "ample" else 1
    assert sorted(outcomes) == (
        ["committed", "committed"] if boundary == "ample" else ["committed", "refused"]
    )
    assert ops.used == 6 * expected_writes
    assert ops.free == (100 if boundary == "ample" else 10) - 6 * expected_writes
    assert ops.writes == expected_writes and ops.maximum_active == 1
