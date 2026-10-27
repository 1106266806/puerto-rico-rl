"""Reviewed execution continuation; the original 256 files and science stay frozen."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from scripts.night_process import run_tree
from scripts.night_recovery import exclusive, read_events, status

from ops_reliability.agent_bridge import ChatSupervisor, actual_context
from ops_reliability.assets import copy_verified, restore_input, verify_inputs
from ops_reliability.common import (
    BACKUP,
    EVIDENCE,
    OBSERVER_END,
    PRIMARY,
    ROOT,
    WRITER_END,
    bound_environment,
    exclusive_claim,
    publish,
    publish_bytes,
    read,
    register,
    runtime_identity,
    sha,
    verify_manifest,
)
from ops_reliability.control import git, ready
from ops_reliability.control02 import hook_main as original_hook
from ops_reliability.control02 import resume_state
from ops_reliability.entry02 import source_inventory
from ops_reliability.execution import load_execution
from ops_reliability.initialization import arm, complete


def instrument() -> bool:
    return bool(
        load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"])).get("qualification_only")
    )


def guard(manifest: Path, expected: str, *, candidate: bool = False) -> dict[str, Any]:
    value = verify_manifest(manifest, expected, committed=not (candidate or instrument()))
    parent = value.get("science_parent")
    if parent:
        old = verify_manifest(Path(parent["manifest"]), parent["sha256"], committed=True)
        if any(
            sha(ROOT / name) != fingerprint for name, fingerprint in old["source_hashes"].items()
        ):
            raise ValueError("an original frozen file changed")
    return value


def preflight(control_root: Path, qualification: Path | None) -> Path:
    actual_context()
    register("continuation_preflight", control_root)
    inputs = verify_inputs()
    free = {str(p): shutil.disk_usage(p).free for p in (PRIMARY, BACKUP)}
    if min(free.values()) < 10 * 1024**3:
        raise ValueError("ten GiB free on both asset volumes required")
    restore = restore_input(control_root / "restores" / str(time.time_ns()))
    sources = source_inventory()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    candidate = qualification is None
    if qualification is not None:
        q = read(qualification)
        if q["status"] != "PASS" or q["source_hashes"] != sources:
            raise ValueError("same-source complete continuation qualification required")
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
            raise ValueError("staged changes remain")
    parent = None
    lineage: list[dict[str, Any]] = []
    inherited: dict[str, Any] | None = None
    if not instrument():
        original = EVIDENCE / "source_manifest.json"
        parent = {"manifest": str(original), "sha256": sha(original)}
        guard(original, parent["sha256"])
        preserved = read(control_root / "preserved_science.json")
        plan = PRIMARY / "night_plan.json"
        events = read_events(PRIMARY / "runs/night", sha(plan))
        if events[-1]["kind"] != "ENGINEERING_REVISION_REQUIRED":
            raise ValueError("parent must have an immutable reviewed engineering terminal")
        if (
            sha(PRIMARY / "runs/night/events" / f"{len(events) - 1:04}.json")
            != preserved["parent_final_event_sha256"]
        ):
            raise ValueError("parent final event changed")
        lineage = [
            {
                "plan": str(plan),
                "sha256": sha(plan),
                "final_event_sha256": preserved["parent_final_event_sha256"],
                "completed_stages": preserved["completed_stages"],
            }
        ]
        inherited = read(control_root / "engineering_revision.json") if not candidate else None
        if not candidate and (
            inherited is None
            or inherited["status"] != "PASS"
            or inherited["source_hashes"] != sources
        ):
            raise ValueError("qualified inherited engineering history required")
    result = {
        "protocol": "OPS_RELIABILITY_02",
        "runtime": runtime_identity(),
        "source_hashes": sources,
        "source_commit": head,
        "qualification_status": "DEVELOPMENT" if candidate else "PASS",
        "qualification_receipt": str(qualification) if qualification else None,
        "qualification_sha256": sha(qualification) if qualification else None,
        "execution_sha256": sha(Path(os.environ["OPS_EXECUTION_MANIFEST"])),
        "control_root": str(control_root.resolve()),
        "science_parent": parent,
        "lineage": lineage,
        "inputs": inputs,
        "backup_restore": restore,
        "storage_free_bytes": free,
        "physical_device_independence": "NOT_ESTABLISHED",
        "window": load_execution(Path(os.environ["OPS_EXECUTION_MANIFEST"]))["window"],
        "limits": {
            "workers": 2,
            "torch_threads": 1,
            "initialization_seconds": 300,
            "unit_seconds": 900,
            "max_attempts_per_issue": 10,
        },
        "engineering_history": str(control_root / "engineering_revision.json")
        if inherited
        else None,
        "engineering_history_sha256": sha(control_root / "engineering_revision.json")
        if inherited
        else None,
        "protocol_prompt_sha256": sha(
            ROOT / "prompts/118_OPS_RELIABILITY_02_COMMITTED_CONTINUATION_PROMPT.md"
        ),
    }
    target = control_root / (
        f"development/{time.time_ns()}/source_manifest.json"
        if candidate
        else "source_manifest.json"
    )
    publish(target, result)
    return target


def fault_histories(
    repository: Path,
    manifest: dict[str, Any],
    plan_path: Path,
    replicates: tuple[int, ...] = (0, 1, 2),
) -> None:
    histories = []
    for parent in manifest["lineage"]:
        path = Path(parent["plan"])
        if sha(path) != parent["sha256"]:
            raise ValueError("parent plan changed")
        plan = read(path)
        root = Path(plan["repository"]) / plan["evidence"]
        events = read_events(root, parent["sha256"])
        if sha(root / "events" / f"{len(events) - 1:04}.json") != parent["final_event_sha256"]:
            raise ValueError("parent terminal changed")
        histories.append(events)
    plan = read(plan_path)
    histories.append(read_events(repository / plan["evidence"], sha(plan_path)))
    for rep in replicates:
        stage = f"s{rep}_fault8"
        matches = []
        for events in histories:
            starts = [
                i
                for i, r in enumerate(events)
                if r["kind"] == "STAGE_STARTED" and r["stage"] == stage
            ]
            ends = [
                i
                for i, r in enumerate(events)
                if r["kind"] == "STAGE_FINISHED" and r["stage"] == stage
            ]
            if starts or ends:
                if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
                    raise ValueError("fault stage lacks a single complete trajectory")
                matches.append(events[starts[0] : ends[0]])
        if len(matches) != 1:
            raise ValueError("fault trajectory duplicated or absent across execution lineage")
        scope = matches[0]
        if not any(r["kind"] == "FAILURE" for r in scope) or not any(
            r["kind"] == "REPAIR_FINISHED" and r["passed"] for r in scope
        ):
            raise ValueError("actual fault and verified repair required")
        for role in ("diagnose", "repair"):
            if not any(r["kind"] == "AGENT_RESPONSE" and r["role"] == role for r in scope):
                raise ValueError("actual Sol response missing")


def deliver(control_root: Path, manifest: Path, code: int) -> None:
    result = PRIMARY / "runs/results/verification.json"
    passed = code == 0 and result.exists() and read(result)["status"] == "PASS"
    statistics = PRIMARY / "runs/results/statistics.json"
    body = (
        "# OPS_RELIABILITY_02 continuation\n\n"
        + (
            "Science: COMPLETE / exploratory fixed-policy baseline\n"
            if passed
            else "Science: NOT_ASSESSED / incomplete\n"
        )
        + "Safety: pending external last-writer proof\nPromotion: NOT_AUTHORIZED\n\n"
    )
    if statistics.exists():
        body += "```json\n" + json.dumps(read(statistics), ensure_ascii=False, indent=2) + "\n```\n"
    target = PRIMARY / "runs/results" / f"delivery_{control_root.name}.md"
    publish_bytes(target, body.encode("utf8"))
    copy_verified(target, BACKUP / target.relative_to(PRIMARY))
    publish(
        control_root / "report_receipt.json",
        {
            "execution_status": "COMPLETE" if passed else "BLOCKED_OR_INCOMPLETE",
            "scientific_status": "EXPLORATORY_BASELINE" if passed else "NOT_ASSESSED",
            "driver_exit_code": code,
            "report": str(target),
            "report_sha256": sha(target),
            "execution_manifest_sha256": sha(manifest),
            "science_manifest_sha256": (read(manifest).get("science_parent") or {}).get(
                "sha256", read(PRIMARY / "ops_control.json")["manifest_sha256"]
            ),
            "verification_sha256": sha(result) if result.exists() else None,
            "requires_external_last_writer_exit": True,
        },
    )


def hook(repository: Path, role: str) -> int:
    arm()
    plan_path = Path(os.environ["NIGHT_PLAN"])
    plan = read(plan_path)
    manifest = Path(plan["ops_control_manifest"])
    value = guard(manifest, plan["ops_control_manifest_sha256"])
    stage = next(
        s
        for s in read(repository / "ops_control.json")["stages"]
        if s["id"] == os.environ["NIGHT_STAGE"]
    )
    if role == "task" and stage["kind"] in {"verify", "report"}:
        from scripts.night_resume import consume_resume

        restored, resume = consume_resume(repository)
        if resume_state(repository, BACKUP) != resume:
            raise ValueError("continuation task restore differs")
        complete()
        if stage["kind"] == "verify":
            from ops_reliability.verification import verify_results

            fault_histories(repository, value, plan_path)
            for rep in range(3):
                publish(
                    repository / f"runs/fault_cases/s{rep}/runs/fault_result.json",
                    {
                        "status": "PASS",
                        "planned_fault_fixture": True,
                        "execution_manifest_sha256": sha(manifest),
                    },
                )
            result = verify_results(repository, BACKUP)
            target = repository / "runs/results/verification.json"
            publish(target, result)
            copy_verified(target, BACKUP / target.relative_to(repository))
        else:
            deliver(Path(value["control_root"]), manifest, 0)
            result = {"content_delivered": True}
        publish(
            Path(os.environ["NIGHT_RECEIPT"]),
            {
                "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
                "token": os.environ["NIGHT_TOKEN"],
                "restored_from": restored,
                "status": "COMPLETE",
                "result": result,
            },
        )
        code = 0
    else:
        code = original_hook(repository, role)
    receipt = Path(os.environ["NIGHT_RECEIPT"])
    publish(
        receipt.parent / "execution_binding.json",
        {
            "receipt_sha256": sha(receipt),
            "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
            "execution_manifest_sha256": sha(manifest),
            "science_manifest_sha256": read(repository / "ops_control.json")["manifest_sha256"],
            "scientific_artifacts": resume_state(repository, BACKUP)["artifacts"],
        },
    )
    complete()
    return code


class ContinuationSupervisor(ChatSupervisor):
    def protected(self) -> None:
        super().protected()
        guard(Path(self.plan["ops_control_manifest"]), self.plan["ops_control_manifest_sha256"])

    def adapter(self, role: str) -> tuple[int, dict[str, Any]]:
        code, row = super().adapter(role)
        binding = read(self.last_receipt.parent / "execution_binding.json")
        if (
            binding["receipt_sha256"] != sha(self.last_receipt)
            or binding["plan_sha256"] != self.sha
            or binding["execution_manifest_sha256"] != self.plan["ops_control_manifest_sha256"]
        ):
            raise ValueError("execution/science receipt binding differs")
        return code, row


def prepare(manifest: Path) -> Path:
    value = guard(manifest, sha(manifest))
    parent_plan = PRIMARY / "night_plan.json"
    old = read(parent_plan)
    completed = value["lineage"][0]["completed_stages"] if value["lineage"] else []
    if completed != [s["id"] for s in old["stages"][: len(completed)]]:
        raise ValueError("parent completed stages must be an exact prefix")
    launch = PRIMARY / "scripts/launch.py"
    if not launch.exists():
        launch.write_text("READY = True\n", encoding="utf8", newline="\n")
    ready(launch)
    wrapper = PRIMARY / "scripts/hook_revision02.py"
    wrapper.write_text(
        "import sys\nfrom pathlib import Path\n"
        f"sys.path[:0]=[{str(ROOT)!r},{str(ROOT / 'src')!r}]\n"
        "from ops_reliability.continuation02 import hook\n"
        "raise SystemExit(hook(Path.cwd(),sys.argv[1]))\n",
        encoding="utf8",
        newline="\n",
    )
    directory = PRIMARY / "inputs/control_revision02"
    copy_verified(manifest, directory / "source_manifest.json")
    plan = dict(old)
    plan.update(
        night_id="OPS02_REV2_" + sha(manifest)[:32],
        evidence="runs/night_revision02",
        stages=old["stages"][len(completed) :],
        ops_control_manifest=str(manifest),
        ops_control_manifest_sha256=sha(manifest),
    )
    plan["protected_files"] = dict(old["protected_files"])
    for name in (
        "scripts/launch.py",
        "scripts/hook_revision02.py",
        "inputs/control_revision02/source_manifest.json",
    ):
        plan["protected_files"][name] = sha(PRIMARY / name)
    if value["engineering_history"]:
        history = Path(value["engineering_history"])
        if sha(history) != value["engineering_history_sha256"]:
            raise ValueError("revision history differs")
        copy_verified(history, directory / "engineering_revision.json")
        h = read(history)
        plan.update(
            inherited_history_file="inputs/control_revision02/engineering_revision.json",
            inherited_attempts_by_issue=h["attempts_by_issue"],
            inherited_repair_seconds=h["repair_seconds"],
        )
        plan["protected_files"][plan["inherited_history_file"]] = sha(history)
        plan["issues"] = {
            **old["issues"],
            "legacy_launch_compatibility": {
                "definition": "Legacy readiness input omitted by the OPS02 execution adapter",
                "impact": "ENGINEERING",
                "repair_kind": "ENGINEERING",
            },
        }
    command = [sys.executable, "-X", "utf8", "-B", "scripts/hook_revision02.py"]
    plan["commands"] = {
        r: [*command, r] for r in ("task", "diagnose", "repair", "validate", "restore")
    }
    git(PRIMARY, "add", "scripts/launch.py", "scripts/hook_revision02.py")
    git(PRIMARY, "commit", "-m", "fix: qualify legacy readiness and immutable continuation wrapper")
    plan["baseline_commit"] = git(PRIMARY, "rev-parse", "HEAD")
    path = directory / "night_plan.json"
    publish(path, plan)
    for name in (
        "scripts/launch.py",
        "scripts/hook_revision02.py",
        "inputs/control_revision02/source_manifest.json",
        "inputs/control_revision02/night_plan.json",
    ):
        copy_verified(PRIMARY / name, BACKUP / name)
    if value["engineering_history"]:
        copy_verified(
            directory / "engineering_revision.json",
            BACKUP / "inputs/control_revision02/engineering_revision.json",
        )
    return path


def run_layer(mode: str, manifest: Path, expected: str) -> int:
    value = guard(manifest, expected)
    root = Path(value["control_root"])
    own = register("continuation_" + mode, root)
    complete()
    if mode == "run":
        with exclusive(root / "preparation.lock"):
            if (root / "launch_claim.json").exists():
                raise ValueError("duplicate continuation launch")
            plan = prepare(manifest)
            exclusive_claim(
                root / "launch_claim.json",
                {
                    "owner": own,
                    "manifest_sha256": expected,
                    "plan": str(plan),
                    "plan_sha256": sha(plan),
                },
            )
        child, deadline = "observer", OBSERVER_END
    else:
        if os.environ.get("OPS_CONT_CLAIM_SHA") != sha(root / "launch_claim.json"):
            raise ValueError("foreign continuation observer")
        child, deadline = "driver", WRITER_END
    environment = dict(bound_environment())
    environment["OPS_CONT_CLAIM_SHA"] = sha(root / "launch_claim.json")
    command = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "-m",
        "ops_reliability.continuation02",
        child,
        "--manifest",
        str(manifest),
        "--sha256",
        expected,
    ]
    target = root / "lifecycle" / f"{mode}_{time.time_ns()}"
    code = run_tree(command, ROOT, target, deadline, environment)
    publish(
        root / f"{child}_external_exit.json",
        {
            "exit_code": code,
            "directory": str(target),
            "closed_sha256": sha(target / "closed.json"),
            "all_job_processes_exited": read(target / "closed.json")["all_job_processes_exited"],
        },
    )
    return code


def driver(manifest: Path, expected: str) -> int:
    value = guard(manifest, expected)
    root = Path(value["control_root"])
    if os.environ.get("OPS_CONT_CLAIM_SHA") != sha(root / "launch_claim.json"):
        raise ValueError("driver claim differs")
    register("continuation_driver", root)
    complete()
    code = 1
    try:
        code = ContinuationSupervisor(Path(read(root / "launch_claim.json")["plan"])).execute()
    except Exception:
        traceback.print_exc()
    finally:
        if instrument():
            publish(root / "instrument_result.json", {"code": code})
        elif not (root / "report_receipt.json").exists():
            deliver(root, manifest, code)
    return code


def verify_rehearsal(proof_path: Path) -> dict[str, Any]:
    from ops_reliability.training import compare_cases
    from ops_reliability.verification import external_exit, identities

    proof = read(proof_path)
    if proof["source_hashes"] != source_inventory():
        raise ValueError("final continuation rehearsal source differs")
    repository = Path(proof["repository"])
    backup = Path(proof["backup"])
    plan = Path(proof["plan"])
    value = read(Path(proof["manifest"]))
    events = read_events(repository / read(plan)["evidence"], sha(plan))
    if events[-1]["kind"] != "COMPLETE":
        raise ValueError("continuation final CLI rehearsal incomplete")
    repairs = [r for r in events if r["kind"] == "REPAIR_FINISHED"]
    if not any(not r["passed"] for r in repairs) or not repairs[-1]["passed"]:
        raise ValueError("actual failed validation and successful Sol repair required")
    fault_histories(repository, value, plan, (0,))
    compared = compare_cases(
        [
            repository / "runs/training/s0_cont",
            repository / "runs/training/s0_clean",
            repository / "runs/fault_cases/s0/runs/training/s0_fault",
        ],
        repository,
        backup,
    )
    eval_receipts = list((repository / "runs/evaluation").rglob("receipt.json"))
    if len(eval_receipts) != 1:
        raise ValueError("one real four-seat nontraining transaction required")
    from ops_reliability.assets import verify_transaction

    evaluation = verify_transaction(
        eval_receipts[0].parent, primary_root=repository, backup_root=backup
    )
    if (
        not read(Path(proof["closed"]))["all_job_processes_exited"]
        or sha(Path(proof["closed"])) != proof["closed_sha256"]
    ):
        raise ValueError("rehearsal native closure differs")
    exit_result = external_exit(identities((Path(proof["evidence"]), repository)))
    if exit_result["status"] != "PASS":
        raise ValueError("rehearsal processes alive or unknown")
    return {
        "status": "PASS",
        "proof_sha256": sha(proof_path),
        "comparison": compared,
        "evaluation_identity": evaluation["identity"],
        "exit": exit_result,
    }


def qualify(control_root: Path, proof_path: Path) -> dict[str, Any]:
    register("continuation_qualification", control_root)
    actual_context()
    sources = source_inventory()
    rehearsal = verify_rehearsal(proof_path)
    original = read(EVIDENCE / "source_manifest.json")
    operations = sorted(
        n
        for n in original["source_hashes"]
        if n.startswith("tests/operations/") and n.endswith(".py")
    )
    directory = control_root / "qualification" / str(time.time_ns())
    temporary = ROOT / "runs/oq02" / str(time.time_ns())
    temporary.mkdir(parents=True)
    base = [sys.executable, "-X", "utf8", "-B", "-m"]
    targets = [
        "ops_reliability",
        "scripts/ops_reliability.py",
        "scripts/night_recovery.py",
        "scripts/night_recovery_v2.py",
        "tests/operations",
    ]
    commands = {
        "format": [*base, "ruff", "format", "--check", *targets],
        "ruff": [*base, "ruff", "check", *targets],
        "mypy": [*base, "mypy", *targets, "--follow-imports=silent"],
        "tests_operations": [
            *base,
            "pytest",
            *(n for n in operations if not n.endswith("test_ops_end_to_end.py")),
            "-q",
        ],
        "tests_end_to_end": [
            *base,
            "pytest",
            "tests/operations/test_ops_end_to_end.py",
            "-q",
        ],
        "tests_legacy_night": [
            *base,
            "pytest",
            "tests/training/test_night_recovery.py",
            "-q",
        ],
        "tests_policy": [*base, "pytest", "tests/training/test_night_policy_v2.py", "-q"],
        "tests_continuation": [
            *base,
            "pytest",
            "tests/operations/test_ops02_continuation.py",
            "-q",
        ],
    }
    evidence: dict[str, Any] = {}
    passed = True
    ids: list[tuple[str, str]] = []
    for name, command in commands.items():
        env = dict(bound_environment())
        is_test = name.startswith("tests_")
        if is_test:
            command.extend(
                [
                    "--basetemp",
                    str(temporary / name),
                    "--junitxml",
                    str(directory / name / "results.xml"),
                ]
            )
        if name in {
            "tests_operations",
            "tests_end_to_end",
            "tests_legacy_night",
            "tests_policy",
        }:
            legacy = read(Path(os.environ["OPS_EXECUTION_MANIFEST"]))
            legacy.update(
                protocol="OPS_RELIABILITY_01",
                qualification_only=True,
                evidence=str(directory / "legacy_ops_reliability02"),
            )
            p = directory / f"{name}_execution.json"
            publish(p, legacy)
            env.update(
                OPS_EXECUTION_MANIFEST=str(p),
                OPS_REGISTER_ROOT=legacy["evidence"],
                OPS_SEED_DOMAIN="qualification",
            )
        elif is_test:
            env["OPS_SEED_DOMAIN"] = "qualification"
        target = directory / name
        timed = False
        try:
            code = run_tree(command, ROOT, target, time.time() + (900 if is_test else 120), env)
        except TimeoutError:
            code = None
            timed = True
        row: dict[str, Any] = {
            "exit_code": code,
            "timed_out": timed,
            "command": command,
            "directory": str(target),
            "closed_sha256": sha(target / "closed.json"),
            "stdout_sha256": sha(target / "stdout.log"),
            "stderr_sha256": sha(target / "stderr.log"),
        }
        evidence[name] = row
        print(name, code, str(target), flush=True)
        passed = passed and code == 0 and read(target / "closed.json")["all_job_processes_exited"]
        if not passed:
            break
        if is_test:
            cases = list(ET.parse(target / "results.xml").getroot().iter("testcase"))
            if any(list(c) for c in cases):
                raise ValueError("qualification skip/failure/unexpected JUnit payload")
            row.update(tests=len(cases), junit_sha256=sha(target / "results.xml"))
            ids.extend((c.attrib["classname"], c.attrib["name"]) for c in cases)
    batches = [
        evidence[n]
        for n in (
            "tests_operations",
            "tests_end_to_end",
            "tests_legacy_night",
            "tests_policy",
            "tests_continuation",
        )
        if n in evidence
    ]
    if passed and ([r["tests"] for r in batches] != [57, 4, 38, 20, 8] or len(set(ids)) != 127):
        raise ValueError("all original119 plus eight continuation cases required")
    checks: dict[str, Any] = {n: evidence[n] for n in ("format", "ruff", "mypy") if n in evidence}
    checks["tests"] = {
        "exit_code": 0 if passed else 1,
        "batches": batches,
        "tests": len(ids),
        "distinct_test_ids": sorted(ids),
    }
    if source_inventory() != sources:
        raise ValueError("candidate changed during qualification")
    result = {
        "status": "PASS" if passed else "FAIL",
        "source_hashes": sources,
        "checks": checks,
        "rehearsal": rehearsal,
    }
    p = directory / "qualification_result.json"
    publish(p, result)
    print(json.dumps({"receipt": str(p), "status": result["status"]}), flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("preflight", "qualify", "run", "observer", "driver", "status", "verify")
    )
    parser.add_argument("--control-root", type=Path, default=EVIDENCE / "freeze_2")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--sha256", default="")
    parser.add_argument("--qualification", type=Path)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    if args.mode == "preflight":
        path = preflight(args.control_root, args.qualification)
        print(json.dumps({"manifest": str(path), "sha256": sha(path)}))
        return 0
    if args.mode == "qualify":
        if args.proof is None:
            raise ValueError("actual final CLI rehearsal proof required")
        return 0 if qualify(args.control_root, args.proof)["status"] == "PASS" else 1
    if args.mode == "status":
        claim = args.control_root / "launch_claim.json"
        print(
            json.dumps(
                status(Path(read(claim)["plan"])) if claim.exists() else {"status": "NOT_STARTED"}
            )
        )
        return 0
    if args.mode == "verify":
        from ops_reliability.verification import verify_results

        print(json.dumps(verify_results()))
        return 0
    if args.manifest is None:
        raise ValueError("explicit frozen manifest required")
    arm()
    return (
        driver(args.manifest, args.sha256)
        if args.mode == "driver"
        else run_layer(args.mode, args.manifest, args.sha256)
    )


if __name__ == "__main__":
    raise SystemExit(main())
