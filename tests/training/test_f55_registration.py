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


def test_full_host_descendant_snapshot_prunes_reused_ancestry(monkeypatch):
    from scripts import f55_native as scope
    from scripts.training_runtime_safety import ProcessIdentity

    owner = ProcessIdentity(100, 1000)
    rows = {
        100: dict(pid=100, created_ticks=1000, parent_pid=1),
        101: dict(pid=101, created_ticks=1100, parent_pid=100),
        102: dict(pid=102, created_ticks=1200, parent_pid=101),
        103: dict(pid=103, created_ticks=900, parent_pid=100),
        104: dict(pid=104, created_ticks=950, parent_pid=103),
        105: dict(pid=105, created_ticks=1300, parent_pid=1),
    }
    reads = []
    monkeypatch.setattr(scope, "snapshot", lambda: (rows, {}))

    def identity(pid):
        reads.append(pid)
        assert pid == owner.pid  # No whole-host OpenProcess loop is permitted.
        return owner

    monkeypatch.setattr(scope.native, "identity", identity)
    assert scope.descendants(owner) == {
        101: ProcessIdentity(101, 1100),
        102: ProcessIdentity(102, 1200),
    }
    assert reads == [100]


@pytest.mark.parametrize("change", ["absent", "reused"])
def test_descendant_root_exit_is_corroborated_by_full_native_snapshot(monkeypatch, change):
    from scripts import f55_native as scope
    from scripts.training_runtime_safety import ProcessIdentity

    owner = ProcessIdentity(100, 1000)
    original = {100: dict(pid=100, created_ticks=1000, parent_pid=1)}
    later = {} if change == "absent" else {100: dict(pid=100, created_ticks=2000, parent_pid=1)}
    observations = iter((original, later))
    monkeypatch.setattr(scope, "snapshot", lambda: (next(observations), {}))
    monkeypatch.setattr(scope.native, "identity", lambda pid: None)
    assert scope.descendants(owner) == {}
    with pytest.raises(StopIteration):
        next(observations)


def test_unreadable_live_descendant_root_and_unknown_snapshot_fail_closed(monkeypatch):
    from scripts import f55_native as scope
    from scripts.training_runtime_safety import ProcessIdentity

    owner = ProcessIdentity(100, 1000)
    rows = {100: dict(pid=100, created_ticks=1000, parent_pid=1)}
    monkeypatch.setattr(scope, "snapshot", lambda: (rows, {}))
    monkeypatch.setattr(scope.native, "identity", lambda pid: None)
    with pytest.raises(RuntimeError, match="GetProcessTimes identity unavailable"):
        scope.descendants(owner)

    def unknown():
        raise RuntimeError("full host snapshot unavailable")

    monkeypatch.setattr(scope, "snapshot", unknown)
    with pytest.raises(RuntimeError, match="full host snapshot unavailable"):
        scope.descendants(owner)


def test_real_private_job_descendant_snapshot_includes_grandchild(tmp_path):
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import JobScope, _process_handle
    from scripts.f55_native import descendants, register
    from scripts.training_runtime_safety import ProcessIdentity

    ready = tmp_path / "descendant_ready.json"
    code = (
        "import json,subprocess,sys,time;from pathlib import Path;"
        "p=subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(30)']);"
        "Path(sys.argv[1]).write_text(json.dumps({'child_pid':p.pid}));time.sleep(30)"
    )
    job = JobScope()
    child = subprocess.Popen(
        [sys.executable, "-B", "-c", code, str(ready)],
        creationflags=subprocess.CREATE_NO_WINDOW | 4,
    )
    grandchild = None
    try:
        ticks = native._ticks(native._kernel(), _process_handle(child))
        assert ticks is not None
        owner = ProcessIdentity(child.pid, ticks)
        register(owner, "descendant_snapshot_real_root", native.identity(os.getpid()))
        job.assign_and_resume(child)
        finish = time.time() + 12
        while not ready.exists():
            if child.poll() is not None or time.time() >= finish:
                raise RuntimeError("real descendant initialization failed")
            time.sleep(0.02)
        pid = json.loads(ready.read_text(encoding="utf-8"))["child_pid"]
        grandchild = native.identity(pid)
        assert grandchild is not None
        observed = descendants(owner)
        assert observed[pid] == grandchild
        register(grandchild, "descendant_snapshot_real_grandchild", owner)
    finally:
        job.close(time.time() + 5)
        child.wait(timeout=5)
    assert native.identity(child.pid) != owner
    assert grandchild is not None and native.identity(grandchild.pid) != grandchild
