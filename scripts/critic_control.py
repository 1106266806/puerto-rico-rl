"""Single-owner fixed-budget study; no estimated-duration admission veto."""

# ruff: noqa: E402
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.native import controller_lock, register

from puerto_rico.rl import critic_spec as spec
from scripts import critic_ops as ops
from scripts import p2_native
from scripts.generalist_control import DispatchWindowClosed


def dispatch(arguments, maximum=600, script="scripts/critic_work.py"):
    ops.guard()
    if time.time() + maximum + 120 >= ops.cutoff("07:30"):
        raise DispatchWindowClosed("next bounded unit and reclaim cannot fit")
    folder = ops.CONTROL / "commands" / uuid.uuid4().hex
    row = p2_native.run(
        [str(ops.PYTHON), script, *arguments], ROOT, folder, ops.cutoff("07:30") - 120, maximum
    )
    if row["exit_code"]:
        raise RuntimeError("critic unit failed: " + str(folder))
    return row


def qualify():
    if ops.get("control/input_inventory.json")["status"] != "PASS":
        raise ValueError("required inputs absent")
    for s in range(3):
        for arm in spec.ARMS:
            path = f"qualification/v2/{arm}/s{s}/result.json"
            if not (ops.PRIMARY / path).exists():
                dispatch([arm, str(s)], 900, "scripts/critic_qualify.py")
            if ops.get(path)["status"] != "PASS":
                raise ValueError("full update qualification absent")
    if not (ops.PRIMARY / "qualification/extra.json").exists():
        dispatch(["extra"], 900, "scripts/critic_qualify.py")
    if not (ops.PRIMARY / "qualification/entry.json").exists():
        if not (ops.PRIMARY / "qualification/entry_train.json").exists():
            dispatch(["entry", "train"], 600, "scripts/critic_qualify.py")
        names = ["S_s0", "D_s0", "P0", "E6", "Strategic"]
        tasks = [(n, "H_role", f"D{t}") for t in range(1, 9) for n in names]
        tasks += [
            (n, m, t)
            for m in ("sample", "argmax")
            for t in ("D1", "D2", "D3", "D7")
            for n in names[:3]
        ]
        for n, m, t in tasks:
            if not (ops.PRIMARY / f"qualification/evaluation/{n}/{m}/{t}/000.json").exists():
                dispatch(["entry", "evaluate", n, m, t], 300, "scripts/critic_qualify.py")
        for n in names[:2]:
            for t in ("D1", "D2", "D3", "D7"):
                if not (
                    ops.PRIMARY / f"qualification/entry_midpoint/{n}/sample/{t}/000.json"
                ).exists():
                    dispatch(["entry", "midpoint", n, t], 300, "scripts/critic_qualify.py")
        dispatch(["entry", "analyze"], 900, "scripts/critic_qualify.py")
    ops.put(
        "control/qualification.json",
        dict(
            status="PASS",
            planned_equivalence_updates=27,
            production_updates=0,
            extra=ops.get("qualification/extra.json"),
            entry=ops.get("qualification/entry.json"),
        ),
    )


def evaluation_tasks():
    names = [f"{a}_s{s}" for a in spec.ARMS for s in range(3)]
    tasks = [
        (n, "H_role", f"D{t}", i)
        for t in range(1, 9)
        for i in range(spec.scenarios(f"D{t}"))
        for n in names + list(spec.P) + ["E6", "Strategic"]
    ]
    tasks += [
        (n, m, t, i)
        for m in ("sample", "argmax")
        for t in ("D1", "D2", "D3", "D7")
        for i in range(4)
        for n in names + list(spec.P)
    ]
    assert len(tasks) * 4 == 5024
    return tasks


def evaluate_if_missing(n, m, t, i, mid=False):
    path = f"{'midpoint' if mid else 'evaluation'}/{n}/{m}/{t}/{i:03}.json"
    if not (ops.PRIMARY / path).exists():
        dispatch(["midpoint" if mid else "evaluate", n, m, t, str(i)], 300)
    ops.get(path)


def pipeline():
    if ops.get("control/qualification.json")["status"] != "PASS":
        raise ValueError("qualification missing")
    if ops.get("control/heartbeat_trigger.json")["origin"] != "scheduled_heartbeat":
        raise ValueError("real scheduled trigger missing")
    for p in spec.P:
        for t in ("D1", "D2", "D3", "D7"):
            for i in range(4):
                evaluate_if_missing(p, "sample", t, i)
    if not (ops.PRIMARY / "diagnostics/probes/0000.json").exists():
        dispatch(["0"], 900, "scripts/critic_probes.py")
    for u in range(1, 129):
        for s in range(3):
            for arm in spec.ARMS:
                row = ops.latest(arm, s)
                if row and row["update"] >= u:
                    continue
                if row is None or row["update"] != u - 1:
                    raise ValueError("round robin cursor gap")
                ops.put(
                    "control/status.json",
                    dict(
                        status="TRAINING",
                        next=dict(arm=arm, seed=s, update=u),
                        completed_updates=(u - 1) * 6 + s * 2 + spec.ARMS.index(arm),
                    ),
                )
                dispatch(["train", arm, str(s)])
        if u in (32, 64, 128) and not (ops.PRIMARY / f"diagnostics/probes/{u:04}.json").exists():
            dispatch([str(u)], 900, "scripts/critic_probes.py")
        if u == 64:
            for s in range(3):
                for arm in spec.ARMS:
                    for t in ("D1", "D2", "D3", "D7"):
                        for i in range(4):
                            evaluate_if_missing(f"{arm}_s{s}", "sample", t, i, True)
            ops.put("control/midpoint_complete.json", dict(games=384, selection=False))
    for n, m, t, i in evaluation_tasks():
        evaluate_if_missing(n, m, t, i)
    dispatch([], 900, "scripts/critic_analysis.py")
    dispatch([], 900, "scripts/critic_closeout.py")
    chosen = ops.get("analysis/selection.json")
    if chosen["eligible"]:
        for t in ("X1", "X2", "X3"):
            for i in range(spec.scenarios(t)):
                for n in [f"{chosen['arm']}_s{s}" for s in range(3)] + list(spec.P) + ["E6"]:
                    evaluate_if_missing(n, "H_role", t, i)
        dispatch(["test"], 900, "scripts/critic_analysis.py")
    for arm in spec.ARMS:
        for s in range(3):
            dispatch(["cold", arm, str(s)])
    ops.put(
        "control/status.json",
        dict(
            status="SCIENTIFIC_COMPLETE",
            completed_updates=768,
            new_samples=1572864,
            dev_games=5408,
            test_run=chosen["eligible"],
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
