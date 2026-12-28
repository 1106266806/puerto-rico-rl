"""RAM decisions for a single experiment controller. No I/O, timers or dispatch."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

GIB = 1 << 30
QUARTER = GIB // 4
RESERVE = 4 * GIB
DRAIN_AT = RESERVE + GIB // 2
DEFAULT_START = 12 * GIB
RECHECK_SECONDS = 30
ALERT_SECONDS = 600


def _count(value: int, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("expected integer bytes or count within range")
    return value


def startup_bytes(peak_bytes: int, *, single_e6: bool = False) -> int:
    """Round only the measured cold tree peak, never the available RAM."""
    peak = _count(peak_bytes, 1)
    rounded = ((peak + QUARTER - 1) // QUARTER) * QUARTER
    return max(9 * GIB if single_e6 else DEFAULT_START, rounded + RESERVE)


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
    single_e6: bool = False,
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
        (k, startup_bytes(by_workers[k], single_e6=single_e6 and k == 1))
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
