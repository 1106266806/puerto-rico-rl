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
from scripts.f46_context import ENGINEERING
from scripts.f46_native import exit_population, run_command, snapshot, state
from scripts.f46_protocol import env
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
    label = "f46_terminal_fixture_" + uuid.uuid4().hex[:8]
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
    code = "import time;from scripts.f46_evaluation import OperationDeadline;\nwith OperationDeadline(time.time()+.3):time.sleep(30)"  # noqa: E501
    p = subprocess.Popen(
        [sys.executable, "-c", code], env=env(), creationflags=subprocess.CREATE_NO_WINDOW
    )
    p.wait(timeout=10)
    assert p.returncode == 124


def test_command_timeout_records_failure_and_reaps() -> None:
    label = "f46_timeout_" + uuid.uuid4().hex[:8]
    with pytest.raises(TimeoutError):
        run_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], label, time.time() + 0.5, env()
        )
    receipt = json.loads((ENGINEERING / "commands" / label / "exit.json").read_text())
    assert receipt["exit_kind"] == "ERROR_OR_UNKNOWN"


def test_scoped_exit_proof_and_global_controller_lock(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f46_native as module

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


def test_real_job_owner_crash_reaps_worker() -> None:
    from scripts.f46_native import register

    output = ENGINEERING / ("crash_fixture_" + uuid.uuid4().hex + ".json")
    code = """import os,sys,json,subprocess
from pathlib import Path
from scripts.f41_maintenance import JobScope
from scripts.f46_native import register
from scripts import training_process_safety as native
job=JobScope()
owner=native.identity(os.getpid());register(owner,'real_crash_fixture_owner')
p=subprocess.Popen(
 [sys.executable,'-c','import time;time.sleep(30)'],
 creationflags=subprocess.CREATE_NO_WINDOW|4
)
identity=native.identity(p.pid);register(identity,'real_crash_fixture_worker',owner)
job.assign_and_resume(p)
Path(sys.argv[1]).write_text(json.dumps({'pid':identity.pid,'created_ticks':identity.created_ticks}))
os._exit(3)
"""
    p = subprocess.Popen(
        [sys.executable, "-c", code, str(output)],
        env=env(),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    own = native.identity(p.pid)
    assert own is not None
    register(own, "crash_fixture_launcher")
    p.wait(timeout=15)
    assert p.returncode == 3
    child = json.loads(output.read_text())
    identity = ProcessIdentity(child["pid"], child["created_ticks"])
    until = time.time() + 5
    while native.identity(identity.pid) == identity and time.time() < until:
        time.sleep(0.1)
    assert exit_population({own, identity})["status"] == "PASS"


def test_unknown_snapshot_never_certifies_exit(monkeypatch: Any) -> None:
    import scripts.f46_native as module

    def unknown() -> Any:
        raise RuntimeError("UNKNOWN native query")

    monkeypatch.setattr(module, "snapshot", unknown)
    with pytest.raises(RuntimeError, match="UNKNOWN"):
        module.exit_population(set())


def test_native_evidence_enumerates_long_paths(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f46_native as m
    from scripts.f46_protocol import publish

    monkeypatch.setattr(m, "ENGINEERING", tmp_path)
    p = tmp_path
    for _ in range(5):
        p = p / ("nested_" + "x" * 45)
    publish(p / "fixture.json", {"fixture": True})
    paths = m.evidence_files()
    assert any(path.name == "fixture.json" for path in paths)
