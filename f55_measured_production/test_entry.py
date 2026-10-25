"""Real native lifecycle and unchanged complete-budget regression for the new entry."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from scripts import training_process_safety as nt
from scripts.f55_context import RUN_ROOT, WORKSPACE, read
from scripts.f55_native import exit_population, probe
from scripts.f55_protocol import env, publish, sha
from scripts.training_runtime_safety import ProcessIdentity

from f55_measured_production import policy


def wait(path: Path, seconds: float = 40) -> dict[str, Any]:
    finish = time.monotonic() + seconds
    while not path.exists():
        if time.monotonic() >= finish:
            raise TimeoutError(str(path))
        time.sleep(0.05)
    return dict(read(path))


def fixture(case: str = "normal", seconds: float = 5) -> tuple[Path, dict[str, str], list[str]]:
    root = policy.CONTROL / "development" / ("f_" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    files = {
        p.relative_to(WORKSPACE).as_posix(): sha(p)
        for p in (WORKSPACE / "f55_measured_production").glob("*.py")
    }
    manifest = root / "entry_source.json"
    publish(
        manifest,
        dict(
            protocol="F55S_MEASURED_PRODUCTION01",
            root=str(WORKSPACE),
            files=files,
            qualifications={},
            core_sha256=policy.CORE,
            binding_sha256=policy.BINDING,
        ),
    )
    environment = {
        **env(),
        "F55_PRODUCTION_FIXTURE": str(root),
        "F55_PRODUCTION_FIXTURE_SECONDS": str(seconds),
        "F55_CONT_CASE": case,
    }
    argv = [
        sys.executable,
        "-B",
        str(WORKSPACE / "f55_measured_production/bootstrap.py"),
        str(manifest),
        sha(manifest),
        "launch",
    ]
    result = subprocess.run(
        argv,
        cwd=WORKSPACE,
        env=environment,
        capture_output=True,
        timeout=35,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 0, (
        result.stdout.decode(errors="replace"),
        result.stderr.decode(errors="replace"),
    )
    return root, environment, argv


def finished(root: Path) -> None:
    proof = wait(root / "external_postcheck_result.json")
    assert proof["status"] == "PASS"
    observer = read(root / "observer_native.json")
    identity = ProcessIdentity(observer["pid"], observer["created_ticks"])
    finish = time.monotonic() + 10
    while probe(identity) == "MATCHING_ALIVE":
        if time.monotonic() >= finish:
            raise TimeoutError("observer failed to exit")
        time.sleep(0.05)
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (root / "native").glob("*.json")
        for v in [read(p)]
    }
    assert exit_population(population)["survivors"] == []
    assert read(root / "driver_external_exit.json")["private_job_all_exited"] is True
    assert not (root / "controller.lock").exists()


@pytest.mark.parametrize("case", ["normal", "failure", "hang", "foreign"])
def test_real_held_job_lifecycle(case: str) -> None:
    root, _, _ = fixture(case)
    finished(root)
    binding = read(root / "root_job_binding.json")
    assert all(
        binding[k] is True
        for k in ("assigned_suspended_before_resume", "held_handle_IsProcessInJob", "kill_on_close")
    )
    assert (root / "driver_result.json").exists() == (case == "normal")
    assert (root / "driver_failure.json").exists() == (case != "normal")
    assert not (policy.CONTROL / "launch_claim.json").exists()


def test_duplicate_launch_keeps_original_claim() -> None:
    root, environment, argv = fixture()
    finished(root)
    before = (root / "launch_claim.json").read_bytes()
    result = subprocess.run(
        argv,
        cwd=WORKSPACE,
        env=environment,
        capture_output=True,
        timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode != 0 and b"already claimed" in result.stderr
    assert (root / "launch_claim.json").read_bytes() == before


def test_observer_death_closes_its_private_job_only() -> None:
    root, _, _ = fixture("hang", 15)
    observer = wait(root / "observer_native.json")
    wait(root / "commands/fixture/launch.json")
    who = ProcessIdentity(observer["pid"], observer["created_ticks"])
    nt.terminate(who, time.time() + 5)
    finish = time.monotonic() + 10
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (root / "native").glob("*.json")
        for v in [read(p)]
    }
    while any(probe(i) == "MATCHING_ALIVE" for i in population):
        if time.monotonic() >= finish:
            raise TimeoutError("private Job descendant survived observer")
        time.sleep(0.1)
    assert exit_population(population)["survivors"] == []
    own = nt.identity(os.getpid())
    assert own is not None and probe(own) == "MATCHING_ALIVE"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0, -1, True, "310"])
def test_bad_budget_observations_rejected(bad: Any) -> None:
    with pytest.raises(ValueError):
        policy.budget(1792920000, 1280, bad, 3000, 8056)


def test_shared_budget_keeps_all_work_and_fixed_final_deadline() -> None:
    row = policy.budget(1792920000, 1280, 310, 3000, 8056)
    assert row["fits"]
    assert set(row["durations"]) == set(policy.STAGES)
    assert row["durations"]["train"] == max(8 * 1280, 9570.715) + 900
    assert row["durations"]["dev"] == 1.25 * max(3100, 4200)
    assert row["required_exit_seconds"] == 2700
    assert row["hard_deadline"] == 1792974600
    assert row["remaining_automatic_repair_attempts"] == 0
    assert not policy.budget(policy.WORK_END, 1280, 310, 3000, 8056)["fits"]
    policy.remaining_gate("train", row, row["decided_at"])
    with pytest.raises(TimeoutError):
        policy.remaining_gate("train", row, policy.WORK_END)


def test_complete_CAL_and_all_inherited_qualifications_verified() -> None:
    from scripts.f55_migration import verify_inheritance

    verify_inheritance()
    wall, projection = policy.cal_measurement()
    assert wall > 0 and projection > 0
    assert not (RUN_ROOT / "formal_result.json").exists()
