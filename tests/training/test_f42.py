"""Regression, independent statistics and actual native-process tests for F42."""

from __future__ import annotations

import json
import os
import struct
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import pytest
from scripts.f42_audit import independent_bootstrap, scalar_metrics
from scripts.f42_context import DEADLINE, ENGINEERING, MODELS, SCOPE, TABLES, require_stage
from scripts.f42_data import validate_task_set
from scripts.f42_native import decode_snapshot, native, probe, run_command, snapshot, state
from scripts.f42_protocol import env, offline_budget
from scripts.f42_statistics import (
    legal_action_metrics,
    legal_greedy,
    seed_cluster_summary,
    shared_draws,
)
from scripts.training_runtime_safety import ProcessIdentity


@pytest.mark.parametrize(
    "stage",
    [
        "PILOT",
        "CALIBRATION",
        "FORMAL",
        "FORMAL_TRAINING",
        "DEV",
        "CONFIRM",
        "DIAGNOSTIC",
        "unexpected",
    ],
)
def test_scope_rejects_production(stage: str) -> None:
    with pytest.raises(ValueError):
        require_stage(SCOPE, stage)


@pytest.mark.parametrize(
    "stage",
    [
        "preflight",
        "source_gate",
        "analyze",
        "g5",
        "audit",
        "deliver",
        "postcheck",
        "status",
        "INSTRUMENT",
    ],
)
def test_scope_accepts_exact_stages(stage: str) -> None:
    require_stage(SCOPE, stage)
    with pytest.raises(ValueError):
        require_stage("wrong", stage)


@pytest.mark.parametrize("bad", [0, -1, True, float("nan"), float("inf"), "10"])
def test_budget_invalid_timing(bad: object) -> None:
    with pytest.raises(ValueError):
        offline_budget(DEADLINE - 50000, bad)  # type: ignore[arg-type]


def test_budget_hard_cutoffs() -> None:
    good = offline_budget(DEADLINE - 30000, 6200)
    assert good["fits"] and good["g5_seconds"] == 9000
    assert not offline_budget(DEADLINE - 10000, 6200)["fits"]
    assert offline_budget(DEADLINE - 50000, 10000)["g5_seconds"] == 12500


@pytest.mark.parametrize("value", [-0.1, 0, 0.1])
def test_cluster_independent_positive_zero_negative(value: float) -> None:
    draws = shared_draws()
    data = np.full((3, 4, 16, 4), value)
    primary = seed_cluster_summary(data, draws)
    audited = independent_bootstrap(data, draws)
    for key in audited:
        np.testing.assert_allclose(primary[key], audited[key], rtol=0, atol=1e-12)
    np.testing.assert_allclose(primary["point"], value)
    assert np.asarray(primary["leave_one_seed_out_sign_flips"]).sum() == 0


def test_cluster_four_seats_and_outlier() -> None:
    delta = np.full((3, 4, 16, 4), -0.1)
    delta[:, :, 0, :] = 2
    result = seed_cluster_summary(delta, shared_draws())
    assert np.asarray(result["point"]).min() > 0
    assert np.asarray(result["leave_one_seed_out"])[:, :, 0].max() < 0
    assert np.asarray(result["leave_one_seed_out_sign_flips"]).min() == 1
    # A seed block is averaged over all seats before resampling.
    delta[:, :, :, 0] = 1
    delta[:, :, :, 1:] = 0
    np.testing.assert_allclose(seed_cluster_summary(delta, shared_draws())["point"], 0.25)


def test_cluster_invalid_shapes_and_draws() -> None:
    with pytest.raises(ValueError):
        seed_cluster_summary(np.zeros((3, 4, 16, 3)), shared_draws())
    bad = shared_draws()
    bad[0, 0] = 16
    with pytest.raises(ValueError):
        seed_cluster_summary(np.zeros((3, 4, 16, 4)), bad)


