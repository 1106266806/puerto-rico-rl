"""Wait outside scientific Jobs, then invoke the unchanged factorial supervisor."""

# ruff: noqa: E402
from __future__ import annotations

import math
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil  # type: ignore[import-untyped]
from experiment_ops.core import checked, encoded, publish, read, sha
from experiment_ops.native import controller_lock, register, snapshot

from scripts import generalist_ops as ops
from scripts.generalist_monitor import run
from scripts.night_recovery import load_plan
from scripts.p2_native import WindowBudget
from scripts.role_window_control import actual_context

GIB = 2**30
SCOPE = ops.CONTROL / "outer_resource_wait05"


def start_headroom(observed_peak: int) -> int:
    """Keep the original 6-GiB free reserve above the observed whole-tree peak."""
    if not 0 < observed_peak <= 6 * GIB:
        raise ValueError("unqualified process-tree peak")
    return 6 * GIB + math.ceil(observed_peak / (GIB // 4)) * (GIB // 4)


def pressure_cause(value: dict[str, Any]) -> str:
    """Use the final failure extrema even when the final pending samples were lost."""
    if (
        value.get("status") != "FAIL"
        or value.get("errors") != ["MemoryError('full native Job tree resource trip')"]
        or not 0 < value.get("maximum_tree_rss", 0) <= 6 * GIB
        or not 0 <= value.get("minimum_system_free", 6 * GIB) < 6 * GIB
    ):
        raise ValueError("external system memory pressure is not proven")
    return "external_system_memory_pressure"


def ready(free: int, disks: dict[str, int], minimum: int) -> bool:
    return free >= minimum and all(
        disks.get(drive, 0) >= reserve * GIB for drive, reserve in (("C", 15), ("D", 30), ("F", 15))
    )


def wait_for_resources(root: Path, budget: WindowBudget, minimum: int) -> None:
    healthy = 0
    with (root / "waits.jsonl").open("xb") as stream:
        while healthy < 2:
            budget.check()
            free = int(psutil.virtual_memory().available)
            disks = {}
            for drive in "CDF":
                try:
                    disks[drive] = int(psutil.disk_usage(drive + ":/").free)
                except OSError:
                    disks[drive] = 0
            healthy = healthy + 1 if ready(free, disks, minimum) else 0
            stream.write(
                encoded(
                    dict(
                        at=time.time(),
                        free_bytes=free,
                        disk_free=disks,
                        minimum_start_free=minimum,
                        healthy=healthy,
                    )
                )
            )
            stream.flush()
            os.fsync(stream.fileno())
            if healthy < 2:
                time.sleep(30)
    budget.check()


def admission() -> dict[str, Any]:
    actual_context()
    row = cast(dict[str, Any], ops.get("control/resource_recovery05.json"))
    if row.get("status") != "QUALIFIED_FOR_RESOURCE_WAIT":
        raise ValueError("resource wait is not qualified")
    if ops.git("rev-parse", "HEAD") != row["execution_commit"]:
        raise ValueError("resource-wait execution commit changed")
    for item in row["evidence"]:
        checked(Path(item["path"]), item["sha256"])
    if sha(Path(__file__)) != row["operational_source_sha256"]:
        raise ValueError("resource-wait operational source changed")
    exit_proof = read(Path(row["exit_receipt"]))
    if (
        exit_proof.get("status") != "PASS"
        or not exit_proof.get("registered")
        or exit_proof.get("survivors")
        or exit_proof.get("unknown")
        or exit_proof.get("exclusions")
    ):
        raise ValueError("prior execution exit is not proven")
    processes, _ = snapshot()
    if any(processes.get(x["pid"]) == int(x["created_ticks"]) for x in row["old_owners"]):
        raise ValueError("a previous supervisor is still running")
    plan = load_plan(checked(Path(row["plan"]), row["plan_sha256"]))
    if (
        plan["inherited_attempts_by_issue"]["external_system_memory_pressure"] != 7
        or plan["work_deadline"] != ops.cutoff("07:30")
        or plan["hard_deadline"] != ops.cutoff("08:30")
        or row["minimum_start_free"] != start_headroom(row["observed_whole_tree_peak"])
    ):
        raise ValueError("resource-wait history, cutoff or headroom differs")
    ops.freeze_check()
    return row


def main() -> None:
    row = admission()
    SCOPE.mkdir(exist_ok=True)
    with controller_lock(SCOPE):
        if (SCOPE / "identity.json").exists():
            raise ValueError("resource-wait attempt already used; preserve its evidence")
        owner = register(SCOPE)
        publish(SCOPE / "identity.json", owner)
        try:
            # One bounded restore and its existing 120-second exit allowance.
            budget = WindowBudget(ops.cutoff("07:30") - 720)
            wait_for_resources(SCOPE, budget, row["minimum_start_free"])
            row = admission()
            with controller_lock(ops.CONTROL / "controller"):
                pass
            ops.configure()
            ops.put(
                "control/status.json",
                dict(
                    status="RECOVERING_RESOURCE",
                    completed_updates=row["completed_updates"],
                    promotion=False,
                    reason="resource headroom passed; canonical cold restore",
                ),
            )
            publish(SCOPE / "dispatch.json", dict(at=time.time(), plan_sha256=row["plan_sha256"]))
            result = run(
                [str(ops.PYTHON), "scripts/role_learn_supervise.py", "run", row["plan"]],
                ops.CONTROL / "resource_outer05",
                ops.cutoff("07:30"),
                ops.cutoff("07:30") - time.time(),
            )
            ops.put("control/resource_resume05_result.json", result)
            if result["exit_code"]:
                raise RuntimeError("resource continuation needs diagnosis")
        except TimeoutError:
            ops.put(
                "control/status.json",
                dict(
                    status="PARTIAL_DEADLINE",
                    promotion=False,
                    reason="resource wait reached next-safe-unit cutoff",
                ),
            )
        except BaseException as error:
            failure = dict(at=time.time(), reason=repr(error), plan_sha256=row["plan_sha256"])
            publish(SCOPE / "failure.json", failure)
            if time.time() < ops.cutoff("07:00"):
                publish(
                    ops.CONTROL / "requests" / ("resource05_" + uuid.uuid4().hex) / "request.json",
                    dict(
                        task="EXPERT_POOL_GENERALIST_FACTORIAL_01",
                        kind="STOPPED_RESOURCE_WAITER",
                        **failure,
                    ),
                )
            raise
        finally:
            publish(SCOPE / "closed.json", dict(at=time.time(), owner=owner))


if __name__ == "__main__":
    main()
