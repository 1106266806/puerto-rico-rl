"""Preserved same-candidate static, native and real-work qualification commands."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from scripts.night_process import run_tree

from ops_reliability.common import EVIDENCE, ROOT, bound_environment, publish, read, register, sha
from ops_reliability.entry import preflight, source_inventory


def run() -> dict[str, Any]:
    register("qualification_supervisor")
    manifest = preflight(True)
    source_hashes = source_inventory()
    directory = EVIDENCE / "qualification" / str(time.time_ns())
    temporary = ROOT / "runs/oq" / str(time.time_ns())
    temporary.parent.mkdir(parents=True, exist_ok=True)
    common = [sys.executable, "-X", "utf8", "-B", "-m"]
    checks = {
        "format": [
            *common,
            "ruff",
            "format",
            "--check",
            "ops_reliability",
            "scripts/ops_reliability.py",
            "tests/operations",
        ],
        "ruff": [
            *common,
            "ruff",
            "check",
            "ops_reliability",
            "scripts/ops_reliability.py",
            "tests/operations",
        ],
        "mypy": [
            *common,
            "mypy",
            "ops_reliability",
            "scripts/ops_reliability.py",
            "tests/operations",
            "--follow-imports=silent",
        ],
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
        target = directory / name
        environment = dict(bound_environment())
        if name == "tests":
            environment["OPS_SEED_DOMAIN"] = "qualification"
        code = run_tree(
            command,
            ROOT,
            target,
            time.time() + (900 if name == "tests" else 120),
            environment,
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
    if source_inventory() != source_hashes:
        raise ValueError("candidate changed during qualification")
    result = {
        "status": "PASS" if passed else "FAIL",
        "source_hashes": source_hashes,
        "manifest": str(manifest),
        "manifest_sha256": sha(manifest),
        "checks": evidence,
        "test_work_directory": str(temporary),
        "planned_fixture_work_is_not_baseline": True,
        "fixture_seed_domain": "qualification",
    }
    path = directory / "qualification_result.json"
    publish(path, result)
    print(
        json.dumps({"status": result["status"], "receipt": str(path)}, ensure_ascii=False),
        flush=True,
    )
    return result


if __name__ == "__main__":
    raise SystemExit(0 if run()["status"] == "PASS" else 1)
