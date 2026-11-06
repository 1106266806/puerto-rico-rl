"""Single-owner objective dispatch with a fixed midpoint and no estimate veto."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.native import controller_lock, register

from puerto_rico.rl import objective_spec as spec
from scripts import objective_ops as ops
from scripts import p2_native
from scripts.generalist_control import DispatchWindowClosed


def dispatch(arguments, maximum=600, script="scripts/objective_work.py"):
    ops.guard()
    if time.time() + maximum + 120 >= ops.cutoff("07:30"):
        raise DispatchWindowClosed("next minimal safe unit cannot fit")
    root = ops.CONTROL / "commands" / uuid.uuid4().hex
    result = p2_native.run(
        [str(ops.PYTHON), script, *arguments], ROOT, root, ops.cutoff("07:30") - 120, maximum
    )
    if result["exit_code"] != 0:
        raise RuntimeError("objective unit failed: " + str(root))
    return result


def qualify():
    if ops.get("control/input_inventory.json")["status"] != "PASS":
        raise ValueError("required independent inputs not verified")
    for arm in spec.ARMS:
        name = f"qualification/{arm}/result.json"
        if not (ops.PRIMARY / name).exists():
            dispatch(["qualify", arm], 900)
        if ops.get(name)["status"] != "PASS":
            raise ValueError("objective true-update recovery failed")
    if not (ops.PRIMARY / "qualification/extra.json").exists():
        dispatch([], 900, "scripts/objective_qualify.py")
    extra = ops.get("qualification/extra.json")
    if extra["status"] != "PASS":
        raise ValueError("objective equivalence/native qualification absent")
    if not (ops.PRIMARY / "qualification/evaluation_entry.json").exists():
        dispatch([], 900, "scripts/objective_eval_qualify.py")
    evaluation = ops.get("qualification/evaluation_entry.json")
    if evaluation["status"] != "PASS":
        raise ValueError("real objective evaluation entry qualification absent")
    ops.put(
        "control/qualification.json",
        dict(
            status="PASS",
            arms=list(spec.ARMS),
            extra=extra,
            evaluation=evaluation,
            production_samples=0,
        ),
    )


def evaluation_tasks():
    final = [f"{a}_s{s}" for a in spec.ARMS for s in range(3)]
    tasks = [
        (n, "H_role", t, i)
        for t in (f"D{j}" for j in range(1, 9))
        for i in range(spec.scenarios(t))
        for n in final + list(spec.P) + ["E6", "Strategic"]
    ]
    tasks += [
        (n, m, t, i)
        for m in ("sample", "argmax")
        for t in ("D1", "D2", "D3", "D7")
        for i in range(4)
        for n in final + list(spec.P)
    ]
    assert len(tasks) * 4 == 6464
    return tasks


def midpoint():
    for table in ("D1", "D2", "D3", "D7"):
        for i in spec.midpoint(table):
            for s in range(3):
                # Parent baseline is the final evaluation row, never double-counted.
                name = f"evaluation/P{s}/H_role/{table}/{i:03}.json"
                if not (ops.PRIMARY / name).exists():
                    dispatch(["evaluate", f"P{s}", "H_role", table, str(i)], 300)
                for arm in spec.ARMS:
                    name = f"midpoint/{arm}_s{s}/H_role/{table}/{i:03}.json"
                    if not (ops.PRIMARY / name).exists():
                        dispatch(["midpoint", f"{arm}_s{s}", "H_role", table, str(i)], 300)
    ops.put(
        "control/midpoint_complete.json", dict(games=576, selection=False, updates_changed=False)
    )


def pipeline():
    if ops.get("control/qualification.json")["status"] != "PASS":
        raise ValueError("qualification absent")
    if ops.get("control/heartbeat_trigger.json")["origin"] != "scheduled_heartbeat":
        raise ValueError("real scheduled heartbeat trigger absent")
    for u in range(1, 129):
        for s in range(3):
            for arm in spec.ARMS:
                row = ops.latest(arm, s)
                if row and row["update"] >= u:
                    continue
                if not row or row["update"] != u - 1:
                    raise ValueError("round-robin complete-state cursor gap")
                ops.put(
                    "control/status.json",
                    dict(
                        status="TRAINING",
                        next=dict(arm=arm, seed=s, update=u),
                        completed_updates=(u - 1) * 9 + s * 3 + spec.ARMS.index(arm),
                    ),
                )
                dispatch(["train", arm, str(s)])
        if u == 64 and not (ops.PRIMARY / "control/midpoint_complete.json").exists():
            midpoint()
    for index, (condition, mode, table, i) in enumerate(evaluation_tasks()):
        name = f"evaluation/{condition}/{mode}/{table}/{i:03}.json"
        if (ops.PRIMARY / name).exists():
            ops.get(name)
            continue
        ops.put(
            "control/status.json", dict(status="EVALUATING", block=index, completed_updates=1152)
        )
        dispatch(["evaluate", condition, mode, table, str(i)], 300)
    dispatch([], 900, "scripts/objective_analysis.py")
    selection = ops.get("analysis/selection.json")
    if selection["eligible"]:
        names = [f"{selection['arm']}_s{s}" for s in range(3)] + list(spec.P) + ["E6"]
        for table in ("X1", "X2", "X3"):
            for i in range(spec.scenarios(table)):
                for name in names:
                    if not (ops.PRIMARY / f"evaluation/{name}/H_role/{table}/{i:03}.json").exists():
                        dispatch(["evaluate", name, "H_role", table, str(i)], 300)
        dispatch(["test"], 900, "scripts/objective_analysis.py")
    for arm in spec.ARMS:
        for s in range(3):
            dispatch(["cold", arm, str(s)])
    ops.put(
        "control/status.json",
        dict(
            status="SCIENTIFIC_COMPLETE",
            completed_updates=1152,
            new_samples=2359296,
            test_run=selection["eligible"],
            promotion=False,
        ),
    )


if __name__ == "__main__":
    register(ops.CONTROL / "controller")
    ops.configure()
    ops.freeze_check()
    with controller_lock(ops.CONTROL / "controller"):
        try:
            {"qualify": qualify, "pipeline": pipeline}[sys.argv[1]]()
        except DispatchWindowClosed as error:
            ops.put(
                "control/status.json",
                dict(status="PARTIAL_DEADLINE", reason=str(error), promotion=False),
            )
