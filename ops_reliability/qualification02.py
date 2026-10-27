"""Final candidate checks plus a separately witnessed real-chat repair rehearsal."""

from __future__ import annotations

import json
import sys
import time
import xml.etree.ElementTree as ET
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
    temporary.mkdir(parents=True, exist_ok=False)
    common = [sys.executable, "-X", "utf8", "-B", "-m"]
    targets = [
        "ops_reliability",
        "scripts/ops_reliability.py",
        "scripts/night_recovery.py",
        "scripts/night_recovery_v2.py",
        "tests/operations",
    ]
    checks = {
        "format": [*common, "ruff", "format", "--check", *targets],
        "ruff": [*common, "ruff", "check", *targets],
        "mypy": [*common, "mypy", *targets, "--follow-imports=silent"],
        "tests_operations": [
            *common,
            "pytest",
            "tests/operations",
            "tests/training/test_night_recovery.py",
            "-q",
            "--basetemp",
            str(temporary / "operations"),
            "--junitxml",
            str(directory / "tests_operations/results.xml"),
        ],
        "tests_policy": [
            *common,
            "pytest",
            "tests/training/test_night_policy_v2.py",
            "-q",
            "--basetemp",
            str(temporary / "policy"),
            "--junitxml",
            str(directory / "tests_policy/results.xml"),
        ],
    }
    evidence: dict[str, Any] = {}
    passed = True
    for name, command in checks.items():
        environment = dict(bound_environment())
        is_test = name.startswith("tests_")
        if is_test:
            # Legacy OPS01 tests retain their original input identities and assertions.
            legacy = read(Path(environment["OPS_EXECUTION_MANIFEST"]))
            legacy["protocol"] = "OPS_RELIABILITY_01"
            legacy["qualification_only"] = True
            legacy["evidence"] = str(directory / "legacy_ops_reliability02")
            legacy_path = directory / f"{name}_execution.json"
            publish(legacy_path, legacy)
            environment["OPS_EXECUTION_MANIFEST"] = str(legacy_path)
            environment["OPS_REGISTER_ROOT"] = legacy["evidence"]
            environment["OPS_SEED_DOMAIN"] = "qualification"
        target = directory / name
        timed_out = False
        try:
            code = run_tree(
                command, ROOT, target, time.time() + (900 if is_test else 120), environment
            )
        except TimeoutError:
            code, timed_out = None, True
        evidence[name] = {
            "exit_code": code,
            "command": command,
            "directory": str(target),
            "stdout_sha256": sha(target / "stdout.log"),
            "stderr_sha256": sha(target / "stderr.log"),
            "closed_sha256": sha(target / "closed.json"),
            "timed_out": timed_out,
        }
        print(name, code, str(target), flush=True)
        passed = passed and code == 0 and read(target / "closed.json")["all_job_processes_exited"]
        if not passed:
            break
    batches = [evidence[n] for n in ("tests_operations", "tests_policy") if n in evidence]
    test_ids: list[tuple[str, str]] = []
    if passed:
        for batch in batches:
            path = Path(batch["directory"]) / "results.xml"
            cases = list(ET.parse(path).getroot().iter("testcase"))
            if any(list(case) for case in cases):
                raise ValueError("test failure, skip or unexpected JUnit payload")
            batch["junit_sha256"] = sha(path)
            batch["tests"] = len(cases)
            test_ids.extend((case.attrib["classname"], case.attrib["name"]) for case in cases)
        if len(batches) != 2 or len(test_ids) != 119 or len(set(test_ids)) != 119:
            raise ValueError("all 119 distinct original and revision qualification cases required")
    checks_result: dict[str, Any] = {
        k: evidence[k] for k in ("format", "ruff", "mypy") if k in evidence
    }
    checks_result["tests"] = {
        "exit_code": 0 if passed else 1,
        "batches": batches,
        "tests": len(test_ids),
        "distinct_test_ids": sorted(test_ids),
    }
    if source_inventory() != sources:
        raise ValueError("qualification candidate changed")
    result = {
        "status": "PASS" if passed else "FAIL",
        "source_hashes": sources,
        "manifest": str(manifest),
        "manifest_sha256": sha(manifest),
        "checks": checks_result,
        "real_chat_rehearsal": rehearsal,
    }
    path = directory / "qualification_result.json"
    publish(path, result)
    print(json.dumps({"receipt": str(path)}, ensure_ascii=False), flush=True)
    return result
