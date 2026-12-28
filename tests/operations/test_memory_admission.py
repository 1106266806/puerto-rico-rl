"""RAM-only decisions. These tests never dispatch games or touch experiment ledgers."""

import pytest
from experiment_ops.memory import (
    ALERT_SECONDS,
    DEFAULT_START,
    DRAIN_AT,
    GIB,
    QUARTER,
    RECHECK_SECONDS,
    RESERVE,
    Peak,
    running_action,
    select_tier,
    startup_bytes,
)

# Raw process tree peaks from DF_1227_0019 (bytes, not rounded display values).
Q01 = 8_390_164_480
P01 = 10_905_546_752
P02 = 6_848_954_368


def test_recorded_peaks_and_resume() -> None:
    assert RESERVE == 4 * GIB
    assert DEFAULT_START == 12 * GIB
    assert startup_bytes(Q01) == startup_bytes(P02) == 12 * GIB
    assert startup_bytes(P01) == 14 * GIB + QUARTER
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
    assert startup_bytes(8 * GIB) == 12 * GIB
    assert startup_bytes(8 * GIB + 1) == 12 * GIB + QUARTER


def test_high_tier_never_blocks_a_qualified_fallback() -> None:
    rows = [Peak("B", 12, 13 * GIB), Peak("B", 7, P01), Peak("B", 3, 5 * GIB)]
    priority = [12, 9, 7, 3]
    assert select_tier("B", priority, rows, 17 * GIB).workers == 12
    assert select_tier("B", priority, rows, 16 * GIB).workers == 7
    assert select_tier("B", priority, rows, 12 * GIB).workers == 3
    assert select_tier("B", priority, rows, 12 * GIB - 1).workers == 0
    assert select_tier("B", [3, 7], rows, 20 * GIB).workers == 3
    assert select_tier("B", [12], rows, 12 * GIB).workers == 0


def test_single_e6_is_explicit_and_does_not_relax_other_tiers() -> None:
    rows = [Peak("A", k, 5 * GIB) for k in (1, 3)]
    assert select_tier("A", [3, 1], rows, 9 * GIB).workers == 0
    assert select_tier("A", [3, 1], rows, 9 * GIB, single_e6=True).workers == 1
    assert startup_bytes(5 * GIB + 1, single_e6=True) == 9 * GIB + QUARTER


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
        startup_bytes(bad)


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
