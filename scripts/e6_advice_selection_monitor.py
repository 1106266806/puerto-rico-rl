"""Bounded asynchronous capacity reconciliation around the existing native Job.

The scientific worker and its per-write capacity checks are unchanged. Slow
directory scans and fsync calls never run on the resource sampling thread.
"""

from __future__ import annotations

import copy
import hashlib
import os
import queue
import stat
import threading
import time
import types
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from experiment_ops.core import encoded, publish, read

from scripts import generalist_monitor, p2_native
from scripts import p2_diag_monitor as native_monitor

CAPACITY_CAP = 16 * 2**30
REFRESH_AFTER = 15.0
SCAN_TIMEOUT = 10.0
MAX_SNAPSHOT_AGE = 30.0
MAX_RESOURCE_GAP = 2.0
MAX_DURABILITY_LAG = 2.0
PROOF = "async_monitor.json"
_RUN_LOCK = threading.Lock()


class WriteReservation:
    """Keep the original capacity check and its actual write in one critical section."""

    def __init__(self, ops: Any) -> None:
        self.ops = ops
        self.lock = threading.Lock()

    def write[T](self, size: int, action: Callable[[], T]) -> T:
        with self.lock:
            self.ops.guard()
            self.ops.check_capacity(size)
            return action()


def readonly_capacity(ops: Any) -> dict[str, Any]:
    """Reconcile logical sizes without changing the original capacity cache."""
    roots = ((Path(ops.PRIMARY), Path(ops.CONTROL)), (Path(ops.BACKUP),))
    # Atomic publication may rename a pending file between enumeration and stat.
    # Retry the complete inventory; never silently omit an observed missing file.
    for attempt in range(3):
        sizes, counts = [0, 0], [0, 0]
        try:
            for side, group in enumerate(roots):
                for root in group:
                    if not root.is_dir():
                        raise OSError(f"Required capacity root is unavailable: {root}")
                    directories = [root]
                    while directories:
                        with os.scandir(directories.pop()) as entries:
                            for entry in entries:
                                info = entry.stat(follow_symlinks=False)
                                if stat.S_ISLNK(info.st_mode) or (
                                    getattr(info, "st_file_attributes", 0)
                                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                                ):
                                    raise OSError("Capacity inventory encountered a reparse entry")
                                if stat.S_ISDIR(info.st_mode):
                                    directories.append(Path(entry.path))
                                elif stat.S_ISREG(info.st_mode):
                                    sizes[side] += info.st_size
                                    counts[side] += 1
            return dict(logical_bytes=sizes, file_counts=counts, inventory_attempts=attempt + 1)
        except FileNotFoundError:
            if attempt == 2:
                raise OSError(
                    "Capacity inventory could not stabilize across atomic publication"
                ) from None
    raise AssertionError("Unreachable capacity inventory state")


