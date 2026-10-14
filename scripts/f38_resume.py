"""Resume a verified normal pause inside the same immutable window and budget."""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from typing import Any

from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import NeedsHandoff, ProtocolViolation, read_json


def _resume_checked(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f37 as runner
    from scripts import training_process_safety as native

    runner.verify_agent_configuration()
    if (root / "final.json").exists() or (root / "controller.lock").exists():
        raise NeedsHandoff("completed or occupied execution cannot resume")
    window = runner.active_window(root)
    if time.time() >= window["dispatch_stop_at"]:
        raise NeedsHandoff("original dispatch cutoff passed")
    state = read_json(root / "execution_status.json")
    if state.get("status") != "PAUSED":
        raise NeedsHandoff("only a verified normal PAUSED state can resume")
    runner.wait_previous_controller_cleanup(root)
    runner.verify_preflight(root)
    runner.verify_local_commit(root)
    folder = root / "windows" / window["window_id"]
    closure = read_json(folder / "closure.json")
    if (
        closure.get("safe_to_sleep") is not True
        or closure.get("survivors")
        or closure.get("execution_status_hash") != file_sha256(root / "execution_status.json")
        or closure.get("window_hash") != runner.window_hash(root)
    ):
        raise ProtocolViolation("normal pause closure binding differs")
    for row in runner.registered(root, window["window_id"]):
        actual = native.identity(row["pid"])
        if actual is not None and actual.created_ticks == row["created_ticks"]:
            raise NeedsHandoff("previous native process remains alive")
    if not (folder / "all_launch_intent.json").exists():
        raise NeedsHandoff("original all authorization missing")
    own = native.identity(os.getpid())
    if own is None:
        raise NeedsHandoff("resume native identity unavailable")
    token = uuid.uuid4().hex
    archive = folder / "resumes" / token
    archive.mkdir(parents=True)
    evidence = {
        "status": "SAME_WINDOW_RESUME",
        "at": time.time(),
        "writer_pid": own.pid,
        "writer_created_ticks": own.created_ticks,
        "window_sha256": runner.window_hash(root),
        "original_T0": read_json(root / "manifest.json")["started_at"],
        "deadline_at": window["stop_at"],
        "old_execution_status_sha256": file_sha256(root / "execution_status.json"),
        "archived_files": {},
    }
    # Files are known controller-state envelopes, never science receipts, seeds or budgets.
    for name in ("closure.json", "closing.json", "pause_result.json", "pause_request.json"):
        source = folder / name
        target = archive / name
        if not source.resolve().is_relative_to(
            root.resolve()
        ) or not target.resolve().is_relative_to(root.resolve()):
            raise ProtocolViolation("resume archive escapes root")
        if source.exists():
            evidence["archived_files"][name] = file_sha256(source)
            source.replace(target)
    runner.write_once(archive / "resume_intent.json", evidence)
    runner.atomic_json(
        root / "execution_status.json",
        {
            "status": "RESUMING",
            "resume_intent": str(archive / "resume_intent.json"),
            "window_id": window["window_id"],
            "at": time.time(),
        },
    )
    return evidence


def resume_same_window(root: Path) -> dict[str, Any]:
    from scripts import training_process_safety as native

    own = native.identity(os.getpid())
    if own is None:
        raise NeedsHandoff("resume native identity unavailable")
    path = root / "resume.lock"
    with path.open("x", encoding="utf-8") as stream:
        import json

        json.dump({"pid": own.pid, "created_ticks": own.created_ticks}, stream)
    try:
        value = _resume_checked(root)
    except BaseException:
        # A rejected/unknown resume is not silently retried.
        raise
    else:
        path.unlink()
        return value
