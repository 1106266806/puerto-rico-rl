"""Explicit OPS02 final CLI, same native lifecycle and scientific transaction engine."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from ops_reliability.assets import restore_input, verify_inputs
from ops_reliability.common import (
    BACKUP,
    EVIDENCE,
    OBSERVER_END,
    PRIMARY,
    PROTOCOL,
    ROOT,
    WRITER_END,
    bound_environment,
    exclusive_claim,
    latest,
    publish,
    read,
    register,
    runtime_identity,
    seed,
    sha,
    verify_manifest,
)
from ops_reliability.execution import load_execution


def source_inventory() -> dict[str, str]:
    from ops_reliability.entry import source_inventory as old_inventory

    result = old_inventory()
    for path in (
        ROOT / "prompts/116_OPS_RELIABILITY_02_SOL_RECOVERY_PROMPT.md",
        ROOT / "docs/ops-reliability-02.md",
        ROOT / "tests/training/test_night_policy_v2.py",
        ROOT / "prompts/117_OPS_RELIABILITY_02_ENGINEERING_CONTINUATION_PROMPT.md",
        ROOT / "AGENTS.md",
        ROOT / "docs/night-recovery-policy-v2.md",
    ):
        if path.is_file():
            result[path.relative_to(ROOT).as_posix()] = sha(path)
    return result


def preflight(candidate: bool, qualification: Path | None = None) -> Path:
    register("ops02_preflight")
    context = load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"]))
    inputs = verify_inputs()
    restored = restore_input(EVIDENCE / "restore_checks" / str(time.time_ns()))
    sources = source_inventory()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    import shutil

    free = {str(p): shutil.disk_usage(p).free for p in (PRIMARY, BACKUP)}
    if min(free.values()) < 10 * 1024**3:
        raise ValueError("ten GiB free on each asset volume required")
    if not candidate:
        if qualification is None:
            raise ValueError("final qualification required")
        q = read(qualification)
        if q["status"] != "PASS" or q["source_hashes"] != sources:
            raise ValueError("complete same-source qualification required")
        for name in sources:
            subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", name],
                cwd=ROOT,
                check=True,
                stdout=subprocess.DEVNULL,
                timeout=10,
            )
            subprocess.run(
                ["git", "diff", "--exit-code", "HEAD", "--", name],
                cwd=ROOT,
                check=True,
                stdout=subprocess.DEVNULL,
                timeout=10,
            )
        if subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=ROOT).strip():
            raise ValueError("staging area not empty")
        if (EVIDENCE / "launch_claim.json").exists():
            raise ValueError("unique driver already claimed; no refreeze")
        if context.get("engineering_revision_history"):
            history = read(Path(context["engineering_revision_history"]))
            if history.get("status") != "PASS" or history.get("source_hashes") != sources:
                raise ValueError("same-source approved engineering revision history required")
    result = {
        "protocol": PROTOCOL,
        "runtime": runtime_identity(),
        "source_hashes": sources,
        "source_commit": commit,
        "qualification_status": "DEVELOPMENT" if candidate else "PASS",
        "qualification_receipt": str(qualification) if qualification else None,
        "qualification_sha256": sha(qualification) if qualification else None,
        "inputs": inputs,
        "backup_restore": restored,
        "storage_free_bytes": free,
        "physical_device_independence": "NOT_ESTABLISHED",
        "window": context["window"],
        "execution_manifest": str(Path(os.environ["OPS_EXECUTION_MANIFEST"]).resolve()),
        "execution_sha256": context["execution_sha256"],
        "training_seeds": [seed("training", i) for i in range(3)],
        "evaluation_seeds": [seed("evaluation", i) for i in range(32)],
        "limits": {
            "workers": 2,
            "torch_threads": 1,
            "unit_seconds": 900,
            "initialization_seconds": 300,
            "max_attempts_per_issue": 10,
        },
    }
    path = EVIDENCE / (
        f"development/{time.time_ns()}/source_manifest.json"
        if candidate
        else "source_manifest.json"
    )
    publish(path, result)
    return path


def driver(manifest: Path, expected: str) -> int:
    from ops_reliability.agent_bridge import ChatSupervisor
    from ops_reliability.control02 import inventory_ready
    from ops_reliability.entry import deliver

    instrument = load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"])).get(
        "qualification_only", False
    )
    verify_manifest(manifest, expected, committed=not instrument)
    if os.environ.get("OPS_ROOT_CLAIM_SHA") != sha(EVIDENCE / "launch_claim.json"):
        raise ValueError("unique supervised launch claim required")
    register("ops02_driver")
    plan = PRIMARY / "night_plan.json"
    if read(PRIMARY / "ops_control.json")["manifest_sha256"] != expected:
        raise ValueError("prepared control belongs to another manifest")
    inventory_ready(PRIMARY)
    from ops_reliability.initialization import complete

    complete()
    code = 1
    try:
        code = ChatSupervisor(plan).execute()
    except Exception:
        traceback.print_exc()
    finally:
        if instrument:
            publish(
                EVIDENCE / "instrument_result.json",
                {"code": code, "plan": str(plan), "source_hashes": source_inventory()},
            )
        elif not (EVIDENCE / "report_receipt.json").exists():
            try:
                deliver(code, manifest)
            except Exception:
                traceback.print_exc()
    return code


def run_layer(mode: str, manifest: Path, expected: str) -> int:
    from scripts.night_process import run_tree

    instrument = load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"])).get(
        "qualification_only", False
    )
    if instrument and os.environ.get("OPS_SEED_DOMAIN") != "qualification":
        raise ValueError("qualification route cannot use formal seed domain")
    verify_manifest(manifest, expected, committed=not instrument)
    own = register("ops02_" + mode)
    from ops_reliability.initialization import complete

    complete()
    if mode == "run":
        verify_inputs()
        from ops_reliability.control02 import (
            InventoryRevisionRequired,
            inventory_ready,
            prepare,
            stages,
        )

        if (EVIDENCE / "launch_claim.json").exists():
            raise ValueError("unique driver already claimed; old run remains immutable")
        selected = stages()
        if instrument:
            selected = [s for s in selected if s["id"] in {"s0_cont", "s0_fault4", "s0_fault8"}]
        plan = PRIMARY / "night_plan.json"
        try:
            if not plan.exists():
                prepare(PRIMARY, BACKUP, manifest, selected, fixture=instrument)
            if read(PRIMARY / "ops_control.json")["manifest_sha256"] != expected:
                raise ValueError("prepared control belongs to another manifest")
            inventory_ready(PRIMARY)
        except InventoryRevisionRequired as error:
            failure = EVIDENCE / "preparation_failures" / f"{time.time_ns()}.json"
            row = {
                "phase": "ENGINEERING_REVISION_REQUIRED",
                "reason": str(error),
                "issue_id": "control_inventory_namespace",
                "manifest_sha256": expected,
                "claim_created": False,
                "scientific_dispatch_started": False,
            }
            publish(failure, row)
            latest(EVIDENCE / "preparation_status.json", {**row, "failure": str(failure)})
            raise
        exclusive_claim(
            EVIDENCE / "launch_claim.json",
            {
                "protocol": PROTOCOL,
                "owner": own,
                "manifest_sha256": expected,
                "started_at": time.time(),
            },
        )
        child, deadline = "observer", OBSERVER_END
    else:
        if os.environ.get("OPS_ROOT_CLAIM_SHA") != sha(EVIDENCE / "launch_claim.json"):
            raise ValueError("observer not authenticated")
        child, deadline = "driver", WRITER_END
    environment = dict(bound_environment())
    environment["OPS_ROOT_CLAIM_SHA"] = sha(EVIDENCE / "launch_claim.json")
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(ROOT / "scripts/ops_reliability.py"),
        child,
        "--manifest",
        str(manifest.resolve()),
        "--sha256",
        expected,
    ]
    directory = EVIDENCE / "lifecycle" / f"{mode}_{time.time_ns()}"
    code = run_tree(command, ROOT, directory, deadline, environment)
    publish(
        EVIDENCE / f"{child}_external_exit.json",
        {
            "protocol": PROTOCOL,
            "exit_code": code,
            "command_directory": str(directory),
            "launch_sha256": sha(directory / "launch.json"),
            "job_closed_sha256": sha(directory / "closed.json"),
            "all_job_processes_exited": read(directory / "closed.json")["all_job_processes_exited"],
            "observer": own,
        },
    )
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=("preflight", "run", "status", "verify", "observer", "driver", "qualify", "agent"),
    )
    parser.add_argument("--manifest", type=Path, default=EVIDENCE / "source_manifest.json")
    parser.add_argument("--sha256", default="")
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--qualification", type=Path)
    parser.add_argument("--action", choices=("pending", "claim", "respond"), default="pending")
    parser.add_argument("--request", type=Path)
    parser.add_argument("--issue", default="")
    parser.add_argument("--reason", default="")
    args = parser.parse_args()
    if args.mode == "status":
        plan = PRIMARY / "night_plan.json"
        preparation = EVIDENCE / "preparation_status.json"
        if preparation.exists() and not (EVIDENCE / "launch_claim.json").exists():
            result = read(preparation)
        elif plan.exists():
            from scripts.night_recovery import status

            result = status(plan)
            agent = PRIMARY / "runs/night/agent_status.json"
            if agent.exists():
                result["agent"] = read(agent)
        else:
            result = {"phase": "NOT_STARTED"}
    elif args.mode == "preflight":
        path = preflight(args.candidate, args.qualification)
        result = {"manifest": str(path), "sha256": sha(path)}
    elif args.mode == "agent":
        from ops_reliability.agent_bridge import claim, pending, respond

        if args.action == "pending":
            result = {"pending": [str(p) for p in pending(args.manifest)]}
        elif args.action == "claim":
            if args.request is None:
                raise ValueError("request required")
            result = claim(args.request)
        else:
            if args.request is None:
                raise ValueError("request required")
            respond(args.request, args.issue, args.reason)
            result = {"response": str(args.request.parent / "response.json")}
    elif args.mode == "qualify":
        from ops_reliability.qualification02 import run

        result = run()
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "checks": {k: v["exit_code"] for k, v in result["checks"].items()},
                },
                ensure_ascii=False,
            )
        )
        return 0 if result["status"] == "PASS" else 1
    elif args.mode == "verify":
        from ops_reliability.verification import external_exit, verify_results

        result = {"results": verify_results(), "exit": external_exit()}
    elif args.mode == "driver":
        return driver(args.manifest, args.sha256)
    else:
        return run_layer(args.mode, args.manifest, args.sha256)
    print(json.dumps(result, ensure_ascii=False))
    return 0