class CapacityWatch:
    """A read-only scanner whose timeout and freshness are checked externally."""

    def __init__(
        self,
        scanner: Callable[[], dict[str, Any]],
        *,
        clock: Callable[[], float] = time.monotonic,
        refresh_after: float = REFRESH_AFTER,
        scan_timeout: float = SCAN_TIMEOUT,
        max_age: float = MAX_SNAPSHOT_AGE,
    ) -> None:
        self.scanner, self.clock = scanner, clock
        self.refresh_after, self.scan_timeout, self.max_age = refresh_after, scan_timeout, max_age
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._loop, name="e6-capacity-inventory", daemon=True)
        self.error: str | None = None
        self.started: float | None = None
        self.last_success: float | None = None
        self.maximum_age = 0.0
        self.history: list[dict[str, Any]] = []
        self.attempts: list[dict[str, Any]] = []
        self.fault: dict[str, Any] | None = None
        self.shutdown_seconds: float | None = None

    def _fail(self, message: str, kind: str = "SCANNER_EXCEPTION", **fields: Any) -> None:
        with self.lock:
            if self.error is None:
                self.error = message
                self.fault = dict(
                    kind=kind,
                    message=message,
                    at=self.clock(),
                    attempt=len(self.attempts),
                    **fields,
                )
        self.ready.set()

    def _loop(self) -> None:
        attempt: dict[str, Any] | None = None
        try:
            while not self.stop.is_set():
                started = self.clock()
                with self.lock:
                    self.started = started
                    attempt = dict(
                        attempt=len(self.attempts) + 1, started=started, status="RUNNING"
                    )
                    self.attempts.append(attempt)
                result = self.scanner()
                finished = self.clock()
                sizes = result.get("logical_bytes")
                if (
                    not isinstance(sizes, (list, tuple))
                    or len(sizes) != 2
                    or any(
                        type(value) is not int or not 0 <= value <= CAPACITY_CAP for value in sizes
                    )
                ):
                    raise OSError(
                        "Read-only capacity reconciliation exceeded the frozen logical cap"
                    )
                if finished - started > self.scan_timeout:
                    raise TimeoutError("Background capacity scan exceeded its ten-second bound")
                with self.lock:
                    attempt.update(finished=finished, **result)
                    if self.error is not None:
                        attempt["status"] = "FINISHED_AFTER_TRIP"
                        return
                    attempt["status"] = "PASS"
                    self.last_success = finished
                    self.started = None
                    self.history.append(dict(started=started, finished=finished, **result))
                self.ready.set()
                self.stop.wait(self.refresh_after)
        except BaseException as error:
            with self.lock:
                if attempt is not None:
                    attempt.update(
                        status="FAIL",
                        finished=self.clock(),
                        exception_type=type(error).__name__,
                        error=str(error),
                    )
            self._fail(f"{type(error).__name__}: {error}", exception_type=type(error).__name__)

    def start(self) -> None:
        self.thread.start()

    def wait_ready(self) -> None:
        started = self.clock()
        while not self.ready.wait(0.025):
            self.ensure_healthy(require_success=False)
            if self.clock() - started > self.scan_timeout:
                self._fail("Initial capacity scan exceeded its ten-second bound", "SCAN_TIMEOUT")
                self.ensure_healthy(require_success=False)
        self.ensure_healthy()

    def ensure_healthy(self, require_success: bool = True) -> None:
        now = self.clock()
        with self.lock:
            error, scan_started, success = self.error, self.started, self.last_success
            if success is not None:
                self.maximum_age = max(self.maximum_age, now - success)
        if error is not None:
            raise RuntimeError("Capacity witness failed: " + error)
        if not self.thread.is_alive():
            self._fail("Capacity scan thread exited unexpectedly", "THREAD_EXIT")
            raise RuntimeError("Capacity scan thread exited unexpectedly")
        if scan_started is not None and now - scan_started > self.scan_timeout:
            self._fail(
                "Capacity scan timeout while the scanner is still pending",
                "SCAN_TIMEOUT",
                scan_elapsed=now - scan_started,
            )
            raise TimeoutError("Capacity scan timeout while the scanner is still pending")
        if success is None:
            if require_success:
                raise RuntimeError("No successful capacity scan has qualified this native child")
        elif now - success > self.max_age:
            self._fail(
                "Successful capacity snapshot became stale",
                "STALE_SNAPSHOT",
                snapshot_age=now - success,
            )
            raise TimeoutError("Successful capacity snapshot became stale")

    def close(self) -> None:
        started = time.monotonic()
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=5.0)
        self.shutdown_seconds = time.monotonic() - started
        if self.thread.is_alive():
            self._fail(
                "Capacity scan thread did not exit within bounded shutdown", "THREAD_SHUTDOWN"
            )

    def summary(self) -> dict[str, Any]:
        with self.lock:
            return dict(
                status="PASS"
                if self.error is None and not self.thread.is_alive() and self.history
                else "FAIL",
                error=self.error,
                thread_alive=self.thread.is_alive(),
                scans=copy.deepcopy(self.history),
                attempts=copy.deepcopy(self.attempts),
                fault=copy.deepcopy(self.fault),
                active_scan_started=self.started,
                last_success=self.last_success,
                shutdown_seconds=self.shutdown_seconds,
                maximum_success_age=self.maximum_age,
                refresh_after=self.refresh_after,
                scan_timeout=self.scan_timeout,
                maximum_snapshot_age=self.max_age,
                updates_original_size_cache=False,
            )


