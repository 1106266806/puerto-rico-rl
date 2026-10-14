"""Guard scientific choices, tensor integrity, and H initialization before production."""

from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
import pytest
from scripts.f37_curriculum import BalancedTableScheduler
from scripts.f38_audit import compare, independent_confirm, independent_dev
from scripts.f38_statistics import analyze_confirm, dev_method_screen, select_n
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f36_f38 import (
    DEADLINE_AT,
    FAMILIES,
    OLD_TABLES,
    RUN_IDS,
    CandidateScore,
    execution_window,
    score_candidate,
)


def scores() -> dict[str, CandidateScore]:
    return {m: CandidateScore(m, m, 0.1, 0.0, 0.0, 0.0) for m in RUN_IDS}


def test_dual_baseline_and_method_selection() -> None:
    h = scores()
    p = scores()
    h["s0B"] = dataclasses.replace(h["s0B"], overall=0.3)
    assert select_n(RUN_IDS, h, p, True).model_id == "s0B"
    assert select_n(RUN_IDS, h, p, False).model_id == "s0C"
    p["s0B"] = dataclasses.replace(p["s0B"], min_table_first=-0.06)
    assert select_n(RUN_IDS, h, p, True).model_id == "s0C"
    for m in RUN_IDS:
        h[m] = dataclasses.replace(h[m], overall=0.049999999)
    assert select_n(RUN_IDS, h, p, True) is None


def test_nomination_refuses_missing_and_wrong_identity() -> None:
    h = scores()
    p = scores()
    p.pop("s2B")
    with pytest.raises(ProtocolViolation):
        select_n(RUN_IDS, h, p, True)
    p = scores()
    p["s0C"] = dataclasses.replace(p["s0C"], identity="wrong")
    with pytest.raises(ProtocolViolation):
        select_n(RUN_IDS, h, p, True)


@pytest.mark.parametrize("winner", ["N", "H"])
def test_independent_confirmation_all_comparisons(winner: str) -> None:
    ranks = {
        m: np.full((37, 96, 4), v, dtype=float)
        for m, v in [("P", 3), ("H", 2), ("N", 1 if winner == "N" else 2)]
    }
    first = {m: (x == 1).astype(float) for m, x in ranks.items()}
    result = analyze_confirm(ranks, first, {"P": "P", "H": "H", "N": "N"})
    assert result["recommendation_role"] == winner
    assert result["ci_level"] == 1 - 0.05 / 3
    compare(independent_confirm(ranks, first, {"P": "P", "H": "H", "N": "N"}), result)


def test_n_must_beat_h_and_p() -> None:
    ranks = {m: np.full((37, 96, 4), v, dtype=float) for m, v in [("P", 1), ("H", 3), ("N", 2)]}
    first = {m: (x == 1).astype(float) for m, x in ranks.items()}
    assert (
        analyze_confirm(ranks, first, {"P": "P", "H": "H", "N": "N"})["recommendation_role"] == "H"
    )


@pytest.mark.parametrize("fault", ["shape", "nan", "rank", "first", "role"])
def test_confirmation_refuses_corrupt_inputs(fault: str) -> None:
    ranks = {m: np.full((37, 96, 4), 2.0, dtype=float) for m in ("P", "H", "N")}
    first = {m: np.zeros((37, 96, 4)) for m in ranks}
    roles = {"P": "P", "H": "H", "N": "N"}
    if fault == "shape":
        ranks["N"] = ranks["N"][:36]
    elif fault == "nan":
        ranks["N"][0, 0, 0] = np.nan
    elif fault == "rank":
        ranks["N"][0, 0, 0] = 1.5
    elif fault == "first":
        first["N"][0, 0, 0] = 0.5
    else:
        roles.pop("N")
    with pytest.raises(ProtocolViolation):
        analyze_confirm(ranks, first, roles)


def test_method_crossed_audit_uses_32_new_seeds() -> None:
    gain = np.random.default_rng(231).normal(0.04, 0.3, (3, 28, 32))
    compare(independent_dev(gain), dev_method_screen(gain))
    with pytest.raises(ProtocolViolation):
        dev_method_screen(gain[:, :, :16])


