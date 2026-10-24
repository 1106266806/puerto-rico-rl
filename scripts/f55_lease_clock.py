"""Process-authenticated elapsed budgets; wall-clock rollback never grants more time."""

from __future__ import annotations

import math
import os
import threading
import time
from collections.abc import Mapping
from typing import Any

from scripts import training_process_safety as native
from scripts.f44_evaluation import OperationDeadline

NANOSECONDS = 1_000_000_000
MAX_UNIT_SECONDS = 900


class LeaseTimingError(ValueError):
    """Retain the precise rejected inequality and observed clocks."""

    def __init__(self, reason: str, observation: Mapping[str, Any]):
        self.reason = reason
        self.observation = dict(observation)
        super().__init__("update lease timing rejected: " + reason)


class LeaseClock:
    """Map elapsed time to a nondecreasing UTC floor for this native process.

    Wall time remains an upper-bound stop signal. A rollback cannot make a just
    dispatched lease appear to precede dispatch, or extend its elapsed budget.
    """

    def __init__(self) -> None:
        owner = native.identity(os.getpid())
        if owner is None:
            raise RuntimeError("lease clock native owner unavailable")
        self.owner = owner
        self.anchor_ns = time.monotonic_ns()
        self.anchor_wall = time.time()
        if (
            type(self.anchor_ns) is not int
            or self.anchor_ns <= 0
            or type(self.anchor_wall) not in (int, float)
            or not math.isfinite(self.anchor_wall)
        ):
            raise RuntimeError("native clock anchor unavailable")
        self.last_at = self.anchor_wall
        self.last_ns = self.anchor_ns

    def sample(self) -> dict[str, Any]:
        raw = time.time()
        ticks = time.monotonic_ns()
        if (
            type(raw) not in (int, float)
            or not math.isfinite(raw)
            or type(ticks) is not int
            or ticks < self.last_ns
        ):
            raise RuntimeError("lease clock observation unavailable or monotonic regression")
        projected = max(
            self.anchor_wall + (ticks - self.anchor_ns) / NANOSECONDS,
            self.last_at + (ticks - self.last_ns) / NANOSECONDS,
        )
        now = max(raw, projected)
        self.last_at, self.last_ns = now, ticks
        return dict(
            at=now,
            raw_wall_at=raw,
            monotonic_ns=ticks,
            owner_pid=self.owner.pid,
            owner_created_ticks=self.owner.created_ticks,
            anchor_wall_at=self.anchor_wall,
            anchor_monotonic_ns=self.anchor_ns,
        )

    def diagnostic(self) -> dict[str, Any]:
        """Clock failure must not mask the original worker error."""
        try:
            return {"status": "OBSERVED", **self.sample()}
        except Exception as error:
            return {
                "status": "UNKNOWN",
                "error": repr(error),
                "owner_pid": self.owner.pid,
                "owner_created_ticks": self.owner.created_ticks,
                "last_at": self.last_at,
                "last_monotonic_ns": self.last_ns,
            }

    def issue(self, finish: float) -> dict[str, Any]:
        sample = self.sample()
        end = min(sample["at"] + MAX_UNIT_SECONDS, finish)
        remaining = end - sample["at"]
        if not math.isfinite(end) or remaining <= 0:
            raise LeaseTimingError("phase_or_hard_cutoff_before_dispatch", sample)
        return dict(
            dispatched_at=sample["at"],
            deadline_at=end,
            lease_clock=dict(
                schema="f55_process_monotonic_unit_v1",
                owner_pid=sample["owner_pid"],
                owner_created_ticks=sample["owner_created_ticks"],
                anchor_wall_at=sample["anchor_wall_at"],
                anchor_monotonic_ns=sample["anchor_monotonic_ns"],
                dispatched_monotonic_ns=sample["monotonic_ns"],
                deadline_monotonic_ns=sample["monotonic_ns"]
                + min(MAX_UNIT_SECONDS * NANOSECONDS, int(remaining * NANOSECONDS)),
                raw_wall_dispatched_at=sample["raw_wall_at"],
            ),
        )

    def validate(self, lease: Mapping[str, Any], hard_finish: float) -> dict[str, Any]:
        sample = self.sample()
        try:
            stamp = lease["lease_clock"]
            validate_clock_shape(lease, hard_finish)
            if (
                stamp["owner_pid"] != self.owner.pid
                or stamp["owner_created_ticks"] != self.owner.created_ticks
                or stamp["anchor_wall_at"] != self.anchor_wall
                or stamp["anchor_monotonic_ns"] != self.anchor_ns
            ):
                raise LeaseTimingError("foreign_native_clock_owner_or_anchor", sample)
            if not stamp["dispatched_monotonic_ns"] <= sample["monotonic_ns"]:
                raise LeaseTimingError("monotonic_before_dispatch", sample)
            if sample["monotonic_ns"] >= stamp["deadline_monotonic_ns"]:
                raise LeaseTimingError("elapsed_unit_budget_expired", sample)
            if sample["at"] >= min(lease["deadline_at"], lease["phase_finish_at"], hard_finish):
                raise LeaseTimingError("absolute_or_projected_cutoff_reached", sample)
            return sample
        except LeaseTimingError:
            raise
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise LeaseTimingError("unknown_or_invalid_clock_evidence", sample) from error


