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


@pytest.mark.parametrize("exited", [False, True])
def test_native_termination_denial_rechecks_same_handle(monkeypatch, exited: bool) -> None:
    waits = []
    closed = []

    class Kernel:
        def OpenProcess(self, *_args):
            return 987

        def WaitForSingleObject(self, handle, timeout):
            assert handle == 987
            waits.append(timeout)
            return 0 if exited and len(waits) == 2 else 0x102

        def TerminateProcess(self, handle, _code):
            assert handle == 987
            return False

        def CloseHandle(self, handle):
            closed.append(handle)

    monkeypatch.setattr(native, "_kernel", Kernel)
    monkeypatch.setattr(native, "_ticks", lambda _kernel, handle: 123 if handle == 987 else None)
    monkeypatch.setattr(native.ctypes, "get_last_error", lambda: 5)
    target = ProcessIdentity(987654, 123)
    if exited:
        assert not native.terminate(target, time.time() - 1)
    else:
        with pytest.raises(OSError) as error:
            native.terminate(target, time.time() - 1)
        assert error.value.winerror == 5
    assert waits == [0, 0] and closed == [987]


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


def test_validation_subtree_excludes_live_host_sibling(tmp_path: Path) -> None:
    """A command registry must not acquire a sibling owned by its pytest host."""
    root = instrument_root(tmp_path / "command_scope")
    marker = tmp_path / "grandchild.json"
    sibling = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    command = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import subprocess,sys,time,json; from pathlib import Path; "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
            "Path(sys.argv[1]).write_text(json.dumps(p.pid)); time.sleep(60)",
            str(marker),
        ],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    grandchild = None
    try:
        deadline = time.time() + 15
        while not marker.exists() and time.time() < deadline:
            time.sleep(0.05)
        grandchild = native.identity(json.loads(marker.read_text()))
        assert grandchild is not None
        r.register_direct_process(root, command, "validation/instrument")
        found = r.register_descendants(root, command.pid)
        assert sibling.pid not in found
        assert grandchild.pid in found
        # A registered grandchild remains recoverable after its immediate parent dies.
        command.kill()
        command.wait(timeout=5)
        assert not r.reap_registered(root, time.time() + 5)
        assert native.identity(grandchild.pid) is None
        assert sibling.poll() is None
        # The independent watchdog still deliberately supervises the entire owner tree.
        global_found = r.register_descendants(root, os.getpid(), owner_pid=os.getpid())
        assert sibling.pid in global_found
    finally:
        if grandchild is not None and native.identity(grandchild.pid) == grandchild:
            native.terminate(grandchild, time.time() + 5)
        for process in (command, sibling):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def test_command_scope_rejects_reused_parent_ticks(tmp_path: Path, monkeypatch) -> None:
    root = instrument_root(tmp_path / "reused_scope")
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        record = r.register_direct_process(root, child, "validation/instrument")
        original = native.identity

        def reused(pid):
            if pid == child.pid:
                return ProcessIdentity(pid, record["created_ticks"] + 1)
            return original(pid)

        monkeypatch.setattr(native, "identity", reused)
        with pytest.raises(r.NeedsHandoff, match="matching native ownership"):
            r.register_descendants(root, child.pid)
        assert len(r.registered(root, "0001")) == 1
    finally:
        child.kill()
        child.wait(timeout=5)


def test_resume_refusal_identifies_live_process(tmp_path: Path) -> None:
    from tests.training.test_stage_f30r_training import close_window

    root = instrument_root(tmp_path / "live_refusal")
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        record = r.register_direct_process(root, child, "validation/live_probe")
        close_window(root)  # Deliberately dishonest fixture: the guard must reject it.
        with pytest.raises(
            r.NeedsHandoff, match=f"previous process still alive: pid={child.pid}"
        ) as e:
            r.ensure_window(root, time.time() + 3600, True)
        assert f"created_ticks={record['created_ticks']}" in str(e.value)
        assert "purpose=validation/live_probe" in str(e.value)
        assert not (root / "windows/0002").exists()
        assert child.poll() is None
    finally:
        child.kill()
        child.wait(timeout=5)


def test_real_g5_pause_resume_across_exited_controllers(tmp_path: Path) -> None:
    """Use actual main/lock/watchdog closure, not a synthetic safe-to-sleep receipt."""
    from datetime import UTC, datetime

    root = instrument_root(tmp_path / "real_g5_resume")
    code = """
import sys
from pathlib import Path
from scripts import train_stage_f30r as r
root = Path(sys.argv[1])
r.guard_execution_mode = lambda *args: None
r.save_window_budget = lambda *args: {}
commands = [
    [sys.executable, '-c',
     'from pathlib import Path; import sys; from scripts import train_stage_f30r as r; '
     'r.request_pause(Path(sys.argv[1]))', str(root)],
    [sys.executable, '-c', "print('second complete command')"],
]
r.validation_commands = lambda stage: commands
def execute(root, workers):
    r.run_validation(root, 'G5')
    raise r.WindowPause('instrument complete')
r.run_all = execute
extra = sys.argv[2:]
sys.argv = ['train_stage_f30r.py', '--mode', 'all', '--root', str(root), *extra]
raise SystemExit(r.main())
"""
    first_log = None
    first_log_before = None
    old_window = root / "windows/0001/window.json"
    old_window_before = old_window.read_bytes(), old_window.stat().st_mtime_ns
    for window_id in ("0001", "0002"):
        extra = (
            []
            if window_id == "0001"
            else [
                "--resume-paused",
                "--stop-at",
                datetime.fromtimestamp(time.time() + 3600, UTC).isoformat(),
            ]
        )
        logfile = tmp_path / f"g5_controller_{window_id}.log"
        with logfile.open("wb") as stream:
            process = subprocess.Popen(
                [sys.executable, "-c", code, str(root), *extra],
                cwd=r.ROOT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONPATH": str(r.ROOT / "src"), "PYTHONUTF8": "1"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                assert process.wait(timeout=45) == 0, logfile.read_text(errors="replace")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
        deadline = time.time() + 15
        closure = root / "windows" / window_id / "closure.json"
        while not closure.exists() and time.time() < deadline:
            time.sleep(0.1)
        assert r.read_json(closure)["safe_to_sleep"]
        watchdogs = list((closure.parent / "watchdogs").glob("*.json"))
        while time.time() < deadline and any(
            native.identity(r.read_json(p)["pid"]) is not None for p in watchdogs
        ):
            time.sleep(0.1)
        assert all(native.identity(r.read_json(p)["pid"]) is None for p in watchdogs)
        assert all(native.identity(row["pid"]) is None for row in r.registered(root, window_id))
        assert not (root / "controller.lock").exists()
        if window_id == "0001":
            assert not (root / "validation_g5.json").exists()
            progress = r.read_json(root / "validation_g5_progress.json")
            first_log = Path(progress["results"][0]["log_path"])
            first_log_before = first_log.read_bytes(), first_log.stat().st_mtime_ns
    result = r.read_json(root / "validation_g5.json")
    assert result["status"] == "PASS"
    assert [row["window_id"] for row in result["results"]] == ["0001", "0002"]
    assert first_log is not None
    assert (first_log.read_bytes(), first_log.stat().st_mtime_ns) == first_log_before
    assert (old_window.read_bytes(), old_window.stat().st_mtime_ns) == old_window_before