def test_scheduler_immediate_counts_and_active_restore() -> None:
    scheduler = BalancedTableScheduler()
    scheduler.next_assignment(0)
    first = scheduler._episode_buckets["0"]
    for _ in range(73):
        scheduler.record_one_sample(0)
    scheduler.next_assignment(1)
    assert scheduler._episode_buckets["1"] != first
    restored = BalancedTableScheduler(scheduler.state_snapshot())
    assert restored.next_assignment(2) == scheduler.next_assignment(2)
    assert restored.state_snapshot() == scheduler.state_snapshot()
    scheduler.complete_episode(0)
    assert scheduler.samples[first] == 73


def test_fixed_absolute_deadline() -> None:
    window = execution_window(DEADLINE_AT - 86400, DEADLINE_AT)
    assert window["delivery_finish_at"] == DEADLINE_AT - 300
    assert window["production_finish_at"] == DEADLINE_AT - 9000
    with pytest.raises(ProtocolViolation):
        execution_window(DEADLINE_AT - 86400, DEADLINE_AT + 1)


def test_score_uses_raw_thresholds_and_table_partition() -> None:
    parent = {t: {"mean_rank": 2.0, "first_place_rate": 0.25} for t in OLD_TABLES}
    cand = {t: {"mean_rank": 1.9, "first_place_rate": 0.25} for t in OLD_TABLES}
    score = score_candidate("s0C", "identity", parent, cand)
    assert score.eligible
    assert tuple(map(len, FAMILIES)) == (13, 9, 6)


def test_real_native_self_deadline(tmp_path: Any) -> None:
    import subprocess
    import sys

    from scripts import training_process_safety as native

    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time;from scripts.f38_native_deadline import arm_native_deadline;"
            "arm_native_deadline(time.time()+.35);time.sleep(20)",
        ]
    )
    identity = native.identity(child.pid)
    assert identity is not None
    assert child.wait(timeout=10) == 124
    assert native.identity(identity.pid) != identity


def test_real_private_job_reaps_worker_after_owner_exit(tmp_path: Any) -> None:
    import json
    import subprocess
    import sys
    import time

    from scripts import training_process_safety as native

    script = tmp_path / "job_owner.py"
    record = tmp_path / "child.json"
    script.write_text(
        """import json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,os.getcwd())
from scripts.f38_maintenance import JobScope
from scripts import training_process_safety as native
job=JobScope()
child=subprocess.Popen(
    [sys.executable,'-c','import time;time.sleep(90)'],
    creationflags=subprocess.CREATE_NO_WINDOW|4)
identity=native.identity(child.pid)
Path(sys.argv[1]).write_text(json.dumps({'pid':identity.pid,'ticks':identity.created_ticks}))
job.assign_and_resume(child)
os._exit(0)
""",
        encoding="utf-8",
    )
    result = subprocess.run([sys.executable, str(script), str(record)], timeout=15)
    assert result.returncode == 0
    row = json.loads(record.read_text())
    finish = time.time() + 5
    while native.identity(row["pid"]) is not None and time.time() < finish:
        time.sleep(0.05)
    actual = native.identity(row["pid"])
    assert actual is None or actual.created_ticks != row["ticks"]


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
def test_budget_refuses_invalid_timings(bad: float) -> None:
    from scripts.stage_f36_f38 import required_seconds

    with pytest.raises(ProtocolViolation):
        required_seconds(bad, 16000.0, [20000.0], [23000.0], 6000.0)


def test_budget_includes_all_reserves_and_historical_maximum() -> None:
    from scripts.stage_f36_f38 import required_seconds

    assert (
        required_seconds(100.0, 16000.0, [20000.0, 19000.0], [23000.0], 6000.0)
        == 1.25 * (16000 + 20000 + 23000) + 2700 + 9000 + 1800 + 5400 + 900
    )


@pytest.mark.parametrize("fault", ["shape", "float", "negative", "range"])
def test_shared_confirmation_draws_are_validated(fault: str) -> None:
    from scripts.f38_statistics import validate_draws

    draws = np.zeros((10000, 96), dtype=np.int64)
    if fault == "shape":
        draws = draws[:99]
    elif fault == "float":
        draws = draws.astype(float)
    elif fault == "negative":
        draws[0, 0] = -1
    else:
        draws[0, 0] = 96
    with pytest.raises(ProtocolViolation):
        validate_draws(draws)
