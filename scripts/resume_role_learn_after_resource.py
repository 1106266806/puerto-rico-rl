"""Wait outside scientific Jobs, then cold-restore the unchanged learning execution."""

# ruff: noqa: E402
from __future__ import annotations

import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil  # type: ignore[import-untyped]
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import controller_lock, register

from scripts import p2_diag_monitor, p2_native
from scripts import role_learn_ops as ops
from scripts import training_process_safety as process
from scripts.resume_role_learn_after_storage import check_f_reserve

GIB = 2**30
# The actual cold restore used 2.357 GiB. Three GiB of start-up headroom leaves
# the unchanged six-GiB runtime reserve; scientific Jobs still enforce six/six.
START_FREE = 9 * GIB


def ready(free: int, c_free: int, d_free: int, f_free: int) -> bool:
    return free >= START_FREE and c_free >= 15 * GIB and d_free >= 30 * GIB and f_free >= 15 * GIB


def pressure_cause(result: dict[str, Any], last_sample: dict[str, Any]) -> str:
    """Classify the actual stopped witness; an unknown/tree-overflow is not external pressure."""
    if (
        result.get("status") != "FAIL"
        or result.get("errors") != ["MemoryError('full native Job tree resource trip')"]
        or result["maximum_tree_rss"] > 6 * GIB
        or last_sample["tree_rss"] > 6 * GIB
        or last_sample["system_free"] >= 6 * GIB
    ):
        raise ValueError("external system pressure is not proven")
    return "external_system_memory_pressure"


def check_recovery(row: dict[str, Any]) -> Path:
    """Require evidence and a committed operational revision before any scientific child."""
    if row.get("status") != "QUALIFIED_FOR_RESOURCE_WAIT":
        raise ValueError("resource recovery has not passed engineering checks")
    if (ops.REVISION, os.environ.get("ROLE_LEARN_NIGHT_NAME")) != ("02", "night04"):
        raise ValueError("explicit revision02/night04 required")
    if ops.parent.git("rev-parse", "HEAD") != row["execution_commit"]:
        raise ValueError("resource recovery local commit differs")
    for item in row["evidence"]:
        checked(Path(item["path"]), item["sha256"])
    proof = read(Path(row["exit_receipt"]))
    if (
        proof.get("status") != "PASS"
        or proof.get("registered", 0) <= 0
        or proof.get("survivors")
        or proof.get("unknown")
        or proof.get("exclusions")
    ):
        raise ValueError("old execution exit is not proven")
    for item in row["old_roots"]:
        observed = process.identity(item["pid"])
        if observed and str(observed.created_ticks) == item["created_ticks"]:
            raise ValueError("old execution is still running")
    ops.freeze_check()
    ops.input_check()
    if ops.BACKUP.resolve() != Path("F:/PuertoRicoArtifactBackup") / (ops.ID + "_REV02"):
        raise ValueError("backup is not the verified physical F storage")
    plan = checked(Path(row["plan"]), row["plan_sha256"])
    from scripts.night_recovery import load_plan

    value = load_plan(plan)
    if value["inherited_attempts_by_issue"]["external_system_memory_pressure"] != 3:
        raise ValueError("external pressure history was reset or changed")
    if value["inherited_attempts_by_issue"]["resource_envelope"] != 10:
        raise ValueError("original resource failure history was reset")
    return plan


def wait_for_resources(scope: Path, budget: p2_native.WindowBudget) -> None:
    healthy, sequence = 0, 0
    while healthy < 2:
        budget.check()
        free = int(psutil.virtual_memory().available)
        disks = {d: int(psutil.disk_usage(d + ":/").free) for d in ("C", "D", "F")}
        healthy = healthy + 1 if ready(free, disks["C"], disks["D"], disks["F"]) else 0
        publish(
            scope / "waits" / f"{sequence:06}.json",
            dict(
                status="RESOURCE_WAIT_NO_SCIENTIFIC_WORK",
                at=time.time(),
                free_bytes=free,
                disk_free=disks,
                start_minimum_bytes=START_FREE,
                healthy=healthy,
            ),
        )
        sequence += 1
        if healthy < 2:
            time.sleep(30)
    budget.check()


def monitored(plan: Path, scope: Path) -> dict[str, Any]:
    original = p2_native.WindowBudget
    last = [0.0, 0]

    class WithFReserve(p2_native.WindowBudget):
        def check(self) -> None:
            super().check()
            free = check_f_reserve()
            now = time.monotonic()
            if now - last[0] >= 1:
                publish(
                    scope / "f_reserve" / f"{int(last[1]):08}.json",
                    dict(free_bytes=free, minimum_bytes=15 * GIB, at=time.time()),
                )
                last[0], last[1] = now, last[1] + 1

    vars(p2_native)["WindowBudget"] = WithFReserve
    try:
        return p2_diag_monitor.run(  # type: ignore[no-untyped-call,no-any-return]
            [sys.executable, "scripts/role_learn_supervise.py", "run", str(plan)],
            scope / "outer",
            ops.parent.cutoff("07:30"),
            ops.parent.cutoff("07:30") - time.time(),
        )
    finally:
        vars(p2_native)["WindowBudget"] = original


def main() -> None:
    row = ops.get("control/resource_recovery04.json")
    plan = check_recovery(row)
    scope = ops.CONTROL / "resource_resume04"
    if (scope / "closed.json").exists():
        raise ValueError("terminal resource wrapper cannot restart")
    with controller_lock(scope):
        own = register(scope)
        publish(scope / "identity.json", own)
        status = "RESOURCE_WAIT_NO_SCIENTIFIC_WORK"
        try:
            # This is the next bounded restore plus save/exit allowance, not a
            # forecast of whether the remaining evaluation matrix will fit.
            budget = p2_native.WindowBudget(ops.parent.cutoff("07:30") - 1020)
            wait_for_resources(scope, budget)
            check_recovery(row)
            status = "CANONICAL_COLD_RESTORE_PENDING"
            publish(
                scope / "dispatch.json", dict(status=status, at=time.time(), plan_sha=sha(plan))
            )
            result = monitored(plan, scope)
            if result["exit_code"]:
                raise RuntimeError("resource continuation supervisor needs diagnosis")
            status = "SUPERVISOR_EXITED"
            ops.put("control/resource_resume04_result.json", dict(status=status, result=result))
        except BaseException as error:
            status = "TIME_LIMIT" if isinstance(error, TimeoutError) else "NEEDS_DIAGNOSIS"
            failure = scope / "failure.json"
            publish(failure, dict(status=status, error=repr(error), at=time.time()))
            if status != "TIME_LIMIT" and time.time() < ops.parent.cutoff("07:00"):
                token = "resource04_" + uuid.uuid4().hex
                publish(
                    ops.parent.CONTROL / "requests" / "learning" / token / "request.json",
                    dict(
                        task=ops.ID,
                        window=ops.WINDOW,
                        kind="DIAGNOSE_STOPPED_RESOURCE_WRAPPER",
                        source=str(failure),
                        source_sha256=sha(failure),
                        plan=str(plan),
                        plan_sha256=sha(plan),
                        at=time.time(),
                    ),
                )
            raise
        finally:
            publish(scope / "closed.json", dict(status=status, at=time.time(), identity=own))


if __name__ == "__main__":
    main()
