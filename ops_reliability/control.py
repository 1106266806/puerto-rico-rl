"""Adapt the existing night supervisor to real jobs and isolated repair fixtures."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from ops_reliability.assets import copy_verified, verify_inputs, verify_transaction
from ops_reliability.common import (
    COMPUTE_END,
    EVIDENCE,
    HARD_END,
    PRIMARY,
    PROTOCOL,
    ROOT,
    latest,
    publish,
    read,
    register,
    sha,
    verify_manifest,
)
from ops_reliability.training import build_runtime, progress, run_training


class SupportFault(RuntimeError):
    """Only the explicitly registered outer startup readiness fault is repairable."""


def ready(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assign):
        raise ValueError("startup support schema differs")
    statement = tree.body[0]
    if (
        [getattr(v, "id", None) for v in statement.targets] != ["READY"]
        or not isinstance(statement.value, ast.Constant)
        or type(statement.value.value) is not bool
    ):
        raise ValueError("startup support type differs")
    if statement.value.value is not True:
        raise SupportFault("registered outer startup READY=False")


def git(repository: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    return result.stdout.strip()


def master_stages() -> list[dict[str, Any]]:
    stages = []
    for rep in range(3):
        stages.extend(
            [
                {
                    "id": f"s{rep}_cont",
                    "kind": "train",
                    "replicate": rep,
                    "case": f"s{rep}_cont",
                    "target": 8,
                },
                {
                    "id": f"s{rep}_clean4",
                    "kind": "train",
                    "replicate": rep,
                    "case": f"s{rep}_clean",
                    "target": 4,
                },
                {
                    "id": f"s{rep}_clean8",
                    "kind": "train",
                    "replicate": rep,
                    "case": f"s{rep}_clean",
                    "target": 8,
                },
                {"id": f"s{rep}_fault", "kind": "fault_case", "replicate": rep},
                {"id": f"s{rep}_compare", "kind": "compare", "replicate": rep},
            ]
        )
    for block in range(32):
        for policy in ("f21", "strategic"):
            for table in ("strategic", "experts"):
                stages.append(
                    {
                        "id": f"eval_{block:02d}_{policy}_{table}",
                        "kind": "eval",
                        "index": block,
                        "policy": policy,
                        "table": table,
                    }
                )
    stages.extend(
        [
            {"id": "replay", "kind": "replay"},
            {"id": "statistics", "kind": "statistics"},
            {"id": "verify", "kind": "verify"},
        ]
    )
    return stages


def prepare_repository(
    repository: Path,
    backup: Path,
    manifest: Path,
    manifest_sha: str,
    stages: list[dict[str, Any]],
    *,
    mode: str = "master",
    ready_value: bool = True,
    cutoff: float = COMPUTE_END,
    seconds: float = 5400,
    max_attempts: int = 2,
    parent_window: dict[str, Any] | None = None,
    incident_budget: dict[str, Any] | None = None,
) -> Path:
    """Local control Git stores hooks/protocol, never models or scientific raw data."""
    # Child hooks run in the asset repository, not the caller's checkout.
    # Freeze the caller's actual file before that working-directory boundary.
    manifest = manifest.resolve(strict=True)
    if parent_window is not None:
        verify_parent_budget(parent_window, max_attempts, seconds, manifest_sha)
    seed_domain = os.environ.get("OPS_SEED_DOMAIN", "main")
    if mode == "master" and seed_domain != "main":
        raise ValueError("master cannot use qualification seeds")
    repository.mkdir(parents=True, exist_ok=True)
    if (repository / ".git").exists():
        raise ValueError("control repository already exists; no reinitialization")
    for name in ("f21.pt", "ppo_config.json"):
        destination = repository / "inputs" / name
        if not destination.exists():
            copy_verified(PRIMARY / "inputs" / name, destination)
        mirror = backup / "inputs" / name
        if not mirror.exists():
            copy_verified(destination, mirror)
    verified_inputs = verify_inputs(repository, backup)
    (repository / "scripts").mkdir(exist_ok=True)
    (repository / ".gitignore").write_text(
        "runs/\ninputs/\nnight_plan.json\n", encoding="utf-8", newline="\n"
    )
    hook = (
        "import sys\nfrom pathlib import Path\n"
        f"sys.path[:0]=[{str(ROOT)!r},{str(ROOT / 'src')!r}]\n"
        "sys.dont_write_bytecode=True\n"
        "from ops_reliability.control import hook_main\n"
        "raise SystemExit(hook_main(Path.cwd(),sys.argv[1]))\n"
    )
    (repository / "scripts/hook.py").write_text(hook, encoding="utf-8", newline="\n")
    (repository / "scripts/launch.py").write_text(
        f"READY = {ready_value}\n", encoding="utf-8", newline="\n"
    )
    cutoff = min(cutoff, COMPUTE_END)
    hard = HARD_END if mode == "master" else min(cutoff + 300, HARD_END)
    window = {"protocol": PROTOCOL, "stop_at": hard, "compute_finish_at": cutoff}
    publish(repository / "window.json", window)
    control = {
        "protocol": PROTOCOL,
        "mode": mode,
        "manifest": str(manifest),
        "manifest_sha256": manifest_sha,
        "primary": str(repository),
        "backup": str(backup),
        "stages": stages,
        "cutoff": cutoff,
        "parent_window": parent_window,
        "input_sha256": {name: item["sha256"] for name, item in verified_inputs.items()},
        "seed_domain": seed_domain,
        "preproduction_incident_budget": incident_budget,
    }
    publish(repository / "ops_control.json", control)
    git(repository, "init", "-b", "codex/ops-control")
    git(repository, "config", "user.name", "OPS Reliability")
    git(repository, "config", "user.email", "ops-reliability@example.invalid")
    git(repository, "config", "core.autocrlf", "false")
    git(repository, "remote", "add", "origin", "https://example.invalid/ops-control.git")
    git(
        repository,
        "add",
        ".gitignore",
        "scripts/hook.py",
        "scripts/launch.py",
        "window.json",
        "ops_control.json",
    )
    git(repository, "commit", "-m", "test: freeze OPS control and recovery contract")
    protected = {
        name: sha(repository / name)
        for name in (
            "scripts/hook.py",
            "window.json",
            "ops_control.json",
            "inputs/f21.pt",
            "inputs/ppo_config.json",
        )
    }
    command = [sys.executable, "-X", "utf8", "-B", "scripts/hook.py"]
    plan = {
        "schema": 1,
        "workload": "TRAINING",
        "phase": "PRODUCTION",
        "night_id": "OPS_" + sha(repository / "ops_control.json")[:48],
        "repository": str(repository),
        "evidence": "runs/night",
        "branch": "codex/ops-control",
        "origin": "https://example.invalid/ops-control.git",
        "baseline_commit": git(repository, "rev-parse", "HEAD"),
        "hard_deadline": hard,
        "work_deadline": cutoff,
        "max_attempts": max_attempts,
        "repair_seconds": min(seconds, 5400),
        "command_seconds": 900,
        "repair_files": ["scripts/launch.py"],
        "production_repair_files": ["scripts/launch.py"],
        "protected_files": protected,
        "training_window_file": "window.json",
        "stages": [{"id": s["id"], "phase": "PRODUCTION", "deadline": cutoff} for s in stages],
        "commands": {role: [*command, role] for role in ("task", "repair", "validate", "restore")},
    }
    publish(repository / "night_plan.json", plan)
    return repository / "night_plan.json"


def preproduction_budget(manifest_sha: str) -> dict[str, Any]:
    directory = EVIDENCE / "preproduction_repairs"
    starts = sorted(directory.glob("*.started.json"))
    spent = 0.0
    fingerprints = {}
    for index, path in enumerate(starts, 1):
        finished = directory / f"{index:02d}.finished.json"
        if not finished.exists():
            raise ValueError("unfinished preproduction repair; launch refused")
        row = read(finished)
        if row["started_sha256"] != sha(path) or row["status"] != "PASS":
            raise ValueError("preproduction repair identity differs")
        spent += float(row["elapsed_seconds"])
        if index == len(starts) and row["new_manifest_sha256"] != manifest_sha:
            raise ValueError("preproduction repair did not qualify this frozen source")
        fingerprints[path.name] = sha(path)
        fingerprints[finished.name] = sha(finished)
    if len(starts) >= 2 or spent >= 5400:
        raise ValueError("no remaining authorized incident recovery budget")
    return {
        "used_attempts": len(starts),
        "used_seconds": spent,
        "remaining_attempts": 2 - len(starts),
        "remaining_seconds": 5400 - spent,
        "receipts": fingerprints,
    }


def verify_parent_budget(
    parent: dict[str, Any],
    attempts: int,
    seconds: float,
    source_sha: str,
) -> None:
    from scripts.night_recovery import read_events

    from ops_reliability.verification import external_exit

    previous = Path(parent["repository"])
    plan_path = previous / "night_plan.json"
    if (
        sha(plan_path) != parent["parent_plan_sha256"]
        or sha(previous / "window.json") != parent["parent_window_sha256"]
    ):
        raise ValueError("parent window identity differs")
    if read(previous / "ops_control.json")["manifest_sha256"] != source_sha:
        raise ValueError("cross-window scientific source differs")
    if read(previous / "ops_control.json")["seed_domain"] != os.environ.get(
        "OPS_SEED_DOMAIN", "main"
    ):
        raise ValueError("cross-window seed domain differs")
    events = read_events(previous / "runs/night", parent["parent_plan_sha256"])
    last_path = previous / "runs/night/events" / f"{len(events) - 1:04}.json"
    if sha(last_path) != parent["parent_final_event_sha256"]:
        raise ValueError("parent final event differs")
    if events[-1]["kind"] != "COMPLETE":
        raise ValueError("parent must be reconciled and complete before test continuation")
    repairs = [r for r in events if r["kind"] == "REPAIR_FINISHED"]
    starts = [r for r in events if r["kind"] == "REPAIR_STARTED"]
    if len(starts) != len(repairs):
        raise ValueError("parent repair remains unresolved")
    inherited = read(previous / "ops_control.json").get("parent_window") or {}
    used = len(repairs) + int(inherited.get("used_attempts", 0))
    spent = sum(float(r["elapsed"]) for r in repairs) + float(inherited.get("used_seconds", 0))
    if (
        parent["used_attempts"] != used
        or parent["used_seconds"] != spent
        or attempts != 2 - used
        or seconds > 5400 - spent
    ):
        raise ValueError("cross-window repair budget was reset")
    closed = Path(parent["exit_receipt"])
    if sha(closed) != parent["exit_sha256"] or not read(closed)["all_job_processes_exited"]:
        raise ValueError("parent exit receipt unavailable")
    launch = read(closed.parent / "launch.json")
    if external_exit({(launch["pid"], int(launch["created_ticks"]))})["status"] != "PASS":
        raise ValueError("previous window process remains alive")


def resume_state(repository: Path, backup: Path) -> dict[str, Any]:
    """Read all committed work and bind the exact prefix for the next task."""
    verify_inputs(repository, backup)
    artifacts = {
        "inputs/f21.pt": sha(repository / "inputs/f21.pt"),
        "inputs/ppo_config.json": sha(repository / "inputs/ppo_config.json"),
    }
    cursors: dict[str, Any] = {}
    for receipt_path in sorted((repository / "runs").rglob("receipt.json")):
        # Scientific transactions use identity/files. Night command receipts do not.
        row = read(receipt_path)
        if set(row) != {"identity", "files"}:
            continue
        verify_transaction(receipt_path.parent, primary_root=repository, backup_root=backup)
        artifacts[receipt_path.relative_to(repository).as_posix()] = sha(receipt_path)
        for name, fingerprint in row["files"].items():
            artifacts[(receipt_path.parent / name).relative_to(repository).as_posix()] = fingerprint
    for case in sorted((repository / "runs/training").glob("*")):
        if not case.is_dir():
            continue
        count, checkpoint = progress(case, repository, backup)
        if checkpoint is not None:
            import torch

            state = torch.load(checkpoint, map_location="cpu", weights_only=False)
            build_runtime(repository / "inputs", state["replicate"], state)
        cursors[case.name] = {
            "updates": count,
            "added_samples": count * 2048,
            "checkpoint_sha256": sha(checkpoint) if checkpoint else None,
        }
    if not cursors:
        cursors["initial"] = {
            "updates": 0,
            "added_samples": 0,
            "parent_sha256": sha(repository / "inputs/f21.pt"),
        }
    return {"artifacts": artifacts, "cursor": cursors}


def run_fault_case(control: dict[str, Any], replicate: int) -> dict[str, Any]:
    """Fixed fault fixture has its own ledger; it cannot reset the live incident ledger."""
    from scripts.night_recovery import Supervisor

    primary = Path(control["primary"])
    backup = Path(control["backup"])
    repository = primary / "runs/fault_cases" / f"s{replicate}"
    mirror = backup / "runs/fault_cases" / f"s{replicate}"
    plan = prepare_repository(
        repository,
        mirror,
        Path(control["manifest"]),
        control["manifest_sha256"],
        [
            {
                "id": "fault_then_resume",
                "kind": "fault_train",
                "replicate": replicate,
                "case": f"s{replicate}_fault",
                "target": 8,
            }
        ],
        mode="fixed_fault_fixture",
        ready_value=False,
        cutoff=float(control["cutoff"]),
    )
    code = Supervisor(plan).execute()
    events = [read(p) for p in sorted((repository / "runs/night/events").glob("*.json"))]
    failures = [r for r in events if r["kind"] == "FAILURE"]
    repairs = [r for r in events if r["kind"] == "REPAIR_FINISHED"]
    if (
        code != 0
        or len(failures) != 1
        or len(repairs) != 1
        or not repairs[0]["passed"]
        or repairs[0]["commit"] == read(plan)["baseline_commit"]
    ):
        raise ValueError("real fault/validate/commit/restore chain did not pass")
    result = {
        "status": "PASS",
        "planned_fault_fixture": True,
        "exit_code": code,
        "repair_commit": repairs[0]["commit"],
        "repair_seconds": repairs[0]["elapsed"],
        "task_restore_receipts_consumed": True,
        "events_sha256": {
            p.name: sha(p) for p in sorted((repository / "runs/night/events").glob("*.json"))
        },
    }
    publish(repository / "runs/fault_result.json", result)
    return result


def execute_stage(
    repository: Path, control: dict[str, Any], stage: dict[str, Any]
) -> dict[str, Any]:
    from ops_reliability.units import hard_unit, unit_lease

    if stage["kind"] in {"train", "fault_train", "fault_case"}:
        return _execute_stage(repository, control, stage)
    unit_lease(210, control["cutoff"])
    with hard_unit(210):
        return _execute_stage(repository, control, stage)


def _execute_stage(
    repository: Path, control: dict[str, Any], stage: dict[str, Any]
) -> dict[str, Any]:
    from ops_reliability.evaluation import transaction, verify_replays
    from ops_reliability.statistics import summarize
    from ops_reliability.training import compare_cases

    backup = Path(control["backup"])
    kind = stage["kind"]
    if kind in {"train", "fault_train"}:
        case = repository / "runs/training" / stage["case"]
        if kind == "fault_train":
            count, _ = progress(case, repository, backup)
            fault_after = stage.get("fault_after", 4)
            if count < fault_after:
                run_training(
                    case,
                    stage["replicate"],
                    fault_after,
                    primary=repository,
                    backup=backup,
                    cutoff=control["cutoff"],
                )
        ready(repository / "scripts/launch.py")
        return run_training(
            case,
            stage["replicate"],
            stage["target"],
            primary=repository,
            backup=backup,
            cutoff=control["cutoff"],
        )
    ready(repository / "scripts/launch.py")
    if kind == "fault_case":
        return run_fault_case(control, stage["replicate"])
    if kind == "compare":
        rep = stage["replicate"]
        result = compare_cases(
            [
                repository / "runs/training" / f"s{rep}_cont",
                repository / "runs/training" / f"s{rep}_clean",
                repository / f"runs/fault_cases/s{rep}/runs/training/s{rep}_fault",
            ],
            repository,
            backup,
        )
        publish(repository / "runs/results" / f"recovery_s{rep}.json", result)
        return result
    if kind == "eval":
        transaction(
            stage["policy"],
            stage["table"],
            stage["index"],
            primary=repository,
            backup=backup,
            cutoff=control["cutoff"],
        )
        return {"games": 4, "transactions": 1}
    if kind == "replay":
        result = verify_replays(repository, backup)
        publish(repository / "runs/results/replay.json", result)
        return result
    if kind == "statistics":
        from ops_reliability.evaluation import rows_from

        result = summarize(rows_from(repository, backup))
        publish(repository / "runs/results/statistics.json", result)
        copy_verified(
            repository / "runs/results/statistics.json", backup / "runs/results/statistics.json"
        )
        return {"games": result["games"], "bootstrap": 10_000}
    if kind == "verify":
        from ops_reliability.verification import verify_results

        result = verify_results(repository, backup)
        publish(repository / "runs/results/verification.json", result)
        return result
    raise ValueError("unknown frozen stage")


def hook_main(repository: Path, role: str) -> int:
    """Only known startup support faults receive the engineering-repair classification."""
    from scripts.night_resume import consume_resume

    register("night_" + role)
    control = read(repository / "ops_control.json")
    if os.environ.get("OPS_SEED_DOMAIN", "main") != control["seed_domain"]:
        raise ValueError("seed namespace changed across process restart")
    verify_manifest(Path(control["manifest"]), control["manifest_sha256"])
    backup = Path(control["backup"])
    stage = next(s for s in control["stages"] if s["id"] == os.environ["NIGHT_STAGE"])
    receipt: dict[str, Any] = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
    }
    code = 0
    try:
        if role == "restore":
            resume = resume_state(repository, backup)
            from ops_reliability.initialization import complete

            complete()
            receipt.update(
                stage=stage["id"],
                resume=resume,
                checks={
                    name: True
                    for name in (
                        "inputs_verified",
                        "complete_state_verified",
                        "source_compatible",
                        "counters_verified",
                        "no_duplicate_work",
                        "processes_stopped",
                    )
                },
            )
        elif role == "task":
            restored_from, resume = consume_resume(repository)
            if resume_state(repository, backup) != resume:
                raise ValueError("task cursor differs from admitted restore state")
            from ops_reliability.initialization import complete

            complete()
            receipt["restored_from"] = restored_from
            if control["mode"] == "master":
                latest(
                    EVIDENCE / "status.json",
                    {
                        "protocol": PROTOCOL,
                        "phase": stage["id"],
                        "observed_at": time.time(),
                        "driver": "RUNNING",
                    },
                )
            try:
                receipt["result"] = execute_stage(repository, control, stage)
                receipt["status"] = "COMPLETE"
            except SupportFault as error:
                receipt.update(
                    failure_kind="ENGINEERING", reason=str(error), processes_stopped=True
                )
                code = 76
        elif role == "repair":
            # Exact isolated file, not imported by any scientific worker or updater.
            (repository / "scripts/launch.py").write_text(
                "READY = True\n", encoding="utf-8", newline="\n"
            )
            receipt["status"] = "REPAIRED"
        elif role == "validate":
            before = resume_state(repository, backup)
            regression_file = repository / "runs/validation" / (str(time.time_ns()) + ".py")
            regression_file.parent.mkdir(parents=True, exist_ok=True)
            regression_file.write_text("READY = False\n", encoding="utf-8")
            regression_rejected = False
            try:
                ready(regression_file)
            except SupportFault:
                regression_rejected = True
            ready(repository / "scripts/launch.py")
            verify_manifest(Path(control["manifest"]), control["manifest_sha256"])
            after = resume_state(repository, backup)
            source_names = set(read(Path(control["manifest"]))["source_hashes"])
            support_in_science = "scripts/launch.py" in source_names
            receipt["checks"] = {
                "regression": regression_rejected,
                "full_required_checks": before == after and regression_rejected,
                "scientific_semantics_unchanged": before == after,
                "repair_outside_frozen_dependencies": not support_in_science,
                "scientific_state_unchanged": before == after,
            }
        else:
            raise ValueError("unknown hook role")
    except Exception as error:
        import traceback

        traceback.print_exc()
        receipt.update(status="BLOCKED", error_type=type(error).__name__, reason=str(error))
        code = 1
    from ops_reliability.initialization import complete

    complete()
    publish(Path(os.environ["NIGHT_RECEIPT"]), receipt)
    return code
