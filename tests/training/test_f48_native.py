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
from scripts.f48_context import ENGINEERING
from scripts.f48_native import exit_population, run_command, snapshot, state
from scripts.f48_protocol import env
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
    label = "f48_terminal_fixture_" + uuid.uuid4().hex[:8]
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
    label = "f48_timeout_" + uuid.uuid4().hex[:8]
    with pytest.raises(TimeoutError):
        run_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], label, time.time() + 0.5, env()
        )
    receipt = json.loads((ENGINEERING / "commands" / label / "exit.json").read_text())
    assert receipt["exit_kind"] == "ERROR_OR_UNKNOWN"


def test_scoped_exit_proof_and_global_controller_lock(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f48_native as module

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
    from scripts.f48_native import register

    output = ENGINEERING / ("crash_fixture_" + uuid.uuid4().hex + ".json")
    code = """import os,sys,json,subprocess
from pathlib import Path
from scripts.f41_maintenance import JobScope
from scripts.f48_native import register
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
    import scripts.f48_native as module

    def unknown() -> Any:
        raise RuntimeError("UNKNOWN native query")

    monkeypatch.setattr(module, "snapshot", unknown)
    with pytest.raises(RuntimeError, match="UNKNOWN"):
        module.exit_population(set())


def test_native_evidence_enumerates_long_paths(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f48_native as m
    from scripts.f48_protocol import publish

    monkeypatch.setattr(m, "ENGINEERING", tmp_path)
    p = tmp_path
    for _ in range(5):
        p = p / ("nested_" + "x" * 45)
    publish(p / "fixture.json", {"fixture": True})
    paths = m.evidence_files()
    assert any(path.name == "fixture.json" for path in paths)


def _gated_worker(channel: Any, root_text: str, ready: Any, acknowledgements: list[Any]) -> None:
    from scripts.stage_f20 import atomic_json, file_sha256

    if not ready.wait(20):
        raise TimeoutError("READY barrier was never released")
    channel.send({"status": "READY"})
    while True:
        request = channel.recv()
        if request == "STOP":
            break
        task = request["task_id"]
        index = int(task.split("_")[1])
        path = Path(root_text) / (task + ".json")
        atomic_json(path, {"task_id": task})
        if not acknowledgements[index].wait(20):
            raise TimeoutError("COMMITTED barrier was never released")
        channel.send({"status": "COMMITTED", "task_id": task, "sha256": file_sha256(path)})
    channel.close()


@pytest.mark.parametrize("first", [4, 5, 6, 7])
@pytest.mark.parametrize("first_worker", [0, 3])
def test_real_pause_resume_ready_and_ack_barriers(
    tmp_path: Path, first: int, first_worker: int
) -> None:
    import multiprocessing as mp
    from collections import Counter

    from scripts.f48_pause import PauseOnce
    from scripts.stage_f20 import file_sha256
    from scripts.stage_f21 import WorkerJob, supervise_workers

    context = mp.get_context("spawn")
    pause = PauseOnce(threshold=first)
    committed: Counter[str] = Counter()
    in_flight: set[str] = set()
    all_tasks = [f"task_{i}" for i in range(8)]
    for wave in range(2):
        ready = [context.Event() for _ in range(4)]
        acknowledgements = [context.Event() for _ in range(8)]
        ready[first_worker].set()
        batch = all_tasks[:first] if wave == 0 else all_tasks[first:]
        queue = iter(batch)
        wave_count = 0

        def next_job(index: int, queue: Any = queue) -> Any:
            if pause.requested:
                return None
            task = next(queue, None)
            if task is None:
                return None
            assert task not in committed and task not in in_flight
            in_flight.add(task)
            return WorkerJob(task, {"op": "EVAL", "task_id": task}, time.time() + 20)

        def lookup(job: Any) -> Any:
            path = tmp_path / (job.task_id + ".json")
            return {"task_id": job.task_id, "sha256": file_sha256(path)} if path.exists() else None

        def settled(
            index: int, job: Any, receipt: Any, wave: int = wave, ready: Any = ready
        ) -> None:
            nonlocal wave_count
            assert committed[job.task_id] == 0
            committed[job.task_id] += 1
            in_flight.remove(job.task_id)
            wave_count += 1
            pause.after_commit(sum(committed.values()), 8)
            if wave == 1:
                assert not pause.requested, "consumed pause was injected again after resume"
            if wave_count == 1:
                # Precisely one worker was allowed to announce READY until this commit.
                assert index == first_worker
                for gate in ready:
                    gate.set()

        def tick(slots: Any, acknowledgements: Any = acknowledgements) -> None:
            complete_files = sorted(t for t in in_flight if (tmp_path / (t + ".json")).exists())
            if complete_files:
                selected = complete_files[-1] if first_worker == 3 else complete_files[0]
                acknowledgements[int(selected.split("_")[1])].set()

        supervise_workers(
            root=tmp_path,
            targets=[
                (_gated_worker, (str(tmp_path), ready[i], acknowledgements)) for i in range(4)
            ],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=settled,
            done=lambda: pause.wave_done(sum(committed.values()), 8, in_flight),
            phase_finish=time.time() + 45,
            recovery_keys=["INSTRUMENT"] * 4,
            journal_path=tmp_path / f"wave_{wave}.json",
            instrument=True,
            instrument_tick=tick,
        )
        assert not in_flight
        if wave == 0:
            assert sum(committed.values()) == first
            pause.resume()
    assert committed == Counter(all_tasks)
    assert len(list(tmp_path.glob("task_*.json"))) == 8


@pytest.mark.parametrize("mode", ["dll_failure", "timeout"])
def test_registered_git_failure_cannot_block_minimal_delivery(
    tmp_path: Path, monkeypatch: Any, mode: str
) -> None:
    import scripts.f48_native as module
    from scripts.f48_delivery import minimal_failure, registered_diagnostics

    original = module.capture_command
    minimal_failure(
        tmp_path,
        failure={"error": "qualification failed"},
        deadline=time.time() + 20,
        receipts={},
        missing=["R2"],
    )

    def fail(command: list[str], timeout: float, environment: dict[str, str], **kwargs: Any) -> Any:
        assert (tmp_path / "minimal_content_receipt.json").exists()
        if mode == "dll_failure":
            code = "import ctypes;ctypes.WinDLL('kernel32').ExitProcess(0xC0000142)"
            return original([sys.executable, "-c", code], 5, environment)
        return original([sys.executable, "-c", "import time;time.sleep(30)"], 0.3, environment)

    monkeypatch.setattr(module, "capture_command", fail)
    result = registered_diagnostics(tmp_path, time.time() + 20)
    assert all(row["status"] == "UNAVAILABLE" for row in result.values())
    if mode == "dll_failure":
        assert all(row["returncode"] == 0xC0000142 for row in result.values())
    assert json.loads((tmp_path / "minimal_failure.json").read_text())["status"] == "INCOMPLETE"


def test_real_nested_job_driver_crash_contains_future_child() -> None:
    from scripts.f48_native import capture_command

    label = "nested_job_" + uuid.uuid4().hex
    output = ENGINEERING / (label + ".json")
    code = """import os,sys,json,subprocess,time
from pathlib import Path
from scripts.f41_maintenance import JobScope
from scripts.f48_native import register
from scripts import training_process_safety as n
job=JobScope()
parent=n.identity(os.getpid());register(parent,'nested_fixture_driver')
p=subprocess.Popen(
 [sys.executable,'-c','import time;time.sleep(30)'],
 creationflags=subprocess.CREATE_NO_WINDOW|4
)
child=n.identity(p.pid);register(child,'nested_fixture_future_worker',parent)
job.assign_and_resume(p)
Path(sys.argv[1]).write_text(json.dumps({'pid':child.pid,'created_ticks':child.created_ticks}))
os._exit(7)
"""
    # capture_command owns the outer observer-style Job. The child creates its own nested Job.
    rc, _, _ = capture_command([sys.executable, "-c", code, str(output)], 15, env())
    assert rc == 7
    saved = json.loads(output.read_text())
    assert (
        exit_population({ProcessIdentity(saved["pid"], saved["created_ticks"])})["status"] == "PASS"
    )