class AsyncJournal(native_monitor.Journal):
    """The original resource observations with a separately bounded durable writer."""

    def __init__(
        self,
        root: Any,
        identity: Any,
        ops: Any,
        capacity: CapacityWatch,
        reservation: WriteReservation | None = None,
    ) -> None:
        super().__init__(root, identity)  # type: ignore[no-untyped-call]  # Frozen witness primitive.
        self.ops, self.capacity = ops, capacity
        self.reservation = reservation if reservation is not None else WriteReservation(ops)
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[int, bytes, str]] = queue.Queue(maxsize=8)
        self._pending_writes: deque[tuple[int, float]] = deque()
        self._writer_stop = threading.Event()
        self._writer_error: str | None = None
        self._durable_previous: str | None = None
        self._last_sample: float | None = None
        self._born = time.monotonic()
        self._maximum_resource_age = 0.0
        self._maximum_write_age = 0.0
        self._writer = threading.Thread(
            target=self._write_loop, name="e6-resource-journal", daemon=True
        )
        self._writer.start()

    def _write_loop(self) -> None:
        try:
            while not self._writer_stop.is_set() or not self._queue.empty():
                try:
                    segment, raw, digest = self._queue.get(timeout=0.05)
                except queue.Empty:
                    continue

                def write_segment(raw: bytes = raw) -> None:
                    self.root.mkdir(parents=True, exist_ok=True)
                    with (self.root / "samples.jsonl").open("ab") as stream:
                        stream.write(raw.rstrip(b"\n") + b"\n")
                        stream.flush()
                        os.fsync(stream.fileno())

                self.reservation.write(len(raw), write_segment)
                with self._lock:
                    if not self._pending_writes or self._pending_writes[0][0] != segment:
                        raise RuntimeError("Asynchronous journal segment order changed")
                    write_age = time.monotonic() - self._pending_writes[0][1]
                    self._maximum_write_age = max(self._maximum_write_age, write_age)
                    if write_age > MAX_DURABILITY_LAG:
                        raise TimeoutError(
                            "Durable journal completion exceeded its two-second bound"
                        )
                    self._pending_writes.popleft()
                    self._durable_previous = digest
                self._queue.task_done()
        except BaseException as error:
            with self._lock:
                self._writer_error = f"{type(error).__name__}: {error}"

    def ensure_healthy(self) -> None:
        now = time.monotonic()
        with self._lock:
            error = self._writer_error
            sample_age = now - (self._last_sample if self._last_sample is not None else self._born)
            write_age = now - self._pending_writes[0][1] if self._pending_writes else 0.0
            self._maximum_resource_age = max(self._maximum_resource_age, sample_age)
            self._maximum_write_age = max(self._maximum_write_age, write_age)
        if error is not None:
            raise RuntimeError("Durable journal writer failed: " + error)
        if not self._writer.is_alive():
            raise RuntimeError("Durable journal writer exited unexpectedly")
        if sample_age > MAX_RESOURCE_GAP:
            raise TimeoutError("Resource sampler failed the original two-second bound")
        if write_age > MAX_DURABILITY_LAG:
            raise TimeoutError("Durable journal write exceeded its two-second bound")

    def append(self, rss: int, free: int) -> None:
        self.capacity.ensure_healthy()
        self.ensure_healthy()
        # rss/free have just been measured by the original monitor loop. No slow
        # directory walk or durability operation occurs before this observation.
        with self._lock:
            self._last_sample = time.monotonic()
        super().append(rss, free)  # type: ignore[no-untyped-call]  # Frozen observation format.
        self.ops.guard()

    def flush(self) -> None:
        if not self.pending:
            return
        raw = encoded(dict(previous_sha256=self.previous, samples=self.pending))
        digest = hashlib.sha256(raw).hexdigest()
        with self._lock:
            self._pending_writes.append((self.segment, time.monotonic()))
        try:
            self._queue.put_nowait((self.segment, raw, digest))
        except queue.Full:
            with self._lock:
                self._writer_error = "Durable journal queue exceeded its fixed bound"
            raise RuntimeError("Durable journal queue exceeded its fixed bound") from None
        self.previous = digest
        self.pending = []
        self.segment += 1
        self.last_flush = time.monotonic()

    def close(self) -> None:
        try:
            self.flush()
        finally:
            self._writer_stop.set()
            self._writer.join(timeout=MAX_DURABILITY_LAG + 0.5)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            pending = len(self._pending_writes)
            error = self._writer_error
            durable = self._durable_previous
        clean = (
            not self._writer.is_alive()
            and error is None
            and not pending
            and durable == self.previous
            and bool(self.sequence)
            and self._maximum_resource_age <= MAX_RESOURCE_GAP
            and self._maximum_write_age <= MAX_DURABILITY_LAG
        )
        return dict(
            status="PASS" if clean else "FAIL",
            thread_alive=self._writer.is_alive(),
            error=error,
            pending_segments=pending,
            durable_sha256=durable,
            queued_sha256=self.previous,
            samples=self.sequence,
            maximum_resource_age=self._maximum_resource_age,
            maximum_write_age=self._maximum_write_age,
            maximum_resource_gap=MAX_RESOURCE_GAP,
            maximum_durability_lag=MAX_DURABILITY_LAG,
        )


