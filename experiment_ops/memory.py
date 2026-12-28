"""RAM decisions for a single experiment controller. No I/O, timers or dispatch."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

GIB = 1 << 30
QUARTER = GIB // 4
RESERVE = 4 * GIB
DRAIN_AT = RESERVE + GIB // 2
RECHECK_SECONDS = 30
ALERT_SECONDS = 600
PRESSURE_SECONDS = 5
STABLE_SECONDS = 120
COOLDOWN_SECONDS = 300


def _count(value: int, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("expected integer bytes or count within range")
    return value


def tier_floor(workers: int) -> int:
    """Return the candidate's minimum, before enforcing its measured peak."""
    k = _count(workers, 1)
    if k == 1:
        return 6 * GIB
    if k <= 3:
        return 8 * GIB
    if k <= 5:
        return 10 * GIB
    return 12 * GIB


def startup_bytes(peak_bytes: int, *, workers: int) -> int:
    """Round only the measured cold tree peak, never the available RAM."""
    peak = _count(peak_bytes, 1)
    rounded = ((peak + QUARTER - 1) // QUARTER) * QUARTER
    return max(tier_floor(workers), rounded + RESERVE)


@dataclass(frozen=True)
class Peak:
    """One validated observation. Profile identifies phase, load and frozen environment."""

    profile: str
    workers: int
    tree_bytes: int


@dataclass(frozen=True)
class Admission:
    """Zero workers always forbids dispatch. Missing evidence needs qualification."""

    workers: int
    reason: Literal["ready", "wait", "unqualified", "missing-sample"]
    thresholds: tuple[tuple[int, int], ...]
    alert: bool


def select_tier(
    profile: str,
    preferred: Sequence[int],
    peaks: Iterable[Peak],
    available_bytes: int | None,
    *,
    waiting_seconds: int = 0,
) -> Admission:
    """Pick the first qualified tier that fits the cold minimum, including the final check.

    The controller supplies only eligible, verified worker counts in throughput order.
    It retains ownership of deadlines, foreground pauses and non-memory checks.
    """
    if not profile.strip() or len(set(preferred)) != len(preferred):
        raise ValueError("missing profile or duplicate worker counts")
    _count(waiting_seconds)
    by_workers: dict[int, int] = {}
    for row in peaks:
        if row.profile == profile and row.workers in preferred:
            k = _count(row.workers, 1)
            by_workers[k] = max(by_workers.get(k, 0), _count(row.tree_bytes, 1))
    thresholds = tuple(
        (k, startup_bytes(by_workers[k], workers=k))
        for k in preferred
        if _count(k, 1) in by_workers
    )
    if not thresholds:
        return Admission(0, "unqualified", (), True)
    if available_bytes is None:
        return Admission(0, "missing-sample", thresholds, True)
    free = _count(available_bytes)
    for workers, floor in thresholds:
        if free >= floor:
            return Admission(workers, "ready", thresholds, False)
    return Admission(0, "wait", thresholds, waiting_seconds >= ALERT_SECONDS)


def running_action(
    available_bytes: int | None, *, extra_bytes: int | None
) -> Literal["stop", "drain", "run"]:
    """At a batch boundary deduct only incremental demand, including saving the unit."""
    if available_bytes is None or _count(available_bytes) < RESERVE:
        return "stop"
    if extra_bytes is None or available_bytes < max(DRAIN_AT, RESERVE + _count(extra_bytes)):
        return "drain"
    return "run"


@dataclass(frozen=True)
class Adjustment:
    """Only 'keep' permits new games. 'verify' permits only read-only receipt checks."""

    action: Literal["keep", "verify", "down", "up", "pause", "stop"]
    candidates: tuple[int, ...] = ()


@dataclass
class PoolMonitor:
    """Observe once a second. Construct a fresh monitor for each new pool.

    Tiers are verified transitions, in order of increasing worker count and
    throughput. Only the owner switches pools, after checkpoint and clean exit.
    """

    workers: int
    tiers: tuple[int, ...]
    started_at: float
    _previous: float = field(init=False)
    _low: float | None = field(default=None, init=False)
    _high: float | None = field(default=None, init=False)
    _first_active: float | None = field(default=None, init=False)
    _verifying: bool = field(default=False, init=False)
    _pending: Adjustment | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not math.isfinite(self.started_at) or self.started_at < 0:
            raise ValueError("monotonic time required")
        _count(self.workers, 1)
        if self.workers not in self.tiers or tuple(sorted(set(self.tiers))) != self.tiers:
            raise ValueError("tiers must increase and include the current pool")
        for k in self.tiers:
            _count(k, 1)
        self._previous = self.started_at

    def observe(
        self,
        now: float,
        available_bytes: int | None,
        *,
        extra_bytes: int | None,
        upgrade_bytes: int | None,
        paused: bool = False,
        verifying_only: bool = False,
    ) -> Adjustment:
        """Use monotonic seconds, current-unit headroom and measured next-tier switch cost.

        Mandatory stops and reductions latch. An upgrade is optional and must
        still be justified by the latest observation at the actual boundary.
        Before the pool is resident, use the verifier's own incremental cost
        and set verifying_only. Recheck cold admission before launching workers.
        """
        if not math.isfinite(now) or now < self._previous:
            raise ValueError("invalid monotonic sample")
        if now - self._previous > 2:
            self._high = self._low = None
        self._previous = now
        status = running_action(available_bytes, extra_bytes=extra_bytes)
        if available_bytes is None or status == "stop":
            self._pending = Adjustment("stop")
        elif paused and (self._pending is None or self._pending.action != "stop"):
            self._pending = Adjustment("pause")
        if self._pending is not None:
            return self._pending
        assert available_bytes is not None
        if verifying_only:
            if self._first_active is not None:
                raise ValueError("a resident pool cannot be reclassified as a verifier")
            self._verifying = True
            if status == "drain":
                self._pending = Adjustment("pause")
                return self._pending
            return Adjustment("verify")
        if self._first_active is None:
            self._first_active = now if self._verifying else self.started_at
        index = self.tiers.index(self.workers)
        lower = self.tiers[:index][::-1]
        if status == "drain":
            self._pending = Adjustment("down", lower)
            return self._pending
        if available_bytes < 5 * GIB and lower:
            self._low = now if self._low is None else self._low
            if now - self._low >= PRESSURE_SECONDS:
                self._pending = Adjustment("down", lower)
                return self._pending
        else:
            self._low = None
        if (
            index + 1 < len(self.tiers)
            and upgrade_bytes is not None
            and available_bytes >= 5 * GIB + _count(upgrade_bytes)
        ):
            self._high = now if self._high is None else self._high
            if now - self._high >= STABLE_SECONDS and now - self._first_active >= COOLDOWN_SECONDS:
                return Adjustment("up", (self.tiers[index + 1], self.workers, *lower))
        else:
            self._high = None
        return Adjustment("keep")
