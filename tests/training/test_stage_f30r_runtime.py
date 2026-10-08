"""F30R native supervision, failure-safe controller exit and training equivalence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from scripts import train_stage_f30r as r
from scripts import training_process_safety as native
from scripts.training_runtime_safety import ProcessIdentity, RuntimeEvidenceError
from tests.training.test_stage_f30r_training import instrument_root, lease, semantic_payload


def test_native_identity_termination_and_reused_pid() -> None:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        owned = native.identity(child.pid)
        assert owned is not None
        with pytest.raises(RuntimeEvidenceError):
            native.terminate(ProcessIdentity(owned.pid, owned.created_ticks + 1), time.time() + 5)
        assert child.poll() is None
        assert native.terminate(owned, time.time() + 5)
        child.wait(timeout=5)
        assert native.identity(child.pid) is None
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


@pytest.mark.parametrize("fail_snapshot", [False, True])
def test_real_controller_pause_without_git_and_supervisor_closure(
    tmp_path: Path, fail_snapshot: bool
) -> None:
    root = instrument_root(tmp_path / "controller")
    code = """
import sys, subprocess
from pathlib import Path
from scripts import train_stage_f30r as r
root = Path(sys.argv[1])
failure = sys.argv[2] == "True"
r.guard_execution_mode = lambda *args: None
r.save_window_budget = lambda *args: {}
def execute(root, workers):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    r.register_process(root, child.pid, "test_direct_owned_child")
    def snapshot(root):
        if failure:
            raise subprocess.CalledProcessError(3221225794, ["git", "show", "historic:file"])
        return {"committed_updates": 0}
    r.progress_snapshot = snapshot
    def forbidden(*args, **kwargs):
        raise AssertionError("Git/subprocess.run is forbidden during closing")
    subprocess.run = forbidden
    raise r.WindowPause("instrument safe drain")
r.run_all = execute
sys.argv = ["train_stage_f30r.py", "--mode", "all", "--root", str(root), "--workers", "4"]
raise SystemExit(r.main())
"""
    logfile = tmp_path / "controller.log"
    with logfile.open("wb") as stream:
        process = subprocess.Popen(
            [sys.executable, "-c", code, str(root), str(fail_snapshot)],
            cwd=r.ROOT,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONPATH": str(r.ROOT / "src"), "PYTHONUTF8": "1"},
        )
        try:
            assert process.wait(timeout=30) == 0, logfile.read_text(errors="replace")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
    finish = time.time() + 15
    closure = root / "windows/0001/closure.json"
    while not closure.exists() and time.time() < finish:
        time.sleep(0.1)
    result = r.read_json(root / "windows/0001/pause_result.json")
    assert result["status"] == ("NEEDS_HANDOFF" if fail_snapshot else "ENGINEERING_CHECKPOINT")
    assert "safe_to_sleep" not in result and result["children_drained"]
    assert r.read_json(closure)["safe_to_sleep"] and not (root / "controller.lock").exists()
    assert not r.reap_registered(root, time.time() + 1)
    with pytest.raises(r.NeedsHandoff, match="closing"):
        with r.exclusive_controller_lock(root):
            pytest.fail("closing window admitted a new controller")


def test_runtime_update_and_snapshot_do_not_probe_git(tmp_path: Path, monkeypatch) -> None:
    root = instrument_root(tmp_path / "no_git")

    def forbidden(*args, **kwargs):
        raise AssertionError("runtime must not probe Git")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "check_output", forbidden)
    runtime = r.build_runtime(root, "s0W", "INSTRUMENT")
    r.execute_one_update(runtime, lease(root, "s0W", 0))
    progress = r.progress_snapshot(root)
    assert progress["cursors"]["FORMAL"]["s0W"] == 0
    payload = r.require_torch().load(
        runtime["store"].committed_checkpoint(), map_location="cpu", weights_only=False
    )
    assert payload["git_worktree_dirty"] is None


@pytest.mark.parametrize("run_id", ["s0U", "s0W"])
def test_new_and_frozen_f30_two_updates_exact(tmp_path: Path, run_id: str) -> None:
    from scripts import train_stage_f30 as old
    from tests.training.test_stage_f30_training import instrument_root as old_root
    from tests.training.test_stage_f30_training import lease as old_lease
    from tests.training.test_stage_f30_training import semantic_payload as old_payload

    before = old_root(tmp_path / "old")
    after = instrument_root(tmp_path / "new")
    old_runtime = old.build_runtime(before, run_id, "INSTRUMENT")
    new_runtime = r.build_runtime(after, run_id, "INSTRUMENT")
    for samples in (0, 2048):
        old.execute_one_update(old_runtime, old_lease(before, run_id, samples))
    # Rebuild fresh after old execution so every stochastic object restores its own RNG.
    new_runtime = r.build_runtime(after, run_id, "INSTRUMENT")
    for samples in (0, 2048):
        r.execute_one_update(new_runtime, lease(after, run_id, samples))
    old_state = old_payload(old_runtime["store"].committed_checkpoint())
    new_state = semantic_payload(new_runtime["store"].committed_checkpoint())
    # This field is an execution namespace, not the environment's role phase.
    # Require the exact intended provenance change, then compare every other field.
    assert old_state["collector_state"]["phase"] == f"stage_f30_instrument_{run_id}"
    assert new_state["collector_state"]["phase"] == f"stage_f30r_instrument_{run_id}"
    new_state["collector_state"]["phase"] = old_state["collector_state"]["phase"]
    assert r._digest(old_state) == r._digest(new_state)


def test_old_f30_remains_frozen_and_seed_bounds_are_new() -> None:
    root = r.ROOT / "runs/ppo_baseline/stage_f30_role_weighted_parent_anchor"
    source = json.loads((root / "source_manifest.json").read_bytes())
    assert all(r.file_sha256(r.ROOT / name) == sha for name, sha in source["files"].items())
    assert r.read_json(root / "execution_status.json")["status"] == "NEEDS_HANDOFF"
    text = Path(r.__file__).read_text(encoding="utf-8")
    assert "range(420_000_000, 420_010_000)" in text


def test_concurrent_native_registration_advisory_purpose(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "registration")
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(r.register_process, root, child.pid, "worker")
            b = pool.submit(r.register_process, root, child.pid, "observer")
            first, second = a.result(timeout=15), b.result(timeout=15)
        assert first["created_ticks"] == second["created_ticks"]
        assert first["owner_created_ticks"] == second["owner_created_ticks"]
    finally:
        child.kill()
        child.wait(timeout=5)


def test_direct_handle_registration_after_fast_exit(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "fast")
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=10)
    record = r.register_direct_process(root, child, "fast_static_check")
    assert record["pid"] == child.pid and record["created_ticks"] > 0
    assert not r.reap_registered(root, time.time() + 1)
