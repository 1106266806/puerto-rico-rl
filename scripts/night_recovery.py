"""Opt-in future-night repair supervisor; imports never start scientific work.

Adapters are frozen, noninteractive commands. Unknown exits are not classified
by guessing from log text. The supervisor verifies Git, scope and receipt binding
itself; domain validation and complete-state equivalence belong to frozen adapters.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from scripts.night_process import run_tree  # noqa: E402
from scripts.night_resume import verify_resume  # noqa: E402
from scripts.training_runtime_safety import publish_once  # noqa: E402

GATES = {
    "validate": ("regression", "full_required_checks", "scientific_semantics_unchanged"),
    "restore": (
        "inputs_verified",
        "complete_state_verified",
        "source_compatible",
        "counters_verified",
        "no_duplicate_work",
        "processes_stopped",
    ),
}


class RecoveryBlocked(RuntimeError):
    """Evidence or pre-authorized repair limits do not permit continuation."""


class EngineeringRevisionRequired(RecoveryBlocked):
    """Pause dependencies for a reviewed Sol engineering revision, not an Astra escalation."""


class GateFailed(RecoveryBlocked):
    """A diagnosed engineering repair did not pass its unchanged validator."""


class DiagnosisRequired(RecoveryBlocked):
    """A stopped command needs independent diagnosis before any re-dispatch."""

    def __init__(self, role: str, directory: Path):
        super().__init__(f"{role}: unclassified failure; see {directory}")
        self.role = role
        self.directory = directory


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise RecoveryBlocked("expected JSON object")
    return value


def relative(repository: Path, name: str) -> Path:
    if not name or "\\" in name or ":" in name or name.startswith("/"):
        raise RecoveryBlocked("canonical repository-relative path required")
    if any(p in {".", "..", ".git"} for p in name.split("/")):
        raise RecoveryBlocked("unsafe relative path")
    path = repository / name
    if not path.resolve().is_relative_to(repository.resolve()) or path.is_symlink():
        raise RecoveryBlocked("path escapes repository or is a symlink")
    return path


def load_plan(path: Path) -> dict[str, Any]:
    plan = read(path)
    if plan.get("workload", "ENGINEERING") not in {"ENGINEERING", "TRAINING"}:
        raise RecoveryBlocked("unsupported workload")
    if plan.get("schema") not in (1, 2) or plan.get("phase") not in {
        "PREPRODUCTION",
        "PRODUCTION",
        "MAINTENANCE",
    }:
        raise RecoveryBlocked("unsupported recovery plan")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", plan.get("night_id", "")):
        raise RecoveryBlocked("stable authorized night id required")
    numeric = ["hard_deadline", "work_deadline", "command_seconds"]
    if plan["schema"] == 1:
        numeric.append("repair_seconds")
    for key in numeric:
        value = plan[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RecoveryBlocked(f"invalid {key}")
        if not math.isfinite(value) or value <= 0:
            raise RecoveryBlocked(f"invalid {key}")
    if plan["work_deadline"] > plan["hard_deadline"] - 5:
        raise RecoveryBlocked("at least five seconds required for independent final cleanup")
    if plan["schema"] == 1:
        if not 0 < plan["repair_seconds"] <= 5400:
            raise RecoveryBlocked("repair budget exceeds ninety minutes")
        if type(plan["max_attempts"]) is not int or not 1 <= plan["max_attempts"] <= 2:
            raise RecoveryBlocked("at most two recovery attempts per night")
    else:
        from scripts.night_recovery_v2 import validate_policy

        validate_policy(plan)
    if not re.fullmatch(r"[0-9a-f]{40}", plan["baseline_commit"]):
        raise RecoveryBlocked("full local commit required")
    if plan["branch"] in {"main", "master", ""} or plan["branch"].startswith("release/"):
        raise RecoveryBlocked("development branch required")
    repository = Path(plan["repository"]).resolve()
    evidence = relative(repository, plan["evidence"])
    if not plan["evidence"].startswith("runs/") or evidence == path.parent:
        raise RecoveryBlocked("separate runs/ evidence directory required")
    if plan["schema"] == 2:
        roots = plan.get("diagnosis_state_roots")
        if not isinstance(roots, list) or not roots or not all(isinstance(p, str) for p in roots):
            raise RecoveryBlocked("explicit read-only scientific state roots required")
        for name in roots:
            state_root = relative(repository, name)
            if evidence.is_relative_to(state_root) or state_root.is_relative_to(evidence):
                raise RecoveryBlocked("diagnosis state and supervisor evidence must be separate")
    allowed = plan["repair_files"]
    if not isinstance(allowed, list) or len(set(allowed)) != len(allowed):
        raise RecoveryBlocked("unique explicit repair paths required")
    for name in allowed:
        relative(repository, name)
        if not name.startswith(("scripts/", "tests/training/")) or not name.endswith(".py"):
            raise RecoveryBlocked("only enumerated engineering code/new tests can be repaired")
        if name in {
            "scripts/night_recovery.py",
            "scripts/night_recovery_v2.py",
            "scripts/night_process.py",
            "scripts/night_resume.py",
            "scripts/training_recovery_checks.py",
            "scripts/training_process_safety.py",
            "scripts/training_runtime_safety.py",
            "scripts/training_window_safety.py",
            "scripts/f35_maintenance.py",
        }:
            raise RecoveryBlocked("supervision and safety implementation cannot repair itself")
    protected = plan["protected_files"]
    if not protected or set(allowed) & set(protected):
        raise RecoveryBlocked("scientific inputs and validators must be protected")
    if plan.get("inherited_attempts_by_issue"):
        history_name = plan.get("inherited_history_file", "")
        if history_name not in protected:
            raise RecoveryBlocked("inherited attempts require a protected revision history")
        history_path = relative(repository, history_name)
        history = read(history_path)
        if (
            digest(history_path) != protected[history_name]
            or history.get("status") != "PASS"
            or history.get("attempts_by_issue") != plan["inherited_attempts_by_issue"]
            or history.get("repair_seconds") != plan.get("inherited_repair_seconds")
        ):
            raise RecoveryBlocked("revision ledger inheritance differs")
    isolated = plan.get("production_repair_files", [])
    if (
        not isinstance(isolated, list)
        or len(set(isolated)) != len(isolated)
        or set(isolated) - set(allowed)
    ):
        raise RecoveryBlocked("production repairs require an explicit subset of engineering files")
    for name, sha in protected.items():
        relative(repository, name)
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise RecoveryBlocked("protected SHA256 required")
    roles = ["task", "repair", "validate", "restore"]
    if plan["schema"] == 2:
        roles.append("diagnose")
    for role in roles:
        command = plan["commands"][role]
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(arg, str) and arg for arg in command)
        ):
            raise RecoveryBlocked("noninteractive argv commands required")
        # Python hook sources must themselves be immutable and independently reviewed.
        # The task's faulty engineering module may be an explicitly editable exception.
        for arg in command[1:]:
            if arg.endswith(".py"):
                script = Path(arg)
                script = script if script.is_absolute() else repository / script
                if not script.resolve().is_relative_to(repository):
                    raise RecoveryBlocked("hook source must be in the reviewed repository")
                name = script.resolve().relative_to(repository).as_posix()
                if name not in protected and not (role == "task" and name in allowed):
                    raise RecoveryBlocked("repair and gate hooks must be protected")
    stages = plan.get("stages", [{"id": "task", "phase": plan["phase"]}])
    order = {"PREPRODUCTION": 0, "PRODUCTION": 1, "MAINTENANCE": 2}
    if not isinstance(stages, list) or not stages:
        raise RecoveryBlocked("nonempty frozen stages required")
    identifiers = []
    phases = []
    for stage in stages:
        if not re.fullmatch(r"[a-z0-9_]+", stage.get("id", "")):
            raise RecoveryBlocked("canonical stage id required")
        if stage.get("phase") not in order:
            raise RecoveryBlocked("unknown stage phase")
        deadline = stage.get("deadline", plan["work_deadline"])
        if (
            isinstance(deadline, bool)
            or not isinstance(deadline, (int, float))
            or not math.isfinite(deadline)
            or deadline <= 0
            or deadline > plan["work_deadline"]
        ):
            raise RecoveryBlocked("stage cannot extend the frozen work deadline")
        identifiers.append(stage["id"])
        phases.append(order[stage["phase"]])
    if len(set(identifiers)) != len(identifiers) or phases != sorted(phases):
        raise RecoveryBlocked("duplicate stage or backwards scientific phase transition")
    if plan.get("workload") == "TRAINING":
        window_name = plan.get("training_window_file", "")
        if window_name not in protected:
            raise RecoveryBlocked("training requires a protected original execution window")
        window = read(relative(repository, window_name))
        if digest(relative(repository, window_name)) != protected[window_name]:
            raise RecoveryBlocked("training window binding changed")
        for key in ("stop_at", "compute_finish_at"):
            if type(window.get(key)) not in (int, float) or not math.isfinite(window[key]):
                raise RecoveryBlocked("invalid original execution deadline")
        if plan["hard_deadline"] > window["stop_at"] or any(
            stage.get("deadline", plan["work_deadline"]) > window["compute_finish_at"]
            for stage in stages
            if stage["phase"] == "PRODUCTION"
        ):
            raise RecoveryBlocked("training plan extends original execution cutoff")
    plan["stages"] = stages
    return plan


def read_events(root: Path, sha: str) -> list[dict[str, Any]]:
    """Read a complete published prefix without creating or changing any files."""
    rows: list[dict[str, Any]] = []
    previous = None
    for index, path in enumerate(sorted((root / "events").glob("*.json"))):
        row = read(path)
        if (
            path.name != f"{index:04}.json"
            or row["plan_sha256"] != sha
            or row["previous_sha256"] != previous
        ):
            raise RecoveryBlocked("journal chain or frozen night identity differs")
        rows.append(row)
        previous = digest(path)
    return rows


def status(path: Path) -> dict[str, Any]:
    """Summarize the bound night without starting work or resetting its clock."""
    plan = load_plan(path)
    sha = digest(path)
    repository = Path(plan["repository"]).resolve()
    root = relative(repository, plan["evidence"])
    registry = repository / "runs/night_recovery_registry" / (plan["night_id"] + ".json")
    if registry.exists() and read(registry) != {"plan_sha256": sha, "evidence": plan["evidence"]}:
        raise RecoveryBlocked("night registry binding changed")
    rows = read_events(root, sha)
    final = (
        rows[-1]
        if rows
        and rows[-1]["kind"]
        in {"COMPLETE", "BLOCKED", "NEEDS_ASTRA", "ENGINEERING_REVISION_REQUIRED"}
        else None
    )
    return {
        "status": final["kind"] if final else "RUNNING_OR_INTERRUPTED" if rows else "NOT_STARTED",
        "reason": final.get("reason") if final else None,
        "attempts": sum(plan.get("inherited_attempts_by_issue", {}).values())
        + sum(r["kind"] == "REPAIR_STARTED" for r in rows),
        "repair_seconds": plan.get("inherited_repair_seconds", 0)
        + sum(r["elapsed"] for r in rows if r["kind"] == "REPAIR_FINISHED"),
        "attempts_by_issue": {
            issue: plan.get("inherited_attempts_by_issue", {}).get(issue, 0)
            + sum(r["kind"] == "REPAIR_STARTED" and r.get("issue_id") == issue for r in rows)
            for issue in sorted(
                {r["issue_id"] for r in rows if r.get("issue_id")}
                | set(plan.get("inherited_attempts_by_issue", {}))
            )
        },
        "completed_stages": [r["stage"] for r in rows if r["kind"] == "STAGE_FINISHED"],
        "hard_deadline": plan["hard_deadline"],
        "evidence": str(root),
    }


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    """OS lock survives neither process death nor PID reuse; file is never unlinked."""
    if sys.platform != "win32":
        raise RuntimeError("native night supervision requires Windows")
    import msvcrt

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RecoveryBlocked("another supervisor owns this night") from error
        try:
            if not stream.read(1):
                stream.write(b"0")
                stream.flush()
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class Supervisor:
    """Immutable attempt journal plus bounded repair/validate/commit/restore loop."""

    def __init__(self, path: Path):
        self.path = path.resolve()
        self.plan = load_plan(self.path)
        self.sha = digest(self.path)
        self.repo = Path(self.plan["repository"]).resolve()
        self.root = relative(self.repo, self.plan["evidence"])
        self.root.mkdir(parents=True, exist_ok=True)
        self.cutoff = float(self.plan["work_deadline"])
        self.monotonic_end = time.monotonic() + max(0, self.cutoff - time.time())
        self.repair_monotonic_end = math.inf
        self.events: list[dict[str, Any]] = []
        self.resume: dict[str, Any] = {}
        self.restore_receipt = self.root / "unset_restore_receipt"
        self.last_receipt = self.root / "unset_receipt"
        self.restore_sha = ""
        self.stage = self.plan["stages"][0]
        # Completed phases may already be past their cutoff when a later phase
        # resumes. Apply a phase cutoff only after resolving the committed prefix.
        self.stage_deadline = self.cutoff
        self.issue_id = ""
        self.diagnosis_context: Path | None = None
        self.diagnosed_resume: dict[str, Any] | None = None
        self.last_directory = self.root / "unset_command"

    def remaining(self) -> float:
        seconds = min(
            self.cutoff - time.time(),
            self.monotonic_end - time.monotonic(),
            self.repair_monotonic_end - time.monotonic(),
            self.stage_deadline - time.time(),
        )
        if seconds <= 0:
            raise TimeoutError("original work/repair cutoff reached")
        return seconds

    def event(self, kind: str, **fields: Any) -> None:
        value = {"kind": kind, "at": time.time(), "plan_sha256": self.sha, **fields}
        index = len(self.events)
        value["previous_sha256"] = (
            digest(self.root / "events" / f"{index - 1:04}.json") if index else None
        )
        publish_once(self.root / "events" / f"{index:04}.json", value)
        self.events.append(value)

    def load_events(self) -> None:
        # Repository-wide identity prevents resetting the same night by changing
        # the evidence path or cloning its plan with a new cutoff.
        publish_once(
            self.repo / "runs/night_recovery_registry" / (self.plan["night_id"] + ".json"),
            {"plan_sha256": self.sha, "evidence": self.plan["evidence"]},
        )
        publish_once(self.root / "binding.json", {"plan_sha256": self.sha})
        self.events = read_events(self.root, self.sha)

    def command(self, argv: list[str], role: str) -> tuple[int, Path]:
        self.remaining()
        directory = self.root / "commands" / f"{role}_{uuid.uuid4().hex}"
        deadline = time.time() + min(self.remaining(), self.plan["command_seconds"])
        report = directory / "receipt.json"
        code = run_tree(
            argv,
            self.repo,
            directory,
            deadline,
            {
                "NIGHT_RECEIPT": str(report),
                "NIGHT_PLAN": str(self.path),
                "NIGHT_PLAN_SHA256": self.sha,
                "NIGHT_TOKEN": directory.name,
                "NIGHT_EVIDENCE": str(self.root),
                "NIGHT_DEADLINE": str(deadline),
                "NIGHT_STAGE": self.stage["id"],
                "NIGHT_PHASE": self.stage["phase"],
                "NIGHT_WORKLOAD": self.plan.get("workload", "ENGINEERING"),
                "NIGHT_RESTORE_RECEIPT": str(getattr(self, "restore_receipt", "")),
                "NIGHT_RESTORE_SHA256": getattr(self, "restore_sha", ""),
                "NIGHT_ISSUE_ID": self.issue_id,
                "NIGHT_DIAGNOSIS_CONTEXT": str(self.diagnosis_context or ""),
            },
        )
        self.event("COMMAND", role=role, exit_code=code, directory=str(directory))
        self.remaining()
        return code, directory

    def git(self, *args: str) -> bytes:
        code, directory = self.command(["git", *args], "git")
        if code:
            raise RecoveryBlocked(f"Git failed: {args[0]}; see {directory}")
        return (directory / "stdout.log").read_bytes()

    def inventory(self) -> dict[str, str]:
        paths = self.git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        result = {}
        for name in paths.decode("utf-8").split("\0"):
            if name:
                path = relative(self.repo, name)
                if not path.is_file():
                    raise RecoveryBlocked(f"missing/nonregular source: {name}")
                result[name] = digest(path)
        return result

    def protected(self) -> None:
        if digest(self.path) != self.sha:
            raise RecoveryBlocked("plan changed")
        for name, sha in self.plan["protected_files"].items():
            if digest(relative(self.repo, name)) != sha:
                raise RecoveryBlocked(f"protected input changed: {name}")

    def git_identity(self, expected: str) -> None:
        if self.git("branch", "--show-current").decode().strip() != self.plan["branch"]:
            raise RecoveryBlocked("branch changed")
        if self.git("remote", "get-url", "origin").decode().strip() != self.plan["origin"]:
            raise RecoveryBlocked("remote identity changed")
        if self.git("rev-parse", "HEAD").decode().strip() != expected:
            raise RecoveryBlocked("unexpected commit/history change")
        self.git("cat-file", "-e", f"{expected}^{{commit}}")
        if self.git("diff", "--cached", "--name-only", "-z"):
            raise RecoveryBlocked("existing staged work must not be included")

    def clean(self) -> None:
        if self.git("diff", "HEAD", "--name-only", "-z"):
            raise RecoveryBlocked("execution source is not committed")

    def adapter(self, role: str) -> tuple[int, dict[str, Any]]:
        self.protected()
        training = self.plan.get("workload") == "TRAINING"
        if training and role == "task":
            if not getattr(self, "restore_sha", ""):
                raise RecoveryBlocked("training task lacks a verified restore receipt")
            if digest(self.restore_receipt) != self.restore_sha:
                raise RecoveryBlocked("restore receipt changed before dispatch")
            verify_resume(self.repo, self.resume)
        self.event("ADAPTER_STARTED", role=role, stage=self.stage["id"])
        code, directory = self.command(self.plan["commands"][role], role)
        self.last_directory = directory
        receipt = directory / "receipt.json"
        if not receipt.exists():
            if self.plan["schema"] == 2 and role in {"task", "restore"}:
                raise DiagnosisRequired(role, directory)
            raise RecoveryBlocked(f"{role}: unknown exit/missing bound receipt")
        row = read(receipt)
        if row.get("plan_sha256") != self.sha or row.get("token") != directory.name:
            raise RecoveryBlocked(f"{role}: stale or mismatched receipt")
        self.event("RECEIPT", role=role, path=str(receipt), sha256=digest(receipt))
        self.protected()
        if training and role == "task" and row.get("restored_from") != self.restore_sha:
            raise RecoveryBlocked("training task did not consume the verified restore point")
        self.last_receipt = receipt
        return code, row

    def gate(self, role: str, *, engineering: bool = False) -> None:
        code, row = self.adapter(role)
        required = GATES[role]
        if role == "validate" and self.stage["phase"] == "PRODUCTION" and engineering:
            required += ("repair_outside_frozen_dependencies", "scientific_state_unchanged")
        if code or any(row.get("checks", {}).get(key) is not True for key in required):
            if (
                self.plan["schema"] == 2
                and role == "restore"
                and row.get("failure_kind") in {"ENGINEERING", "TRANSIENT"}
            ):
                raise DiagnosisRequired(role, self.last_directory)
            raise GateFailed(f"{role} gate failed")
        if role == "restore" and self.plan.get("workload") == "TRAINING":
            if row.get("stage") != self.stage["id"]:
                raise RecoveryBlocked("restore receipt stage differs")
            verify_resume(self.repo, row.get("resume", {}))
            self.resume = row["resume"]
            self.restore_receipt = self.last_receipt
            self.restore_sha = digest(self.restore_receipt)

    def check_scope(self, before: dict[str, str], allow_edits: bool) -> list[str]:
        after = self.inventory()
        changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
        scope = (
            self.plan.get("production_repair_files", [])
            if self.stage["phase"] == "PRODUCTION"
            else self.plan["repair_files"]
        )
        allowed = set(scope) if allow_edits else set()
        if set(changed) - allowed or set(before) - set(after):
            raise RecoveryBlocked(f"out-of-scope edit/deletion: {changed}")
        return changed

    def repair(self, kind: str, baseline: dict[str, str], commit: str) -> str:
        attempts = [row for row in self.events if row["kind"] == "REPAIR_STARTED"]
        finished = [row for row in self.events if row["kind"] == "REPAIR_FINISHED"]
        if len(attempts) != len(finished):
            raise RecoveryBlocked("unfinished repair requires evidence reconciliation; no reset")
        spent = sum(row["elapsed"] for row in finished) + self.plan.get(
            "inherited_repair_seconds", 0
        )
        if self.plan["schema"] == 1:
            if len(attempts) >= self.plan["max_attempts"] or spent >= self.plan["repair_seconds"]:
                raise RecoveryBlocked("night recovery budget exhausted")
            allowance = self.plan["repair_seconds"] - spent
        else:
            from scripts.night_recovery_v2 import check_attempt

            check_attempt(self.plan, self.events, self.issue_id)
            allowance = self.remaining()
            if spent >= 5400 and not any(r["kind"] == "REPAIR_TIME_WARNING" for r in self.events):
                self.event("REPAIR_TIME_WARNING", elapsed=spent, action="continue_within_deadline")
        engineering = kind == "ENGINEERING"
        if (
            engineering
            and self.stage["phase"] == "PRODUCTION"
            and not self.plan.get("production_repair_files")
        ):
            raise RecoveryBlocked("scientific production cannot hot-patch its frozen source")
        started = time.time()
        started_monotonic = time.monotonic()
        self.repair_monotonic_end = started_monotonic + allowance
        self.cutoff = min(self.cutoff, started + allowance)
        self.event(
            "REPAIR_STARTED",
            attempt=len(attempts) + 1,
            failure_kind=kind,
            issue_id=self.issue_id,
            repair_deadline=self.cutoff,
            remaining_budget=allowance,
        )
        self.remaining()
        # Establish the recovery point BEFORE any repair hook can touch ignored
        # scientific artifacts. A post-repair boolean alone cannot prove this.
        before_resume = None
        if self.plan.get("workload") == "TRAINING":
            if self.plan["schema"] == 2 and self.diagnosed_resume is not None:
                verify_resume(self.repo, self.diagnosed_resume)
                before_resume = self.diagnosed_resume
            else:
                self.gate("restore")
                before_resume = self.resume
        try:
            if engineering:
                code, row = self.adapter("repair")
                if code or row.get("status") != "REPAIRED":
                    raise GateFailed("repair adapter failed")
            self.check_scope(baseline, engineering)
            self.git_identity(commit)
            candidate = self.inventory()
            self.gate("validate", engineering=engineering)
            if before_resume is not None:
                verify_resume(self.repo, before_resume)
            if self.inventory() != candidate:
                raise RecoveryBlocked("validator changed source")
        except GateFailed:
            if before_resume is not None:
                verify_resume(self.repo, before_resume)
            self.protected()
            self.check_scope(baseline, engineering)
            self.git_identity(commit)
            self.event(
                "REPAIR_FINISHED",
                commit=commit,
                elapsed=time.monotonic() - started_monotonic,
                passed=False,
                inventory=baseline,
            )
            self.cutoff = float(self.plan["work_deadline"])
            self.repair_monotonic_end = math.inf
            raise
        self.check_scope(baseline, engineering)
        self.git_identity(commit)
        # Validators cannot silently alter source after their PASS.
        validated = self.inventory()
        changed = self.check_scope(baseline, engineering)
        self.git_identity(commit)
        self.protected()
        if changed:
            self.git("diff", "--check")
            self.git("add", "--", *changed)
            staged = set(self.git("diff", "--cached", "--name-only", "-z").decode().split("\0")) - {
                ""
            }
            if staged != set(changed):
                raise RecoveryBlocked("staged changes differ from approved repair scope")
            self.git("diff", "--cached", "--check")
            patch = self.git("diff", "--cached")  # Reviewable diff retained in local evidence.
            if re.search(
                rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{20,}"
                rb"|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}"
                rb"|(?i:password|api_key|access_token)\s*=\s*['\"][^'\"\s]{8,}",
                patch,
            ):
                raise RecoveryBlocked("suspected credential in staged repair; no commit/upload")
            self.git("commit", "-m", "fix: recover bounded night engineering failure")
            new_commit = self.git("rev-parse", "HEAD").decode().strip()
            if self.git("rev-parse", "HEAD^").decode().strip() != commit:
                raise RecoveryBlocked("repair commit is not a direct successor")
            commit = new_commit
        self.clean()
        if self.inventory() != validated:
            raise RecoveryBlocked("source changed during commit")
        self.git_identity(commit)
        self.gate("restore")
        if before_resume is not None and self.resume != before_resume:
            raise RecoveryBlocked("repair changed the committed scientific recovery point")
        if self.inventory() != validated:
            raise RecoveryBlocked("restore gate changed source")
        self.git_identity(commit)
        self.clean()
        self.remaining()
        self.event(
            "REPAIR_FINISHED",
            commit=commit,
            elapsed=time.monotonic() - started_monotonic,
            changed_files=changed,
            backup_status="PUSH_PENDING",
            passed=True,
            inventory=validated,
        )
        self.cutoff = float(self.plan["work_deadline"])
        self.repair_monotonic_end = math.inf
        return commit

    def execute(self) -> int:
        with exclusive(self.root / "supervisor.lock"):
            self.load_events()
            if any(
                row["kind"]
                in {"COMPLETE", "BLOCKED", "NEEDS_ASTRA", "ENGINEERING_REVISION_REQUIRED"}
                for row in self.events
            ):
                return 0 if self.events[-1]["kind"] == "COMPLETE" else 2
            try:
                self.remaining()
                commit = self.plan["baseline_commit"]
                for row in self.events:
                    if row["kind"] == "REPAIR_FINISHED":
                        commit = row["commit"]
                self.git_identity(commit)
                self.clean()
                self.protected()
                baseline = self.inventory()
                tracked = set(self.git("ls-files", "-z").decode().split("\0"))
                if any(
                    p.startswith("tests/") and (p in tracked or p in baseline)
                    for p in self.plan["repair_files"]
                ):
                    raise RecoveryBlocked("existing tests/user files cannot be rewritten by repair")
                if not any(row["kind"] == "START" for row in self.events):
                    self.event("START", commit=commit, inventory=baseline)
                else:
                    # A crashed attempt is never retried as a fresh night.
                    starts = sum(row["kind"] == "REPAIR_STARTED" for row in self.events)
                    ends = sum(row["kind"] == "REPAIR_FINISHED" for row in self.events)
                    if starts != ends:
                        raise RecoveryBlocked("interrupted repair; preserve evidence and budget")
                    launched = sum(row["kind"] == "ADAPTER_STARTED" for row in self.events)
                    received = sum(row["kind"] == "RECEIPT" for row in self.events)
                    if launched != received:
                        raise RecoveryBlocked("unclassified adapter interruption; no blind restart")
                    saved = [row["inventory"] for row in self.events if "inventory" in row][-1]
                    if baseline != saved:
                        raise RecoveryBlocked(
                            "source/user files differ from last committed inventory"
                        )
                completed = [r["stage"] for r in self.events if r["kind"] == "STAGE_FINISHED"]
                if completed != [s["id"] for s in self.plan["stages"][: len(completed)]]:
                    raise RecoveryBlocked("stage history is not an ordered prefix")
                if self.plan["schema"] == 2:
                    from scripts.night_recovery_v2 import execute_stages

                    return execute_stages(self, baseline, commit, len(completed))
                for stage in self.plan["stages"][len(completed) :]:
                    self.stage = stage
                    self.stage_deadline = float(stage.get("deadline", self.plan["work_deadline"]))
                    self.remaining()
                    self.event("STAGE_STARTED", stage=stage["id"], phase=stage["phase"])
                    self.gate("restore")
                    self.check_scope(baseline, False)
                    self.git_identity(commit)
                    while True:
                        code, row = self.adapter("task")
                        self.check_scope(baseline, False)
                        self.git_identity(commit)
                        if code == 0 and row.get("status") == "COMPLETE":
                            self.gate("restore")
                            self.check_scope(baseline, False)
                            self.git_identity(commit)
                            self.event("STAGE_FINISHED", stage=stage["id"], commit=commit)
                            break
                        kind = str(row.get("failure_kind"))
                        if (code, kind) not in {(75, "TRANSIENT"), (76, "ENGINEERING")}:
                            raise RecoveryBlocked("unknown/integrity/scientific failure; no retry")
                        if row.get("processes_stopped") is not True or not row.get("reason"):
                            raise RecoveryBlocked("failure not safely paused with diagnosed reason")
                        self.event(
                            "FAILURE", failure_kind=kind, reason=row["reason"], stage=stage["id"]
                        )
                        while True:
                            try:
                                commit = self.repair(kind, baseline, commit)
                                break
                            except GateFailed:
                                if kind != "ENGINEERING":
                                    raise
                        baseline = self.inventory()
                self.event("COMPLETE", commit=commit)
                return 0
            except Exception as error:
                terminal = "NEEDS_ASTRA" if self.plan["schema"] == 2 else "BLOCKED"
                if isinstance(error, TimeoutError):
                    terminal = "BLOCKED"
                elif isinstance(error, EngineeringRevisionRequired) and self.plan.get(
                    "allow_engineering_revision"
                ):
                    terminal = "ENGINEERING_REVISION_REQUIRED"
                self.event(terminal, error_type=type(error).__name__, reason=str(error))
                return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "status", "run", "_supervise"))
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    plan = load_plan(args.plan)
    if args.mode == "status":
        print(json.dumps(status(args.plan), ensure_ascii=False))
        return 0
    if args.mode == "check":
        print(
            json.dumps(
                {"status": "STRUCTURE_VALID", "phase": plan["phase"], "training_started": False}
            )
        )
        return 0
    if args.mode == "_supervise":
        return Supervisor(args.plan).execute()
    # Independent parent owns the whole supervisor tree and the final absolute cutoff.
    repo = Path(plan["repository"]).resolve()
    root = relative(repo, plan["evidence"])
    launch = root / "launches" / uuid.uuid4().hex
    try:
        code = run_tree(
            [sys.executable, str(Path(__file__).resolve()), "_supervise", str(args.plan.resolve())],
            repo,
            launch,
            plan["hard_deadline"] - 2,
        )
    except TimeoutError:
        code = 124
    publish_once(
        launch / "result.json",
        {"exit_code": code, "hard_deadline": plan["hard_deadline"], "job_exit_verified": True},
    )
    return code


if __name__ == "__main__":
    # Use one canonical module identity, including exception classes imported by v2.
    from scripts.night_recovery import main as module_main

    raise SystemExit(module_main())
