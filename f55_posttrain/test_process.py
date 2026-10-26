"""Real native lifecycle qualification isolated from all scientific namespaces."""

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
from scripts.f41_maintenance import JobScope, _process_handle
from scripts.f55_native import exit_population, probe
from scripts.training_runtime_safety import ProcessIdentity

from f55_posttrain import context as c


def wait(path: Path, seconds: float = 40) -> dict[str, Any]:
    finish = time.monotonic() + seconds
    while not path.exists():
        if time.monotonic() >= finish:
            raise TimeoutError(str(path))
        time.sleep(0.05)
    return c.read(path)


def fixture(case: str = "normal", seconds: float = 3) -> tuple[Path, list[str]]:
    root = c.CONTROL / "development" / ("lifecycle_" + uuid.uuid4().hex[:10])
    root.mkdir(parents=True)
    current = c.authority()
    binding = c.authority_path().parent / "source_binding_manifest.json"
    c.publish(root / "source_binding_manifest.json", c.read(binding))
    value = dict(
        current,
        rehearsal=True,
        rehearsal_config=dict(path=str(root), seconds=seconds, case=case),
    )
    manifest = root / "source_manifest.json"
    c.publish(manifest, value)
    argv = [
        sys.executable,
        "-B",
        str(c.ROOT / "f55_posttrain/bootstrap.py"),
        str(manifest),
        c.sha(manifest),
        "fixture",
    ]
    result = subprocess.run(
        argv,
        cwd=c.ROOT,
        env=c.environment(),
        capture_output=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 0, (
        result.stdout.decode(errors="replace"),
        result.stderr.decode(errors="replace"),
    )
    return root, argv


def finished(root: Path) -> None:
    proof = wait(root / "external_postcheck_result.json")
    assert proof["status"] == "PASS"
    observer = c.read(root / "observer_native.json")
    who = ProcessIdentity(observer["pid"], observer["created_ticks"])
    finish = time.monotonic() + 10
    while probe(who) == "MATCHING_ALIVE":
        if time.monotonic() >= finish:
            raise TimeoutError("observer did not exit")
        time.sleep(0.05)
    population = {
        ProcessIdentity(row["pid"], row["created_ticks"])
        for p in (root / "native").glob("*.json")
        for row in [c.read(p)]
    }
    assert exit_population(population)["survivors"] == []
    assert c.read(root / "driver_external_exit.json")["private_job_all_exited"] is True
    assert not (root / "controller.lock").exists()
    assert c.read(root / "report_receipt.json")["scientific_samples"] == 0


@pytest.mark.parametrize("case", ["normal", "failure", "hang", "foreign"])
def test_real_held_job_lifecycle(case: str) -> None:
    root, _ = fixture(case)
    finished(root)
    binding = c.read(root / "root_job_binding.json")
    assert all(
        binding[key] is True
        for key in (
            "assigned_suspended_before_resume",
            "held_handle_IsProcessInJob",
            "kill_on_close",
        )
    )
    assert (root / "driver_result.json").exists() == (case == "normal")
    assert (root / "driver_failure.json").exists() == (case != "normal")
    assert not (c.RUN / "dev_task_manifest.json").exists()
    assert not (c.CONTROL / "launch_claim.json").exists()


def test_duplicate_launch_preserves_claim() -> None:
    root, argv = fixture()
    finished(root)
    path = root / "launch_claim.json"
    before = path.read_bytes()
    result = subprocess.run(
        argv,
        cwd=c.ROOT,
        env=c.environment(),
        capture_output=True,
        timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode != 0
    assert path.read_bytes() == before


def test_observer_death_reaps_only_its_job() -> None:
    from f55_posttrain.runtime import register

    own = nt.identity(os.getpid())
    assert own is not None
    job = JobScope()
    sibling = subprocess.Popen(
        [sys.executable, "-B", "-c", "import time;time.sleep(45)"],
        cwd=c.ROOT,
        env=c.environment(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    try:
        ticks = nt._ticks(nt._kernel(), _process_handle(sibling))
        assert ticks is not None
        sibling_id = ProcessIdentity(sibling.pid, ticks)
        register(sibling_id, "rehearsal_sibling", own)
        job.assign_and_resume(sibling)
        root, _ = fixture("hang", 12)
        observer = wait(root / "observer_native.json")
        wait(root / "commands/fixture/launch.json")
        nt.terminate(ProcessIdentity(observer["pid"], observer["created_ticks"]), time.time() + 5)
        population = {
            ProcessIdentity(row["pid"], row["created_ticks"])
            for p in (root / "native").glob("*.json")
            for row in [c.read(p)]
        }
        until = time.monotonic() + 10
        while any(probe(who) == "MATCHING_ALIVE" for who in population):
            if time.monotonic() >= until:
                raise TimeoutError("observer private Job descendant survived")
            time.sleep(0.05)
        assert exit_population(population)["survivors"] == []
        from f55_posttrain.runtime import reap_development_locks

        reaped = reap_development_locks(root)
        assert len(reaped) == 1
        assert not (root / "controller.lock").exists()
        preserved = c.read(Path(reaped[0]["receipt"]))
        assert bytes.fromhex(preserved["original_bytes_hex"])
        assert probe(sibling_id) == "MATCHING_ALIVE"
        assert probe(own) == "MATCHING_ALIVE"
    finally:
        job.close(time.time() + 5)
        sibling.wait(timeout=5)
