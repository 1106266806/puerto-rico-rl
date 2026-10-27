"""Explicit independently frozen OPS02 context, before importing scientific adapters."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any


def load_execution(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict):
        raise ValueError("execution object required")
    value: dict[str, Any] = raw
    legacy_fixture = (
        value.get("protocol") == "OPS_RELIABILITY_01"
        and value.get("qualification_only") is True
        and "ops_reliability02" in str(value.get("evidence", ""))
    )
    if value.get("schema") != 2 or (
        value.get("protocol") != "OPS_RELIABILITY_02" and not legacy_fixture
    ):
        raise ValueError("explicit OPS02 execution context required")
    roots = [Path(value[name]) for name in ("primary", "backup", "evidence")]
    if any(not p.is_absolute() for p in roots) or len({p.resolve() for p in roots}) != 3:
        raise ValueError("distinct absolute execution roots required")
    if any(a.resolve().is_relative_to(b.resolve()) for a in roots for b in roots if a != b):
        raise ValueError("execution roots cannot nest")
    names = ("network_end", "compute_end", "delivery_end", "writer_end", "observer_end", "hard_end")
    times = [value["window"][name] for name in names]
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in times):
        raise ValueError("finite execution deadlines required")
    if times != sorted(set(times)) or times[-1] != 1793233800:
        raise ValueError("OPS02 hard cutoff must be 2026-10-29 08:30 Beijing")
    if times != [1793230200, 1793231100, 1793232000, 1793232600, 1793233200, 1793233800]:
        raise ValueError("authorized shutdown reserve changed")
    value["execution_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return value
