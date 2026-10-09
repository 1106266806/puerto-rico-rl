"""Actual Git and immutable-window regressions without learner updates."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

import pytest
from scripts.training_runtime_safety import RuntimeEvidenceError
from scripts.training_window_safety import (
    bind_window,
    claim_launch,
    claim_preflight_attempt,
    commit_reviewed_changes,
)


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


def third_window(tmp_path: Path):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    digest = hashlib.sha256((tmp_path / "manifest.json").read_bytes()).hexdigest().upper()
    path = tmp_path / "windows/0003/window.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            dict(
                window_id="0003",
                manifest_hash=digest,
                started_at=1,
                dispatch_stop_at=2,
                compute_finish_at=3,
                watchdog_reap_at=4,
                stop_at=5,
            )
        ),
        encoding="utf-8",
    )
    return bind_window(tmp_path, "0003")


def retry_evidence(bound):
    now = time.time()
    return dict(
        window_id="0003",
        window_sha256=bound.window_sha256,
        production_updates=0,
        production_identity_frozen=False,
        verified_normal_error_exit=True,
        children_and_watchdog_exited=True,
        lock_released=True,
        root_cause_confirmed=True,
        repair_preserves_science=True,
        targeted_checks_passed=True,
        repair_started_at=now - 60,
        repair_finished_at=now - 1,
        first_source_hash="before",
        repaired_source_hash="after",
    )


def test_third_window_two_attempts_keep_first_claim(tmp_path: Path) -> None:
    bound = third_window(tmp_path)
    first = claim_preflight_attempt(bound, 1)
    before = first.read_bytes(), first.stat().st_mtime_ns
    with pytest.raises(RuntimeEvidenceError, match="conflict"):
        claim_preflight_attempt(bound, 1)
    second = claim_preflight_attempt(bound, 2, retry_evidence(bound))
    assert second.exists() and (first.read_bytes(), first.stat().st_mtime_ns) == before
    with pytest.raises(RuntimeEvidenceError, match="conflict"):
        claim_preflight_attempt(bound, 2, retry_evidence(bound))
    with pytest.raises(ValueError):
        claim_preflight_attempt(bound, 3)


@pytest.mark.parametrize(
    "bad", ("live", "frozen", "same_source", "expired", "unknown", "wrong_window", "updates")
)
def test_third_window_retry_rejects_unsafe_admission(tmp_path: Path, bad: str) -> None:
    bound = third_window(tmp_path)
    claim_preflight_attempt(bound, 1)
    evidence = retry_evidence(bound)
    if bad == "live":
        evidence["children_and_watchdog_exited"] = False
    elif bad == "frozen":
        (tmp_path / "source_manifest.json").write_text("{}", encoding="utf-8")
    elif bad == "same_source":
        evidence["repaired_source_hash"] = evidence["first_source_hash"]
    elif bad == "expired":
        evidence["repair_started_at"] = evidence["repair_finished_at"] - 5401
    elif bad == "unknown":
        evidence["root_cause_confirmed"] = False
    elif bad == "wrong_window":
        evidence["window_id"] = "0002"
    else:
        evidence["production_updates"] = 1
    with pytest.raises(RuntimeEvidenceError):
        claim_preflight_attempt(bound, 2, evidence)
    assert not (bound.directory / "preflight_attempts/02/launch_intent.json").exists()
