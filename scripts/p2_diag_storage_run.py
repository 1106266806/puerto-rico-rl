"""Qualified storage-v2 controller and bounded qualification dispatcher."""
# ruff: noqa: E402 -- repository bootstrap before project imports.

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts.p2_diag import CONDITIONS, put
from scripts.p2_diag_controller import wait_resources
from scripts.p2_diag_monitor import audit, run
from scripts.p2_diag_storage_eval import manifest
from scripts.p2_diag_storage_ops import CONTROL, check_freeze
from scripts.p2_native import WindowBudget


def eval_args(mode, condition, table="T1", index=0):
    m = manifest()
    return [
        "scripts/p2_diag_storage_eval.py",
        mode,
        "--source-manifest",
        str(CONTROL.parent / "manifest.json"),
        "--revision-manifest",
        str(CONTROL / "revision_final.json"),
        "--output-root",
        m["primary"],
        "--condition",
        condition,
        "--table",
        table,
        "--index",
        str(index),
    ]


def dispatch(command, root, maximum):
    m = manifest()
    result = run([sys.executable, *command], root, m["window"]["compute_end"] - 120, maximum)
    if result["exit_code"] != 0:
        raise RuntimeError("command failed: " + str(root))
    witness = audit(root)
    publish(root / "accepted.json", dict(result=result, witness=witness))
    return result


def qualify():
    m = manifest()
    budget = WindowBudget(m["window"]["compute_end"] - 420)
    commands = [
        (k, ["scripts/p2_diag_storage_check.py", k])
        for k in ["oracle", "legacy_scan", "revised_scan", "deep_legacy", "deep_revised"]
    ]
    commands += [
        (f"{arm}_{mode}", ["scripts/p2_diag_storage_cold.py", mode, arm])
        for arm in "AB"
        for mode in ["export", "restore"]
    ]
    commands += [
        ("failed_block", eval_args("block", "B_final_argmax", "T2", 0)),
        ("Random", eval_args("block", "Random")),
        ("E6", eval_args("block", "E6")),
        ("A_argmax", eval_args("block", "A_final_argmax")),
        ("shipping_legacy", ["scripts/p2_diag_storage_check.py", "shipping_legacy"]),
        ("shipping_revised", ["scripts/p2_diag_storage_check.py", "shipping_revised"]),
    ]
    for name, argv in commands:
        root = CONTROL / "qualification" / name
        if (root / "accepted.json").exists():
            prior = read(root / "monitor_result.json")
            if prior["result"]["exit_code"] != 0 or prior["status"] != "PASS":
                raise ValueError("cannot inherit failed qualification")
            audit(root)
            continue
        wait_resources(budget)
        dispatch(argv, root, 420)


def controller():
    m = manifest()
    check_freeze(admitted=True)
    scope = CONTROL / "controller01"
    if (scope / "closed.json").exists():
        raise ValueError("terminal controller cannot restart")
    own = register(scope)
    publish(scope / "identity.json", own)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    os.environ["P2_JOB_ROOT_PID"] = str(os.getpid())
    budget = WindowBudget(m["window"]["compute_end"] - 420)
    status = "INCOMPLETE"
    with controller_lock(CONTROL):
        try:
            for condition in CONDITIONS:
                check_freeze(admitted=True)
                wait_resources(budget)
                dispatch(
                    eval_args("condition", condition),
                    scope / condition,
                    min(24 * 420, m["window"]["compute_end"] - time.time() - 120),
                )
                publish(
                    scope / "events" / f"{condition}.json", dict(status="COMPLETE", at=time.time())
                )
            dispatch(["scripts/p2_diag_storage_audit.py"], scope / "domain_audit", 420)
            dispatch(["scripts/p2_diag_storage_analysis.py"], scope / "analysis", 420)
            decision = read(Path(m["primary"]) / "analysis/diagnostic.json")
            status = "DIAGNOSTIC_COMPLETE_EXTENSION_NOT_ELIGIBLE"
            if decision["gate"]["eligible"]:
                status = "DIAGNOSTIC_COMPLETE_EXTENSION_QUALIFICATION_PENDING"
                publish(
                    CONTROL / "agent_requests/extension/request.json",
                    dict(
                        status=status,
                        diagnostic_sha256=sha(Path(m["primary"]) / "analysis/diagnostic.json"),
                        scope=(
                            "full-state versioned migration, 128 total updates and384 "
                            "reassessment; original budget gate"
                        ),
                    ),
                )
            put(
                m,
                "control/controller_complete.json",
                dict(status=status, at=time.time(), identity=own),
            )
        except BaseException as error:
            publish(
                CONTROL / "agent_requests/failure01/request.json",
                dict(
                    error=repr(error), at=time.time(), scope=str(scope), status="PENDING_DIAGNOSIS"
                ),
            )
            raise
        finally:
            publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))
    print(status, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["qualify", "controller"])
    a = p.parse_args()
    qualify() if a.mode == "qualify" else controller()
