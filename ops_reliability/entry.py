"""Four public operations plus authenticated internal lifecycle modes."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from ops_reliability.assets import copy_verified, restore_input, verify_inputs
from ops_reliability.common import (
    BACKUP,
    COMPUTE_END,
    DELIVERY_END,
    EVIDENCE,
    HARD_END,
    NETWORK_END,
    OBSERVER_END,
    PRIMARY,
    PROTOCOL,
    ROOT,
    WRITER_END,
    bound_environment,
    exclusive_claim,
    latest,
    publish,
    publish_bytes,
    read,
    register,
    runtime_identity,
    seed,
    sha,
    verify_manifest,
)


def source_inventory() -> dict[str, str]:
    paths = [
        *ROOT.glob("src/**/*.py"),
        *ROOT.glob("scripts/*.py"),
        *ROOT.glob("ops_reliability/**/*.py"),
        *ROOT.glob("tests/operations/*.py"),
    ]
    paths.extend(
        [ROOT / "pyproject.toml", ROOT / "prompts/114_OPS_RELIABILITY_REAL_RECOVERY_PROMPT.md"]
    )
    paths.append(ROOT / "tests/training/test_night_recovery.py")
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths)) if p.is_file()}


def preflight(candidate: bool, qualification: Path | None = None) -> Path:
    register("preflight")
    inputs = verify_inputs()
    restored = restore_input(EVIDENCE / "restore_checks" / str(time.time_ns()))
    available = {}
    import shutil

    for base in (PRIMARY, BACKUP):
        free = shutil.disk_usage(base).free
        if free < 10 * 1024**3:
            raise OSError("at least 10 GiB free storage required")
        available[str(base)] = free
    sources = source_inventory()
    commit_id = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not candidate:
        if qualification is None:
            raise ValueError("production requires qualification receipt")
        q = read(qualification)
        if q["status"] != "PASS" or q["source_hashes"] != sources:
            raise ValueError("same-candidate complete qualification required")
        for name in sources:
            result = subprocess.run(
                ["git", "diff", "--exit-code", "HEAD", "--", name],
                cwd=ROOT,
                capture_output=True,
                timeout=10,
            )
            if result.returncode:
                raise ValueError(f"execution file is not committed: {name}")
            subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", name],
                cwd=ROOT,
                check=True,
                stdout=subprocess.DEVNULL,
                timeout=10,
            )
        if subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=ROOT).strip():
            raise ValueError("staged modifications remain")
    manifest: dict[str, Any] = {
        "protocol": PROTOCOL,
        "runtime": runtime_identity(),
        "source_hashes": sources,
        "source_commit": commit_id,
        "qualification_status": "DEVELOPMENT" if candidate else "PASS",
        "qualification_receipt": str(qualification) if qualification else None,
        "qualification_sha256": sha(qualification) if qualification else None,
        "inputs": inputs,
        "backup_restore": restored,
        "storage_free_bytes": available,
        "physical_device_independence": "NOT_ESTABLISHED",
        "window": {
            "network_end": NETWORK_END,
            "compute_end": COMPUTE_END,
            "delivery_end": DELIVERY_END,
            "writer_end": WRITER_END,
            "observer_end": OBSERVER_END,
            "hard_end": HARD_END,
        },
        "training_seeds": [seed("training", i, domain="main") for i in range(3)],
        "evaluation_seeds": [seed("evaluation", i, domain="main") for i in range(32)],
        "qualification_seeds": [seed("training", i, domain="qualification") for i in range(3)]
        + [seed("evaluation", i, domain="qualification") for i in range(32)],
        "limits": {
            "workers": 2,
            "torch_threads": 1,
            "unit_seconds": 900,
            "initialization_seconds": 300,
            "training_unit_seconds": 60,
            "evaluation_unit_seconds": 210,
            "repair_attempts": 2,
            "repair_seconds": 5400,
        },
    }
    all_seeds = (
        manifest["training_seeds"] + manifest["evaluation_seeds"] + manifest["qualification_seeds"]
    )
    if len(set(all_seeds)) != len(all_seeds):
        raise ValueError("seed namespace collision")
    if candidate:
        path = EVIDENCE / "development" / str(time.time_ns()) / "source_manifest.json"
    else:
        if (EVIDENCE / "launch_claim.json").exists():
            raise ValueError("production has started; cannot refreeze")
        path = EVIDENCE / "source_manifest.json"
        if path.exists():
            revisions = [1] + [
                int(p.parent.name[7:])
                for p in EVIDENCE.glob("freeze_*/source_manifest.json")
                if p.parent.name[7:].isdigit()
            ]
            path = EVIDENCE / f"freeze_{max(revisions) + 1:02d}" / "source_manifest.json"
    publish(path, manifest)
    return path


def write_report(target: Path, mirror: Path, body: str) -> None:
    if PROTOCOL == "OPS_RELIABILITY_02":
        from ops_reliability.control02 import support_value

        body = support_value(PRIMARY, "report_delivery", body.rstrip("\n"))
    publish_bytes(target, body.encode("utf-8"))
    copy_verified(target, mirror)


def deliver(code: int, manifest: Path) -> None:
    """Content is delivered before external exit evidence; it never self-certifies exit."""
    from ops_reliability.control import git

    verify = PRIMARY / "runs/results/verification.json"
    passed = code == 0 and verify.exists() and read(verify)["status"] == "PASS"
    state = "COMPLETE" if passed else "BLOCKED_OR_INCOMPLETE"
    statistics = PRIMARY / "runs/results/statistics.json"
    lines = [
        f"# {PROTOCOL} result",
        "",
        f"Execution: {state}",
        "Promotion: NOT_AUTHORIZED",
        "Safety: pending external last-writer proof",
        "",
        "This is a new engineering/reproducibility experiment and fixed-policy baseline.",
    ]
    if passed:
        lines.extend(
            [
                "",
                "72 PPO updates / 147456 samples; 18432 next-batch check samples.",
                "Three seeds: uninterrupted, clean restart and repaired restart exactly equal.",
                "512 baseline games / 128 four-seat transactions; 128 action replays passed.",
            ]
        )
    if statistics.exists():
        result = read(statistics)
        lines.extend(
            [
                "",
                "| Policy/table | Average rank | Joint first | Score margin |",
                "|---|---:|---:|---:|",
            ]
        )
        for name, item in result["means"].items():
            lines.append(
                f"| {name} | {item['rank']['mean']:.4f} | "
                f"{item['joint_first']['mean']:.4%} | {item['score_margin']['mean']:.4f} |"
            )
        lines.extend(
            [
                "",
                "Effects and paired seed-block 95% intervals:",
                "```json",
                json.dumps(result["paired_effects"], ensure_ascii=False, indent=2),
                "```",
            ]
        )
    lines.extend(
        [
            "",
            "Models and raw data have independent local file copies; not GitHub backups.",
            "F55 historical status is unchanged. "
            "A policy gain is not inferred from short training.",
        ]
    )
    target = PRIMARY / "runs/results/delivery.md"
    write_report(target, BACKUP / "runs/results/delivery.md", "\n".join(lines) + "\n")
    receipt = {
        "protocol": PROTOCOL,
        "execution_status": state,
        "driver_exit_code": code,
        "report": str(target),
        "report_sha256": sha(target),
        "manifest_sha256": sha(manifest),
        "source_commit": read(manifest)["source_commit"],
        "control_commit": git(PRIMARY, "rev-parse", "HEAD"),
        "verification_sha256": sha(verify) if verify.exists() else None,
        "scientific_status": "EXPLORATORY_BASELINE" if passed else "NOT_ASSESSED",
        "safe_to_sleep": False,
        "requires_external_last_writer_exit": True,
    }
    publish(EVIDENCE / "report_receipt.json", receipt)
    latest(EVIDENCE / "status.json", {**receipt, "phase": "DELIVERED_PENDING_EXIT"})


def driver(manifest: Path, expected: str) -> int:
    from scripts.night_recovery import Supervisor

    from ops_reliability.control import master_stages, prepare_repository, preproduction_budget

    verify_manifest(manifest, expected, committed=True)
    if os.environ.get("OPS_ROOT_CLAIM_SHA") != sha(EVIDENCE / "launch_claim.json"):
        raise ValueError("driver requires the unique supervised launch claim")
    register("driver")
    budget = preproduction_budget(expected)
    plan = prepare_repository(
        PRIMARY,
        BACKUP,
        manifest,
        expected,
        master_stages(),
        max_attempts=budget["remaining_attempts"],
        seconds=budget["remaining_seconds"],
        incident_budget=budget,
    )
    from ops_reliability.initialization import complete

    complete()
    code = 1
    try:
        code = Supervisor(plan).execute()
    except Exception:
        traceback.print_exc()
    finally:
        deliver(code, manifest)
    return code


def run_layer(mode: str, manifest: Path, expected: str) -> int:
    from scripts.night_process import run_tree

    verify_manifest(manifest, expected, committed=True)
    own = register(mode)
    from ops_reliability.initialization import complete

    complete()
    if mode == "run":
        verify_inputs()
        from ops_reliability.control import preproduction_budget

        budget = preproduction_budget(expected)
        claim = {
            "protocol": PROTOCOL,
            "owner": own,
            "manifest_sha256": expected,
            "started_at": time.time(),
            "preproduction_budget": budget,
        }
        exclusive_claim(EVIDENCE / "launch_claim.json", claim)
        child_mode, deadline = "observer", OBSERVER_END
    else:
        if os.environ.get("OPS_ROOT_CLAIM_SHA") != sha(EVIDENCE / "launch_claim.json"):
            raise ValueError("observer launch not authenticated")
        child_mode, deadline = "driver", WRITER_END
    environment = dict(bound_environment())
    environment["OPS_ROOT_CLAIM_SHA"] = sha(EVIDENCE / "launch_claim.json")
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(ROOT / "scripts/ops_reliability.py"),
        child_mode,
        "--manifest",
        str(manifest),
        "--sha256",
        expected,
    ]
    command_path = EVIDENCE / "lifecycle" / f"{mode}_{time.time_ns()}"
    code = run_tree(command, ROOT, command_path, deadline, environment)
    publish(
        EVIDENCE / f"{child_mode}_external_exit.json",
        {
            "protocol": PROTOCOL,
            "exit_code": code,
            "command_directory": str(command_path),
            "launch_sha256": sha(command_path / "launch.json"),
            "job_closed_sha256": sha(command_path / "closed.json"),
            "all_job_processes_exited": read(command_path / "closed.json")[
                "all_job_processes_exited"
            ],
            "observer": own,
        },
    )
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("preflight", "run", "status", "verify", "observer", "driver")
    )
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--qualification", type=Path)
    parser.add_argument("--manifest", type=Path, default=EVIDENCE / "source_manifest.json")
    parser.add_argument("--sha256", default="")
    args = parser.parse_args()
    if args.mode == "status":
        path = EVIDENCE / "status.json"
        print(
            json.dumps(
                read(path) if path.exists() else {"phase": "NOT_STARTED"}, ensure_ascii=False
            )
        )
        return 0
    if args.mode == "preflight":
        path = preflight(args.candidate, args.qualification)
        print(json.dumps({"manifest": str(path), "sha256": sha(path)}, ensure_ascii=False))
        return 0
    if args.mode == "verify":
        from ops_reliability.verification import external_exit, verify_results

        print(
            json.dumps({"results": verify_results(), "exit": external_exit()}, ensure_ascii=False)
        )
        return 0
    if args.mode == "driver":
        return driver(args.manifest, args.sha256)
    return run_layer(args.mode, args.manifest, args.sha256)
