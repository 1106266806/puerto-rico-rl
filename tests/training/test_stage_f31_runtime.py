"""F30R native supervision, failure-safe controller exit and training equivalence."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from scripts import train_stage_f31 as r
from scripts import training_process_safety as native
from scripts.training_runtime_safety import ProcessIdentity, RuntimeEvidenceError
from tests.training.test_stage_f31_training import instrument_root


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
from scripts import train_stage_f31 as r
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
sys.argv = ["train_stage_f31.py", "--mode", "all", "--root", str(root), "--workers", "4"]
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
