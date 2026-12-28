"""RAM-only decisions. These tests never dispatch games or touch experiment ledgers."""

import pytest
from experiment_ops.memory import (
    ALERT_SECONDS,
    DRAIN_AT,
    GIB,
    QUARTER,
    RECHECK_SECONDS,
    RESERVE,
    Adjustment,
    Peak,
    PoolMonitor,
    running_action,
    select_tier,
    startup_bytes,
    tier_floor,
)

# Raw process tree peaks from DF_1227_0019 (bytes, not rounded display values).
Q01 = 8_390_164_480
P01 = 10_905_546_752
P02 = 6_848_954_368


def test_recorded_peaks_and_resume() -> None:
    assert RESERVE == 4 * GIB
    assert startup_bytes(Q01, workers=7) == startup_bytes(P02, workers=7) == 12 * GIB
    assert startup_bytes(P01, workers=7) == 14 * GIB + QUARTER
    # Evaluation peak and earlier qualification are not silently applied to training.
    peaks = [Peak("eval", 7, P01), Peak("train", 7, P02), Peak("train", 7, Q01)]
    for available in (12, 14, 15.59):
        result = select_tier("train", [7], peaks, int(available * GIB))
        assert result.workers == 7 and not result.alert
    assert select_tier("eval", [7], peaks, 14 * GIB).workers == 0
    assert select_tier("eval", [7], peaks, int(15.59 * GIB)).workers == 7


def test_same_tier_high_water_and_exact_byte_boundary() -> None:
    peaks = [Peak("B", 7, P01), Peak("B", 7, P02)]
    limit = 14 * GIB + QUARTER
    for rows in (peaks, peaks[::-1]):
        assert select_tier("B", [7], rows, limit - 1).reason == "wait"
        assert select_tier("B", [7], rows, limit).workers == 7
    assert startup_bytes(8 * GIB, workers=7) == 12 * GIB
    assert startup_bytes(8 * GIB + 1, workers=7) == 12 * GIB + QUARTER


def test_high_tier_never_blocks_a_qualified_fallback() -> None:
    rows = [Peak("B", 12, 13 * GIB), Peak("B", 7, P01), Peak("B", 3, 5 * GIB)]
    priority = [12, 9, 7, 3]
    assert select_tier("B", priority, rows, 17 * GIB).workers == 12
    assert select_tier("B", priority, rows, 16 * GIB).workers == 7
    assert select_tier("B", priority, rows, 12 * GIB).workers == 3
    assert select_tier("B", priority, rows, 12 * GIB - 1).workers == 3
    assert select_tier("B", priority, rows, 9 * GIB - 1).workers == 0
    assert select_tier("B", [3, 7], rows, 20 * GIB).workers == 3
    assert select_tier("B", [12], rows, 12 * GIB).workers == 0


@pytest.mark.parametrize(
    ("workers", "minimum"),
    [(1, 6), (2, 8), (3, 8), (4, 10), (5, 10), (6, 12), (7, 12), (9, 12), (12, 12)],
)
def test_start_tiers_have_exact_floors_and_no_peak_discount(workers: int, minimum: int) -> None:
    floor = minimum * GIB
    peak = floor - RESERVE
    assert tier_floor(workers) == floor
    assert startup_bytes(peak, workers=workers) == floor
    assert startup_bytes(peak + 1, workers=workers) == floor + QUARTER
    rows = [Peak("B", workers, peak)]
    assert select_tier("B", [workers], rows, floor - 1).workers == 0
    assert select_tier("B", [workers], rows, floor).workers == workers
    assert select_tier("B", [workers], rows, floor + 1).workers == workers


def test_progressive_fallback_keeps_only_the_qualified_tiers() -> None:
    priority = [7, 5, 3, 1]
    rows = [Peak("B", k, k * GIB) for k in priority]
    for free, expected in [(12, 7), (11, 5), (10, 5), (8, 3), (6, 1), (5, 0)]:
        assert select_tier("B", priority, rows, free * GIB).workers == expected
    assert select_tier("B", [7, 3], rows, 11 * GIB).workers == 3
    assert select_tier("B", [7, 3], rows, 7 * GIB).workers == 0
    assert startup_bytes(5 * GIB + 1, workers=1) == 9 * GIB + QUARTER


