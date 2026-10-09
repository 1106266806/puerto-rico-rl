"""Opt-in runtime guards for future controllers; never patches frozen experiments."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class RuntimeEvidenceError(RuntimeError):
    """An operation cannot be accepted with the available identity/evidence."""


def _publication_path(path: Path) -> Path:
    """Use extended Windows paths only for I/O, without changing stored identities."""
    if os.name != "nt":
        return path
    # Normalize before adding the prefix: extended paths do not interpret '..'.
    # abspath is lexical and does not resolve symlinks or require an existing file.
    absolute = os.path.abspath(path)
    if absolute.startswith("\\\\?\\"):
        return Path(absolute)
    if absolute.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + absolute[2:])
    return Path("\\\\?\\" + absolute)


def publish_once(path: Path, value: Mapping[str, Any]) -> None:
    """Read back fsynced bytes before atomically publishing without replacement."""
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    path = _publication_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A fixed-size sibling retains the full UUID without duplicating a possibly
    # long destination filename. Keep it on the same volume for atomic linking.
    temporary = path.with_name(f".{uuid.uuid4().hex}.tmp")
    with temporary.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if temporary.read_bytes() != raw:
        raise RuntimeEvidenceError(f"readback failed: {temporary}")
    try:
        os.link(temporary, path)
    except FileExistsError:
        if path.read_bytes() != raw:
            # Keep the unpublished attempt as evidence of the conflict.
            raise RuntimeEvidenceError(f"immutable evidence conflict: {path}") from None
    temporary.unlink()


def _remaining(deadline_at: float) -> float:
    if isinstance(deadline_at, bool) or not math.isfinite(deadline_at):
        raise ValueError("finite absolute deadline required")
    remaining = deadline_at - time.time()
    if remaining <= 0:
        raise TimeoutError("shared deadline reached")
    return remaining


def read_git_blob(
    repository: Path,
    revision: str,
    relative_path: str,
    expected_sha256: str,
    *,
    deadline_at: float,
    evidence_directory: Path,
) -> bytes:
    """Verify exact local bytes, retrying only the observed startup code once.

    No network, repair, worktree fallback, or hash bypass. subprocess.run kills
    and waits for its direct Git child on timeout. Each call gets separate logs.
    This belongs in admission/auditing, not the critical shutdown cleanup path.
    """
    if not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        raise ValueError("full commit identity required")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("SHA256 required")
    if (
        not relative_path
        or relative_path.startswith("/")
        or "\\" in relative_path
        or ":" in relative_path
        or any(part in ("", ".", "..") for part in relative_path.split("/"))
    ):
        raise ValueError("repository-relative file path required")
    attempt_directory = evidence_directory / uuid.uuid4().hex
    command = ["git", "--no-pager", "show", f"{revision}:{relative_path}"]
    for attempt in (1, 2):
        remaining = _remaining(deadline_at)
        started_at = time.time()
        stdout = b""
        record: dict[str, Any] = {
            "attempt": attempt,
            "command": command,
            "expected_sha256": expected_sha256.upper(),
            "started_at": started_at,
            "deadline_at": deadline_at,
        }
        try:
            result = subprocess.run(
                command,
                cwd=repository,
                capture_output=True,
                timeout=min(30.0, remaining),
                check=False,
            )
            stdout = result.stdout
            code = result.returncode
            record.update(
                returncode=code,
                stderr=result.stderr.decode("utf-8", errors="replace"),
                stdout_sha256=hashlib.sha256(stdout).hexdigest(),
            )
        except subprocess.TimeoutExpired as error:
            record.update(
                error_type=type(error).__name__,
                error=str(error),
                stderr=(error.stderr or b"").decode("utf-8", errors="replace"),
                stdout_sha256=hashlib.sha256(error.stdout or b"").hexdigest(),
            )
            code = None
        except OSError as error:
            record.update(error_type=type(error).__name__, error=str(error))
            code = None
        record["ended_at"] = time.time()
        verified = (
            code == 0 and hashlib.sha256(stdout).hexdigest().upper() == expected_sha256.upper()
        )
        record["content_verified"] = verified
        publish_once(attempt_directory / f"attempt_{attempt}.json", record)
        if verified:
            _remaining(deadline_at)
            return stdout
        # Windows may report the same status as a signed or unsigned integer.
        if code is None or code & 0xFFFFFFFF != 0xC0000142 or attempt == 2:
            raise RuntimeEvidenceError(
                f"Git blob verification failed; evidence: {attempt_directory}"
            )
    raise AssertionError("unreachable")


@dataclass(frozen=True)
class ProcessIdentity:
    """Native integer creation ticks, not a rounded floating timestamp."""

    pid: int
    created_ticks: int

    def __post_init__(self) -> None:
        if (
            type(self.pid) is not int
            or self.pid <= 0
            or type(self.created_ticks) is not int
            or self.created_ticks <= 0
        ):
            raise ValueError("invalid process identity")


@dataclass(frozen=True)
class ProcessNode:
    identity: ProcessIdentity
    parent_pid: int


def authenticated_descendants(
    owner: ProcessIdentity,
    snapshot: Mapping[int, ProcessNode],
    read_current: Callable[[int], ProcessIdentity | None],
) -> dict[int, ProcessIdentity]:
    """Prune unverified or chronologically impossible ancestry at every edge.

    Input must be an OS snapshot. Returned identities are candidates to register,
    not permission to kill a PID: termination must revalidate the native handle.
    Explicitly launched sibling supervisors require separate ownership receipts.
    """
    if any(pid != node.identity.pid for pid, node in snapshot.items()):
        raise ValueError("snapshot key differs from process identity")
    root = snapshot.get(owner.pid)
    if root is None or root.identity != owner or read_current(owner.pid) != owner:
        raise RuntimeEvidenceError("owner identity cannot be authenticated")
    selected: dict[int, ProcessIdentity] = {}
    frontier = [owner]
    while frontier:
        parent = frontier.pop()
        if read_current(parent.pid) != parent:
            raise RuntimeEvidenceError("ancestor changed while collecting descendants")
        for pid, node in snapshot.items():
            if pid == owner.pid or pid in selected or node.parent_pid != parent.pid:
                continue
            child = node.identity
            if child.created_ticks < parent.created_ticks or read_current(pid) != child:
                continue
            selected[pid] = child
            frontier.append(child)
    if read_current(owner.pid) != owner:
        raise RuntimeEvidenceError("owner changed during enumeration")
    return selected


def finalize_pause(
    receipt_path: Path,
    *,
    window_identity: Mapping[str, str],
    reason: str,
    deadline_at: float,
    cleanup: Callable[[float], Sequence[ProcessIdentity]],
    snapshot: Callable[[float], Mapping[str, Any]],
    release_lock: Callable[[], None],
    verify_closed: Callable[[], bool],
) -> dict[str, Any]:
    """Persist a closure even when progress collection fails after safe draining.

    Callbacks must be bounded and source-bound by the integrating controller.
    Cleanup precedes optional progress collection; this function never runs Git.
    A failed snapshot is NEEDS_HANDOFF even if processes safely stopped. Disk
    failure propagates: the independent watchdog must require a valid receipt.
    """
    # An already-expired deadline must not skip best-effort cleanup. The cleanup
    # callback may not grant new wait time; progress collection below is skipped.
    if isinstance(deadline_at, bool) or not math.isfinite(deadline_at):
        raise ValueError("finite absolute deadline required")
    identity = dict(window_identity)
    if not identity or not all(isinstance(v, str) and v for v in identity.values()):
        raise ValueError("nonempty frozen window identity required")
    if receipt_path.exists():
        previous: dict[str, Any] = json.loads(receipt_path.read_bytes())
        if previous.get("window_identity") != identity or previous.get("reason") != reason:
            raise RuntimeEvidenceError("closure identity/reason conflict")
        if not previous.get("safe_to_sleep") or not verify_closed():
            raise RuntimeEvidenceError("existing closure is not currently verified safe")
        return previous

    errors: list[dict[str, str]] = []
    survivors: Sequence[ProcessIdentity] | None = None
    progress: Mapping[str, Any] | None = None
    safe = False

    def failed(stage: str, error: BaseException) -> None:
        errors.append({"stage": stage, "type": type(error).__name__, "error": str(error)})

    try:
        survivors = cleanup(deadline_at)
    except BaseException as error:
        failed("cleanup", error)
    if survivors is not None and not survivors:
        try:
            _remaining(deadline_at)
            progress = snapshot(deadline_at)
            # Serialization is also fallible; check before the final receipt.
            json.dumps(progress, allow_nan=False)
        except BaseException as error:
            progress = None
            failed("progress_snapshot", error)
        finally:
            try:
                release_lock()
            except BaseException as error:
                failed("release_lock", error)
        try:
            safe = verify_closed()
        except BaseException as error:
            failed("verify_closed", error)
    value: dict[str, Any] = {
        "window_identity": identity,
        "reason": reason,
        "status": "PAUSED" if safe and not errors else "NEEDS_HANDOFF",
        "ended_at": time.time(),
        "deadline_at": deadline_at,
        "progress": progress,
        "errors": errors,
        "survivors": None if survivors is None else [asdict(item) for item in survivors],
        "safe_to_sleep": safe,
        "learning_evidence_status": "NOT_ASSESSED",
    }
    publish_once(receipt_path, value)
    return value
