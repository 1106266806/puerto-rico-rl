"""Persistent single-chat Sol requests; protected gates retain commit authority."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from scripts.night_recovery import EngineeringRevisionRequired, RecoveryBlocked, Supervisor

from ops_reliability.common import NETWORK_END, latest, publish, read, register, sha


def actual_context() -> dict[str, Any]:
    """Read the complete bounded binary tail, then select this chat's latest context."""
    thread = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if not thread:
        raise RecoveryBlocked("actual chat identity unavailable")
    paths = list((Path.home() / ".codex/sessions").rglob(f"*{thread}*.jsonl"))
    if not paths:
        raise RecoveryBlocked("actual rollout unavailable")
    path = max(paths, key=lambda p: p.stat().st_mtime_ns)
    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        offset = max(0, size - 16 * 1024 * 1024)
        stream.seek(offset)
        tail = stream.read()
    contexts = []
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        if row.get("type") == "turn_context":
            contexts.append(row)
    if not contexts:
        raise RecoveryBlocked("no actual context in bounded tail")
    row = contexts[-1]
    payload = row["payload"]
    effort = payload.get("effort") or payload.get("collaboration_mode", {}).get("settings", {}).get(
        "reasoning_effort"
    )
    tier = payload.get("service_tier")
    if (
        payload.get("model") != "gpt-6.1-sol"
        or effort != "xhigh"
        or tier not in (None, "default", "standard")
    ):
        raise RecoveryBlocked(
            "Sol/xhigh/default Standard context required; read-only preservation only"
        )
    import hashlib

    return {
        "thread_id": thread,
        "turn_id": payload.get("turn_id"),
        "timestamp": row["timestamp"],
        "model": payload["model"],
        "effort": effort,
        "service_tier": tier,
        "tier_interpretation": "default only; not independently proven" if tier is None else tier,
        "rollout": str(path),
        "read_bytes": len(tail),
        "offset": offset,
        "tail_sha256": hashlib.sha256(tail).hexdigest(),
    }


class ChatSupervisor(Supervisor):
    """Keep the native driver alive while the chat responds, without a waiting child."""

    def adapter(self, role: str) -> tuple[int, dict[str, Any]]:
        if role not in {"diagnose", "repair"}:
            return super().adapter(role)
        self.protected()
        if time.time() >= NETWORK_END:
            raise TimeoutError("new chat/model repair requests closed at network boundary")
        request_dir = self.root / "agent_requests" / f"{len(self.events):04}_{role}"
        from scripts.night_recovery_v2 import state_inventory

        scientific_before = state_inventory(self)
        request = {
            "protocol": "OPS_RELIABILITY_02",
            "role": role,
            "stage": self.stage["id"],
            "plan": str(self.path),
            "plan_sha256": self.sha,
            "issue_id": self.issue_id,
            "failure_directory": str(self.last_directory),
            "diagnosis_context": str(self.diagnosis_context) if self.diagnosis_context else None,
            "diagnosis_context_sha256": sha(self.diagnosis_context)
            if self.diagnosis_context
            else None,
            "allowed_files": self.plan["production_repair_files"] if role == "repair" else [],
            "repository": str(self.repo),
            "baseline_inventory": self.inventory(),
            "resume": self.diagnosed_resume or self.resume,
            "requested_at": time.time(),
            "expires_at": min(self.cutoff, NETWORK_END),
            "thread_id": self.plan["agent_thread_id"],
            "issues": self.plan["issues"],
            "previous_validation": str(self.last_directory),
        }
        publish(request_dir / "request.json", request)
        self.event("AGENT_REQUEST", role=role, request=str(request_dir / "request.json"))
        latest(
            self.root / "agent_status.json",
            {
                "status": "WAITING_FOR_SOL",
                "request": str(request_dir / "request.json"),
                "role": role,
                "stage": self.stage["id"],
                "pid": os.getpid(),
            },
        )
        while not (request_dir / "response.json").exists():
            self.remaining()
            if time.time() >= request["expires_at"]:
                raise TimeoutError("agent request expired; preserve without retry")
            time.sleep(0.25)
        self.remaining()
        response = read(request_dir / "response.json")
        claim = read(request_dir / "claim.json")
        for context in (claim["context"], response.get("context", {})):
            if (
                context.get("thread_id") != request["thread_id"]
                or context.get("model") != "gpt-6.1-sol"
                or context.get("effort") != "xhigh"
                or context.get("service_tier") not in (None, "default", "standard")
            ):
                raise RecoveryBlocked("agent response context mismatch")
        if (
            response.get("request_sha256") != sha(request_dir / "request.json")
            or response.get("claim_sha256") != sha(request_dir / "claim.json")
            or claim["context"]["thread_id"] != request["thread_id"]
            or response.get("responded_at", float("inf")) >= request["expires_at"]
        ):
            raise RecoveryBlocked("stale/foreign agent response")
        if response.get("status") == "ENGINEERING_REVISION_REQUIRED":
            from scripts.night_resume import verify_resume

            if (
                role != "diagnose"
                or not self.plan.get("allow_engineering_revision")
                or response.get("impact") != "ENGINEERING"
                or not response.get("reason")
                or self.inventory() != request["baseline_inventory"]
                or state_inventory(self) != scientific_before
            ):
                raise RecoveryBlocked("engineering revision lacks unchanged-source/state proof")
            verify_resume(self.repo, request["resume"])
            self.protected()
            raise EngineeringRevisionRequired(response["reason"])
        if response.get("status") != "READY_FOR_GATE":
            raise RecoveryBlocked(
                "Sol requested preservation/Astra review: " + response.get("reason", "")
            )
        self.agent_issue = str(response.get("issue_id", ""))
        self.agent_reason = response.get("reason", "")
        if self.agent_issue not in self.plan["issues"] or not self.agent_reason:
            raise RecoveryBlocked("unregistered root cause or missing diagnosis")
        if role == "diagnose" and self.inventory() != request["baseline_inventory"]:
            raise RecoveryBlocked("chat diagnosis changed source")
        self.issue_id = self.agent_issue
        code, row = super().adapter(role)
        if role == "diagnose":
            row["issue_id"] = self.agent_issue
            row["reason"] = self.agent_reason
        self.event("AGENT_RESPONSE", role=role, response_sha256=sha(request_dir / "response.json"))
        latest(
            self.root / "agent_status.json", {"status": "GATE_RUNNING", "stage": self.stage["id"]}
        )
        return code, row

    def repair(self, kind: str, baseline: dict[str, str], commit: str) -> str:
        from scripts.night_recovery_v2 import state_inventory

        before = state_inventory(self)
        try:
            return super().repair(kind, baseline, commit)
        finally:
            if state_inventory(self) != before:
                raise RecoveryBlocked(
                    "repair changed scientific files, including uncommitted attempts"
                )


