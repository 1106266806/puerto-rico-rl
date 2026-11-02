"""One foreground owner, independent native jobs and a fixed noon budget gate."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psutil  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read
from experiment_ops.native import controller_lock, register, run

from scripts.credit_supervisor import wait_resources
from scripts.p2_diag_monitor import audit
from scripts.p2_diag_monitor import run as monitored
from scripts.p2_native import WindowBudget
from scripts.role_diag_ops import CONTROL, TABLES, check_freeze, cutoff, put


def dispatch(label: str, arguments: list[str], maximum: float) -> float:
    scope = CONTROL / "commands" / label
    if scope.exists():
        raise ValueError("attempt identity already used; diagnose before revision")
    if psutil.virtual_memory().available < 6 * 2**30 or any(
        psutil.disk_usage(d).free < reserve * 2**30 for d, reserve in [("C:/", 15), ("D:/", 30)]
    ):
        wait_resources(WindowBudget(cutoff("11:20") - maximum - 120), 6)
    started = time.perf_counter()
    result = run([sys.executable, *arguments], ROOT, scope, cutoff("11:20") - 120, maximum)
    elapsed = time.perf_counter() - started
    put(f"control/commands/{label}.json", dict(result=result, seconds_with_startup=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError(f"native command failed: {scope}")
    print(f"COMMAND {label} {elapsed:.3f}s", flush=True)
    return elapsed


def controller() -> None:
    if (CONTROL / "controller/closed.json").exists():
        raise ValueError("closed controller cannot restart")
    status = "FAILED"
    with controller_lock(CONTROL):
        own = register(CONTROL / "controller")
        try:
            check_freeze()
            times = []
            for mode in ("argmax", "sample", "H_role", "H_other"):
                for table in ("T2", "T5"):
                    if time.time() >= cutoff("10:40"):
                        raise TimeoutError("qualification did not finish before engineering cutoff")
                    seconds = dispatch(
                        f"qualification_{mode}_{table}",
                        ["scripts/role_diag_work.py", "block", mode, table, "0", "qualification"],
                        300,
                    )
                    if mode.startswith("H_"):
                        times.append(seconds)
            if time.time() >= cutoff("10:40"):
                raise TimeoutError("qualification finished late")
            put(
                "control/qualification.json",
                dict(
                    status="PASS",
                    games=32,
                    mixed_block_seconds=times,
                    at=time.time(),
                    optimizer_updates=0,
                    new_training_steps=0,
                ),
            )
            dispatch("state_bank", ["scripts/role_diag_work.py", "bank"], 900)
            required = 1.5 * (48 * max(times) + 600) + 120
            available = cutoff("11:20") - time.time()
            admitted = required < available
            put(
                "control/budget_gate.json",
                dict(
                    admitted=admitted,
                    required_seconds=required,
                    remaining_seconds=available,
                    maximum_measured_block=max(times),
                    at=time.time(),
                ),
            )
            if not admitted:
                status = "A_COMPLETE_B_NOT_ADMITTED"
                return
            for mode in ("H_role", "H_other"):
                for table in TABLES:
                    for index in range(4):
                        dispatch(
                            f"production_{mode}_{table}_{index}",
                            [
                                "scripts/role_diag_work.py",
                                "block",
                                mode,
                                table,
                                str(index),
                                "production",
                            ],
                            300,
                        )
            status = "COMPUTE_COMPLETE"
        finally:
            put("control/compute_status.json", dict(status=status, at=time.time(), identity=own))
            publish(
                CONTROL / "controller/closed.json",
                dict(status=status, at=time.time(), identity=own),
            )


def outer() -> None:
    scope = CONTROL / "outer01"
    if scope.exists():
        raise ValueError("outer identity already used")
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    result = monitored(
        [sys.executable, "scripts/role_diag_control.py", "controller"],
        scope,
        cutoff("11:20"),
        cutoff("11:20") - time.time(),
    )
    proof = audit(scope)
    put(
        "control/outer_audit.json",
        dict(result=result, proof=proof, resource_summary=read(scope / "monitor_result.json")),
    )
    if result["exit_code"] != 0:
        raise RuntimeError("controller failed; inspect immutable native logs")


if __name__ == "__main__":
    {"outer": outer, "controller": controller}[sys.argv[1]]()
