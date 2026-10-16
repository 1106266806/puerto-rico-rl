"""Restart admission, real failure evidence and native process regression tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from scripts.f41_restart import RUN_SCOPE, diagnostic_budget, guard_root_stage, require_stage
from scripts.stage_f21 import ProtocolViolation


@pytest.mark.parametrize(
    "stage", ["PILOT", "CALIBRATION", "FORMAL", "FORMAL_TRAINING", "DEV", "CONFIRM"]
)
def test_forbidden_production_never_enters_restart(stage):
    with pytest.raises(ProtocolViolation):
        require_stage(RUN_SCOPE, stage)


@pytest.mark.parametrize("g1", [True, -1, 0, float("nan"), float("inf")])
def test_invalid_timing_fails_closed(g1):
    with pytest.raises(ProtocolViolation):
        diagnostic_budget(1.0, g1, 100000.0)


def test_exact_budget_boundary_and_g5_measured_wall():
    value = diagnostic_budget(100.0, 10000.0, 1e6)
    assert value["g5_seconds"] == 12500.0
    total = 5400 + 900 + 12500 + 3600 + 5400 + 900
    assert value["required_seconds"] == total
    assert diagnostic_budget(100.0, 10000.0, 100 + total)["fits"]
    assert not diagnostic_budget(100.0, 10000.0, 100 + total - 0.001)["fits"]


def test_instrument_cannot_be_used_as_production_escape(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"run_kind": "INSTRUMENT"}))
    guard_root_stage(tmp_path, "INSTRUMENT")
    with pytest.raises(ProtocolViolation):
        guard_root_stage(tmp_path, "DEV")


def test_actual_failure_and_teardown_details_flushed(tmp_path):
    module = tmp_path / "test_failure_fixture.py"
    module.write_text(
        "import pytest\n@pytest.fixture\ndef broken():\n yield 1\n"
        ' raise RuntimeError("ACTUAL_TEARDOWN_ERROR")\n'
        'def test_actual(broken):\n assert False, "ACTUAL_ASSERTION"\n'
    )
    log = tmp_path / "events.jsonl"
    env = {
        **os.environ,
        "F41_PYTEST_EVIDENCE": str(log),
        "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(module),
            "-p",
            "tests.training.f41_restart_evidence",
            "--tb=short",
            "-o",
            f"cache_dir={tmp_path / 'cache'}",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert any(
        x["when"] == "call" and x["outcome"] == "failed" and "ACTUAL_ASSERTION" in x["longrepr"]
        for x in rows
    )
    assert any(
        x["when"] == "teardown"
        and x["outcome"] == "failed"
        and "ACTUAL_TEARDOWN_ERROR" in x["longrepr"]
        for x in rows
    )


@pytest.mark.parametrize(
    "model,effort",
    [("gpt-6.1-sol", "high"), ("gpt-6-luna", "xhigh"), ("gpt-6-astra", "xhigh"), (None, None)],
)
def test_model_admission_rejects_other_actual_contexts(model, effort, monkeypatch, tmp_path):
    from scripts import train_stage_f40 as runner

    session = tmp_path / "session.jsonl"
    session.write_text(
        json.dumps({"type": "turn_context", "payload": {"model": model, "effort": effort}}) + "\n"
    )
    monkeypatch.setenv("CODEX_THREAD_ID", "test")
    original = Path.glob
    monkeypatch.setattr(
        Path,
        "glob",
        lambda self, pattern: (
            [session] if str(self).endswith("sessions") else original(self, pattern)
        ),
    )
    with pytest.raises(ProtocolViolation):
        runner.verify_agent_configuration()


def test_model_admission_actual_sol_xhigh(monkeypatch, tmp_path):
    from scripts import train_stage_f40 as runner

    session = tmp_path / "session.jsonl"
    session.write_text(
        json.dumps(
            {
                "type": "turn_context",
                "timestamp": "now",
                "payload": {"model": "gpt-6.1-sol", "effort": "xhigh", "turn_id": "test"},
            }
        )
        + "\n"
    )
    monkeypatch.setenv("CODEX_THREAD_ID", "test")
    original = Path.glob
    monkeypatch.setattr(
        Path,
        "glob",
        lambda self, pattern: (
            [session] if str(self).endswith("sessions") else original(self, pattern)
        ),
    )
    assert runner.verify_agent_configuration()["model"] == "gpt-6.1-sol"


def test_real_job_closes_child_and_native_pid_ticks(tmp_path):
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import JobScope

    job = JobScope()
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(90)"],
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    try:
        identity = native.identity(child.pid)
        assert identity is not None
        job.assign_and_resume(child)
    finally:
        job.close(time.time() + 5)
    child.wait(timeout=5)
    assert native.identity(child.pid) != identity


def test_real_driver_command_records_nonzero_exit(tmp_path, monkeypatch):
    from scripts import f41_night

    monkeypatch.setattr(f41_night, "BASE", tmp_path)
    result = f41_night.log_command(
        [sys.executable, "-c", "print('REAL_COMMAND_FAILURE', flush=True); raise SystemExit(7)"],
        "fixture_failure",
        20,
    )
    assert result == 7
    evidence = json.loads((tmp_path / "fixture_failure_result.json").read_text(encoding="utf-8"))
    assert evidence["exit_code"] == 7
    assert "REAL_COMMAND_FAILURE" in (tmp_path / "fixture_failure.log").read_text(encoding="utf-8")


def test_real_observer_preserves_unknown_driver_exit_and_lock(tmp_path):
    from scripts import training_process_safety as native

    run = tmp_path / "run"
    base = tmp_path / "maintenance"
    run.mkdir()
    base.mkdir()
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(90)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    identity = native.identity(child.pid)
    assert identity is not None
    (run / "implementation_window.json").write_text(
        json.dumps({"engineering_deadline_at": time.time() + 30})
    )
    (base / "external_launch.json").write_text(
        json.dumps({"pid": identity.pid, "created_ticks": identity.created_ticks})
    )
    lock = {"pid": identity.pid, "created_ticks": identity.created_ticks}
    (run / "controller.lock").write_text(json.dumps(lock))
    project = Path(__file__).resolve().parents[2]
    watcher = subprocess.Popen(
        [
            sys.executable,
            str(project / "scripts/f41_restart_watch.py"),
            "--root",
            str(run),
            "--base",
            str(base),
        ],
        cwd=project,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "PYTHONPATH": str(project / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        finish = time.time() + 15
        while not (base / "observer_native.json").exists():
            assert watcher.poll() is None
            assert time.time() < finish
            time.sleep(0.05)
        child.kill()
        child.wait(timeout=5)
        stdout, stderr = watcher.communicate(timeout=20)
        assert watcher.returncode == 125, (stdout, stderr)
        assert (
            json.loads((base / "abnormal_driver_exit.json").read_text(encoding="utf-8"))["status"]
            == "UNKNOWN_EXIT_WITHOUT_SUCCESS_RECEIPT"
        )
        assert (
            json.loads((run / "unknown_exit_controller_lock.json").read_text(encoding="utf-8"))
            == lock
        )
        assert not (run / "controller.lock").exists()
        assert (
            json.loads((run / "failure_delivery.json").read_text(encoding="utf-8"))["safe_to_sleep"]
            is False
        )
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if watcher.poll() is None:
            watcher.kill()
            watcher.wait(timeout=5)


def test_trace_json_roundtrip_preserves_real_replay_and_rejects_event_change():
    from scripts.f39_trace import play_recorded_game, verify_replay
    from scripts.stage_f21 import read_json

    project = Path(__file__).resolve().parents[2]
    seed = read_json(
        project
        / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
        / "engineering_seed_scope/seed_manifest.json"
    )["namespaces"]["G1_REPLAY"]["base"]
    recorded = play_recorded_game(
        seed=seed, focal=0, labels=("R",) * 4, policies={}, deadline_at=time.time() + 60
    )
    trace = json.loads(json.dumps(recorded["trace"]))
    assert verify_replay(trace, time.time() + 60)["status"] == "PASS"
    trace["public_events"][0]["sequence"] = -999
    with pytest.raises(ProtocolViolation):
        verify_replay(trace, time.time() + 60)


def test_native_probe_identifies_reused_pid_without_termination():
    from scripts import training_process_safety as native
    from scripts.f41_restart_watch import inspect_native
    from scripts.training_runtime_safety import ProcessIdentity

    own = native.identity(os.getpid())
    assert own is not None
    assert inspect_native(own)[0] == "MATCHING_ALIVE"
    assert inspect_native(ProcessIdentity(own.pid, own.created_ticks + 1))[0] == "PID_REUSED"
