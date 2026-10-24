"""Actual engineering CLI regressions; no network, science, or quota credential is fabricated."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest
from scripts.f55_context import ENGINEERING, RUN_ROOT
from scripts.f55_protocol import sha
from tests.training.f55_cli_fixture import build_case, execute_case


@pytest.mark.parametrize("case", ["accepted", "push_pending"])
def test_real_admit_cli_success_includes_status_and_bound_receipts(case: str) -> None:
    before = (RUN_ROOT / "formal_admission.json").exists()
    directory, run = build_case(case)
    receipt, output = execute_case(directory, case)
    assert receipt["exit_kind"] == "NATIVE_NORMAL_EXIT" and receipt["returncode"] == 0, output
    assert json.loads(output.strip().splitlines()[-1]) == dict(stage="admit", status="ACCEPTED")
    budget = json.loads((run / "budget.json").read_bytes())
    admission = json.loads((run / "formal_admission.json").read_bytes())
    assert "status" not in budget and budget["fits"] is True
    expected_projection = (
        sum(
            Fraction(2000 + 100 * table + 10 * model + 3, 1000) * (64 if table == 0 else 32)
            for table in range(4)
            for model in range(7)
        )
        / 4
    )
    assert budget["measured"]["projection"] == pytest.approx(float(expected_projection), abs=1e-12)
    assert admission["status"] == "ACCEPTED"
    assert admission["budget_sha256"] == sha(run / "budget.json")
    assert (
        json.loads((run / "phase_schedule.json").read_bytes())["train_finish_at"]
        == budget["leases"]["train"]
    )
    assert admission["quota_observation"]["source"] == "ENGINEERING_DOUBLE_NOT_REAL_API"
    eng = directory / ENGINEERING.relative_to(ENGINEERING.parents[2])
    if case == "push_pending":
        assert (
            json.loads((eng / "source_backup_unavailable.json").read_bytes())["status"]
            == "PUSH_PENDING"
        )
    assert not (run / "formal_result.json").exists()
    assert (RUN_ROOT / "formal_admission.json").exists() == before


def test_original_status_bug_is_reproduced_in_separate_actual_cli_copy() -> None:
    directory, run = build_case("original_bug")
    receipt, output = execute_case(directory, "original_bug")
    assert receipt["returncode"] != 0
    assert "KeyError: 'status'" in output
    assert json.loads((run / "formal_admission.json").read_bytes())["status"] == "ACCEPTED"
    assert not (run / "formal_result.json").exists()


@pytest.mark.parametrize(
    "case, message",
    [
        ("budget_refused", "complete frozen budget does not fit"),
        ("partial_pilot", "full pilot/CAL required"),
        ("wrong_window", "window.window_id"),
        ("wrong_source", "frozen execution source changed"),
        ("quota_unavailable", "ordinary usage unavailable"),
        ("expired", "invalid F55 native deadline"),
    ],
)
def test_real_admit_cli_refusals_never_publish_admission(case: str, message: str) -> None:
    directory, run = build_case(case)
    receipt, output = execute_case(directory, case)
    assert receipt["returncode"] != 0 and message in output, output
    assert '"status": "ACCEPTED"' not in output
    assert not (run / "formal_admission.json").exists()
    assert not (run / "formal_result.json").exists()


def test_duplicate_actual_cli_does_not_overwrite_first_admission_or_budget() -> None:
    directory, run = build_case("accepted")
    first, output = execute_case(directory, "first")
    assert first["returncode"] == 0, output
    before = {
        name: sha(run / name)
        for name in ("budget.json", "formal_admission.json", "phase_schedule.json")
    }
    second, output = execute_case(directory, "duplicate")
    assert second["returncode"] != 0 and "FileExistsError" in output, output
    assert all(sha(run / name) == digest for name, digest in before.items())
    assert not (run / "formal_result.json").exists()


@pytest.mark.parametrize("mode", ["run", "capture", "observer"])
def test_real_suspended_child_registration_failure_is_reaped_before_first_instruction(
    tmp_path: Path,
    monkeypatch,
    mode: str,
) -> None:
    import os
    import subprocess
    import sys
    import time

    from scripts import f55_native as scope
    from scripts import f55_night as night
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import _process_handle
    from scripts.training_runtime_safety import ProcessIdentity

    marker = tmp_path / "MUST_NOT_EXECUTE"
    command = [
        sys.executable,
        "-B",
        "-c",
        "from pathlib import Path;import sys;Path(sys.argv[1]).write_text('ran')",
        str(marker),
    ]
    spawned = []
    original_popen = subprocess.Popen
    original_register = scope.register
    fault = (
        "driver_at_suspended_launch"
        if mode == "observer"
        else ("captured_command" if mode == "capture" else "fault_before_job")
    )

    def popen(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        ticks = native._ticks(native._kernel(), _process_handle(process))
        assert ticks is not None
        spawned.append((process, ProcessIdentity(process.pid, ticks)))
        return process

    def registration(identity, purpose, owner=None):
        if purpose == fault:
            raise RuntimeError("ENGINEERING_FAULT_before_private_job_assignment")
        original_register(identity, purpose, owner)

    monkeypatch.setattr(scope.subprocess, "Popen", popen)
    monkeypatch.setattr(scope, "register", registration)
    monkeypatch.setattr(scope, "ENGINEERING", tmp_path / "native_engineering")
    if mode == "observer":
        monkeypatch.setattr(night, "register", registration)
        monkeypatch.setattr(night, "ENGINEERING", tmp_path / "observer_engineering")
        monkeypatch.setattr(night, "start", lambda mode, flags: popen(command, creationflags=flags))
        assert night.observer() == 1
        failure = json.loads((night.ENGINEERING / "observer_failure.json").read_bytes())
        assert "ENGINEERING_FAULT" in failure["error"]
    else:
        with pytest.raises(RuntimeError, match="ENGINEERING_FAULT"):
            if mode == "run":
                scope.run_command(command, fault, time.time() + 30, dict(os.environ))
            else:
                scope.capture_command(command, 30, dict(os.environ))
    assert len(spawned) == 1
    process, identity = spawned[0]
    assert process.returncode == 124
    assert native._kernel().WaitForSingleObject(_process_handle(process), 0) == 0
    assert not marker.exists()
    host, proof = scope.snapshot()
    assert proof["host_System_PID4_visible"] and proof["self_crosscheck_GetProcessTimes"]
    assert scope.state(identity, host) != "MATCHING_ALIVE"
    original_register(identity, "external_failed_child_exit_evidence")


@pytest.mark.parametrize("outcome", ["signal", "timeout", "unknown"])
def test_held_child_termination_race_requires_actual_signal(monkeypatch, outcome: str) -> None:
    import ctypes
    import subprocess
    import sys
    import time

    from scripts import f55_native as scope
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import JobScope, _process_handle

    job = JobScope()
    child = subprocess.Popen(
        [sys.executable, "-B", "-c", "pass"],
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    invoked = False
    try:
        job.assign_and_resume(child)
        assert child.wait(timeout=10) == 0
        kernel = native._kernel()
        handle = _process_handle(child)
        assert kernel.WaitForSingleObject(handle, 0) == 0
        waits = []
        terminations = []

        class ExitSignalBoundary:
            def WaitForSingleObject(self, observed_handle, milliseconds):
                assert observed_handle == handle
                waits.append(milliseconds)
                if len(waits) == 1 or outcome == "timeout":
                    return 0x102
                if outcome == "unknown":
                    ctypes.set_last_error(6)
                    return 0xFFFFFFFF
                return kernel.WaitForSingleObject(observed_handle, milliseconds)

            def TerminateProcess(self, observed_handle, code):
                assert observed_handle == handle and code == 124
                terminations.append(code)
                ctypes.set_last_error(5)
                return 0

        monkeypatch.setattr(scope.native, "_kernel", lambda: ExitSignalBoundary())
        invoked = True
        if outcome == "signal":
            scope.close_owned_process(job, child, time.time() + 3)
        else:
            with pytest.raises(OSError) as error:
                scope.close_owned_process(job, child, time.time() + 3)
            assert error.value.winerror == (5 if outcome == "timeout" else 6)
        assert len(terminations) == 1
        assert len(waits) == 2 and waits[0] == 0 and 0 < waits[1] <= 3000
        assert kernel.WaitForSingleObject(handle, 0) == 0 and child.returncode == 0
    finally:
        if not invoked:
            job.close(time.time() + 5)
        child.wait(timeout=5)
