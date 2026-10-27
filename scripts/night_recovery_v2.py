"""Future-night per-issue recovery policy; no model service or scientific computation.

Frozen domain adapters diagnose failures. This module verifies their binding and
scope, accounts attempts across stages, and routes unsafe/unsolved cases to review.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from scripts.night_resume import verify_resume
from scripts.training_runtime_safety import publish_once

if TYPE_CHECKING:
    from scripts.night_recovery import Supervisor

DIAGNOSIS_CHECKS = (
    "root_cause_verified",
    "inputs_verified",
    "scientific_state_verified",
    "processes_stopped",
    "repair_scope_verified",
)


def validate_policy(plan: dict[str, Any]) -> None:
    """Schema 1 is historical; schema 2 deliberately has no whole-night count cap."""
    from scripts.night_recovery import RecoveryBlocked

    if "max_attempts" in plan or "repair_seconds" in plan:
        raise RecoveryBlocked("schema 2 uses per-issue attempts and the original work deadline")
    if type(plan.get("allow_engineering_revision", False)) is not bool:
        raise RecoveryBlocked("engineering revision switch must be boolean")
    inherited = plan.get("inherited_attempts_by_issue", {})
    if not isinstance(inherited, dict) or any(
        not isinstance(k, str) or type(v) is not int or not 0 <= v <= 10
        for k, v in inherited.items()
    ):
        raise RecoveryBlocked("invalid inherited per-issue repair counters")
    spent = plan.get("inherited_repair_seconds", 0)
    import math

    if type(spent) not in (int, float) or not math.isfinite(spent) or spent < 0:
        raise RecoveryBlocked("invalid inherited repair duration")
    limit = plan.get("max_attempts_per_issue")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise RecoveryBlocked("per-issue attempt limit must be an integer from one to ten")
    issues = plan.get("issues")
    if not isinstance(issues, dict) or not issues:
        raise RecoveryBlocked("frozen issue definitions required; no renaming to reset attempts")
    for identity, issue in issues.items():
        if (
            not re.fullmatch(r"[a-z0-9_]{1,80}", identity)
            or not isinstance(issue, dict)
            or issue.get("impact") not in {"ENGINEERING", "MAJOR"}
            or issue.get("repair_kind") not in {"ENGINEERING", "TRANSIENT"}
            or not isinstance(issue.get("definition"), str)
            or not issue["definition"].strip()
        ):
            raise RecoveryBlocked("each issue needs a stable definition, impact and repair kind")
    if set(inherited) - set(issues):
        raise RecoveryBlocked("inherited roots must keep their stable registered identities")


def check_attempt(plan: dict[str, Any], events: list[dict[str, Any]], issue: str) -> None:
    """Count every started attempt for this cause, including unsuccessful validations."""
    from scripts.night_recovery import RecoveryBlocked

    if issue not in plan["issues"]:
        raise RecoveryBlocked("unregistered issue; requires diagnosis/scope review")
    if plan["issues"][issue]["impact"] == "MAJOR":
        raise RecoveryBlocked(f"major impact requires Astra review: {issue}")
    attempts = plan.get("inherited_attempts_by_issue", {}).get(issue, 0) + sum(
        r["kind"] == "REPAIR_STARTED" and r.get("issue_id") == issue for r in events
    )
    if attempts >= plan["max_attempts_per_issue"]:
        raise RecoveryBlocked(f"per-issue attempts exhausted; Astra review required: {issue}")


def state_inventory(controller: Supervisor) -> dict[str, str]:
    """Pin ignored scientific artifacts as well as tracked source during diagnosis."""
    from scripts.night_recovery import RecoveryBlocked, digest, relative

    result = {}
    for name in controller.plan["diagnosis_state_roots"]:
        root = relative(controller.repo, name)
        paths = root.rglob("*") if root.is_dir() else [root] if root.exists() else []
        for path in paths:
            if path.is_symlink() or not path.resolve().is_relative_to(controller.repo):
                raise RecoveryBlocked("diagnosis state root contains aliased/escaping artifact")
            if path.is_file():
                result[path.relative_to(controller.repo).as_posix()] = digest(path)
    return result


def diagnose(controller: Supervisor, role: str, directory: Path) -> str:
    """Diagnose a closed command without running it again or trusting stderr as commands."""
    from scripts.night_recovery import RecoveryBlocked, digest, read

    if read(directory / "closed.json").get("all_job_processes_exited") is not True:
        raise RecoveryBlocked("failed command process-tree exit is not proven")
    evidence = {str(p.resolve()): digest(p) for p in directory.iterdir() if p.is_file()}
    context = controller.root / "diagnoses" / f"{len(controller.events):04}.json"
    publish_once(context, {"role": role, "directory": str(directory), "artifacts": evidence})
    context_sha = digest(context)
    controller.diagnosis_context = context
    before = controller.inventory()
    scientific_before = state_inventory(controller)
    # A diagnosis is read-only. Repairs require a separate counted transaction.
    for attempt in range(1, controller.plan["max_attempts_per_issue"] + 1):
        controller.remaining()
        started = time.monotonic()
        controller.event("DIAGNOSIS_STARTED", context=str(context), attempt=attempt)
        code, row = controller.adapter("diagnose")
        controller.event("DIAGNOSIS_FINISHED", elapsed=time.monotonic() - started)
        current_evidence = {str(p.resolve()): digest(p) for p in directory.iterdir() if p.is_file()}
        if controller.inventory() != before or current_evidence != evidence:
            raise RecoveryBlocked("diagnosis changed source or original failure evidence")
        if state_inventory(controller) != scientific_before:
            raise RecoveryBlocked("diagnosis changed scientific artifacts")
        if digest(context) != context_sha or row.get("context_sha256") != context_sha:
            raise RecoveryBlocked("diagnosis belongs to another failure")
        if code == 0 and row.get("status") == "UNRESOLVED":
            continue
        if code or row.get("status") != "DIAGNOSED":
            raise RecoveryBlocked("invalid diagnosis; preserve evidence for Astra review")
        issue = row.get("issue_id")
        if not isinstance(issue, str):
            raise RecoveryBlocked("diagnosis lacks a stable issue identity")
        check_attempt(controller.plan, controller.events, issue)
        if any(row.get("checks", {}).get(key) is not True for key in DIAGNOSIS_CHECKS):
            raise RecoveryBlocked("diagnosis cannot prove safe engineering recovery")
        if not isinstance(row.get("reason"), str) or not row["reason"].strip():
            raise RecoveryBlocked("diagnosis lacks a verified explanation")
        if controller.plan.get("workload") == "TRAINING":
            # Independent inspection must work even if the normal restore launcher failed.
            resume = row.get("resume", {})
            verify_resume(controller.repo, resume)
            if set(resume["artifacts"]) - (
                set(scientific_before) | set(controller.plan["protected_files"])
            ):
                raise RecoveryBlocked("diagnosis recovery artifacts outside pinned read-only scope")
            controller.diagnosed_resume = resume
        controller.event("DIAGNOSED", issue_id=issue, reason=row["reason"], context=str(context))
        return issue
    raise RecoveryBlocked("diagnosis unresolved after attempt limit; Astra review required")


def execute_stages(
    controller: Supervisor, baseline: dict[str, str], commit: str, completed: int
) -> int:
    """Run the frozen dependency chain, diagnosing startup failures before recovery."""
    from scripts.night_recovery import DiagnosisRequired, GateFailed, RecoveryBlocked

    for stage in controller.plan["stages"][completed:]:
        controller.stage = stage
        controller.stage_deadline = float(stage.get("deadline", controller.plan["work_deadline"]))
        controller.event("STAGE_STARTED", stage=stage["id"], phase=stage["phase"])
        task_complete = False
        while True:
            controller.remaining()
            try:
                controller.gate("restore")
                controller.check_scope(baseline, False)
                controller.git_identity(commit)
                if not task_complete:
                    code, row = controller.adapter("task")
                    controller.check_scope(baseline, False)
                    controller.git_identity(commit)
                    if code == 0 and row.get("status") == "COMPLETE":
                        task_complete = True
                    else:
                        if row.get("failure_kind") in {"INTEGRITY", "NUMERICAL", "SCIENTIFIC"}:
                            raise RecoveryBlocked(
                                "high-impact scientific/input failure; Astra review"
                            )
                        raise DiagnosisRequired("task", controller.last_directory)
                controller.gate("restore")
                controller.check_scope(baseline, False)
                controller.git_identity(commit)
                controller.event("STAGE_FINISHED", stage=stage["id"], commit=commit)
                break
            except DiagnosisRequired as failure:
                controller.check_scope(baseline, False)
                controller.git_identity(commit)
                controller.issue_id = diagnose(controller, failure.role, failure.directory)
                controller.git_identity(commit)
                kind = controller.plan["issues"][controller.issue_id]["repair_kind"]
                controller.event(
                    "FAILURE",
                    issue_id=controller.issue_id,
                    failure_kind=kind,
                    stage=stage["id"],
                    role=failure.role,
                )
                while True:
                    try:
                        commit = controller.repair(kind, baseline, commit)
                        break
                    except GateFailed:
                        if kind != "ENGINEERING":
                            raise
                baseline = controller.inventory()
                controller.diagnosed_resume = None
    controller.event("COMPLETE", commit=commit)
    return 0
