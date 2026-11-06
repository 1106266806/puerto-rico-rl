"""External-memory pause recovery; original objectives and resource limits stay fixed."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import controller_lock, register, snapshot

from scripts import objective_ops as ops
from scripts.generalist_resource_wait import pressure_cause, start_headroom, wait_for_resources
from scripts.night_recovery import load_plan
from scripts.objective_monitor import run
from scripts.p2_native import WindowBudget
from scripts.role_window_control import actual_context


def attempt_label(attempt: int) -> str:
    """Keep each authorized retry's evidence separate without resetting its cause."""
    if type(attempt) is not int or not 1 <= attempt <= 10:
        raise ValueError("invalid resource wait attempt")
    return f"{attempt:02}"


def admission(attempt: int = 1):
    label = attempt_label(attempt)
    actual_context()
    row = ops.get(f"control/resource_recovery{label}.json")
    if row["status"] != "QUALIFIED_FOR_RESOURCE_WAIT":
        raise ValueError("resource continuation not qualified")
    if ops.git("rev-parse", "HEAD") != row["execution_commit"]:
        raise ValueError("resource execution commit changed")
    if sha(Path(__file__)) != row["operational_source_sha256"]:
        raise ValueError("resource operational source changed")
    for item in row["evidence"]:
        checked(Path(item["path"]), item["sha256"])
    failure = read(Path(row["monitor_failure"]))
    if pressure_cause(failure) != "external_system_memory_pressure":
        raise ValueError("original pressure diagnosis changed")
    if row["minimum_start_free"] != start_headroom(failure["maximum_tree_rss"]):
        raise ValueError("original reserve plus observed peak admission changed")
    proof = ops.get(f"control/resource_exit{label}.json")
    if proof["status"] != "PASS" or proof["survivors"] or proof["unknown"]:
        raise ValueError("prior execution exit not proven")
    live, _ = snapshot()
    if any(live.get(p["pid"]) == int(p["created_ticks"]) for p in row["old_owners"]):
        raise ValueError("prior supervisor remains live")
    plan = load_plan(checked(Path(row["plan"]), row["plan_sha256"]))
    if (
        plan["work_deadline"] != ops.cutoff("07:30")
        or plan["hard_deadline"] != ops.cutoff("08:30")
        or type(row["external_pressure_counter"]) is not int
        or not 1 <= row["external_pressure_counter"] <= 10
        or plan["inherited_attempts_by_issue"]["external_system_memory_pressure"]
        != row["external_pressure_counter"]
    ):
        raise ValueError("resource history/window binding changed")
    ops.freeze_check()
    return row


def main(attempt: int = 1):
    label = attempt_label(attempt)
    scope = ops.CONTROL / f"resource_wait{label}"
    row = admission(attempt)
    scope.mkdir(exist_ok=True)
    # A shared lock also rejects concurrent owners with different attempt labels.
    with controller_lock(ops.CONTROL / "resource_wait_owner"), controller_lock(scope):
        if (scope / "identity.json").exists():
            raise ValueError("resource wait attempt already used; preserve it")
        owner = register(scope)
        publish(scope / "identity.json", owner)
        try:
            # One bounded 900s cold-restore unit plus its 120s reclaim allowance.
            wait_for_resources(
                scope, WindowBudget(ops.cutoff("07:30") - 1020), row["minimum_start_free"]
            )
            row = admission(attempt)
            ops.configure()
            ops.put(
                "control/status.json",
                dict(
                    status="RECOVERING_RESOURCE",
                    completed_updates=row["completed_updates"],
                    new_samples=row["completed_updates"] * 2048,
                    reason="observed peak plus original system reserve admitted; F cold restore",
                ),
            )
            publish(scope / "dispatch.json", dict(plan_sha256=row["plan_sha256"]))
            result = run(
                [str(ops.PYTHON), "scripts/role_learn_supervise.py", "run", row["plan"]],
                ops.CONTROL / f"resource_outer{label}",
                ops.cutoff("07:30"),
                ops.cutoff("07:30") - __import__("time").time(),
            )
            ops.put(f"control/resource_resume{label}_result.json", result)
            if result["exit_code"]:
                raise RuntimeError("resource continuation needs diagnosis")
        except TimeoutError:
            ops.put(
                "control/status.json",
                dict(
                    status="PARTIAL_DEADLINE",
                    completed_updates=row["completed_updates"],
                    reason="resource wait reached next safe cold-restore cutoff",
                ),
            )
        except BaseException as error:
            import time
            import uuid

            failure = dict(reason=repr(error), at=time.time(), plan_sha256=row["plan_sha256"])
            publish(scope / "failure.json", failure)
            if time.time() < ops.cutoff("07:00"):
                publish(
                    ops.CONTROL
                    / "requests"
                    / (f"resource{label}_" + uuid.uuid4().hex)
                    / "request.json",
                    dict(
                        task="EXPERT_POOL_OBJECTIVE_REFINEMENT_01",
                        kind="STOPPED_RESOURCE_WAITER",
                        **failure,
                    ),
                )
            raise
        finally:
            publish(scope / "closed.json", dict(owner=owner))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=int, default=1)
    main(parser.parse_args().attempt)
