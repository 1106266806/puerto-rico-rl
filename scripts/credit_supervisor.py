"""Torch-free native dispatch and resource waiting for the credit experiment."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts.credit_ops import CONTROL, check_freeze, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.p2_native import WindowBudget


def wait_resources(budget, minimum=10.2):
    healthy = 0
    while healthy < 2:
        budget.check()
        ready = psutil.virtual_memory().available >= minimum * 2**30 and all(
            psutil.disk_usage(d).free >= reserve * 2**30
            for d, reserve in [("C:/", 15), ("D:/", 30)]
        )
        healthy = healthy + 1 if ready else 0
        if healthy < 2:
            time.sleep(30)


def dispatch(label, arguments, maximum, minimum=10.2):
    m = manifest()
    reservation = 720 if "train" in arguments else min(maximum, 600) + 120
    budget = WindowBudget(m["window"]["compute_end"] - reservation)
    scope = CONTROL / "commands" / label
    if (scope / "accepted.json").exists():
        prior = read(scope / "accepted.json")
        audit(scope)
        return prior
    if scope.exists():
        raise ValueError("existing attempt is not accepted; diagnose before a new revision")
    wait_resources(budget, minimum)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    if arguments and arguments[0] == "scripts/credit_work.py":
        arguments = ["scripts/credit_entry.py", *arguments[1:]]
    result = run([sys.executable, *arguments], scope, m["window"]["compute_end"] - 120, maximum)
    if result["exit_code"] != 0:
        raise RuntimeError("credit command failure: " + str(scope))
    witness = audit(scope)
    value = dict(status="PASS", result=result, resources=witness, at=time.time())
    publish(scope / "accepted.json", value)
    return value


def qualify():
    for group in ("C0S", "C1M", "C1S", "C0M"):
        for mode in ("base", "cold", "logger"):
            dispatch(f"full03_{group}_{mode}", ["scripts/credit_work.py", mode, group], 600)
        for location in ("collection", "optimization"):
            for mode in ("stop", "resume"):
                dispatch(
                    f"full03_{group}_{location}_{mode}",
                    ["scripts/credit_work.py", mode, group, "--location", location],
                    600,
                )
    for condition in (
        "init_argmax",
        "init_sample",
        "C0S_argmax",
        "C1M_sample",
        "C1S_argmax",
        "C0M_sample",
        "Random",
        "E6",
    ):
        dispatch(
            f"eval_{condition}", ["scripts/credit_work.py", "eval_qualification", condition], 420, 8
        )
    for case in ("native", "worker-exit", "worker-ipc", "transaction", "models"):
        dispatch(f"fault_{case}", ["scripts/credit_faults.py", case], 120)


def controller():
    from scripts.credit_ops import admit

    m = manifest()
    check_freeze()
    plan = read(CONTROL / "night_plan.json")
    if plan["execution_sha256"] != sha(CONTROL / "execution.json"):
        raise ValueError("controller plan identity mismatch")
    scope = CONTROL / "controller01"
    if (scope / "closed.json").exists():
        raise ValueError("terminal controller cannot restart")
    budget = WindowBudget(m["window"]["compute_end"] - 720)
    status = "WAIT_GENUINE_HEARTBEAT"
    with controller_lock(CONTROL):
        own = register(scope)
        publish(scope / "identity.json", own)
        try:
            cost = read(CONTROL / "budget_gate.json")
            if (
                not cost["enter_production"]
                or time.time() + cost["required_seconds"] >= m["window"]["compute_end"]
            ):
                status = "QUALIFIED_BUDGET_NOT_FIT"
                put(
                    "control/compute_complete.json",
                    dict(status=status, updates=0, games=0, at=time.time()),
                )
                publish(
                    CONTROL / "agent_requests/delivery/request.json",
                    dict(status="QUALIFICATION_ONLY_DELIVERY", at=time.time()),
                )
                return
            while not (CONTROL / "heartbeat_trigger.json").exists():
                budget.check()
                time.sleep(5)
            if time.time() + cost["required_seconds"] >= m["window"]["compute_end"]:
                status = "QUALIFIED_BUDGET_EXPIRED_DURING_TRIGGER_WAIT"
                put(
                    "control/compute_complete.json",
                    dict(status=status, updates=0, games=0, at=time.time()),
                )
                publish(
                    CONTROL / "agent_requests/delivery/request.json",
                    dict(status="QUALIFICATION_ONLY_DELIVERY", at=time.time()),
                )
                return
            admit()
            for group in ("C0S", "C1M", "C1S", "C0M"):
                check_freeze()
                dispatch(
                    f"production_{group}",
                    ["scripts/credit_work.py", "train", group],
                    min(64 * 600, m["window"]["compute_end"] - time.time() - 120),
                )
                publish(
                    scope / "events" / f"train_{group}.json",
                    dict(status="COMPLETE", updates=64, at=time.time()),
                )
            conditions = (
                ("init_argmax", "init_sample")
                + tuple(
                    f"{group}_{mode}"
                    for group in ("C0S", "C1M", "C1S", "C0M")
                    for mode in ("argmax", "sample")
                )
                + ("Random", "E6")
            )
            for condition in conditions:
                check_freeze()
                dispatch(
                    f"evaluation_{condition}",
                    ["scripts/credit_work.py", "eval", condition],
                    min(32 * 300, m["window"]["compute_end"] - time.time() - 120),
                    8,
                )
                publish(
                    scope / "events" / f"eval_{condition}.json",
                    dict(status="COMPLETE", games=128, at=time.time()),
                )
            dispatch("domain_analysis", ["scripts/credit_analysis.py"], 600, 8)
            status = "COMPUTE_COMPLETE_DELIVERY_PENDING"
            put(
                "control/compute_complete.json",
                dict(
                    status=status,
                    at=time.time(),
                    updates=256,
                    games=1536,
                    analysis_sha256=sha(Path(m["primary"]) / "analysis/final.json"),
                ),
            )
            publish(
                CONTROL / "agent_requests/delivery/request.json",
                dict(status="PENDING_FINAL_REPORT_BACKUP_GIT_EXIT", at=time.time()),
            )
        except BaseException as error:
            status = "NEEDS_DIAGNOSIS"
            publish(
                CONTROL / "agent_requests/failure01/request.json",
                dict(
                    status=status,
                    error=repr(error),
                    at=time.time(),
                    source_scope=str(scope),
                    next_action="read native logs and commits; never restart terminal blindly",
                ),
            )
            raise
        finally:
            publish(scope / "closed.json", dict(status=status, at=time.time(), identity=own))


def outer():
    m = manifest()
    check_freeze()
    root = CONTROL / "outer01"
    if root.exists():
        raise ValueError("outer namespace already used")
    read(CONTROL / "night_plan.json")
    own = register(root)
    publish(root / "identity.json", own)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    remaining = m["window"]["compute_end"] - time.time()
    result = run(
        [sys.executable, "scripts/credit_supervisor.py", "controller"],
        root / "compute_scope",
        m["window"]["compute_end"],
        remaining,
    )
    publish(
        root / "closed.json", dict(status="EXITED", result=result, at=time.time(), identity=own)
    )


def public():
    dispatch("prepare_public", ["scripts/credit_entry_prepare.py"], 60, 8)
    for group in ("C0S", "C1M", "C1S", "C0M"):
        dispatch(
            f"public_{group}",
            ["scripts/credit_entry.py", "cold", group, "--session", "entry03"],
            600,
        )
    dispatch("fault_models", ["scripts/credit_faults.py", "models"], 120)
    dispatch("fault_evaluation", ["scripts/credit_faults.py", "evaluation"], 420)
    for condition in (
        "init_argmax",
        "init_sample",
        "C0S_argmax",
        "C1M_sample",
        "C1S_argmax",
        "C0M_sample",
        "Random",
        "E6",
    ):
        dispatch(
            f"independent_eval_{condition}", ["scripts/credit_eval_qual.py", condition], 8 * 300, 8
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["qualify", "public", "command", "controller", "outer"])
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.mode == "qualify":
        qualify()
    elif args.mode == "command":
        label, *arguments = args.arguments
        dispatch(label, arguments, 600)
    else:
        globals()[args.mode]()