def test_wait_escalates_and_rechecks_without_silently_changing_floor() -> None:
    rows = [Peak("A", 7, Q01)]
    assert RECHECK_SECONDS == 30 and ALERT_SECONDS == 600
    for elapsed in (0, 599, 600, 28_800):
        r = select_tier("A", [7], rows, 12 * GIB - 1, waiting_seconds=elapsed)
        assert r.workers == 0 and r.reason == "wait" and r.alert == (elapsed >= 600)
    assert select_tier("A", [7], rows, 12 * GIB, waiting_seconds=28_801).workers == 7


def test_missing_evidence_and_sensor_fail_closed() -> None:
    rows = [Peak("A", 7, Q01)]
    assert select_tier("A", [7], rows, None).reason == "missing-sample"
    for r in [
        select_tier("B", [7], rows, 31 * GIB),
        select_tier("A", [5], rows, 31 * GIB),
        select_tier("A", [], rows, 31 * GIB),
    ]:
        assert r.workers == 0 and r.alert and r.reason == "unqualified"
    assert running_action(None, extra_bytes=0) == "stop"
    assert running_action(15 * GIB, extra_bytes=None) == "drain"


def test_resident_checks_only_incremental_demand() -> None:
    assert DRAIN_AT == 4 * GIB + GIB // 2
    assert running_action(RESERVE - 1, extra_bytes=0) == "stop"
    assert running_action(RESERVE, extra_bytes=0) == "drain"
    assert running_action(DRAIN_AT - 1, extra_bytes=0) == "drain"
    assert running_action(DRAIN_AT, extra_bytes=0) == "run"
    assert running_action(6 * GIB, extra_bytes=2 * GIB) == "run"
    assert running_action(6 * GIB, extra_bytes=2 * GIB + 1) == "drain"


@pytest.mark.parametrize("bad", [False, True, -1, 0, 0.25, float("nan")])
def test_invalid_peak(bad: int) -> None:
    with pytest.raises(ValueError):
        startup_bytes(bad, workers=7)


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        select_tier("", [3], [], 12 * GIB)
    with pytest.raises(ValueError):
        select_tier("B", [7, 7], [], 12 * GIB)
    with pytest.raises(ValueError):
        select_tier("B", [0], [], 12 * GIB)
    with pytest.raises(ValueError):
        select_tier("B", [7], [Peak("B", 7, P01)], -1)
    with pytest.raises(ValueError):
        running_action(10 * GIB, extra_bytes=-1)


def observe(m: PoolMonitor, t: float, free: int) -> Adjustment:
    return m.observe(t, free, extra_bytes=QUARTER, upgrade_bytes=2 * GIB)


def test_foreground_app_uses_ram_then_exits() -> None:
    tiers = (1, 3, 5, 7, 9)
    # Synthetic qualified peaks. A new cold reading is required for every switch.
    rows = [Peak("B", k, k * GIB) for k in tiers]
    busy = PoolMonitor(7, tiers, 0)
    for t in range(5):
        assert observe(busy, t, 5 * GIB - 1).action == "keep"
    down = observe(busy, 5, 5 * GIB - 1)
    assert down == Adjustment("down", (5, 3, 1))
    assert observe(busy, 6, 15 * GIB) == down
    assert select_tier("B", down.candidates, rows, 9 * GIB).workers == 3
    small = PoolMonitor(3, tiers, 10)
    for t in range(10, 310):
        assert observe(small, t, 7 * GIB).action == "keep"
    up = observe(small, 310, 7 * GIB)
    assert up == Adjustment("up", (5, 3, 1))
    assert select_tier("B", up.candidates, rows, 16 * GIB).workers == 5
    assert select_tier("B", up.candidates, rows, 8 * GIB).workers == 3
    assert select_tier("B", up.candidates, rows, 6 * GIB - 1).workers == 0


