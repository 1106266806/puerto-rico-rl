import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from scripts import training_process_safety as native
from scripts.f45_context import ENGINEERING
from scripts.f45_native import exit_population, run_command, snapshot, state
from scripts.f45_protocol import env
from scripts.training_runtime_safety import ProcessIdentity


def test_native_reused_pid_never_is_matching() -> None:
    rows, _ = snapshot()
    own = native.identity(os.getpid())
    assert own is not None
    assert state(own, rows) == "MATCHING_ALIVE"
    reused = ProcessIdentity(own.pid, own.created_ticks + 1)
    assert state(reused, rows) == "PID_REUSED_NATIVE_SNAPSHOT"
    assert exit_population({reused})["status"] == "PASS"


def test_real_stray_worker_refuses_exit_proof() -> None:
    process = subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(30)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    identity = native.identity(process.pid)
    assert identity is not None
    try:
        with pytest.raises(RuntimeError, match="still alive"):
            exit_population({identity})
    finally:
        native.terminate(identity, time.time() + 5)
        process.wait(timeout=5)
    assert exit_population({identity})["status"] == "PASS"


def test_real_two_phase_content_and_writer_descendant_exit() -> None:
    label = "f45_terminal_fixture_" + uuid.uuid4().hex[:8]
    output = ENGINEERING / (label + ".json")
    code = "import subprocess,sys,json,os; from pathlib import Path; child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(2)']); Path(sys.argv[1]).write_text(json.dumps({'status':'CONTENT_VERIFIED_PENDING_EXIT','writer':os.getpid(),'child':child.pid}));"  # noqa: E501
    receipt = run_command([sys.executable, "-c", code, str(output)], label, time.time() + 20, env())
    saved = json.loads(output.read_text())
    assert saved["status"] == "CONTENT_VERIFIED_PENDING_EXIT"
    assert receipt["exit_kind"] == "NATIVE_NORMAL_EXIT" and receipt["returncode"] == 0
    identities = set()
    for p in (ENGINEERING / "native").glob("*.json"):
        row = json.loads(p.read_text())
        if row["pid"] in {saved["writer"], saved["child"]}:
            identities.add(ProcessIdentity(row["pid"], row["created_ticks"]))
    assert any(i.pid == saved["writer"] for i in identities)
    assert exit_population(identities)["status"] == "PASS"


def test_native_worker_deadline_exits_real_process() -> None:
    code = "import time;from scripts.f45_evaluation import OperationDeadline;\nwith OperationDeadline(time.time()+.3):time.sleep(30)"  # noqa: E501
    p = subprocess.Popen(
        [sys.executable, "-c", code], env=env(), creationflags=subprocess.CREATE_NO_WINDOW
    )
    p.wait(timeout=10)
    assert p.returncode == 124


def test_command_timeout_records_failure_and_reaps() -> None:
    label = "f45_timeout_" + uuid.uuid4().hex[:8]
    with pytest.raises(TimeoutError):
        run_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], label, time.time() + 0.5, env()
        )
    receipt = json.loads((ENGINEERING / "commands" / label / "exit.json").read_text())
    assert receipt["exit_kind"] == "ERROR_OR_UNKNOWN"


def test_scoped_exit_proof_and_global_controller_lock(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f45_native as module

    monkeypatch.setattr(module, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(module, "ENGINEERING", tmp_path / "engineering")
    lock = tmp_path / "controller.lock"
    lock.write_text("active outer driver")
    try:
        assert module.exit_population(set())["status"] == "PASS"
        with pytest.raises(RuntimeError, match="lock remains"):
            module.clear()
    finally:
        lock.unlink()
