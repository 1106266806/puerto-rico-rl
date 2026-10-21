"""Validate a live app quota observation without translating token cost to quota."""

from __future__ import annotations

from typing import Any


def validate_api_evidence(observation: dict[str, Any]) -> None:
    import json

    evidence = observation["api_evidence"]
    windows: list[dict[str, Any]] = []
    permissions: list[Any] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if "ordinaryUsageAllowed" in value:
                permissions.append(value["ordinaryUsageAllowed"])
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
    if type(used) not in (int, float) or not 0 <= used <= 100:
        raise ValueError("weekly quota must be a known percentage")
    if not permissions or any(value is not True for value in permissions):
        raise ValueError("ordinary account usage is unavailable or disallowed")
    if not windows or any(type(w.get("usedPercent")) not in (int, float) for w in windows):
        raise ValueError("raw weekly quota window unavailable")
    # Conflicting buckets cannot be silently selected as the most permissive one.
    if any(w["usedPercent"] != used for w in windows):
        raise ValueError("raw API weekly quota differs or is ambiguous")
    if not any(type(w.get("resetsAt")) in (int, float) for w in windows):
        raise ValueError("raw weekly reset evidence missing")


def admission_policy() -> dict[str, Any]:
    """Authenticate the user's quota override without changing an old window."""
    from pathlib import Path

    from scripts.f51_context import DEADLINE, ENGINEERING, PROTOCOL, WORKSPACE, read
    from scripts.f51_protocol import sha

    path = ENGINEERING / "quota_policy_override.json"
    value = read(path)
    prompt = WORKSPACE / "prompts/98_STAGE_F51_HISTORICAL_CONTEXT_PREFLIGHT_AND_REAUDIT_PROMPT.md"
    if (
        value.get("protocol") != PROTOCOL
        or value.get("status") != "USER_AUTHORIZED"
        or Path(value.get("authorization_prompt", "")).as_posix()
        != prompt.relative_to(WORKSPACE).as_posix()
        or value.get("authorization_prompt_sha256") != sha(prompt)
        or value.get("weekly_used_percent_cap", "MISSING") is not None
        or value.get("ordinary_usage_allowed_required") is not True
        or value.get("fresh_observation_required") is not True
        or value.get("deadline_at") != DEADLINE
    ):
        raise ValueError("F51 quota override authorization differs")
    return dict(value, policy_sha256=sha(path))
