"""Publication authority remains complete under failures and real process interruption."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from validation.source_provenance import publish_registration


def record() -> dict[str, Any]:
    return dict(
        pid=12345, created_ticks=134372000000000001, source_manifest_sha256="A" * 64, purpose="test"
    )


def test_exclusive_atomic_publication_collision_and_corrupt_authority(tmp_path: Path):
    path = tmp_path / "native.json"
    row = record()
    publish_registration(path, row)
    assert json.loads(path.read_bytes()) == row
    publish_registration(path, row)
    assert not list(tmp_path.glob("*.pending"))
    with pytest.raises(RuntimeError):
        publish_registration(path, dict(row, source_manifest_sha256="B" * 64))
    assert json.loads(path.read_bytes()) == row
    bad = tmp_path / "bad.json"
    bad.write_bytes(b"")
    with pytest.raises(json.JSONDecodeError):
        publish_registration(bad, row)
    assert bad.read_bytes() == b""
    assert list(tmp_path.glob("*.pending"))


@pytest.mark.parametrize("stage", ["before_write", "before_publish", "after_publish"])
def test_real_job_kill_at_publication_boundary(tmp_path: Path, stage: str):
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import JobScope, _process_handle
    from scripts.f55_native import register
    from scripts.training_runtime_safety import ProcessIdentity

    path = tmp_path / "native.json"
    marker = tmp_path / "boundary"
    script = tmp_path / "probe.py"
    script.write_text(
        """import os,sys,time
from pathlib import Path
from validation.source_provenance import publish_registration
path,marker,stage=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
original_link=os.link;original_sync=os.fsync;original_open=Path.open
def wait():
 marker.write_text('ready');time.sleep(60)
def linked(a,b):
 original_link(a,b)
 if stage=='after_publish':wait()
def synced(fd):
 original_sync(fd)
 if stage=='before_publish':wait()
def opened(self,*a,**kw):
 if stage=='before_write' and self.suffix=='.pending':wait()
 return original_open(self,*a,**kw)
os.link=linked;os.fsync=synced;Path.open=opened
publish_registration(path,dict(pid=os.getpid(),created_ticks=134372000000000001,source_manifest_sha256='A'*64,purpose='fault'))
""",
        encoding="utf-8",
    )
    job = JobScope()
    child = subprocess.Popen(
        [sys.executable, str(script), str(path), str(marker), stage],
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    try:
        ticks = native._ticks(native._kernel(), _process_handle(child))
        assert ticks is not None
        expected = ProcessIdentity(child.pid, ticks)
        register(expected, "publication_fault_child", native.identity(os.getpid()))
        job.assign_and_resume(child)
        finish = time.time() + 20
        while not marker.exists():
            if child.poll() is not None:
                raise AssertionError("publication child failed before boundary")
            if time.time() > finish:
                raise TimeoutError("publication boundary timeout")
            time.sleep(0.02)
        if stage == "after_publish":
            assert json.loads(path.read_bytes())["pid"] == child.pid
        else:
            assert not path.exists()
    finally:
        job.close(time.time() + 5)
        child.wait(timeout=5)
    assert native.identity(child.pid) != expected
    if path.exists():
        assert json.loads(path.read_bytes())["pid"] == child.pid
    if stage == "before_publish":
        assert list(tmp_path.glob("*.pending"))


def test_peer_failure_aborts_real_private_job(tmp_path):
    import threading

    from scripts.f55_native import run_command

    ready = tmp_path / "ready.json"
    abort = tmp_path / "abort.json"

    def fail_peer():
        finish = time.time() + 10
        while not ready.exists():
            if time.time() > finish:
                return
            time.sleep(0.01)
        abort.write_text("{}", encoding="utf-8")

    thread = threading.Thread(target=fail_peer)
    thread.start()
    code = (
        "from pathlib import Path;import sys,time;Path(sys.argv[1]).write_text('{}');time.sleep(60)"
    )
    try:
        with pytest.raises(RuntimeError, match="peer task failed"):
            run_command(
                [sys.executable, "-B", "-c", code, str(ready)],
                f"peer_abort_{time.time_ns()}",
                time.time() + 15,
                dict(os.environ),
                ready_record=ready,
                abort_record=abort,
            )
    finally:
        thread.join(timeout=12)
    assert ready.exists() and abort.exists()


def test_native_deadline_shortens_and_cannot_be_extended(tmp_path):
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import JobScope, _process_handle
    from scripts.f55_native import register
    from scripts.training_runtime_safety import ProcessIdentity

    code = (
        "from scripts.f55_deadline import arm_native_deadline;import time;"
        "arm_native_deadline(time.time()+60);arm_native_deadline(time.time()+.25);"
        "arm_native_deadline(time.time()+120);time.sleep(60)"
    )
    job = JobScope()
    child = subprocess.Popen(
        [sys.executable, "-B", "-c", code], creationflags=subprocess.CREATE_NO_WINDOW | 4
    )
    try:
        ticks = native._ticks(native._kernel(), _process_handle(child))
        assert ticks is not None
        expected = ProcessIdentity(child.pid, ticks)
        register(expected, "shortenable_deadline_child", native.identity(os.getpid()))
        job.assign_and_resume(child)
        began = time.time()
        assert child.wait(timeout=8) == 124
        assert time.time() - began < 4
    finally:
        job.close(time.time() + 5)
        child.wait(timeout=5)
    assert native.identity(child.pid) != expected
