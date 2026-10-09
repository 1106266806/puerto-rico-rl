"""Window-bound maintenance and reviewed Git commits; never dispatches training."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.training_runtime_safety import RuntimeEvidenceError, publish_once


@dataclass(frozen=True)
class WindowBinding:
    """Capture one authorized window instead of following future active pointers."""

    root: Path
    window_id: str
    window_sha256: str
    manifest_sha256: str
    window: dict[str, Any]

    @property
    def directory(self) -> Path:
        return self.root / "windows" / self.window_id

    def verify(self) -> None:
        for path, expected in (
            (self.directory / "window.json", self.window_sha256),
            (self.root / "manifest.json", self.manifest_sha256),
        ):
            if hashlib.sha256(path.read_bytes()).hexdigest().upper() != expected:
                raise RuntimeEvidenceError("bound window or manifest changed")


def bind_window(root: Path, window_id: str | None = None) -> WindowBinding:
    """Read actual immutable window files and validate deadline ordering."""
    if window_id is None:
        window_id = json.loads((root / "active_window.json").read_bytes())["window_id"]
    if not isinstance(window_id, str) or not re.fullmatch(r"[0-9]{4}", window_id):
        raise RuntimeEvidenceError("invalid window identifier")
    path = root / "windows" / window_id / "window.json"
    raw = path.read_bytes()
    window = json.loads(raw)
    manifest_hash = hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest().upper()
    if window.get("window_id") != window_id or window.get("manifest_hash") != manifest_hash:
        raise RuntimeEvidenceError("window manifest identity differs")
    times = [
        window.get(k)
        for k in (
            "started_at",
            "dispatch_stop_at",
            "compute_finish_at",
            "watchdog_reap_at",
            "stop_at",
        )
    ]
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in times):
        raise RuntimeEvidenceError("invalid bound deadline")
    if times != sorted(set(times)):
        raise RuntimeEvidenceError("unordered bound deadlines")
    return WindowBinding(
        root, window_id, hashlib.sha256(raw).hexdigest().upper(), manifest_hash, window
    )


def commit_reviewed_changes(
    allowed_paths: Iterable[str], git: Callable[..., bytes]
) -> dict[str, Any]:
    """Commit only reviewed task paths, or verify HEAD without an empty commit.

    The caller supplies a bounded, authenticated Git executor and separately
    verifies frozen source bytes against the returned full local commit.
    """
    allowed = set(allowed_paths)
    if not allowed or any(
        not p
        or p.startswith("/")
        or "\\" in p
        or ":" in p
        or any(part in ("", ".", "..") for part in p.split("/"))
        for p in allowed
    ):
        raise ValueError("reviewed repository-relative paths required")

    def names(*args: str) -> set[str]:
        return set(git(*args, "-z").decode("utf-8").strip("\0").split("\0")) - {""}

    changed = names("diff", "--name-only") | names("diff", "--cached", "--name-only")
    if changed - allowed:
        raise RuntimeEvidenceError("unrelated tracked or staged changes present")
    untracked = names("ls-files", "--others", "--exclude-standard") & allowed
    changed |= untracked
    if changed:
        git("add", "--", *sorted(changed))
        staged = names("diff", "--cached", "--name-only")
        if not staged or staged - allowed:
            raise RuntimeEvidenceError("reviewed stage differs")
        git("diff", "--cached", "--check")
        git("diff", "--cached", "--stat")
        git("commit", "-m", "fix: prepare F30R second-window supervised execution")
    commit = git("rev-parse", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit):
        raise RuntimeEvidenceError("full local commit required")
    git("cat-file", "-e", commit + "^{commit}")
    git("diff", "--exit-code", commit, "--", *sorted(allowed))
    return {"local_commit": commit, "created_commit": bool(changed), "paths": sorted(changed)}


def claim_launch(bound: WindowBinding, mode: str) -> Path:
    """Reserve one launch; an interrupted reservation requires explicit handoff."""
    if mode not in {"preflight", "all"}:
        raise ValueError("unsupported controller launch")
    bound.verify()
    path = bound.directory / f"{mode}_launch_intent.json"
    publish_once(
        path,
        {
            "mode": mode,
            "window_id": bound.window_id,
            "window_sha256": bound.window_sha256,
            "owner_pid": os.getpid(),
            "nonce": uuid.uuid4().hex,
        },
    )
    return path


def claim_preflight_attempt(
    bound: WindowBinding, attempt: int, retry_evidence: Mapping[str, Any] | None = None
) -> Path:
    """Claim at most two engineering launches without deleting the first claim."""
    if type(attempt) is not int or attempt not in (1, 2):
        raise ValueError("preflight attempt must be 1 or 2")
    bound.verify()
    if (
        any(
            (bound.root / name).exists()
            for name in (
                "source_manifest.json",
                "PREPARATION_READY.json",
                "local_backup.json",
                "final.json",
                "controller.lock",
            )
        )
        or (bound.directory / "closing.json").exists()
    ):
        raise RuntimeEvidenceError("preflight claim requires unfrozen idle engineering")
    if (bound.directory / "all_launch_intent.json").exists():
        raise RuntimeEvidenceError("production launch already claimed")
    attempts = bound.directory / "preflight_attempts"
    if attempt == 2:
        if not (attempts / "01/launch_intent.json").exists():
            raise RuntimeEvidenceError("first attempt evidence required")
        evidence = dict(retry_evidence or {})
        required = (
            "verified_normal_error_exit",
            "children_and_watchdog_exited",
            "lock_released",
            "root_cause_confirmed",
            "repair_preserves_science",
            "targeted_checks_passed",
        )
        start, finish = evidence.get("repair_started_at"), evidence.get("repair_finished_at")
        if (
            isinstance(start, bool)
            or not isinstance(start, (int, float))
            or isinstance(finish, bool)
            or not isinstance(finish, (int, float))
            or not math.isfinite(start)
            or not math.isfinite(finish)
        ):
            raise RuntimeEvidenceError("finite retry timing required")
        if (
            evidence.get("window_id") != bound.window_id
            or evidence.get("window_sha256") != bound.window_sha256
            or any(evidence.get(key) is not True for key in required)
            or type(evidence.get("production_updates")) is not int
            or evidence["production_updates"] != 0
            or evidence.get("production_identity_frozen") is not False
            or not 0 <= finish - start <= 5400
            or finish > time.time()
            or not evidence.get("first_source_hash")
            or not evidence.get("repaired_source_hash")
            or evidence["first_source_hash"] == evidence["repaired_source_hash"]
        ):
            raise RuntimeEvidenceError("bounded engineering retry not admitted")
    elif (attempts / "02/launch_intent.json").exists():
        raise RuntimeEvidenceError("retry already claimed")
    path = attempts / f"{attempt:02d}" / "launch_intent.json"
    publish_once(
        path,
        {
            "mode": "preflight",
            "attempt": attempt,
            "window_id": bound.window_id,
            "window_sha256": bound.window_sha256,
            "owner_pid": os.getpid(),
            "nonce": uuid.uuid4().hex,
            "retry_evidence": dict(retry_evidence) if retry_evidence is not None else None,
        },
    )
    return path
