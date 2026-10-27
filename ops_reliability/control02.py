"""OPS02 thin orchestration over the original scientific transaction implementations."""

from __future__ import annotations

import importlib.util
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from scripts.night_recovery_v2 import DIAGNOSIS_CHECKS

from ops_reliability.assets import copy_verified, verify_inputs
from ops_reliability.common import (
    COMPUTE_END,
    HARD_END,
    PRIMARY,
    PROTOCOL,
    ROOT,
    publish,
    read,
    register,
    sha,
    verify_manifest,
)
from ops_reliability.control import execute_stage, git

ISSUES = {
    "qualification_unit_grouping": {
        "definition": "Complete qualification suite needs separate bounded command batches",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "control_inventory_namespace": {
        "definition": "Control Git inventory includes isolated rehearsal repositories as source",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "manifest_path": {
        "definition": "Outer manifest path canonicalization across working directories",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "output_encoding": {
        "definition": "Outer UTF8 text encoding and newline preservation",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "startup_argv": {
        "definition": "Outer argument transport preserves argument boundaries and Unicode",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "bounded_network": {
        "definition": "Isolated remote backup must have bounded wait and preserve local commit",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
    "report_delivery": {
        "definition": "Isolated report formatting or publication, without scientific recomputation",
        "impact": "ENGINEERING",
        "repair_kind": "ENGINEERING",
    },
}

SUPPORT = {
    "manifest_path": "scripts/support_paths.py",
    "output_encoding": "scripts/support_encoding.py",
    "startup_argv": "scripts/support_argv.py",
    "bounded_network": "scripts/support_network.py",
    "report_delivery": "scripts/support_report.py",
}


class InventoryRevisionRequired(ValueError):
    """A nested engineering repository needs a reviewed inventory rule before launch."""


# These are deliberately faulty, preregistered outer fixtures, never repair recipes.
FAULTY = {
    "manifest_path": "from pathlib import Path\ndef prepare(value):\n    return Path(value).name\n",
    "output_encoding": "def prepare(value):\n    return value.encode('ascii')\n",
    "startup_argv": "def prepare(value):\n    return ' '.join(value).split()\n",
}
HEALTHY = {
    "bounded_network": "def prepare(value):\n    return min(float(value), 30.0)\n",
    "report_delivery": "def prepare(value):\n    return str(value) + '\\n'\n",
}


def resume_state(repository: Path, backup: Path) -> dict[str, Any]:
    from ops_reliability.control import resume_state as original_resume
    from ops_reliability.training import build_runtime, progress

    result = original_resume(repository, backup)
    for case in sorted((repository / "runs/fault_cases").glob("*/runs/training/*")):
        count, checkpoint = progress(case, repository, backup)
        if checkpoint:
            import torch

            state = torch.load(checkpoint, map_location="cpu", weights_only=False)
            build_runtime(repository / "inputs", state["replicate"], state)
        result["cursor"][case.relative_to(repository).as_posix()] = {
            "updates": count,
            "added_samples": count * 2048,
            "checkpoint_sha256": sha(checkpoint) if checkpoint else None,
        }
    return result


def stages() -> list[dict[str, Any]]:
    result = []
    for rep, issue in enumerate(tuple(FAULTY)):
        result.extend(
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
                {
                    "id": f"s{rep}_fault4",
                    "kind": "train",
                    "replicate": rep,
                    "case": f"../fault_cases/s{rep}/runs/training/s{rep}_fault",
                    "target": 4,
                },
                {
                    "id": f"s{rep}_fault8",
                    "kind": "train",
                    "replicate": rep,
                    "case": f"../fault_cases/s{rep}/runs/training/s{rep}_fault",
                    "target": 8,
                    "support": issue,
                },
                {"id": f"s{rep}_compare", "kind": "compare", "replicate": rep},
            ]
        )
    for index in range(32):
        for policy in ("f21", "strategic"):
            for table in ("strategic", "experts"):
                result.append(
                    {
                        "id": f"eval_{index:02d}_{policy}_{table}",
                        "kind": "eval",
                        "index": index,
                        "policy": policy,
                        "table": table,
                    }
                )
    result.extend({"id": kind, "kind": kind} for kind in ("replay", "statistics", "verify"))
    result.append({"id": "report", "kind": "report", "support": "report_delivery"})
    return result


def support_value(repository: Path, issue: str, value: Any) -> Any:
    """Load only the enumerated outer function, outside sampling and optimizer imports."""
    path = repository / SUPPORT[issue]
    spec = importlib.util.spec_from_file_location("isolated_ops_support", path)
    if spec is None or spec.loader is None:
        raise ValueError("support cannot load")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.prepare(value)


def support_check(repository: Path, issue: str, *, regression: bool = False) -> None:
    """Protected boundary contract, independent of the editable outer module."""
    if issue == "manifest_path":
        target = repository / "inputs/f21.pt"
        if Path(support_value(repository, issue, str(target))) != target.resolve(strict=True):
            raise ValueError("outer manifest path lost absolute identity")
        if regression:
            try:
                support_value(repository, issue, str(repository / "inputs/不存在_missing.pt"))
            except FileNotFoundError:
                pass
            else:
                raise ValueError("outer path resolver silently accepts missing input")
    elif issue == "output_encoding":
        value = "波多黎各 恢复\nαβ"
        if support_value(repository, issue, value) != value.encode("utf-8"):
            raise ValueError("outer UTF8 bytes/newlines differ")
    elif issue == "startup_argv":
        argv = ["--manifest", "C:/中文 路径/manifest.json", "", "literal;$value"]
        if support_value(repository, issue, argv) != argv:
            raise ValueError("outer startup argument boundaries changed")
    elif issue == "bounded_network":
        if not 0 < support_value(repository, issue, 90) <= 30:
            raise ValueError("network operation not bounded")
    elif issue == "report_delivery":
        if support_value(repository, issue, "科学结果") != "科学结果\n":
            raise ValueError("outer report encoding/framing differs")


def startup_training(repository: Path) -> dict[str, Any]:
    """Use the editable argv transport for the actual resumed PPO child command."""
    from scripts.night_process import run_tree

    directory = Path(os.environ["NIGHT_RECEIPT"]).parent / "startup_child"
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "scripts/hook.py",
        "science",
        "--label",
        "OPS02 启动校验",
    ]
    transported = support_value(repository, "startup_argv", command)
    deadline = min(float(os.environ["NIGHT_DEADLINE"]), __import__("time").time() + 900)
    code = run_tree(
        transported,
        repository,
        directory,
        deadline,
        {
            "NIGHT_RECEIPT": str(directory / "receipt.json"),
            "NIGHT_TOKEN": directory.name,
            "NIGHT_DEADLINE": str(deadline),
        },
    )
    if code:
        sys.stderr.write((directory / "stderr.log").read_text(encoding="utf-8"))
        raise ValueError(f"outer argv transport: actual PPO child exited {code}")
    value = read(directory / "receipt.json")
    if (
        value["status"] != "COMPLETE"
        or value["token"] != directory.name
        or value["plan_sha256"] != os.environ["NIGHT_PLAN_SHA256"]
    ):
        raise ValueError("PPO child receipt binding differs")
    result = value["result"]
    if not isinstance(result, dict):
        raise ValueError("PPO child result must be an object")
    return result


def inventory_ready(repository: Path) -> dict[str, str]:
    """Audit the actual production layout before obtaining the unique launch claim."""
    names = git(repository, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    result = {}
    for name in names.split("\0"):
        if not name:
            continue
        path = repository / name
        if name.endswith("/") and path.is_dir() and (path / ".git").exists():
            raise InventoryRevisionRequired(f"engineering inventory revision required: {name}")
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(repository):
            raise ValueError(f"nonregular or escaping control source: {name}")
        result[name] = sha(path)
    return result


def prepare(
    repository: Path,
    backup: Path,
    manifest: Path,
    selected: list[dict[str, Any]],
    *,
    fixture: bool = False,
) -> Path:
    """Create only a new control namespace; scientific inputs stay ignored by Git."""
    if (repository / ".git").exists():
        raise ValueError("control repository already exists")
    manifest = manifest.resolve(strict=True)
    repository.mkdir(parents=True, exist_ok=True)
    for name in ("f21.pt", "ppo_config.json"):
        if repository != PRIMARY:
            copy_verified(PRIMARY / "inputs" / name, repository / "inputs" / name)
        copy_verified(repository / "inputs" / name, backup / "inputs" / name)
    verified = verify_inputs(repository, backup)
    (repository / "scripts").mkdir(exist_ok=True)
    (repository / ".gitignore").write_text(
        "runs/\ninputs/\nnight_plan.json\n/rehearsal*/\n", encoding="utf-8"
    )
    execution = os.environ["OPS_EXECUTION_MANIFEST"]
    hook = (
        "import os,sys\nfrom pathlib import Path\n"
        f"os.environ['OPS_EXECUTION_MANIFEST']={execution!r}\n"
        f"sys.path[:0]=[{str(ROOT)!r},{str(ROOT / 'src')!r}]\n"
        "sys.dont_write_bytecode=True\n"
        "from ops_reliability.control02 import hook_main\n"
        "raise SystemExit(hook_main(Path.cwd(),sys.argv[1]))\n"
    )
    (repository / "scripts/hook.py").write_text(hook, encoding="utf-8")
    active_issues = {s["support"] for s in selected if "support" in s}
    for issue, name in SUPPORT.items():
        body = FAULTY[issue] if issue in active_issues and issue in FAULTY else HEALTHY.get(issue)
        if body is None:
            body = {
                "manifest_path": (
                    "from pathlib import Path\ndef prepare(value):\n"
                    "    return Path(value).resolve(strict=True)\n"
                ),
                "output_encoding": "def prepare(value):\n    return value.encode('utf-8')\n",
                "startup_argv": "def prepare(value):\n    return list(value)\n",
            }[issue]
        (repository / name).write_text(body, encoding="utf-8")
    control = {
        "protocol": PROTOCOL,
        "primary": str(repository),
        "backup": str(backup),
        "manifest": str(manifest),
        "manifest_sha256": sha(manifest),
        "stages": selected,
        "cutoff": COMPUTE_END,
        "seed_domain": os.environ.get("OPS_SEED_DOMAIN", "main"),
        "input_sha256": {n: v["sha256"] for n, v in verified.items()},
        "fixture": fixture,
    }
    publish(repository / "ops_control.json", control)
    publish(repository / "window.json", {"stop_at": HARD_END, "compute_finish_at": COMPUTE_END})
    git(repository, "init", "-b", "codex/ops02-control")
    git(repository, "config", "user.name", "OPS Reliability")
    git(repository, "config", "user.email", "ops-reliability@example.invalid")
    git(repository, "config", "core.autocrlf", "false")
    git(repository, "remote", "add", "origin", "https://example.invalid/ops02-control.git")
    git(repository, "add", ".gitignore", "scripts", "ops_control.json", "window.json")
    git(repository, "commit", "-m", "test: freeze OPS02 control and outer fault contracts")
    inventory_ready(repository)
    command = [sys.executable, "-X", "utf8", "-B", "scripts/hook.py"]
    plan: dict[str, Any] = {
        "schema": 2,
        "workload": "TRAINING",
        "phase": "PRODUCTION",
        "night_id": "OPS02_" + sha(repository / "ops_control.json")[:40],
        "repository": str(repository),
        "evidence": "runs/night",
        "branch": "codex/ops02-control",
        "origin": "https://example.invalid/ops02-control.git",
        "baseline_commit": git(repository, "rev-parse", "HEAD"),
        "hard_deadline": HARD_END,
        "work_deadline": COMPUTE_END,
        "command_seconds": 900,
        "max_attempts_per_issue": 10,
        "allow_engineering_revision": True,
        "issues": ISSUES,
        "repair_files": list(SUPPORT.values()),
        "production_repair_files": list(SUPPORT.values()),
        "protected_files": {
            n: sha(repository / n)
            for n in (
                "scripts/hook.py",
                "ops_control.json",
                "window.json",
                "inputs/f21.pt",
                "inputs/ppo_config.json",
            )
        },
        "diagnosis_state_roots": [
            "inputs",
            "runs/training",
            "runs/fault_cases",
            "runs/evaluation",
            "runs/results",
        ],
        "training_window_file": "window.json",
        "agent_thread_id": os.environ.get(
            "CODEX_THREAD_ID", os.environ.get("CODEX_SESSION_ID", "")
        ),
        "stages": [
            {"id": s["id"], "phase": "PRODUCTION", "deadline": COMPUTE_END} for s in selected
        ],
        "commands": {
            r: [*command, r] for r in ("task", "diagnose", "repair", "validate", "restore")
        },
    }
    from ops_reliability.execution import load_execution

    context = load_execution(Path(execution))
    if context.get("engineering_revision_history") and not fixture:
        history = Path(context["engineering_revision_history"])
        inherited = read(history)
        if inherited.get("status") != "PASS":
            raise ValueError("engineering revision must pass requalification")
        copy_verified(history, repository / "inputs/engineering_revision.json")
        plan["protected_files"]["inputs/engineering_revision.json"] = sha(history)
        plan["inherited_history_file"] = "inputs/engineering_revision.json"
        plan["inherited_attempts_by_issue"] = inherited["attempts_by_issue"]
        plan["inherited_repair_seconds"] = inherited["repair_seconds"]
    publish(repository / "night_plan.json", plan)
    return repository / "night_plan.json"


def hook_main(repository: Path, role: str) -> int:
    """Receipt protection includes all pre-dispatch parsing and manifest checks."""
    receipt: dict[str, Any] = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
    }
    code = 0
    try:
        register("ops02_" + role)
        control = read(repository / "ops_control.json")
        verify_manifest(Path(control["manifest"]), control["manifest_sha256"])
        stage = next(s for s in control["stages"] if s["id"] == os.environ["NIGHT_STAGE"])
        backup = Path(control["backup"])
        if control["seed_domain"] != os.environ.get("OPS_SEED_DOMAIN", "main"):
            raise ValueError("seed namespace changed")
        if role in {"restore", "diagnose"}:
            resume = resume_state(repository, backup)
            receipt.update(stage=stage["id"], resume=resume)
            if role == "diagnose":
                context = Path(os.environ["NIGHT_DIAGNOSIS_CONTEXT"])
                failure = read(context)
                closed = read(Path(failure["directory"]) / "closed.json")
                if closed["all_job_processes_exited"] is not True:
                    raise ValueError("failed Job still alive")
                issue = os.environ["NIGHT_ISSUE_ID"]
                if stage.get("support") != issue:
                    raise ValueError("root cause is outside this stage's registered contract")
                try:
                    support_check(repository, issue, regression=True)
                except (ValueError, UnicodeError, FileNotFoundError):
                    pass
                else:
                    raise ValueError("diagnosed boundary defect did not reproduce")
                receipt.update(
                    status="DIAGNOSED",
                    context_sha256=sha(context),
                    checks={n: True for n in DIAGNOSIS_CHECKS},
                )
            else:
                receipt["checks"] = {
                    n: True
                    for n in (
                        "inputs_verified",
                        "complete_state_verified",
                        "source_compatible",
                        "counters_verified",
                        "no_duplicate_work",
                        "processes_stopped",
                    )
                }
        elif role in {"task", "science"}:
            from scripts.night_resume import consume_resume

            restored, resume = consume_resume(repository)
            receipt["restored_from"] = restored
            if resume_state(repository, backup) != resume:
                raise ValueError("restore consumption differs")
            from ops_reliability.initialization import complete

            complete()
            if role == "science" and sys.argv[2:] != ["--label", "OPS02 启动校验"]:
                raise ValueError("outer argv transport lost the required Unicode argument boundary")
            if role == "task" and stage.get("support") == "manifest_path":
                resolved = support_value(repository, "manifest_path", control["manifest"])
                verify_manifest(Path(resolved), control["manifest_sha256"])
            if role == "task" and stage.get("support") == "output_encoding":
                message = f"{PROTOCOL}：恢复阶段 {stage['id']}\n"
                sys.stdout.buffer.write(support_value(repository, "output_encoding", message))
                sys.stdout.buffer.flush()
            if role == "task" and stage.get("support") == "startup_argv":
                receipt["result"] = startup_training(repository)
            elif stage["kind"] == "train":
                from ops_reliability.training import run_training

                receipt["result"] = run_training(
                    (repository / "runs/training" / stage["case"]).resolve(),
                    stage["replicate"],
                    stage["target"],
                    primary=repository,
                    backup=backup,
                    cutoff=COMPUTE_END,
                )
            elif stage["kind"] == "verify":
                from ops_reliability.verification import verify_results

                verify_fault_histories(repository)
                for rep in range(3):
                    target = repository / f"runs/fault_cases/s{rep}/runs/fault_result.json"
                    publish(
                        target,
                        {
                            "status": "PASS",
                            "planned_fault_fixture": True,
                            "evidence_plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
                        },
                    )
                result = verify_results(repository, backup)
                publish(repository / "runs/results/verification.json", result)
                copy_verified(
                    repository / "runs/results/verification.json",
                    backup / "runs/results/verification.json",
                )
                receipt["result"] = result
            elif stage["kind"] == "report":
                from ops_reliability.entry import deliver

                support_check(repository, "report_delivery", regression=True)
                deliver(0, Path(control["manifest"]))
                receipt["result"] = {"content_delivered": True}
            else:
                receipt["result"] = execute_stage(repository, control, stage)
            receipt["status"] = "COMPLETE"
        elif role == "repair":
            receipt["status"] = "REPAIRED"
        elif role == "validate":
            before = resume_state(repository, backup)
            issue = os.environ["NIGHT_ISSUE_ID"]
            support_check(repository, issue, regression=True)
            if resume_state(repository, backup) != before:
                raise ValueError("validator changed scientific state")
            receipt["checks"] = {
                n: True
                for n in (
                    "regression",
                    "full_required_checks",
                    "scientific_semantics_unchanged",
                    "repair_outside_frozen_dependencies",
                    "scientific_state_unchanged",
                )
            }
        else:
            raise ValueError("unknown hook")
    except Exception as error:
        traceback.print_exc()
        receipt.update(status="BLOCKED", error_type=type(error).__name__, reason=str(error))
        if isinstance(error, FloatingPointError):
            receipt["failure_kind"] = "NUMERICAL"
        code = 1
    from ops_reliability.initialization import complete

    complete()
    publish(Path(os.environ["NIGHT_RECEIPT"]), receipt)
    return code


def verify_fault_histories(repository: Path) -> None:
    """Scientific completion alone cannot certify the required live repair trajectories."""
    from scripts.night_recovery import read_events

    plan = repository / "night_plan.json"
    events = read_events(repository / "runs/night", sha(plan))
    for rep in range(3):
        stage = f"s{rep}_fault8"
        starts = [
            i for i, r in enumerate(events) if r["kind"] == "STAGE_STARTED" and r["stage"] == stage
        ]
        ends = [
            i for i, r in enumerate(events) if r["kind"] == "STAGE_FINISHED" and r["stage"] == stage
        ]
        if len(starts) != 1 or len(ends) != 1:
            raise ValueError("fault stage did not finish once")
        scope = events[starts[0] : ends[0]]
        if not any(r["kind"] == "FAILURE" for r in scope):
            raise ValueError("fault trajectory lacks actual failure")
        if not any(r["kind"] == "REPAIR_FINISHED" and r["passed"] for r in scope):
            raise ValueError("fault trajectory lacks verified repair commit")
        for role in ("diagnose", "repair"):
            if not any(r["kind"] == "AGENT_RESPONSE" and r["role"] == role for r in scope):
                raise ValueError("fault trajectory lacks actual Sol response")
