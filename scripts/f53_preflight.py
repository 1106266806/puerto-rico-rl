"""Execute complete test bodies under the exact qualification plugins and evidence settings."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import time
from typing import Any

from scripts.f53_context import DEVELOPMENT_END, ENGINEERING, WORKSPACE
from scripts.f53_native import register, run_command
from scripts.f53_protocol import agent_configuration, canonical, publish, sha, source_files
from scripts.f53_run import qualification_commands
from scripts.f53_validation import qualification_environment


def inventory() -> dict[str, Any]:
    records: dict[str, Any] = {}
    for path in sorted((WORKSPACE / "tests").rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        functions = {
            n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        calls = {
            name: sorted({ast.unparse(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)})
            for name, node in functions.items()
        }
        for name in functions:
            if not name.startswith("test_"):
                continue
            closure = {name}
            while True:
                expanded = closure | {
                    callee for caller in closure for callee in calls[caller] if callee in functions
                }
                if expanded == closure:
                    break
                closure = expanded
            invoked = sorted({c for caller in closure for c in calls[caller]})
            markers = (
                "Process",
                "Popen",
                "subprocess",
                "supervise_workers",
                "run_wave",
                "run_training_wave",
                "run_evaluation",
                "Event",
                "Barrier",
                "sleep",
                "spawn",
                "restore",
                "replay",
                "_exercise_supervisor",
                "_run_synchronized_writers",
                "run_command",
            )
            reasons = sorted({c for c in invoked if any(m in c for m in markers)})
            records[path.relative_to(WORKSPACE).as_posix() + "::" + name] = dict(
                source_sha256=sha(path),
                local_helper_closure=sorted(closure),
                calls=invoked,
                concurrency_review=reasons,
                actual_body_required=True,
            )
    if not records:
        raise ValueError("no test bodies found")
    return dict(
        status="COMPLETE_BODY_INVENTORY",
        tests=records,
        selection="ENTIRE_COLLECTED_SUITE_NO_IMPORT_ONLY_SUBSTITUTION",
        concurrency_test_functions=sum(bool(r["concurrency_review"]) for r in records.values()),
    )


def fingerprint() -> str:
    return (
        hashlib.sha256(canonical({n: sha(WORKSPACE / n) for n in source_files()}))
        .hexdigest()
        .upper()
    )


def execute(label: str) -> dict[str, Any]:
    if not label.replace("_", "").isalnum():
        raise ValueError("invalid exclusive preflight label")
    directory = ENGINEERING / "development" / label
    if directory.exists():
        raise FileExistsError("preflight evidence already exists")
    start = time.time()
    finish = min(DEVELOPMENT_END, start + 7200)
    if finish <= start:
        raise TimeoutError("development preflight window closed")
    from scripts import training_process_safety as native
    from scripts.f38_native_deadline import arm_native_deadline

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("preflight native identity missing")
    register(own, "full_body_preflight/" + label)
    arm_native_deadline(finish + 15)
    agent_configuration()
    discovered = inventory()
    publish(directory / "inventory.json", discovered)
    before = fingerprint()
    events = directory / "pytest_events.jsonl"
    command = qualification_commands("V1")[0]
    # Development inventory must expose every failing body in one run.
    # The frozen V1/V2 gate commands keep their original fail-fast policy.
    command[command.index("--maxfail=1")] = "--maxfail=0"
    command[command.index("--basetemp") + 1] = str(WORKSPACE / "runs/f53t" / label)
    command[command.index("-o") + 1] = f"cache_dir={directory / 'pytest_cache'}"
    environment = qualification_environment("TARGETED", events, finish)
    (WORKSPACE / "runs/f53t").mkdir(parents=True, exist_ok=True)
    try:
        receipt = run_command(command, label, finish, environment)
        rows = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()]
        observed: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            observed.setdefault(row["nodeid"], []).append(row)
        # Parameterized node names map to their exact original test function prefix.
        actual_functions = {name.split("[", 1)[0] for name in observed}
        if actual_functions != set(discovered["tests"]):
            raise ValueError("actual body execution differs from complete inventory")
        if any(
            [r["when"] for r in group] != ["setup", "call", "teardown"]
            or any(r["outcome"] != "passed" for r in group)
            for group in observed.values()
        ):
            raise ValueError("full body preflight lacks complete passing three-phase evidence")
        from scripts.f53_testmap import verify_executed

        coverage = verify_executed(events)
        if fingerprint() != before:
            raise ValueError("source changed during body preflight")
        result = dict(
            status="PASS",
            all_three_phases_pass=True,
            source_fingerprint=before,
            tests=len(observed),
            events=len(rows),
            test_functions=len(actual_functions),
            concurrency_test_functions=discovered["concurrency_test_functions"],
            inventory_sha256=sha(directory / "inventory.json"),
            evidence_sha256=sha(events),
            command_receipt=receipt,
            coverage=coverage,
            wall_seconds=time.time() - start,
            at=time.time(),
        )
        publish(directory / "result.json", result)
        return result
    except BaseException as error:
        publish(
            directory / "failure.json",
            dict(
                status="FAILED_DEVELOPMENT_PREFLIGHT",
                error_type=type(error).__name__,
                error=str(error),
                source_fingerprint=before,
                at=time.time(),
            ),
        )
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    result = execute(parser.parse_args().label)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
