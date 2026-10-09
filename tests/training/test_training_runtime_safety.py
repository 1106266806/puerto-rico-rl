"""Fault regressions for future runtime guards, without invoking any training."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts import training_runtime_safety as safety


def test_git_real_blob_and_immutable_attempts(tmp_path: Path) -> None:
    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", *args], cwd=tmp_path, capture_output=True, check=True, timeout=10
        ).stdout

    git("init")
    raw = b"reviewed source\n"
    (tmp_path / "source.txt").write_bytes(raw)
    git("add", "source.txt")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "test")
    revision = git("rev-parse", "HEAD").decode().strip()
    expected = hashlib.sha256(raw).hexdigest()
    for _ in range(2):
        assert (
            safety.read_git_blob(
                tmp_path,
                revision,
                "source.txt",
                expected,
                deadline_at=time.time() + 15,
                evidence_directory=tmp_path / "evidence",
            )
            == raw
        )
    attempts = list((tmp_path / "evidence").glob("*/attempt_1.json"))
    assert len(attempts) == 2
    assert all(json.loads(path.read_bytes())["content_verified"] for path in attempts)


@pytest.mark.parametrize("first_code", [3221225794, -1073741502])
def test_git_startup_failure_one_retry_preserves_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first_code: int
) -> None:
    calls: list[float] = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(kwargs["timeout"])
        return subprocess.CompletedProcess(
            command,
            first_code if len(calls) == 1 else 0,
            b"" if len(calls) == 1 else b"verified",
            b"startup failure" if len(calls) == 1 else b"",
        )

    monkeypatch.setattr(safety.subprocess, "run", run)
    result = safety.read_git_blob(
        tmp_path,
        "a" * 40,
        "file.py",
        hashlib.sha256(b"verified").hexdigest(),
        deadline_at=time.time() + 10,
        evidence_directory=tmp_path / "evidence",
    )
    assert result == b"verified" and len(calls) == 2
    assert 0 < calls[1] <= calls[0] <= 10
    attempts = sorted((tmp_path / "evidence").glob("*/*.json"))
    assert [json.loads(p.read_bytes())["returncode"] for p in attempts] == [first_code, 0]


@pytest.mark.parametrize("code,expected_attempts", [(128, 1), (0, 1), (3221225794, 2)])
def test_git_failures_do_not_bypass_hash_or_retry_forever(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, expected_attempts: int
) -> None:
    monkeypatch.setattr(
        safety.subprocess,
        "run",
        lambda command, **kw: subprocess.CompletedProcess(command, code, b"wrong", b"error"),
    )
    with pytest.raises(safety.RuntimeEvidenceError):
        safety.read_git_blob(
            tmp_path,
            "a" * 40,
            "file.py",
            "0" * 64,
            deadline_at=time.time() + 10,
            evidence_directory=tmp_path / "evidence",
        )
    assert len(list((tmp_path / "evidence").glob("*/*.json"))) == expected_attempts


def test_git_retry_cannot_extend_deadline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100.0]
    monkeypatch.setattr(safety.time, "time", lambda: now[0])

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        now[0] = 102.0
        return subprocess.CompletedProcess(command, 3221225794, b"", b"error")

    monkeypatch.setattr(safety.subprocess, "run", run)
    with pytest.raises(TimeoutError):
        safety.read_git_blob(
            tmp_path,
            "a" * 40,
            "file.py",
            "0" * 64,
            deadline_at=101,
            evidence_directory=tmp_path / "evidence",
        )
    assert len(list((tmp_path / "evidence").glob("*/*.json"))) == 1


@pytest.mark.parametrize("failure", ["timeout", "os_error"])
def test_git_timeout_and_launch_error_preserve_evidence_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, 0.1, b"partial", b"diagnostic")
        raise OSError("cannot launch git")

    monkeypatch.setattr(safety.subprocess, "run", run)
    with pytest.raises(safety.RuntimeEvidenceError):
        safety.read_git_blob(
            tmp_path,
            "a" * 40,
            "file.py",
            "0" * 64,
            deadline_at=time.time() + 10,
            evidence_directory=tmp_path / "evidence",
        )
    paths = list((tmp_path / "evidence").glob("*/*.json"))
    assert len(paths) == 1
    record = json.loads(paths[0].read_bytes())
    assert record["error_type"] == ("TimeoutExpired" if failure == "timeout" else "OSError")
    if failure == "timeout":
        assert record["stderr"] == "diagnostic"


def test_actual_git_subprocess_timeout_is_reaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_run = subprocess.run
    real_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def popen(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        child = real_popen(*args, **kwargs)
        children.append(child)
        return child

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        # A real slow child replaces Git, exercising subprocess.run's timeout cleanup.
        kwargs["timeout"] = 0.1
        return real_run([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)

    monkeypatch.setattr(safety.subprocess, "Popen", popen)
    monkeypatch.setattr(safety.subprocess, "run", run)
    try:
        with pytest.raises(safety.RuntimeEvidenceError):
            safety.read_git_blob(
                tmp_path,
                "a" * 40,
                "file.py",
                "0" * 64,
                deadline_at=time.time() + 10,
                evidence_directory=tmp_path / "evidence",
            )
        assert len(children) == 1 and children[0].poll() is not None
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def test_ancestry_prunes_old_parent_pid_subtree_and_unknown_process() -> None:
    root = safety.ProcessIdentity(10, 1000)
    nodes = {
        10: safety.ProcessNode(root, 1),
        11: safety.ProcessNode(safety.ProcessIdentity(11, 500), 10),
        12: safety.ProcessNode(safety.ProcessIdentity(12, 2000), 11),
        13: safety.ProcessNode(safety.ProcessIdentity(13, 1100), 10),
        14: safety.ProcessNode(safety.ProcessIdentity(14, 1200), 13),
        15: safety.ProcessNode(safety.ProcessIdentity(15, 1300), 10),
    }
    current = {pid: node.identity for pid, node in nodes.items() if pid != 15}
    result = safety.authenticated_descendants(root, nodes, current.get)
    assert set(result) == {13, 14}
    current[10] = safety.ProcessIdentity(10, 2001)
    with pytest.raises(safety.RuntimeEvidenceError, match="owner"):
        safety.authenticated_descendants(root, nodes, current.get)


def test_ancestry_mid_scan_pid_reuse_rejected() -> None:
    root = safety.ProcessIdentity(10, 1000)
    child = safety.ProcessIdentity(11, 1100)
    reads = 0

    def current(pid: int) -> safety.ProcessIdentity | None:
        nonlocal reads
        if pid == 11:
            reads += 1
            return child if reads == 1 else safety.ProcessIdentity(11, 1200)
        return root

    with pytest.raises(safety.RuntimeEvidenceError, match="ancestor"):
        safety.authenticated_descendants(
            root, {10: safety.ProcessNode(root, 1), 11: safety.ProcessNode(child, 10)}, current
        )


def test_real_child_cleanup_survives_git_failure_in_pause_handler(tmp_path: Path) -> None:
    """Reproduce the nested except failure shape of F30 with a real owned child."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    lock = tmp_path / "controller.lock"
    lock.write_text("owned test lock")
    receipt = tmp_path / "closure.json"
    calls: list[str] = []

    def cleanup(deadline: float) -> list[safety.ProcessIdentity]:
        calls.append("cleanup")
        child.kill()  # Popen retains the handle of this directly launched child.
        child.wait(timeout=max(0.01, deadline - time.time()))
        return []

    def snapshot(deadline: float) -> dict[str, Any]:
        assert child.poll() is not None
        calls.append("snapshot")
        raise subprocess.CalledProcessError(3221225794, ["git", "show", "historical:file"])

    try:
        try:
            raise InterruptedError("pause after committed update")
        except InterruptedError:
            result = safety.finalize_pause(
                receipt,
                window_identity={"manifest": "test", "window": "0001"},
                reason="ENGINEERING_SAFETY",
                deadline_at=time.time() + 10,
                cleanup=cleanup,
                snapshot=snapshot,
                release_lock=lock.unlink,
                verify_closed=lambda: child.poll() is not None and not lock.exists(),
            )
        assert calls == ["cleanup", "snapshot"]
        assert result["status"] == "NEEDS_HANDOFF" and result["safe_to_sleep"]
        assert result["progress"] is None
        assert result["errors"][0]["type"] == "CalledProcessError"
        assert json.loads(receipt.read_bytes()) == result
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


