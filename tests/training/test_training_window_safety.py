"""Actual Git and immutable-window regressions without learner updates."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from scripts.training_runtime_safety import RuntimeEvidenceError
from scripts.training_window_safety import bind_window, claim_launch, commit_reviewed_changes


def git_executor(root: Path):
    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=True, timeout=10
        ).stdout

    git("init")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (root / "source.py").write_text("initial\n", encoding="utf-8")
    git("add", "source.py")
    git("commit", "-m", "fixture")
    return git


def test_existing_and_changed_reviewed_commit(tmp_path: Path) -> None:
    git = git_executor(tmp_path)
    (tmp_path / "historical.txt").write_text("preserve", encoding="utf-8")
    before = git("rev-parse", "HEAD")
    result = commit_reviewed_changes(["source.py", "protocol.md"], git)
    assert not result["created_commit"] and git("rev-parse", "HEAD") == before
    (tmp_path / "source.py").write_text("updated\n", encoding="utf-8")
    (tmp_path / "protocol.md").write_text("reviewed\n", encoding="utf-8")
    result = commit_reviewed_changes(["source.py", "protocol.md"], git)
    assert result["created_commit"] and git("rev-parse", "HEAD") != before
    assert git("ls-files").decode().splitlines() == ["protocol.md", "source.py"]
    assert (tmp_path / "historical.txt").read_text() == "preserve"
    assert not commit_reviewed_changes(["source.py", "protocol.md"], git)["created_commit"]


def test_unrelated_changes_never_staged(tmp_path: Path) -> None:
    git = git_executor(tmp_path)
    (tmp_path / "source.py").write_text("user change\n", encoding="utf-8")
    before = git("rev-parse", "HEAD")
    with pytest.raises(RuntimeEvidenceError, match="unrelated"):
        commit_reviewed_changes(["protocol.md"], git)
    assert git("rev-parse", "HEAD") == before and not git("diff", "--cached")


def test_bound_second_window_ignores_later_active_pointer(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"started_at": 1}', encoding="utf-8")
    manifest_hash = hashlib.sha256(manifest.read_bytes()).hexdigest().upper()
    old = tmp_path / "windows/0001/window.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"history": true}', encoding="utf-8")
    before = old.read_bytes(), old.stat().st_mtime_ns
    path = tmp_path / "windows/0002/window.json"
    path.parent.mkdir(parents=True)
    window = dict(
        window_id="0002",
        manifest_hash=manifest_hash,
        started_at=10,
        dispatch_stop_at=20,
        compute_finish_at=30,
        watchdog_reap_at=40,
        stop_at=50,
    )
    path.write_text(json.dumps(window), encoding="utf-8")
    pointer = tmp_path / "active_window.json"
    pointer.write_text('{"window_id":"0002"}', encoding="utf-8")
    bound = bind_window(tmp_path)
    pointer.write_text('{"window_id":"0003"}', encoding="utf-8")
    bound.verify()
    assert bound.window["stop_at"] == 50 and bound.window_id == "0002"
    assert (old.read_bytes(), old.stat().st_mtime_ns) == before
    claim = claim_launch(bound, "all")
    claim_before = claim.read_bytes(), claim.stat().st_mtime_ns
    with pytest.raises(RuntimeEvidenceError, match="conflict"):
        claim_launch(bound, "all")
    assert (claim.read_bytes(), claim.stat().st_mtime_ns) == claim_before
    path.write_text(json.dumps({**window, "stop_at": 60}), encoding="utf-8")
    with pytest.raises(RuntimeEvidenceError, match="changed"):
        bound.verify()


def test_bound_window_rejects_wrong_manifest(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    path = tmp_path / "windows/0002/window.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"window_id":"0002","manifest_hash":"wrong"}', encoding="utf-8")
    with pytest.raises(RuntimeEvidenceError, match="identity"):
        bind_window(tmp_path, "0002")