def test_pressure_and_hard_stop_take_priority_over_upgrades() -> None:
    m = PoolMonitor(5, (1, 3, 5, 7), 0)
    assert observe(m, 0, DRAIN_AT).action == "keep"
    assert observe(m, 1, DRAIN_AT - 1) == Adjustment("down", (3, 1))
    assert observe(m, 1.1, RESERVE - 1) == Adjustment("stop")
    assert observe(m, 2, 12 * GIB).action == "stop"
    low = PoolMonitor(1, (1, 5), 0)
    assert observe(low, 1, RESERVE) == Adjustment("down")
    assert low.observe(2, None, extra_bytes=0, upgrade_bytes=None) == Adjustment("stop")


def test_oscillation_and_sample_gap_do_not_cause_an_upgrade() -> None:
    m = PoolMonitor(3, (1, 3, 7), 0)
    for t in range(300, 419):
        assert observe(m, t, 7 * GIB).action == "keep"
    assert observe(m, 419, 7 * GIB - 1).action == "keep"
    for t in range(420, 539):
        assert observe(m, t, 7 * GIB).action == "keep"
    for t in range(545, 665):
        assert observe(m, t, 7 * GIB).action == "keep"
    assert observe(m, 665, 7 * GIB).action == "up"
    assert observe(m, 666, 7 * GIB - 1).action == "keep"
    assert observe(m, 667, DRAIN_AT - 1) == Adjustment("down", (1,))


def test_user_pause_and_unknown_switch_cost() -> None:
    m = PoolMonitor(3, (3, 5), 0)
    for t in range(340):
        assert m.observe(t, 15 * GIB, extra_bytes=0, upgrade_bytes=None).action == "keep"
    assert m.observe(340, 15 * GIB, extra_bytes=0, upgrade_bytes=0, paused=True).action == "pause"
    assert observe(m, 341, 15 * GIB) == Adjustment("pause")
    assert observe(m, 342, RESERVE - 1) == Adjustment("stop")


def test_tier_and_clock_validation() -> None:
    for tiers in [(1, 5), (3, 1), (3, 3), (0, 3)]:
        with pytest.raises(ValueError):
            PoolMonitor(3, tiers, 0)
    m = PoolMonitor(3, (3,), 10)
    for t in [float("nan"), 9, float("inf")]:
        with pytest.raises(ValueError):
            observe(m, t, 9 * GIB)


def test_verify_history_cannot_request_upgrade_or_consume_pool_cooldown() -> None:
    m = PoolMonitor(3, (1, 3, 7), 0)
    for t in range(1200):
        free = (5 * GIB - 1) if 300 < t < 600 else 16 * GIB
        decision = m.observe(t, free, extra_bytes=QUARTER, upgrade_bytes=GIB, verifying_only=True)
        assert decision == Adjustment("verify")
    # A late change in available RAM requires cold selection again before dispatch.
    peaks = [Peak("B", 7, P01), Peak("B", 3, 4 * GIB)]
    assert select_tier("B", [7, 3], peaks, 9 * GIB).workers == 3
    for t in range(1200, 1500):
        assert observe(m, t, 14 * GIB).action == "keep"
    assert observe(m, 1500, 14 * GIB).action == "up"
    with pytest.raises(ValueError):
        m.observe(1501, 9 * GIB, extra_bytes=0, upgrade_bytes=None, verifying_only=True)


def test_verification_does_not_bypass_safety_checks() -> None:
    for free, pause, expected in (
        (None, False, "stop"),
        (RESERVE - 1, True, "stop"),
        (DRAIN_AT - 1, False, "pause"),
        (12 * GIB, True, "pause"),
    ):
        m = PoolMonitor(1, (1, 3), 0)
        result = m.observe(
            1, free, extra_bytes=0, upgrade_bytes=None, paused=pause, verifying_only=True
        )
        assert result.action == expected
        assert observe(m, 2, 12 * GIB) == result