@pytest.mark.parametrize("failure", ["cleanup", "survivor", "release", "verify", "serialize"])
def test_shutdown_never_claims_clean_pause_on_failure(tmp_path: Path, failure: str) -> None:
    def cleanup(deadline: float) -> list[safety.ProcessIdentity]:
        if failure == "cleanup":
            raise RuntimeError("cleanup failed")
        return [safety.ProcessIdentity(123, 100)] if failure == "survivor" else []

    def release() -> None:
        if failure == "release":
            raise OSError("lock failed")

    result = safety.finalize_pause(
        tmp_path / "closure.json",
        window_identity={"window": "1"},
        reason="WINDOW_END",
        deadline_at=time.time() + 10,
        cleanup=cleanup,
        snapshot=lambda deadline: (
            {"bad": float("nan")} if failure == "serialize" else {"update": 76}
        ),
        release_lock=release,
        verify_closed=lambda: failure not in ("release", "verify"),
    )
    assert result["status"] == "NEEDS_HANDOFF"
    assert result["safe_to_sleep"] is (failure == "serialize")


def test_normal_pause_idempotence_and_identity_conflict(tmp_path: Path) -> None:
    path = tmp_path / "closure.json"
    arguments: dict[str, Any] = {
        "window_identity": {"manifest": "hash", "window": "1"},
        "reason": "USER_REQUEST",
        "deadline_at": time.time() + 10,
        "cleanup": lambda deadline: [],
        "snapshot": lambda deadline: {"updates": 76},
        "release_lock": lambda: None,
        "verify_closed": lambda: True,
    }
    assert safety.finalize_pause(path, **arguments)["status"] == "PAUSED"
    before = path.read_bytes(), path.stat().st_mtime_ns
    safety.finalize_pause(path, **arguments)
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    arguments["window_identity"] = {"window": "2"}
    with pytest.raises(safety.RuntimeEvidenceError):
        safety.finalize_pause(path, **arguments)


