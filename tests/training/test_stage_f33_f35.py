"""Selection, accounting, statistics, and native ownership regressions for F33--F35."""

from __future__ import annotations

import copy
import dataclasses
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts.f34_curriculum import BalancedTableScheduler
from scripts.f35_audit import compare, independent_confirm, independent_dev
from scripts.f35_statistics import (
    analyze_confirm,
    confirm_candidate,
    dev_method_screen,
    final_choice,
)
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f33_f35 import (
    DEADLINE_AT,
    FAMILIES,
    OLD_TABLES,
    RUN_IDS,
    CandidateScore,
    choose_candidate,
    execution_window,
    phase_schedule,
    score_candidate,
)


def test_candidate_order_and_all_protection_lines() -> None:
    valid = CandidateScore("a", "x", 0.05, -0.10, -0.25, -0.05)
    assert valid.eligible
    for field in ("overall", "worst_family", "min_table_rank", "min_table_first"):
        assert not dataclasses.replace(valid, **{field: getattr(valid, field) - 0.000001}).eligible
    assert choose_candidate([]) is None
    assert choose_candidate([dataclasses.replace(valid, model_id="b"), valid]) == valid
    better_family = dataclasses.replace(valid, model_id="z", worst_family=0.1)
    assert choose_candidate([valid, better_family]) == better_family
    with pytest.raises(ProtocolViolation):
        choose_candidate([valid, valid])


def test_default_entrypoints_share_the_authorized_bootstrap_directory() -> None:
    from scripts import evaluate_stage_f35, f35_night, train_stage_f34

    # The entrypoints may be authenticated historical modules while this test is new-tree source.
    source_root = Path(train_stage_f34.__file__).resolve().parents[1]
    assert Path(evaluate_stage_f35.__file__).resolve().parents[1] == source_root
    assert Path(f35_night.__file__).resolve().parents[1] == source_root
    expected = source_root / "runs/ppo_baseline/stage_f33_f35_curriculum_confirmation"
    assert train_stage_f34.RUN_ROOT == evaluate_stage_f35.RUN_ROOT == expected
    assert f35_night.runner.RUN_ROOT == expected


def test_candidate_input_rejects_missing_nonfinite_and_bad_family() -> None:
    parent = {t: {"mean_rank": 2.5, "first_place_rate": 0.2} for t in OLD_TABLES}
    candidate = {t: {"mean_rank": 2.4, "first_place_rate": 0.3} for t in OLD_TABLES}
    assert score_candidate("a", "x", parent, candidate).eligible
    del candidate[OLD_TABLES[0]]
    with pytest.raises(ProtocolViolation):
        score_candidate("a", "x", parent, candidate)
    candidate = copy.deepcopy(parent)
    candidate[OLD_TABLES[0]]["mean_rank"] = float("nan")
    with pytest.raises(ProtocolViolation):
        score_candidate("a", "x", parent, candidate)
    with pytest.raises(ProtocolViolation):
        score_candidate("a", "x", parent, parent, families=FAMILIES[::-1])


def test_scheduler_real_samples_drive_next_assignment_and_recover() -> None:
    scheduler = BalancedTableScheduler()
    first = scheduler.next_assignment(0)
    scheduler.record_one_sample(0)
    second = scheduler.next_assignment(1)
    assert first.bucket != second.bucket
    for _ in range(100):
        scheduler.record_one_sample(1)
    restored = BalancedTableScheduler(scheduler.state_snapshot())
    scheduler.complete_episode(0)
    restored.complete_episode(0)
    assert scheduler.next_assignment(2) == restored.next_assignment(2)
    for field in ("next_episode_id", "samples", "active", "details"):
        bad = copy.deepcopy(scheduler.state_snapshot())
        if field == "next_episode_id":
            bad[field] += 1
        elif field == "samples":
            bad[field][OLD_TABLES[0]] = -1
        elif field == "active":
            bad[field]["999"] = OLD_TABLES[0]
        else:
            bad[field]["0"]["seat"] = 3
        with pytest.raises(ProtocolViolation):
            BalancedTableScheduler(bad)


def test_scheduler_full_budget_variable_game_lengths_and_table_seats() -> None:
    scheduler = BalancedTableScheduler()
    active = [scheduler.next_assignment(i) for i in range(4)]
    lengths = [0] * 4
    for sample in range(524288):
        lane = sample % 4
        assignment = active[lane]
        scheduler.record_one_sample(assignment.assignment.episode_id)
        lengths[lane] += 1
        limit = 40 + (OLD_TABLES.index(assignment.bucket) * 17) % 220
        if lengths[lane] == limit:
            scheduler.complete_episode(assignment.assignment.episode_id)
            active[lane] = scheduler.next_assignment(scheduler.next_episode_id)
            lengths[lane] = 0
    assert scheduler.check_endpoint(524288)["status"] == "PASS"
    for table in OLD_TABLES:
        seats = [row["seat"] for row in scheduler.details.values() if row["table"] == table]
        counts = [seats.count(i) for i in range(4)]
        assert max(counts) - min(counts) <= 1
    with pytest.raises(ProtocolViolation):
        scheduler.check_endpoint(524287)


@pytest.mark.parametrize(
    "values,passed",
    [
        ([0.05, 0.05, -0.01], True),
        ([0.2, 0.0, 0.0], False),
        ([0.2, 0.2, -0.11], False),
        ([0.02, 0.02, 0.02], False),
    ],
)
def test_dev_repeat_gates_and_independent_statistics(values: list[float], passed: bool) -> None:
    gain = np.stack([np.full((28, 16), v) for v in values])
    result = dev_method_screen(gain)
    assert result["passed"] == passed
    compare(independent_dev(gain), result)


