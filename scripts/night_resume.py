"""Bind a verified complete-state receipt to the very next training task."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any


def verify_resume(repository: Path, value: dict[str, Any]) -> None:
    """Independently rehash committed pointers, checkpoints and protocol bindings."""
    artifacts, cursor = value.get("artifacts"), value.get("cursor")
    if (
        not isinstance(artifacts, dict)
        or not artifacts
        or not isinstance(cursor, dict)
        or not cursor
    ):
        raise ValueError("training restore requires artifacts and exact cursors")
    for name, expected in artifacts.items():
        if not isinstance(name, str) or "\\" in name or ":" in name:
            raise ValueError("canonical resume artifact path required")
        path = repository / name
        if (
            not isinstance(name, str)
            or Path(name).is_absolute()
            or any(part in {"..", ".git"} for part in name.split("/"))
            or not path.resolve().is_relative_to(repository.resolve())
            or path.is_symlink()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise ValueError(f"resume artifact changed or escaped repository: {name}")


def read_resume_receipt() -> tuple[str, dict[str, Any]]:
    """Read immutable task admission without assuming mutable outputs stayed frozen."""
    path = Path(os.environ["NIGHT_RESTORE_RECEIPT"])
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != os.environ["NIGHT_RESTORE_SHA256"]:
        raise ValueError("restore receipt changed")
    row = json.loads(raw)
    if (
        row["plan_sha256"] != os.environ["NIGHT_PLAN_SHA256"]
        or row["stage"] != os.environ["NIGHT_STAGE"]
    ):
        raise ValueError("restore receipt belongs to another plan/stage")
    if time.time() >= float(os.environ["NIGHT_DEADLINE"]):
        raise TimeoutError("training dispatch cutoff reached")
    return sha, row["resume"]


def consume_resume(repository: Path) -> tuple[str, dict[str, Any]]:
    """Call once before task dispatch and echo the digest as task.restored_from."""
    sha, resume = read_resume_receipt()
    verify_resume(repository, resume)
    return sha, resume


def verify_task_runtime(
    repository: Path, run_id: str, checkpoint: Path | None, samples: int, updates: int
) -> None:
    """Called by the real worker loader before it can accept the first update lease."""
    if os.environ.get("NIGHT_WORKLOAD") != "TRAINING":
        return
    _, resume = read_resume_receipt()
    cursor = resume["cursor"].get(run_id, {})
    base = cursor.get("updates")
    if type(base) is not int or not 0 <= base <= updates or samples != updates * 2048:
        raise ValueError("worker restored a different committed cursor")
    if cursor.get("added_samples") != base * 2048:
        raise ValueError("admitted sample/update counters differ")
    if checkpoint is None:
        if samples != 0 or updates != 0:
            raise ValueError("missing committed checkpoint for nonzero cursor")
    else:
        name = checkpoint.resolve().relative_to(repository.resolve()).as_posix()
        sha = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        if base == updates:
            if resume["artifacts"].get(name) != sha or cursor.get("checkpoint_sha256") != sha:
                raise ValueError("worker checkpoint differs from verified restore receipt")
        else:
            # A later wave in the SAME task legitimately advances the cursor.
            # Receipts survive checkpoint pruning; prove ancestry to admission.
            previous = cursor.get("receipt_sha256") if base else None
            if base and not isinstance(previous, str):
                raise ValueError("missing admitted receipt chain anchor")
            final = {}
            for update in range(base + 1, updates + 1):
                receipt = checkpoint.parent.parent / "receipts" / f"update_{update:06d}.json"
                raw = receipt.read_bytes()
                final = json.loads(raw)
                link = final.get("previous_receipt_sha256")
                if (
                    (link.lower() if isinstance(link, str) else link) != previous
                    or final.get("update_count") != update
                    or final.get("added_samples") != update * 2048
                ):
                    raise ValueError("worker progress is not descended from admitted receipt")
                previous = hashlib.sha256(raw).hexdigest()
            if str(final.get("sha256", "")).lower() != sha:
                raise ValueError("worker receipt and checkpoint hash differ")