@pytest.mark.parametrize(
    "ids,h,c",
    [
        ([1, 2], [0.2, 0.8], [0.8, 0.2]),
        ([2, 5], [0.5, 0.5], [0.5, 0.5]),
        ([3], [1], [1]),
        ([1, 2, 3], [0.1, 0.8, 0.1], [0.2, 0.6, 0.2]),
    ],
)
def test_probability_independent(ids: list[int], h: list[float], c: list[float]) -> None:
    a = legal_action_metrics(ids, h, c)
    b = scalar_metrics(ids, h, c)
    for key in b:
        if b[key] is None:
            assert a[key] is None
        elif isinstance(b[key], str):
            assert a[key] == b[key]
        else:
            assert abs(float(a[key]) - float(b[key])) <= 1e-12
    if len(ids) == 1:
        assert a["h_margin"] is None and a["forced_action"]


@pytest.mark.parametrize(
    "ids,h,c",
    [
        ([1, 1], [0.5, 0.5], [0.5, 0.5]),
        ([], [], []),
        ([2, 1], [0.5, 0.5], [0.5, 0.5]),
        ([True], [1], [1]),
        ([1], [0.8], [1]),
        ([1, 2], [float("nan"), 0.5], [0.5, 0.5]),
        ([1, 2], [0.5, 0.5], [0.2]),
        ([1, 2], [-0.1, 1.1], [0.5, 0.5]),
    ],
)
def test_probability_rejects_corruption(ids: list[int], h: list[float], c: list[float]) -> None:
    with pytest.raises(ValueError):
        legal_action_metrics(ids, h, c)


def test_greedy_illegal_placeholder_regression() -> None:
    import torch

    h = torch.tensor([[0.0, -1.6, -0.2]])
    c = torch.tensor([[0.0, -0.2, -1.6]])
    mask = torch.tensor([[False, True, True]])
    assert int(h.exp().argmax()) == int(c.exp().argmax()) == 0
    assert int(legal_greedy(h, mask)) == 2
    assert int(legal_greedy(c, mask)) == 1
    assert int(legal_greedy(torch.zeros((1, 3)), mask)) == 1
    with pytest.raises(ValueError):
        legal_greedy(h, torch.zeros_like(mask))
    with pytest.raises(ValueError):
        legal_greedy(h, mask.float())


def test_greedy_teacher_no_rng_side_effect() -> None:
    import torch

    torch.manual_seed(123)
    state_before = torch.get_rng_state().clone()
    h = torch.tensor([[0.0, -1.6, -0.2]])
    saved = h.clone()
    legal_greedy(h, torch.tensor([[False, True, True]]))
    assert torch.equal(state_before, torch.get_rng_state())
    assert torch.equal(saved, h)
    with pytest.raises(FloatingPointError):
        legal_greedy(torch.tensor([[0.0, float("nan")]]), torch.tensor([[False, True]]))


def test_task_inventory_rejection() -> None:
    good = [
        {"model_id": m, "table_id": t, "seed_index": s}
        for m in MODELS
        for t in TABLES
        for s in range(16)
    ]
    validate_task_set(good)
    for wrong in (good[:-1], [*good[:-1], good[0]], [{**good[0], "model_id": "wrong"}, *good[1:]]):
        with pytest.raises(ValueError):
            validate_task_set(wrong)


def test_native_snapshot_and_pid_reuse() -> None:
    own = native.identity(os.getpid())
    assert own is not None
    rows, evidence = snapshot()
    assert evidence["self_crosscheck_GetProcessTimes"]
    assert state(own, rows) == "MATCHING_ALIVE"
    assert (
        state(ProcessIdentity(own.pid, own.created_ticks - 1), rows) == "PID_REUSED_NATIVE_SNAPSHOT"
    )
    assert state(ProcessIdentity(0x7FFFFFFF, 1), rows) == "ABSENT_NATIVE_SNAPSHOT"
    with pytest.raises(RuntimeError):
        decode_snapshot(b"\0" * 50, 0)
    bad = bytearray(96)
    struct.pack_into("<I", bad, 0, 32)
    with pytest.raises(RuntimeError):
        decode_snapshot(bytes(bad), 0)


def test_native_real_command_exit() -> None:
    label = "unit_exit_" + uuid.uuid4().hex[:10]
    result = run_command(
        [sys.executable, "-c", "print('native-smoke')"], label, time.time() + 30, env()
    )
    assert result["returncode"] == 0 and result["exit_kind"] == "NATIVE_NORMAL_EXIT"
    assert probe(ProcessIdentity(result["pid"], result["created_ticks"])) != "MATCHING_ALIVE"


