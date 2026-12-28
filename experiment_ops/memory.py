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
    """Round only the measured additional cold demand, never the available RAM."""
    peak = _count(peak_bytes, 1)
    rounded = ((peak + QUARTER - 1) // QUARTER) * QUARTER
    return max(tier_floor(workers), rounded + RESERVE)


@dataclass(frozen=True)
class PoolConfig:
    """Maximum dispatched logical units per fresh pool. None is the legacy long pool."""

    workers: int
    max_units: int | None = None

    def __post_init__(self) -> None:
        _count(self.workers, 1)
        if self.max_units is not None:
            _count(self.max_units, 1)


@dataclass(frozen=True)
class Peak:
    """Evidence through exit, bound to one workload, worker count and pool lifetime.

    resident_bytes is the proven retained private baseline of this controller
    included in tree_bytes. Leave zero for unknown baselines and legacy rows.
    """

    profile: str
    workers: int
    tree_bytes: int
    max_units: int | None = None
    resident_bytes: int = 0

    def additional(self, controller_bytes: int) -> int:
        """Only the same controller's verified, still resident baseline is creditable."""
        total = _count(self.tree_bytes, 1)
        retained = _count(self.resident_bytes)
        if retained >= total:
            raise ValueError("controller baseline must be below the full tree peak")
        return total - min(retained, _count(controller_bytes))


Reason = Literal["ready", "wait", "unqualified", "missing-sample"]


@dataclass(frozen=True)
class PoolAdmission:
    """Only a ready choice may create a pool. An alert requests controller intervention."""

    choice: PoolConfig | None
    reason: Reason
    thresholds: tuple[tuple[PoolConfig, int], ...]
    next_step: Literal["start", "resample", "qualify", "diagnose", "check-sensor"]
    profile: str
    missing_fallbacks: tuple[PoolConfig, ...]

    @property
    def alert(self) -> bool:
        return self.next_step not in ("start", "resample")

    def monitor(self, tiers: tuple[int, ...], started_at: float) -> "PoolMonitor":
        """Carry the measured lifetime into the controller's actual dispatch gate."""
        if self.choice is None or self.reason != "ready":
            raise ValueError("pool has no admission")
        return PoolMonitor(
            self.choice.workers, tiers, started_at, self.choice.max_units, self.profile
        )


def select_pool(
    profile: str,
    preferred: Sequence[PoolConfig],
    peaks: Iterable[Peak],
    available_bytes: int | None,
    *,
    controller_bytes: int = 0,
    waiting_seconds: int = 0,
) -> PoolAdmission:
    """Choose in throughput order from qualified lifetimes, including same-size fallbacks.

    available_bytes is the minimum Windows Available over the cold check and
    final sample. Never subtract external programs or add back anticipated releases.
    """
    if not profile.strip() or len(set(preferred)) != len(preferred):
        raise ValueError("missing profile or duplicate pool configurations")
    _count(waiting_seconds)
    _count(controller_bytes)
    demands: dict[PoolConfig, int] = {}
    for row in peaks:
        if row.profile != profile:
            continue
        cfg = PoolConfig(row.workers, row.max_units)
        if cfg in preferred:
            demands[cfg] = max(demands.get(cfg, 0), row.additional(controller_bytes))
    thresholds = tuple(
        (cfg, startup_bytes(demands[cfg], workers=cfg.workers))
        for cfg in preferred
        if cfg in demands
    )
    # An omitted low tier is also a coverage gap. Do not add it to the
    # dispatch list or hold up another qualified pool that fits right now.
    ceiling = max((cfg.workers for cfg in preferred), default=0)
    missing = tuple(
        cfg
        for cfg in (PoolConfig(1, 1), PoolConfig(3, 1))
        if cfg.workers <= ceiling and cfg not in demands
    )
    if not thresholds:
        return PoolAdmission(None, "unqualified", (), "qualify", profile, missing)
    if available_bytes is None:
        return PoolAdmission(None, "missing-sample", thresholds, "check-sensor", profile, missing)
    free = _count(available_bytes)
    for cfg, floor in thresholds:
        if free >= floor:
            return PoolAdmission(cfg, "ready", thresholds, "start", profile, missing)
    if waiting_seconds >= ALERT_SECONDS:
        return PoolAdmission(None, "wait", thresholds, "diagnose", profile, missing)
    # Flag a missing low-cost path immediately. This does not grant a new budget.
    if any(free >= tier_floor(cfg.workers) for cfg in missing):
        return PoolAdmission(None, "wait", thresholds, "qualify", profile, missing)
    return PoolAdmission(None, "wait", thresholds, "resample", profile, missing)


@dataclass(frozen=True)
class Admission:
    """Zero workers always forbids dispatch. Missing evidence needs qualification."""

    workers: int
    reason: Reason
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
    """Legacy unbounded pools only. Never borrow evidence from a limited pool."""
    result = select_pool(
        profile,
        [PoolConfig(k) for k in preferred],
        peaks,
        available_bytes,
        waiting_seconds=waiting_seconds,
    )
    return Admission(
        result.choice.workers if result.choice is not None else 0,
        result.reason,
        tuple((cfg.workers, threshold) for cfg, threshold in result.thresholds),
        # Legacy callers have no bounded-pool support. Keep their wait alarm schedule.
        result.reason not in ("ready", "wait") or result.next_step == "diagnose",
    )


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
    """Only 'keep' from claim_unit permits dispatch. 'recycle' requires a clean exit."""

    action: Literal["keep", "verify", "down", "up", "recycle", "pause", "stop"]
    candidates: tuple[int, ...] = ()

    def cold_choices(
        self, current: PoolConfig, allowed: Sequence[PoolConfig]
    ) -> tuple[PoolConfig, ...]:
        """Filter allowed transitions after exit. Every candidate still needs cold admission."""
        if self.action not in ("down", "recycle", "up"):
            return ()
        choices = []
        for cfg in allowed:
            if cfg.workers == current.workers:
                shorter = cfg.max_units is not None and (
                    current.max_units is None or cfg.max_units < current.max_units
                )
                if shorter or (self.action != "down" and cfg == current):
                    choices.append(cfg)
            elif cfg.workers in self.candidates:
                choices.append(cfg)
        return tuple(choices)


@dataclass
class PoolMonitor:
    """Observe once a second. Construct a fresh monitor for each new pool.

    Tiers are verified transitions, in order of increasing worker count and
    throughput. Only the owner switches pools, after checkpoint and clean exit.
    """

    workers: int
    tiers: tuple[int, ...]
    started_at: float
    max_units: int | None = None
    profile: str = ""
    _claimed: int = field(default=0, init=False)
    _previous: float = field(init=False)
    _low: float | None = field(default=None, init=False)
    _high: float | None = field(default=None, init=False)
    _upgrade_bytes: int | None = field(default=None, init=False)
    _first_active: float | None = field(default=None, init=False)
    _verifying: bool = field(default=False, init=False)
    _pending: Adjustment | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not math.isfinite(self.started_at) or self.started_at < 0:
            raise ValueError("monotonic time required")
        PoolConfig(self.workers, self.max_units)
        if self.workers not in self.tiers or tuple(sorted(set(self.tiers))) != self.tiers:
            raise ValueError("tiers must increase and include the current pool")
        for k in self.tiers:
            _count(k, 1)
        self._previous = self.started_at

    def after_recycle(self, admission: PoolAdmission, now: float) -> "PoolMonitor":
        """After verified exit and fresh admission, continue only the same tier's clocks.

        Sample through teardown and cold checks. A gap discards stability, but
        regular recycling is not itself a failed attempt to raise concurrency.
        """
        if (
            not self.profile
            or self.profile != admission.profile
            or self.max_units is None
            or self._claimed < self.max_units
            or self._pending is not None
            or admission.choice != PoolConfig(self.workers, self.max_units)
            or now < self._previous
        ):
            raise ValueError("not a scheduled same-profile recycle")
        fresh = admission.monitor(self.tiers, now)
        fresh._first_active = self._first_active
        if now - self._previous <= 2:
            fresh._high, fresh._low = self._high, self._low
            fresh._upgrade_bytes = self._upgrade_bytes
            fresh._previous = self._previous
        self._pending = Adjustment("stop")
        return fresh

    def claim_unit(
        self,
        now: float,
        available_bytes: int | None,
        *,
        extra_bytes: int | None,
        upgrade_bytes: int | None = None,
        paused: bool = False,
    ) -> Adjustment:
        """Single owner, under its dispatch lock, once per whole unit including retries.

        A claim consumes pool lifetime even on failure. Scientific receipts
        and budgets are independent and must still be checked by the owner.
        """
        decision = self.observe(
            now,
            available_bytes,
            extra_bytes=extra_bytes,
            upgrade_bytes=upgrade_bytes,
            paused=paused,
        )
        if decision.action == "keep":
            self._claimed += 1
        return decision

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
        if not math.isfinite(now) or now < max(self._previous, self.started_at):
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
        if upgrade_bytes != self._upgrade_bytes:
            self._upgrade_bytes = upgrade_bytes
            self._high = None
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
        if self.max_units is not None and self._claimed >= self.max_units:
            return Adjustment("recycle", (self.workers, *lower))
        return Adjustment("keep")