def test_evidence_conflict_is_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    safety.publish_once(path, {"status": "failed"})
    with pytest.raises(safety.RuntimeEvidenceError):
        safety.publish_once(path, {"status": "passed"})
    assert json.loads(path.read_bytes()) == {"status": "failed"}


@pytest.mark.parametrize("parent_length", [214, 300])
def test_long_path_publication_idempotence_and_conflict(tmp_path: Path, parent_length: int) -> None:
    """Reproduce the 266-character temporary path and a parent beyond MAX_PATH."""
    parent = tmp_path.resolve()
    while len(str(parent)) < parent_length:
        count = min(48, parent_length - len(str(parent)) - 1)
        if count <= 0:
            break
        parent /= "x" * count
    path = parent / "identity.json"
    safety.publish_once(path, {"status": "failed", "text": "保留证据"})
    # Independent read path, not the implementation's conversion helper.
    readable = Path("\\\\?\\" + str(path)) if os.name == "nt" else path
    before = readable.read_bytes(), readable.stat().st_mtime_ns
    safety.publish_once(path, {"status": "failed", "text": "保留证据"})
    assert (readable.read_bytes(), readable.stat().st_mtime_ns) == before
    assert not list(readable.parent.glob("*.tmp"))
    with pytest.raises(safety.RuntimeEvidenceError, match="immutable evidence conflict"):
        safety.publish_once(path, {"status": "passed"})
    assert (readable.read_bytes(), readable.stat().st_mtime_ns) == before
    attempts = list(readable.parent.glob("*.tmp"))
    assert len(attempts) == 1
    assert json.loads(attempts[0].read_bytes()) == {"status": "passed"}


def test_publication_relative_path_preserves_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "child").mkdir()
    monkeypatch.chdir(tmp_path)
    safety.publish_once(Path("child/../identity.json"), {"value": 1})
    assert json.loads((tmp_path / "identity.json").read_bytes()) == {"value": 1}


def test_long_path_real_process_publication_race(tmp_path: Path) -> None:
    parent = tmp_path.resolve()
    while len(str(parent)) < 280:
        parent /= "race" * 10
    path = parent / "identity.json"
    readable = Path("\\\\?\\" + str(path)) if os.name == "nt" else path
    code = (
        "from pathlib import Path; import sys,time; "
        "from scripts.training_runtime_safety import publish_once; "
        "time.sleep(max(0,float(sys.argv[2])-time.time())); "
        "publish_once(Path(sys.argv[1]), {'same':True})"
    )
    children: list[subprocess.Popen[bytes]] = []
    deadline = time.monotonic() + 20
    try:
        start = str(time.time() + 1)
        for _ in range(4):
            children.append(
                subprocess.Popen(
                    [sys.executable, "-c", code, str(path), start],
                    cwd=Path(__file__).resolve().parents[2],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            )
        for child in children:
            output = child.communicate(timeout=max(0.01, deadline - time.monotonic()))
            assert child.returncode == 0, output
        assert json.loads(readable.read_bytes()) == {"same": True}
        assert not list(readable.parent.glob("*.tmp"))
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def test_expired_deadline_still_attempts_cleanup_without_snapshot(tmp_path: Path) -> None:
    calls: list[str] = []
    result = safety.finalize_pause(
        tmp_path / "closure.json",
        window_identity={"window": "1"},
        reason="WINDOW_END",
        deadline_at=time.time() - 1,
        cleanup=lambda deadline: calls.append("cleanup") or [],
        snapshot=lambda deadline: calls.append("snapshot") or {},
        release_lock=lambda: calls.append("release"),
        verify_closed=lambda: True,
    )
    assert calls == ["cleanup", "release"]
    assert result["status"] == "NEEDS_HANDOFF" and result["safe_to_sleep"]
    assert result["errors"][0]["type"] == "TimeoutError"


def test_receipt_write_failure_still_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fail_write(*args: Any) -> None:
        raise OSError("disk unavailable")

    monkeypatch.setattr(safety, "publish_once", fail_write)
    with pytest.raises(OSError, match="disk unavailable"):
        safety.finalize_pause(
            tmp_path / "closure.json",
            window_identity={"window": "1"},
            reason="WINDOW_END",
            deadline_at=time.time() + 10,
            cleanup=lambda deadline: calls.append("cleanup") or [],
            snapshot=lambda deadline: {},
            release_lock=lambda: calls.append("release"),
            verify_closed=lambda: True,
        )
    assert calls == ["cleanup", "release"]
