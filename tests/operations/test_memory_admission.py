"""RAM-only decisions. These tests never dispatch games or touch experiment ledgers."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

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
    PoolConfig,
    PoolMonitor,
    running_action,
    select_pool,
    select_tier,
    startup_bytes,
    tier_floor,
)

# Raw process tree peaks from DF_1227_0019 (bytes, not rounded display values).
Q01 = 8_390_164_480
P01 = 10_905_546_752
P02 = 6_848_954_368

# DF_1227_0019_R84: proof3/status, rep8401/pools/15/close and rep8402/driver/stdout.
SHORT3 = PoolConfig(3, 1)
LONG3 = PoolConfig(3)
SHORT1 = PoolConfig(1, 1)
REP_PEAKS = (
    Peak("REP", 3, 8_401_993_728),
    Peak("REP", 3, 3_217_035_264, 1),
    Peak("REP", 7, 6_793_842_688),
    Peak("REP", 9, 8_507_723_776),
    Peak("REP", 12, 11_152_654_336),
)
REP_CHOICES = (PoolConfig(12), PoolConfig(9), PoolConfig(7), LONG3, SHORT3, SHORT1)
# DF_1227_0019_R84/extra/gate.json. Keep the earlier choices intact to
# reproduce the original wait separately from the qualified recovery path.
SHORT5 = PoolConfig(5, 1)
QUALIFIED_PEAKS = (
    *REP_PEAKS,
    Peak("REP", 1, 1_476_841_472, 1),
    Peak("REP", 5, 4_911_153_152, 1),
)
QUALIFIED_ORDER = (PoolConfig(12), PoolConfig(9), PoolConfig(7), SHORT5, SHORT3, SHORT1)


def test_night_restart_uses_proven_lifetime_with_no_peak_reset() -> None:
    # Preserve the historical long-pool high water. The same samples now fit one block.
    for free in (8 * GIB, 9_610_432_512, 10_253_008_896, 11_718_852_608, 11_826_892_800):
        for rows in (REP_PEAKS, REP_PEAKS[::-1]):
            assert select_tier("REP", [9, 7, 3], rows, free).reason == "wait"
            gate = select_pool("REP", REP_CHOICES, rows, free, waiting_seconds=600)
            assert gate.choice == SHORT3 and gate.next_step == "start" and not gate.alert
            assert dict(gate.thresholds)[LONG3] == 12 * GIB
            assert dict(gate.thresholds)[SHORT3] == 8 * GIB
            assert SHORT1 not in dict(gate.thresholds)
    assert select_pool("REP", REP_CHOICES, REP_PEAKS, 12 * GIB).choice == PoolConfig(9)
    assert select_pool("REP", REP_CHOICES, REP_PEAKS, 15 * GIB).choice == PoolConfig(12)


def test_recorded_rep8402_wait_trace_no_long_pool_contamination() -> None:
    # 22 consecutive cold minima, in bytes. GPU was above its separate minimum throughout.
    samples = (
        8_309_334_016,
        8_322_793_472,
        8_309_751_808,
        8_509_210_624,
        8_543_670_272,
        8_517_222_400,
        9_610_432_512,
        9_514_156_032,
        10_253_008_896,
        10_298_142_720,
        11_718_852_608,
        11_668_172_800,
        11_742_588_928,
        11_985_227_776,
        11_910_578_176,
        11_826_892_800,
        11_812_114_432,
        11_815_555_072,
        11_793_100_800,
        11_835_834_368,
        11_867_553_792,
        11_806_158_848,
    )
    observed = []
    for i, free in enumerate(samples):
        assert select_tier("REP", [12, 9, 7, 3], REP_PEAKS, free).workers == 0
        gate = select_pool("REP", REP_CHOICES, REP_PEAKS, free, waiting_seconds=10 + i * 30)
        observed.append(gate.next_step)
        assert gate.choice == (SHORT3 if i >= 6 else None)
    assert observed == ["qualify"] * 6 + ["start"] * 16

    # Replay only the cold observations with the newly measured peaks.
    picks = [select_pool("REP", QUALIFIED_ORDER, QUALIFIED_PEAKS, x).choice for x in samples]
    assert picks == [SHORT1] * 6 + [SHORT3] * 4 + [SHORT5] * 12


@pytest.mark.parametrize("workers", [1, 3, 5, 7, 9, 12])
def test_mixed_lifetimes_across_the_entire_ladder(workers: int) -> None:
    tiers = (1, 3, 5, 7, 9, 12)
    order, rows = QUALIFIED_ORDER, QUALIFIED_PEAKS
    cfg = next(c for c in order if c.workers == workers)
    eligible = order[order.index(cfg) :]
    floor = dict(select_pool("REP", order, rows, 0).thresholds)[cfg]
    assert floor == {1: 6, 3: 8, 5: 10, 7: 12, 9: 12, 12: 14.5}[workers] * GIB
    gate = select_pool("REP", eligible, rows, floor)
    assert gate.choice == cfg
    # Both 7 and 9 require 12 GiB. Cold selection prefers 9, but an upgrade
    # from 5 may try only 7. A single byte below 12 GiB must drop to 5.
    fallback = {1: 0, 3: 1, 5: 3, 7: 5, 9: 5, 12: 9}[workers]
    below = select_pool("REP", eligible, rows, floor - 1).choice
    assert (below.workers if below else 0) == fallback
    busy = gate.monitor(tiers, 0)
    down = busy.claim_unit(1, DRAIN_AT - 1, extra_bytes=0)
    assert down.action == "down"
    lower = down.cold_choices(cfg, order)
    assert cfg not in lower
    assert select_pool("REP", lower, rows, 6 * GIB).choice == (SHORT1 if workers > 1 else None)
    m = gate.monitor(tiers, 0)
    for t in range(300):
        if t == 0 or (workers <= 5 and t % 60 == 0):
            if t:
                m = m.after_recycle(gate, t)
            assert m.claim_unit(t, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB).action == "keep"
        else:
            tick = m.observe(t, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB)
            assert tick.action == ("recycle" if workers <= 5 else "keep")
    decision = m.observe(300, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB)
    if workers == 12:
        assert decision.action == "keep"
        return
    assert decision.action == "up"
    choices = decision.cold_choices(cfg, order)
    assert choices[0].workers == tiers[tiers.index(workers) + 1]
    assert select_pool("REP", choices, rows, 16 * GIB).choice == choices[0]
    # A failed cold check on the next tier must still admit an affordable pool.
    if workers <= 5:
        assert select_pool("REP", choices, rows, floor).choice == cfg


def test_preflight_exposes_missing_fallbacks_even_if_caller_omitted_them() -> None:
    options = [PoolConfig(9), LONG3]
    ready = select_pool("REP", options, REP_PEAKS, 15 * GIB)
    assert ready.choice == options[0] and ready.missing_fallbacks == (SHORT1, SHORT3)
    blocked = select_pool("REP", options, REP_PEAKS, 11 * GIB)
    assert blocked.choice is None and blocked.next_step == "qualify" and blocked.alert
    assert blocked.missing_fallbacks == (SHORT1, SHORT3)
    allowed = select_pool("REP", [SHORT1], [Peak("REP", 1, GIB, 1)], 6 * GIB)
    assert allowed.choice == SHORT1 and not allowed.missing_fallbacks
    assert select_pool("REP", REP_CHOICES, REP_PEAKS, 10 * GIB).missing_fallbacks == (SHORT1,)


def test_pressure_can_shorten_the_same_worker_tier_without_looping() -> None:
    long = PoolMonitor(3, (1, 3, 7), 0)
    down = long.claim_unit(1, DRAIN_AT - 1, extra_bytes=0)
    eligible = down.cold_choices(LONG3, REP_CHOICES)
    assert eligible == (SHORT3, SHORT1)
    assert select_pool("REP", eligible, REP_PEAKS, 11 * GIB).choice == SHORT3
    assert down.cold_choices(SHORT3, REP_CHOICES) == (SHORT1,)
    assert Adjustment("down").cold_choices(LONG3, REP_CHOICES) == (SHORT3,)
    recycle = Adjustment("recycle", (3, 1))
    assert recycle.cold_choices(SHORT3, REP_CHOICES) == (SHORT3, SHORT1)
    assert Adjustment("stop").cold_choices(LONG3, REP_CHOICES) == ()
    assert Adjustment("pause").cold_choices(LONG3, REP_CHOICES) == ()


def test_real_worker_exit_between_two_bounded_pools() -> None:
    # Exercise process lifetime only, with a synthetic ledger and stable input order.
    ctx = multiprocessing.get_context("spawn")
    done: list[int] = []
    first = select_pool("REP", REP_CHOICES, REP_PEAKS, 11 * GIB)
    monitor = first.monitor((3, 7), 0)
    for batch in range(2):
        if batch:
            fresh = select_pool("REP", REP_CHOICES, REP_PEAKS, 8 * GIB)
            monitor = monitor.after_recycle(fresh, batch * 10)
        assert monitor.claim_unit(batch * 10, 8 * GIB, extra_bytes=GIB).action == "keep"
        existing = set(multiprocessing.active_children())
        with ProcessPoolExecutor(monitor.workers, mp_context=ctx) as pool:
            pid = pool.submit(os.getpid).result(timeout=30)
            children = set(multiprocessing.active_children()) - existing
            assert pid != os.getpid() and any(c.pid == pid for c in children)
            start = len(done)
            done.extend(pool.map(abs, range(start, start + 6), timeout=30))
            assert monitor.claim_unit(batch * 10 + 1, 8 * GIB, extra_bytes=0).action == "recycle"
        assert all(not c.is_alive() and c.exitcode == 0 for c in children)
    assert done == list(range(12))


def test_same_short_pool_can_upgrade_after_many_brief_cycles() -> None:
    gate = select_pool("REP", REP_CHOICES, REP_PEAKS, 10 * GIB)
    m = gate.monitor((3, 7, 9), 0)
    for t in range(300):
        if t % 75 == 0:
            if t:
                old = m
                m = old.after_recycle(gate, t)
                assert old.observe(t, 12 * GIB, extra_bytes=0, upgrade_bytes=GIB).action == "stop"
            assert m.claim_unit(t, 10 * GIB, extra_bytes=0, upgrade_bytes=GIB).action == "keep"
        else:
            assert m.observe(t, 10 * GIB, extra_bytes=0, upgrade_bytes=GIB).action == "recycle"
    assert m.observe(300, 12 * GIB, extra_bytes=0, upgrade_bytes=GIB) == Adjustment("up", (7, 3))
    assert select_pool("REP", [PoolConfig(7), SHORT3], REP_PEAKS, 11 * GIB).choice == SHORT3


def test_cold_handoff_cannot_revive_unfinished_or_blocked_pools() -> None:
    gate = select_pool("REP", REP_CHOICES, REP_PEAKS, 8 * GIB)
    m = gate.monitor((3, 7), 0)
    with pytest.raises(ValueError):
        m.after_recycle(gate, 1)
    assert m.claim_unit(1, 8 * GIB, extra_bytes=0).action == "keep"
    other = select_pool("PPO", [SHORT3], [Peak("PPO", 3, GIB, 1)], 9 * GIB)
    refused = select_pool("REP", REP_CHOICES, REP_PEAKS, 7 * GIB)
    for candidate in (other, refused):
        with pytest.raises(ValueError):
            m.after_recycle(candidate, 2)
    for t in range(2, 299):
        m.observe(t, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB)
    fresh = m.after_recycle(gate, 305)
    assert fresh.claim_unit(305, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB).action == "keep"
    for t in range(306, 425):
        fresh.observe(t, 8 * GIB, extra_bytes=0, upgrade_bytes=GIB)
    assert fresh.observe(425, 8 * GIB, extra_bytes=0, upgrade_bytes=2 * GIB).action == "recycle"
    assert fresh.observe(426, RESERVE, extra_bytes=0, upgrade_bytes=0).action == "down"
    with pytest.raises(ValueError):
        fresh.after_recycle(gate, 427)


def test_short_cannot_be_misused_for_more_work_and_growing_peak_is_kept() -> None:
    rows = [Peak("REP", 3, 4 * GIB, 1), Peak("REP", 3, 4 * GIB + 1, 1)]
    assert select_tier("REP", [3], rows, 22 * GIB).reason == "unqualified"
    assert select_pool("REP", [PoolConfig(3, 2)], rows, 22 * GIB).choice is None
    assert select_pool("PPO", [SHORT3], rows, 22 * GIB).choice is None
    assert select_pool("REP", [SHORT3], rows, 8 * GIB).choice is None
    assert select_pool("REP", [SHORT3], rows, 8 * GIB + QUARTER).choice == SHORT3
    assert select_pool("REP", [SHORT3], REP_PEAKS[:1], 22 * GIB).reason == "unqualified"


def test_bounded_pool_release_and_new_cold_check() -> None:
    gate = select_pool("REP", REP_CHOICES, REP_PEAKS, 8 * GIB)
    monitor = gate.monitor((3, 7, 9, 12), 0)
    for t in range(12):
        assert monitor.observe(t, 8 * GIB, extra_bytes=0, upgrade_bytes=None).action == "keep"
    assert monitor.claim_unit(12, 8 * GIB, extra_bytes=QUARTER).action == "keep"
    # A failed attempt also consumes a slot. Lighter sampling never resets the lease.
    for t in (13, 50, 700):
        assert monitor.claim_unit(t, 16 * GIB, extra_bytes=0).action == "recycle"
    assert monitor.claim_unit(701, RESERVE - 1, extra_bytes=0).action == "stop"
    refused = select_pool("REP", REP_CHOICES, REP_PEAKS, 8 * GIB - 1)
    assert refused.alert and refused.next_step == "qualify"
    with pytest.raises(ValueError):
        refused.monitor((3,), 800)
    qualified = (*REP_PEAKS, Peak("REP", 1, 2 * GIB, 1))
    assert select_pool("REP", REP_CHOICES, qualified, 6 * GIB).choice == SHORT1
    wait = select_pool("REP", REP_CHOICES, qualified, 6 * GIB - 1)
    assert wait.next_step == "resample" and wait.choice is None
    assert select_pool("REP", REP_CHOICES, qualified, 8 * GIB).choice == SHORT3


def test_bounded_pool_respects_pause_and_pressure_before_recycle() -> None:
    cfg = PoolConfig(3, 2)
    gate = select_pool("REP", [cfg], [Peak("REP", 3, 3 * GIB, 2)], 8 * GIB)
    for free, paused, action in (
        (9 * GIB, True, "pause"),
        (DRAIN_AT - 1, False, "down"),
        (None, False, "stop"),
    ):
        m = gate.monitor((1, 3, 7), 0)
        for t in (1, 2):
            assert m.claim_unit(t, 7 * GIB, extra_bytes=GIB).action == "keep"
        assert m.claim_unit(3, free, extra_bytes=QUARTER, paused=paused).action == action


def test_windows_available_and_verified_controller_baseline_are_counted_once() -> None:
    # Windows Available is net of other apps. Only measured resident controller pages
    # common to qualification and the live tree are creditable, never hypothetical frees.
    rows = [Peak("B", 3, 5 * GIB, 1, GIB)]
    for live, required in ((0, 9 * GIB), (QUARTER, 9 * GIB - QUARTER), (2 * GIB, 8 * GIB)):
        assert select_pool("B", [SHORT3], rows, required - 1, controller_bytes=live).choice is None
        assert select_pool("B", [SHORT3], rows, required, controller_bytes=live).choice == SHORT3
    rows.append(Peak("B", 3, 5 * GIB, 1))  # unmeasured baseline, use full tree
    assert select_pool("B", [SHORT3], rows, 8 * GIB, controller_bytes=GIB).choice is None
    assert select_pool("B", [SHORT3], rows, 9 * GIB, controller_bytes=GIB).choice == SHORT3


def test_wait_is_actionable_and_bad_evidence_fails_closed() -> None:
    assert select_pool("REP", REP_CHOICES, REP_PEAKS, None).next_step == "check-sensor"
    assert select_pool("REP", REP_CHOICES, [], 9 * GIB).next_step == "qualify"
    for t in (ALERT_SECONDS, 28_800):
        r = select_pool("REP", REP_CHOICES, REP_PEAKS, 7 * GIB, waiting_seconds=t)
        assert r.next_step == "diagnose" and r.alert and r.choice is None
    with pytest.raises(ValueError):
        PoolConfig(3, 0)
    with pytest.raises(ValueError):
        PoolConfig(3, True)
    with pytest.raises(ValueError):
        select_pool("B", [SHORT3, SHORT3], [], 11 * GIB)
    with pytest.raises(ValueError):
        select_pool("B", [SHORT3], [Peak("B", 3, GIB, 1, GIB)], 9 * GIB)
    with pytest.raises(ValueError):
        select_pool("B", [SHORT3], [], 9 * GIB, controller_bytes=-1)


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
