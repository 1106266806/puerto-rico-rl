"""Torch-free single native owner; qualification precedes genuine-trigger production."""

# ruff: noqa: E402
import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts.credit_supervisor import wait_resources
from scripts.followup_ops import CONTROL, check_freeze, manifest, put, trigger_check
from scripts.p2_diag_monitor import audit, run
from scripts.p2_native import WindowBudget


def dispatch(label: Any, args: Any, maximum: Any, minimum: Any = 10.2) -> Any:
    m = manifest()
    scope = CONTROL / "commands" / label
    if args and args[0] == "scripts/followup_work.py":
        group = args[2]
        update = int(args[args.index("--update") + 1]) if "--update" in args else 64
        if update == 64:
            row = m["sources"].get(group)
            old = read(Path(m["parent"]) / "manifest.json")
            if row is None:
                row = read(Path(old["primary"]) / f"runs/{group}/receipts/0064.json")
            root = old["primary"]
        else:
            row = read(Path(m["primary"]) / f"runs/{group}/receipts/{update:04}.json")
            root = m["primary"]
        args = [
            *args,
            "--checkpoint",
            str(Path(root) / row["checkpoint"]),
            "--sha256",
            row["checkpoint_sha256"],
            "--output",
            m["primary"],
        ]
    if (scope / "accepted.json").exists():
        audit(scope)
        return read(scope / "accepted.json")
    if scope.exists():
        raise ValueError("failed attempt must be diagnosed, not restarted")
    wait_resources(WindowBudget(m["window"]["compute_end"] - maximum - 120), minimum)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = run([sys.executable, *args], scope, m["window"]["compute_end"] - 120, maximum)
    if result["exit_code"] != 0:
        raise RuntimeError("followup native failure " + str(scope))
    evidence = audit(scope)
    value = dict(status="PASS", result=result, resources=evidence, at=time.time())
    publish(scope / "accepted.json", value)
    return value


def qualify() -> Any:
    for group in ("C0M", "C1M"):
        for variant in (
            "base",
            "cold",
            "logger",
            "stop_collection",
            "resume_collection",
            "stop_optimization",
            "resume_optimization",
        ):
            dispatch(
                f"train_{group}_{variant}",
                ["scripts/followup_work.py", "qual_train", group, "--variant", variant],
                600,
            )
    for case in ("native", "worker-exit", "worker-ipc", "evaluation"):
        dispatch(f"fault_{case}", ["scripts/followup_faults.py", case], 120)
    for group in ("C0S", "C1S", "C0M", "C1M"):
        for mode in ("argmax", "sample"):
            dispatch(
                f"equivalence_{group}_{mode}",
                [
                    "scripts/followup_work.py",
                    "qual_eval",
                    group,
                    "--policy",
                    mode,
                    "--stage",
                    "equivalence",
                ],
                24 * 300,
                8,
            )
    for mode in ("H_role", "H_other"):
        dispatch(
            f"qual_hybrid_{mode}",
            [
                "scripts/followup_work.py",
                "qual_eval",
                "C1M",
                "--policy",
                mode,
                "--stage",
                "qualification",
            ],
            8 * 300,
            8,
        )
    publish(
        CONTROL / "qualification_commands_complete.json",
        dict(status="COMMANDS_COMPLETE_REQUIRES_DOMAIN_VALIDATION", at=time.time()),
    )


def controller() -> Any:
    m = manifest()
    scope = CONTROL / "controller01"
    if scope.exists():
        raise ValueError("controller identity already used")
    with controller_lock(CONTROL):
        own = register(scope)
        publish(scope / "identity.json", own)
        status = "WAIT_TRIGGER"
        try:
            check_freeze()
            ready = read(CONTROL / "qualification_ready.json")
            if ready["status"] != "PASS" or ready["execution_sha256"] != sha(
                CONTROL / "execution.json"
            ):
                raise ValueError("qualification identity")
            budget = WindowBudget(m["window"]["compute_end"] - 420)
            while not (CONTROL / "heartbeat_trigger.json").exists():
                budget.check()
                time.sleep(5)
            trigger_check()
            admission = dict(
                status="PASS",
                execution_sha256=sha(CONTROL / "execution.json"),
                qualification_sha256=sha(CONTROL / "qualification_ready.json"),
                heartbeat_sha256=sha(CONTROL / "heartbeat_trigger.json"),
                at=time.time(),
            )
            publish(CONTROL / "production_admission.json", admission)
            put("control/production_admission.json", admission)
            for mode in ("H_role", "H_other"):
                dispatch(
                    f"F1_{mode}",
                    ["scripts/followup_work.py", "eval", "C1M", "--policy", mode, "--stage", "F1"],
                    32 * 300,
                    8,
                )
            dispatch("F1_analysis", ["scripts/followup_analysis.py", "F1"], 300, 8)
            cost = read(CONTROL / "budget_gate.json")
            if (
                not cost["enter_production"]
                or time.time() + cost["required_seconds"] >= m["window"]["compute_end"]
            ):
                status = "DIAGNOSIS_COMPLETE_BUDGET_NOT_FIT"
                return
            for group in ("C0M", "C1M"):
                dispatch(
                    f"production_{group}",
                    ["scripts/followup_work.py", "train", group],
                    min(64 * 600, m["window"]["compute_end"] - time.time() - 120),
                )
            for update in (64, 128):
                for group in ("C0M", "C1M"):
                    for mode in ("argmax", "sample"):
                        dispatch(
                            f"F3_{group}_{update}_{mode}",
                            [
                                "scripts/followup_work.py",
                                "eval",
                                group,
                                "--update",
                                str(update),
                                "--policy",
                                mode,
                                "--stage",
                                "F3",
                            ],
                            32 * 300,
                            8,
                        )
            dispatch("F3_analysis", ["scripts/followup_analysis.py", "F3"], 600, 8)
            status = "COMPUTE_COMPLETE_DELIVERY_PENDING"
        except BaseException as error:
            status = "NEEDS_DIAGNOSIS"
            publish(
                CONTROL / "agent_requests/failure01/request.json",
                dict(status=status, error=repr(error), at=time.time()),
            )
            raise
        finally:
            publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))
            if status != "NEEDS_DIAGNOSIS":
                publish(
                    CONTROL / "agent_requests/delivery/request.json",
                    dict(status=status, at=time.time()),
                )


def outer() -> Any:
    m = manifest()
    scope = CONTROL / "outer01"
    if scope.exists():
        raise ValueError("outer namespace used")
    own = register(scope)
    publish(scope / "identity.json", own)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = run(
        [sys.executable, __file__, "controller"],
        scope / "compute_scope",
        m["window"]["compute_end"],
        m["window"]["compute_end"] - time.time(),
    )
    publish(scope / "closed.json", dict(result=result, identity=own, at=time.time()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["qualify", "controller", "outer", "command"])
    p.add_argument("args", nargs=argparse.REMAINDER)
    a = p.parse_args()
    if a.mode == "command":
        dispatch(a.args[0], a.args[1:], 600)
    else:
        globals()[a.mode]()