@pytest.mark.parametrize(
    "hp,np_,nh,expected",
    [
        (False, False, None, "P"),
        (True, False, None, "H"),
        (False, True, None, "N"),
        (True, True, (0.06, 0.01, 0.1), "N"),
        (True, True, (0.04, 0.01, 0.1), "H"),
        (True, True, (0.06, -0.01, 0.1), "H"),
        (True, True, (0.0, 0.0, 0.0), "H"),
    ],
)
def test_final_choice_branches(hp: bool, np_: bool, nh: object, expected: str) -> None:
    assert final_choice(hp, np_, nh) == expected
    with pytest.raises(ProtocolViolation):
        final_choice(True, True)


def test_confirmation_guards_missing_slots_alias_and_independent_audit() -> None:
    rng = np.random.default_rng(16535)
    ranks = {m: rng.uniform(1.5, 3.5, (37, 96, 4)) for m in ("P", "H", "s0C")}
    ranks["H"] = ranks["P"] - 0.10
    first = {m: np.full((37, 96, 4), 0.25) for m in ranks}
    for roles in (
        {"P": "P", "H": "H", "N": "s0C"},
        {"P": "P", "H": "H"},
        {"P": "P", "H": "H", "N": "H"},
        {"P": "P", "H": "P", "N": "H"},
    ):
        result = analyze_confirm(ranks, first, roles)
        compare(independent_confirm(ranks, first, roles), result)
        assert result["missing_alpha_recycled"] is False
    gain, win = np.full((37, 96), 0.1), np.zeros((37, 96))
    assert confirm_candidate(gain, win)["passed"]
    gain[36] = -0.3
    assert not confirm_candidate(gain, win)["passed"]
    with pytest.raises(ProtocolViolation):
        confirm_candidate(gain[:36], win)
    tampered = analyze_confirm(ranks, first, {"P": "P", "H": "H"})
    tampered["candidate_results"]["H"]["overall"][0] += 1e-8
    with pytest.raises(ProtocolViolation):
        compare(independent_confirm(ranks, first, {"P": "P", "H": "H"}), tampered)


def test_eight_six_route_barriers_and_absolute_cutoffs() -> None:
    from scripts.stage_f34 import TARGET_SAMPLES, next_barrier

    assert len(RUN_IDS) == 6
    levels: list[int] = []
    for level in range(65536, TARGET_SAMPLES + 1, 65536):
        assert next_barrier(TARGET_SAMPLES, dict.fromkeys(RUN_IDS, level - 65536), levels) == level
        levels.append(level)
    assert next_barrier(TARGET_SAMPLES, dict.fromkeys(RUN_IDS, TARGET_SAMPLES), levels) is None
    with pytest.raises(ProtocolViolation):
        next_barrier(TARGET_SAMPLES, {**dict.fromkeys(RUN_IDS, 0), "s0B": 131072}, [])
    window = {**execution_window(DEADLINE_AT - 86400, DEADLINE_AT), "window_id": "0001"}
    phases = phase_schedule(window, [1000.0] * 10)
    assert phases["g5_reserve_seconds"] == 12500
    assert window["production_finish_at"] == DEADLINE_AT - 9000
    assert window["compute_finish_at"] == DEADLINE_AT - 3600
    with pytest.raises(ProtocolViolation):
        execution_window(DEADLINE_AT - 86400, DEADLINE_AT + 1)


@pytest.mark.parametrize(
    "finish,has_h,expected",
    [
        (100000, True, "TRAIN_DEV_CONFIRM"),
        (4000, True, "CONFIRM_H"),
        (4000, False, "NO_NEW_CANDIDATE"),
        (100, True, "INSUFFICIENT_BUDGET"),
    ],
)
def test_budget_freezes_once_and_uses_two_model_h_branch(
    tmp_path: Path, monkeypatch: Any, finish: float, has_h: bool, expected: str
) -> None:
    from scripts import train_stage_f34 as runner

    for name in (
        "manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "pilot_summary.json",
    ):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    (tmp_path / "historical_selection.json").write_text(
        json.dumps({"P": {"identity": "p"}, "H": {"identity": "h" if has_h else "p"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(runner, "verify_source", lambda _root: "0" * 64)
    monkeypatch.setattr(runner, "validate_ready", lambda _root: None)
    monkeypatch.setattr(
        runner, "frozen_phase_schedule", lambda _root: {"evaluation_finish_at": finish}
    )
    monkeypatch.setattr(runner.time, "time", lambda: 0.0)
    pilot = {
        "pilot_cycle_seconds": 62.5,
        "training_trial_skipped": False,
        "evaluation_estimates": {"DEV": [1000], "CONFIRM": [3000], "CONFIRM_H": [2000]},
    }
    result = runner.freeze_plan_and_ready(tmp_path, pilot)
    assert result["branch"] == expected
    raw = (tmp_path / "budget.json").read_bytes()
    monkeypatch.setattr(runner.time, "time", lambda: 1000000.0)
    assert runner.freeze_plan_and_ready(tmp_path, pilot) == result
    assert (tmp_path / "budget.json").read_bytes() == raw
    with pytest.raises(ProtocolViolation):
        runner.freeze_plan_and_ready(tmp_path, {**pilot, "pilot_cycle_seconds": 1.0})


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows ownership")
def test_private_job_terminates_real_child() -> None:
    from scripts import training_process_safety as native
    from scripts.f35_maintenance import JobScope
    from scripts.training_runtime_safety import ProcessIdentity

    scope = JobScope()
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    scope.assign_and_resume(child)
    identity = native.identity(child.pid)
    assert isinstance(identity, ProcessIdentity)
    scope.close(time.time() + 5)
    child.wait(timeout=5)
    assert native.identity(child.pid) != identity
