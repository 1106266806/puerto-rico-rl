"""One controller, native bounded work units, immutable gates and pending failures."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read, sha
from experiment_ops.native import controller_lock, register, run

from scripts.credit_supervisor import wait_resources
from scripts.p2_diag_monitor import audit
from scripts.p2_diag_monitor import run as monitored
from scripts.p2_native import WindowBudget
from scripts.role_value_ops import (
    ARMS,
    CONTROL,
    MODES,
    TABLES,
    check_freeze,
    cutoff,
    get,
    manifest,
    put,
)


def dispatch(label: str, arguments: list[str], maximum: float = 300) -> Any:
    scope = CONTROL / "commands" / label
    if scope.exists():
        raise ValueError("attempt exists; diagnose and bind a new engineering revision")
    wait_resources(WindowBudget(cutoff("07:30") - maximum - 120), 6)
    start = time.perf_counter()
    result = run([sys.executable, *arguments], ROOT, scope, cutoff("07:30") - 120, maximum)
    row = dict(result=result, seconds_with_startup=time.perf_counter() - start)
    put(f"control/commands/{label}.json", row)
    if result["exit_code"] != 0:
        raise RuntimeError("native work unit failed: " + str(scope))
    print("ACCEPTED", label, row["seconds_with_startup"], flush=True)
    return row


def collect(domain: str, table: str, i: int) -> Any:
    return dispatch(
        f"collect_{domain}_{table}_{i}",
        ["scripts/role_value_work.py", "collect", domain, table, str(i)],
    )


def branch(domain: str, table: str, i: int, seat: int) -> Any:
    return dispatch(
        f"branch_{domain}_{table}_{i}_{seat}",
        ["scripts/role_value_work.py", "branches", domain, table, str(i), str(seat)],
    )


def qualify() -> None:
    check_freeze()
    dispatch("micro_Q", ["scripts/role_value_work.py", "micro"])
    times: dict[str, list[float]] = dict(
        collect=[], branches=[], training=[], evaluation=[], audit=[]
    )
    for table in TABLES:
        times["collect"].append(collect("Q", table, 0)["seconds_with_startup"])
        for seat in range(4):
            times["branches"].append(branch("Q", table, 0, seat)["seconds_with_startup"])
    times["audit"].append(
        dispatch("audit_Q", ["scripts/role_value_analysis.py", "Q"], 900)["seconds_with_startup"]
    )
    for kind in ("Bias", "Context"):
        times["training"].append(
            dispatch("fit_Q_" + kind, ["scripts/role_value_work.py", "train", kind, "0", "Q"], 600)[
                "seconds_with_startup"
            ]
        )
    for mode in ("argmax", "H_role", "sample", "Bias_0", "Context_0"):
        for table in TABLES:
            times["evaluation"].append(
                dispatch(
                    f"eval_Q_{mode}_{table}",
                    ["scripts/role_value_work.py", "evaluate", mode, table, "0", "Q"],
                )["seconds_with_startup"]
            )
    contracts = get("control/contracts.json")
    if contracts["status"] != "PASS":
        raise ValueError("contracts not passed")
    put(
        "control/qualification.json",
        dict(
            status="PASS",
            times=times,
            source_games=24,
            engineering_optimizer_updates=400,  # per arm continuous100 + partial37 + resumed63.
            contracts_sha256=sha(Path(manifest()["primary"]) / "control/contracts.json"),
        ),
    )


def budget(stage: str) -> bool:
    q = get("control/qualification.json")["times"]
    if stage == "A":
        # Full per-root units are measured, including cold restores, repeat Q and all legal roles.
        seconds = 48 * max(q["collect"]) + 192 * max(q["branches"]) + 1200
    else:
        # Engineering fitting includes two full paths; multiply by actual production batch count.
        seconds = 6 * max(q["training"]) * 5 + 432 * max(q["evaluation"]) + 1200
    required = 1.5 * seconds + 3600
    remaining = cutoff("07:30") - time.time()
    put(
        f"control/budget_{stage}.json",
        dict(
            admitted=required < remaining,
            required_seconds=required,
            remaining_seconds=remaining,
            raw_seconds=seconds,
            qualification_sha256=sha(Path(manifest()["primary"]) / "control/qualification.json"),
        ),
    )
    return bool(required < remaining)


def controller(phase: str) -> None:
    with controller_lock(CONTROL):
        register(CONTROL / ("controller_" + phase))
        status = "FAILED"
        try:
            if phase == "qualification":
                qualify()
                status = "QUALIFICATION_COMPLETE"
                return
            check_freeze()
            if get("control/qualification.json")["status"] != "PASS":
                raise ValueError("qualification incomplete")
            trigger = get("control/heartbeat_trigger.json")
            if (
                trigger["model"],
                trigger["effort"],
                trigger["origin"],
                trigger["automation_id"],
                trigger["manifest_sha256"],
            ) != (
                "gpt-6.1-sol",
                "xhigh",
                "scheduled_heartbeat",
                "automation",
                sha(CONTROL / "manifest.json"),
            ):
                raise ValueError("genuine heartbeat not bound")
            if not budget("A"):
                status = "A_NOT_ADMITTED_BUDGET"
                return
            for table in TABLES:
                for i in range(8):
                    collect("A", table, i)
                    for seat in range(4):
                        branch("A", table, i, seat)
            dispatch("audit_A", ["scripts/role_value_analysis.py", "A"], 900)
            if not get("analysis/A_summary.json")["training_screen"]:
                status = "A_COMPLETE_TRAINING_SCREEN_FAILED"
                return
            if not budget("BC"):
                status = "A_COMPLETE_BC_NOT_ADMITTED_BUDGET"
                return
            for arm in ARMS:
                kind, s = arm.split("_")
                dispatch("fit_A_" + arm, ["scripts/role_value_work.py", "train", kind, s], 600)
            for mode in MODES:
                for table in TABLES:
                    for i in range(8):
                        dispatch(
                            f"eval_C_{mode}_{table}_{i}",
                            ["scripts/role_value_work.py", "evaluate", mode, table, str(i)],
                        )
            dispatch("audit_C", ["scripts/role_value_analysis.py", "C"], 900)
            status = "COMPUTE_COMPLETE"
        except BaseException as error:
            put(
                f"control/failure_{phase}.json",
                dict(
                    error=repr(error),
                    at=time.time(),
                    requires_diagnosis=True,
                    policy="sol-astra-escalation-boundary",
                ),
            )
            raise
        finally:
            put(f"control/status_{phase}.json", dict(status=status, at=time.time()))
            publish(
                CONTROL / f"controller_{phase}/closed.json", dict(status=status, at=time.time())
            )


def outer(phase: str) -> None:
    scope = CONTROL / ("outer_" + phase)
    if scope.exists():
        raise ValueError("outer attempt already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = monitored(
        [sys.executable, "scripts/role_value_control.py", phase],
        scope,
        cutoff("07:30"),
        cutoff("07:30") - time.time(),
    )
    witness = audit(scope)
    put(
        f"control/outer_{phase}.json",
        dict(result=result, monitor=witness, resources=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("controller failed; read original native stderr")


if __name__ == "__main__":
    if sys.argv[1] == "outer":
        outer(sys.argv[2])
    else:
        controller(sys.argv[1])