def test_native_real_command_timeout() -> None:
    label = "unit_timeout_" + uuid.uuid4().hex[:10]
    with pytest.raises(TimeoutError):
        run_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], label, time.time() + 0.8, env()
        )
    launch = json.loads((ENGINEERING / "commands" / label / "launch.json").read_text())
    assert probe(ProcessIdentity(launch["pid"], launch["created_ticks"])) != "MATCHING_ALIVE"


def test_native_real_owner_crash_closes_private_job() -> None:
    import subprocess

    label = "unit_crash_" + uuid.uuid4().hex[:10]
    code = (
        "import threading,os,time,sys;"
        "from scripts.f42_native import run_command;"
        "from scripts.f42_protocol import env;"
        "threading.Timer(1.5,lambda:os._exit(19)).start();"
        f"run_command([sys.executable,'-c','import time;time.sleep(60)'],{label!r},time.time()+20,env())"  # noqa: E501
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        env=env(),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert process.wait(timeout=25) == 19
    launch = json.loads((ENGINEERING / "commands" / label / "launch.json").read_text())
    identity = ProcessIdentity(launch["pid"], launch["created_ticks"])
    until = time.time() + 5
    while probe(identity) == "MATCHING_ALIVE" and time.time() < until:
        time.sleep(0.1)
    assert probe(identity) != "MATCHING_ALIVE"


def test_native_real_self_deadline() -> None:
    import subprocess

    code = "import time;from scripts.f38_native_deadline import arm_native_deadline;arm_native_deadline(time.time()+.5);time.sleep(30)"  # noqa: E501
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        env=env(),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert process.wait(timeout=10) == 124


def test_inherited_controller_refuses_f42_scope() -> None:
    import subprocess

    project = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-m", "scripts.train_stage_f40", "--mode", "all"],
        cwd=project,
        env=env(),
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode != 0
    assert "F42 refuses inherited production/controller entrypoints" in result.stderr


def test_real_supervisor_exit_is_detected() -> None:
    import subprocess

    from scripts.f42_native import require_supervisors

    child = subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(60)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    identity = native.identity(child.pid)
    assert identity is not None
    try:
        require_supervisors([identity])
    finally:
        child.kill()
        child.wait(timeout=5)
    with pytest.raises(RuntimeError):
        require_supervisors([identity])


@pytest.mark.parametrize(
    "model,effort",
    [
        ("gpt-6.1-sol", "high"),
        ("gpt-6-astra", "xhigh"),
        ("gpt-6-luna", "medium"),
        (None, None),
    ],
)
def test_f42_actual_configuration_rejection(model, effort, monkeypatch, tmp_path) -> None:
    from scripts.f42_protocol import agent_configuration

    session = tmp_path / "session.jsonl"
    session.write_text(
        json.dumps(
            {
                "type": "turn_context",
                "timestamp": "now",
                "payload": {"model": model, "effort": effort, "turn_id": "test"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    original = Path.glob
    monkeypatch.setenv("CODEX_THREAD_ID", "test")
    monkeypatch.setattr(
        Path,
        "glob",
        lambda self, pattern: (
            [session] if str(self).endswith("sessions") else original(self, pattern)
        ),
    )
    with pytest.raises(ValueError):
        agent_configuration()


def test_competition_last_group_preserves_ties() -> None:
    from scripts.f42_data import terminal_last_group

    assert terminal_last_group({"players": [{"rank": r} for r in (1, 2, 3, 3)], "terminal_rank": 3})
    assert not terminal_last_group(
        {"players": [{"rank": r} for r in (1, 2, 3, 3)], "terminal_rank": 2}
    )
    assert terminal_last_group({"players": [{"rank": 1} for _ in range(4)], "terminal_rank": 1})
    with pytest.raises(ValueError):
        terminal_last_group({"players": [{"rank": 1}], "terminal_rank": 1})


def test_write_once_publication_is_atomic_and_preserves_original(tmp_path) -> None:
    from scripts.f42_protocol import publish

    path = tmp_path / "receipt.json"
    publish(path, {"value": 1})
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        publish(path, {"value": 2})
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))


def test_independent_audit_rejects_nonfinite_result() -> None:
    from scripts.f42_audit import compare

    with pytest.raises(ValueError):
        compare({"metric": 0.0}, {"metric": float("nan")}, [0], [0.0])
