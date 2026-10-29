"""Local supervision freshness records, independent of model availability."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from experiment_ops.core import publish, read


def classify(now: float, last_success: float, pending_since: float | None) -> str:
    if now < last_success or (pending_since is not None and now < pending_since):
        return "CLOCK_ANOMALY"
    if now - last_success >= 3600:
        return "SUPERVISION_LOST"
    if pending_since is not None and now - pending_since >= 1800:
        return "PENDING_RISK"
    return "CURRENT"


def record(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"])
    successes = list((root / "heartbeat" / "success").glob("*.json"))
    last = max((float(read(p)["at"]) for p in successes), default=m["authorized_at"])
    requests = [
        p
        for p in (root / "repairs").rglob("request.json")
        if not (p.parent / "response.json").exists()
    ]
    since = min((p.stat().st_mtime for p in requests), default=None)
    now = time.time()
    value = {
        "at": now,
        "status": classify(now, last, since),
        "last_success": last,
        "pending": [str(p) for p in requests],
        "pending_since": since,
        "notification_guarantee": "NOT_PROVEN",
    }
    publish(root / "supervision" / f"{time.time_ns()}.json", value)
    return value
