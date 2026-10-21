"""Standard-library evidence first; diagnostics and Git backup are separate outcomes."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any


def atomic_once(path: Path, value: Any) -> str:
    if os.name == "nt":
        text = os.path.abspath(str(path))
        slash = chr(92)
        prefix = slash * 2 + "?" + slash
        if not text.startswith(prefix):
            text = (
                prefix + "UNC" + slash + text[2:] if text.startswith(slash * 2) else prefix + text
            )
        path = Path(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return hashlib.sha256(payload).hexdigest().upper()


def diagnose(command: list[str], cwd: Path, finish: float) -> dict[str, Any]:
    remaining = min(10.0, finish - time.time())
    if remaining <= 0:
        return dict(status="UNAVAILABLE", error="diagnostic deadline exhausted")
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=remaining,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return dict(
            status="PASS" if result.returncode == 0 else "UNAVAILABLE",
            returncode=result.returncode,
            stdout=result.stdout.decode("utf-8", errors="replace")[-65536:],
            stderr=result.stderr.decode("utf-8", errors="replace")[-65536:],
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return dict(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")


def minimal_failure(
    directory: Path,
    *,
    failure: dict[str, Any],
    deadline: float,
    receipts: dict[str, Any],
    missing: list[str],
) -> dict[str, Any]:
    """Must complete before importing optional packages or executing an external command."""
    evidence = dict(
        protocol="stage_f51_historical_context_preflight_and_reaudit_v1",
        status="INCOMPLETE",
        effects="SEALED",
        failure=failure,
        deadline_at=deadline,
        recorded_at=time.time(),
        receipts=receipts,
        missing=missing,
        safe_to_sleep=False,
        original_execution_status="INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
    )
    digest = atomic_once(directory / "minimal_failure.json", evidence)
    receipt = dict(
        content_status="DELIVERED",
        minimal_failure_sha256=digest,
        backup_status="NOT_ATTEMPTED",
        external_exit_status="NOT_VERIFIED",
        safe_to_sleep=False,
    )
    atomic_once(directory / "minimal_content_receipt.json", receipt)
    return receipt


def append_diagnostics(directory: Path, workspace: Path, finish: float) -> dict[str, Any]:
    result = {
        name: diagnose(command, workspace, finish)
        for name, command in (
            ("branch", ["git", "branch", "--show-current"]),
            ("commit", ["git", "rev-parse", "HEAD"]),
            ("worktree", ["git", "status", "--short"]),
        )
    }
    atomic_once(directory / "optional_git_diagnostics.json", result)
    return result


def registered_diagnostics(directory: Path, finish: float) -> dict[str, Any]:
    """Optional production diagnostics use suspended, registered native children."""
    from scripts.f51_native import capture_command
    from scripts.f51_protocol import env

    result = {}
    for name, command in (
        ("branch", ["git", "branch", "--show-current"]),
        ("commit", ["git", "rev-parse", "HEAD"]),
        ("worktree", ["git", "status", "--short"]),
    ):
        try:
            remaining = min(10.0, finish - time.time())
            if remaining <= 0:
                raise TimeoutError("optional diagnostic time exhausted")
            code, out, err = capture_command(command, remaining, env())
            result[name] = dict(
                status="PASS" if code == 0 else "UNAVAILABLE",
                returncode=code,
                stdout=out.decode("utf-8", errors="replace")[-65536:],
                stderr=err.decode("utf-8", errors="replace")[-65536:],
            )
        except Exception as error:
            result[name] = dict(status="UNAVAILABLE", error=f"{type(error).__name__}: {error}")
    atomic_once(directory / "optional_git_diagnostics.json", result)
    return result
