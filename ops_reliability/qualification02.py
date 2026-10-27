"""Final candidate checks plus a separately witnessed real-chat repair rehearsal."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from scripts.night_process import run_tree

from ops_reliability.common import EVIDENCE, ROOT, bound_environment, publish, read, register, sha
from ops_reliability.entry02 import preflight, source_inventory


def verify_chat_rehearsal(path: Path, sources: dict[str, str]) -> dict[str, Any]:
    from scripts.night_recovery import read_events

    proof = read(path)
    if proof["source_hashes"] != sources:
        raise ValueError("real Sol rehearsal must match the final candidate")
    repository = Path(proof["repository"])
    plan = repository / "night_plan.json"
    events = read_events(repository / "runs/night", sha(plan))
    if events[-1]["kind"] != "COMPLETE":
        raise ValueError("real Sol rehearsal not complete")
    repairs = [r for r in events if r["kind"] == "REPAIR_FINISHED"]
    if not any(not r["passed"] for r in repairs) or not repairs[-1]["passed"]:
        raise ValueError("real failed validation followed by repair required")
    if not any(r["kind"] == "AGENT_RESPONSE" and r["role"] == "diagnose" for r in events):
        raise ValueError("actual chat diagnosis missing")
    responses = list((repository / "runs/night/agent_requests").glob("*/response.json"))
    if len(responses) < 3:
        raise ValueError("diagnosis and two repair responses required")
    for response in responses:
        row = read(response)
        if row["context"]["model"] != "gpt-6.1-sol" or row["context"]["effort"] != "xhigh":
            raise ValueError("real Sol/xhigh response identity missing")
    closed = Path(proof["closed"])
    if sha(closed) != proof["closed_sha256"] or not read(closed)["all_job_processes_exited"]:
        raise ValueError("rehearsal native exit evidence missing")
    from ops_reliability.training import compare_cases

    comparison = compare_cases(
        [
            repository / "runs/training/s0_cont",
            repository / "runs/fault_cases/s0/runs/training/s0_fault",
        ],
        repository,
        Path(proof["backup"]),
    )
    return {
        "proof": str(path),
        "proof_sha256": sha(path),
        "repair_attempts": len(repairs),
        "comparison": comparison,
    }


def run() -> dict[str, Any]:
    register("ops02_qualification")
    manifest = preflight(True)
    sources = source_inventory()
    matches = [
        p
        for p in sorted(EVIDENCE.glob("chat_rehearsal*.json"))
        if read(p).get("source_hashes") == sources
    ]
    if not matches:
        raise ValueError("no real Sol rehearsal for this final candidate")
    rehearsal = verify_chat_rehearsal(matches[-1], sources)
    directory = EVIDENCE / "qualification" / str(time.time_ns())
    temporary = ROOT / "runs/oq02" / str(time.time_ns())
    temporary.parent.mkdir(parents=True, exist_ok=True)
    common = [sys.executable, "-X", "utf8", "-B", "-m"]
    targets = ["ops_reliability", "scripts/ops_reliability.py", "tests/operations"]
    checks = {
        "format": [*common, "ruff", "format", "--check", *targets],
        "ruff": [*common, "ruff", "check", *targets],
        "mypy": [*common, "mypy", *targets, "--follow-imports=silent"],
        "tests": [
            *common,
            "pytest",
            "tests/operations",
            "tests/training/test_night_recovery.py",
            "-q",
            "--basetemp",
            str(temporary),
        ],
    }
    evidence = {}
    passed = True
    for name, command in checks.items():
        environment = dict(bound_environment())
        if name == "tests":
            # Legacy OPS01 tests retain their original input identities and assertions.
            legacy = read(Path(environment["OPS_EXECUTION_MANIFEST"]))
            legacy["protocol"] = "OPS_RELIABILITY_01"
            legacy["qualification_only"] = True
            legacy["evidence"] = str(directory / "legacy_ops_reliability02")
            legacy_path = directory / "legacy_execution.json"
            publish(legacy_path, legacy)
            environment["OPS_EXECUTION_MANIFEST"] = str(legacy_path)
            environment["OPS_REGISTER_ROOT"] = legacy["evidence"]
            environment["OPS_SEED_DOMAIN"] = "qualification"
        target = directory / name
        code = run_tree(
            command, ROOT, target, time.time() + (900 if name == "tests" else 120), environment
        )
        evidence[name] = {
            "exit_code": code,
            "command": command,
            "directory": str(target),
            "stdout_sha256": sha(target / "stdout.log"),
            "stderr_sha256": sha(target / "stderr.log"),
            "closed_sha256": sha(target / "closed.json"),
        }
        print(name, code, str(target), flush=True)
        passed = passed and code == 0 and read(target / "closed.json")["all_job_processes_exited"]
        if not passed:
            break
    if source_inventory() != sources:
        raise ValueError("qualification candidate changed")
    result = {
        "status": "PASS" if passed else "FAIL",
        "source_hashes": sources,
        "manifest": str(manifest),
        "manifest_sha256": sha(manifest),
        "checks": evidence,
        "real_chat_rehearsal": rehearsal,
    }
    path = directory / "qualification_result.json"
    publish(path, result)
    print(json.dumps({"receipt": str(path)}, ensure_ascii=False), flush=True)
    return result
