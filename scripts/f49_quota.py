"""Validate a live app quota observation without translating token cost to quota."""

from __future__ import annotations

from typing import Any


def validate_api_evidence(observation: dict[str, Any]) -> None:
    import json

    evidence = observation["api_evidence"]
    windows: list[dict[str, Any]] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("windowDurationMins") == 10080:
                windows.append(value)
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and value.lstrip().startswith(("{", "[")):
            try:
                walk(json.loads(value))
            except json.JSONDecodeError:
                pass

    walk(evidence)
    used = observation["weekly_used_percent"]
    if not windows or any(type(w.get("usedPercent")) not in (int, float) for w in windows):
        raise ValueError("raw weekly quota window unavailable")
    # Conflicting buckets cannot be silently selected as the most permissive one.
    if any(w["usedPercent"] != used for w in windows):
        raise ValueError("raw API weekly quota differs or is ambiguous")
    if not any(type(w.get("resetsAt")) in (int, float) for w in windows):
        raise ValueError("raw weekly reset evidence missing")