def _native_run(
    command: Any, root: Any, cutoff: float, maximum: float, factory: Any, writer: Any
) -> Any:
    function = types.FunctionType(
        native_monitor.run.__code__,
        {**vars(native_monitor), "Journal": factory, "publish": writer},
        "e6_async_capacity_native_monitor",
        native_monitor.run.__defaults__,
    )
    return function(command, root, cutoff, maximum)


class MonitorAdapter:
    def __init__(self, ops: Any, scanner: Callable[[], dict[str, Any]]) -> None:
        self.ops, self.scanner = ops, scanner

    def run(self, command: list[str], root: Path, cutoff: float, maximum: float) -> Any:
        root = Path(root)
        if (root / PROOF).exists() or (root / "monitor/samples.jsonl").exists():
            raise FileExistsError("Native monitor evidence requires a new, unrecorded unit root")
        if not _RUN_LOCK.acquire(blocking=False):
            raise RuntimeError("An existing native monitor already owns the WindowBudget binding")
        capacity = CapacityWatch(self.scanner)
        journal: AsyncJournal | None = None
        original_budget = p2_native.WindowBudget
        result, errors = None, []
        reservation = WriteReservation(self.ops)

        def checked_publish(path: Any, value: Any) -> Any:
            return reservation.write(len(encoded(value)), lambda: publish(path, value))

        def factory(path: Any, identity: Any) -> AsyncJournal:
            nonlocal journal
            if journal is not None:
                raise RuntimeError("Native unit attempted to create a second resource journal")
            journal = AsyncJournal(path, identity, self.ops, capacity, reservation)
            return journal

        adapter = self

        class CapacityBudget(original_budget):  # type: ignore[misc, valid-type]  # Existing native hook.
            def check(self) -> None:
                super().check()
                capacity.ensure_healthy()
                adapter.ops.guard()
                if journal is not None:
                    journal.ensure_healthy()

        try:
            self.ops.guard()
            capacity.start()
            capacity.wait_ready()
            vars(p2_native)["WindowBudget"] = CapacityBudget
            try:
                result = _native_run(command, root, cutoff, maximum, factory, checked_publish)
                capacity.ensure_healthy()
                if journal is not None:
                    journal.ensure_healthy()
            except BaseException as error:
                errors.append(f"{type(error).__name__}: {error}")
        except BaseException as error:
            errors.append(f"{type(error).__name__}: {error}")
        finally:
            vars(p2_native)["WindowBudget"] = original_budget
            if journal is not None:
                try:
                    journal.close()
                except BaseException as error:
                    errors.append(f"Journal shutdown {type(error).__name__}: {error}")
            try:
                if capacity.thread.ident is not None:
                    capacity.close()
            except BaseException as error:
                errors.append(f"Capacity shutdown {type(error).__name__}: {error}")
            proof: dict[str, Any] = dict(
                status="PASS" if not errors else "FAIL",
                errors=errors,
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                capacity=capacity.summary(),
                journal=journal.summary() if journal is not None else None,
                original_resource_gap=MAX_RESOURCE_GAP,
                per_write_capacity_check_retained=True,
            )
            if (
                proof["capacity"]["status"] != "PASS"
                or proof["journal"] is None
                or proof["journal"]["status"] != "PASS"
            ):
                proof["status"] = "FAIL"
            try:
                checked_publish(root / PROOF, proof)
            finally:
                _RUN_LOCK.release()
        if proof["status"] != "PASS":
            raise RuntimeError("Bounded native monitor failed closed: " + repr(proof["errors"]))
        return result

    def audit(self, root: Path) -> dict[str, Any]:
        original = generalist_monitor.audit(root)
        proof = read(Path(root) / PROOF)
        if (
            proof["status"] != "PASS"
            or proof["original_resource_gap"] != MAX_RESOURCE_GAP
            or proof["implementation_sha256"]
            != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            or proof["per_write_capacity_check_retained"] is not True
        ):
            raise ValueError("Asynchronous capacity/durability witness did not qualify")
        capacity, journal = proof["capacity"], proof["journal"]
        if (
            capacity["status"] != "PASS"
            or capacity["thread_alive"]
            or capacity["error"] is not None
            or capacity["scan_timeout"] != SCAN_TIMEOUT
            or capacity["refresh_after"] != REFRESH_AFTER
            or capacity["maximum_snapshot_age"] != MAX_SNAPSHOT_AGE
            or capacity["maximum_success_age"] > MAX_SNAPSHOT_AGE
            or capacity["updates_original_size_cache"] is not False
            or not capacity["scans"]
        ):
            raise ValueError("Capacity scan freshness, timeout, cap, or thread closure failed")
        for scan in capacity["scans"]:
            if (
                scan["finished"] - scan["started"] > SCAN_TIMEOUT
                or max(scan["logical_bytes"]) > CAPACITY_CAP
            ):
                raise ValueError(
                    "Capacity scan violated its original logical cap or bounded duration"
                )
        if (
            journal["status"] != "PASS"
            or journal["thread_alive"]
            or journal["error"] is not None
            or journal["pending_segments"]
            or journal["durable_sha256"] != original["sha256"]
            or journal["queued_sha256"] != original["sha256"]
            or journal["samples"] != original["samples"]
            or journal["maximum_resource_age"] > MAX_RESOURCE_GAP
            or journal["maximum_write_age"] > MAX_DURABILITY_LAG
        ):
            raise ValueError("Durable journal, original resource gap, or writer closure failed")
        return original | dict(
            async_capacity="PASS", async_durability="PASS", backend_threads_exited=True
        )


def make_monitor(
    ops: Any, readonly_capacity: Callable[[], dict[str, Any]] | None = None
) -> MonitorAdapter:
    scanner = readonly_capacity if readonly_capacity is not None else lambda: _default_capacity(ops)
    return MonitorAdapter(ops, scanner)


_default_capacity = readonly_capacity