def pending(plan_path: Path) -> list[Path]:
    plan = read(plan_path)
    root = Path(plan["repository"]) / plan["evidence"] / "agent_requests"
    return [
        p for p in sorted(root.glob("*/request.json")) if not (p.parent / "response.json").exists()
    ]


def claim(request_path: Path) -> dict[str, Any]:
    context = actual_context()
    request = read(request_path)
    if context["thread_id"] != request["thread_id"] or time.time() >= request["expires_at"]:
        raise RecoveryBlocked("foreign/expired request")
    target = request_path.parent / "claim.json"
    value = {"request_sha256": sha(request_path), "context": context, "claimed_at": time.time()}
    if target.exists():
        old = read(target)
        if (
            old["request_sha256"] != sha(request_path)
            or old["context"]["thread_id"] != context["thread_id"]
        ):
            raise RecoveryBlocked("conflicting claim")
        return old
    from ops_reliability.common import exclusive_claim

    try:
        exclusive_claim(target, value)
    except ValueError:
        # Another command from this same chat may win a forced simultaneous claim.
        old = read(target)
        if (
            old["request_sha256"] != sha(request_path)
            or old["context"]["thread_id"] != context["thread_id"]
        ):
            raise RecoveryBlocked("conflicting concurrent claim") from None
        return old
    register("sol_claim")
    return value


def respond(request_path: Path, issue: str, reason: str, *, status: str = "READY_FOR_GATE") -> None:
    context = actual_context()
    request = read(request_path)
    target = request_path.parent / "claim.json"
    claimed = read(target)
    if (
        context["thread_id"] != request["thread_id"]
        or claimed["request_sha256"] != sha(request_path)
        or time.time() >= request["expires_at"]
        or time.time() >= NETWORK_END
    ):
        raise RecoveryBlocked("expired/mismatched response")
    revision = status == "ENGINEERING_REVISION_REQUIRED" and request["role"] == "diagnose"
    if (issue not in request["issues"] and not revision) or not reason.strip():
        raise RecoveryBlocked("stable registered issue and actual diagnosis required")
    publish(
        request_path.parent / "response.json",
        {
            "request_sha256": sha(request_path),
            "claim_sha256": sha(target),
            "status": status,
            "issue_id": issue,
            "reason": reason,
            "responded_at": time.time(),
            "context": context,
            "impact": "ENGINEERING" if revision else None,
        },
    )
    register("sol_response")