def validate_clock_shape(lease: Mapping[str, Any], hard_finish: float) -> None:
    """Validate retained timing evidence without reinterpreting its old expiry."""

    stamp = lease["lease_clock"]
    if stamp["schema"] != "f55_process_monotonic_unit_v1":
        raise ValueError("foreign clock schema")
    for name in (
        "owner_pid",
        "owner_created_ticks",
        "anchor_monotonic_ns",
        "dispatched_monotonic_ns",
        "deadline_monotonic_ns",
    ):
        if type(stamp[name]) is not int or stamp[name] <= 0:
            raise ValueError("unknown integer native/monotonic clock evidence")
    for value in (
        lease["dispatched_at"],
        lease["deadline_at"],
        lease["phase_finish_at"],
        stamp["anchor_wall_at"],
        stamp["raw_wall_dispatched_at"],
        hard_finish,
    ):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("unknown finite clock evidence")
    if not (
        stamp["anchor_monotonic_ns"]
        <= stamp["dispatched_monotonic_ns"]
        < stamp["deadline_monotonic_ns"]
    ):
        raise ValueError("nonpositive or pre-anchor elapsed lease")
    if (
        stamp["deadline_monotonic_ns"] - stamp["dispatched_monotonic_ns"]
        > MAX_UNIT_SECONDS * NANOSECONDS
    ):
        raise ValueError("oversized elapsed lease")
    if not (
        stamp["anchor_wall_at"]
        <= lease["dispatched_at"]
        < lease["deadline_at"]
        <= lease["phase_finish_at"]
        <= hard_finish
    ):
        raise ValueError("invalid absolute lease bounds")
    if lease["deadline_at"] - lease["dispatched_at"] > MAX_UNIT_SECONDS + 0.000001:
        raise ValueError("oversized UTC lease")


_clock: LeaseClock | None = None


def clock() -> LeaseClock:
    global _clock
    if _clock is None:
        _clock = LeaseClock()
    return _clock


def clock_diagnostic() -> dict[str, Any]:
    """Preserve the original failure even if native clock initialization failed."""
    try:
        return clock().diagnostic()
    except Exception as error:
        return {"status": "UNKNOWN", "error": repr(error), "clock_initialized": False}


class UnitDeadline(OperationDeadline):
    """Replace the existing per-unit held-handle watchdog with two clock bounds."""

    def __init__(self, finish: float, monotonic_finish_ns: int) -> None:
        super().__init__(finish)
        self.monotonic_finish_ns = monotonic_finish_ns

    def __enter__(self) -> UnitDeadline:
        def reap() -> None:
            while not self.stop.is_set():
                try:
                    wall, ticks = time.time(), time.monotonic_ns()
                    if not math.isfinite(wall) or type(ticks) is not int:
                        raise RuntimeError("deadline clock unavailable")
                    remaining = min(
                        self.finish - wall,
                        (self.monotonic_finish_ns - ticks) / NANOSECONDS,
                    )
                except Exception:
                    # Unknown clock observations must not disable the held-handle cutoff.
                    self.kernel.TerminateProcess(self.handle, 124)
                    return
                if remaining <= 0:
                    self.kernel.TerminateProcess(self.handle, 124)
                    return
                if self.stop.wait(min(0.05, remaining)):
                    return

        self.thread = threading.Thread(target=reap, daemon=True, name="f55-unit-deadline")
        self.thread.start()
        return self
