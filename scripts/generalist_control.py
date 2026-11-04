"""Single-owner bounded dispatch; no full-window estimate admission veto."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.native import controller_lock, register

from puerto_rico.rl import generalist_spec as spec


class DispatchWindowClosed(RuntimeError):
    """Expected window end; completed scientific units remain valid."""


from scripts import generalist_ops as ops
from scripts import p2_native


def dispatch(
    arguments: list[str], maximum: int = 600, script: str = "scripts/generalist_work.py"
) -> Any:
    ops.guard()
    if time.time() + maximum + 120 >= ops.cutoff("07:30"):
        raise DispatchWindowClosed("next minimal safe unit cannot fit")
    command = [str(ops.PYTHON), script, *arguments]
    root = ops.CONTROL / "commands" / uuid.uuid4().hex
    result = p2_native.run(command, ROOT, root, ops.cutoff("07:30") - 120, maximum)
    if result["exit_code"] != 0:
        raise RuntimeError("factorial unit failed: " + str(root))
    return result


def qualify() -> None:
    if ops.get("control/input_inventory.json")["status"] != "PASS":
        raise ValueError("verified inputs missing")
    component = ops.get("control/component_acceptance.json")
    if component["status"] != "PASS":
        raise ValueError("component acceptance missing")
    from experiment_ops.core import checked

    for item in component["files"]:
        checked(ROOT / item["path"], item["sha256"])
    for arm in spec.ARMS:
        path = f"qualification/{arm}/result.json"
        if not (ops.PRIMARY / path).exists():
            dispatch(["qualify", arm], 900)
        if ops.get(path)["status"] != "PASS":
            raise ValueError("factorial qualification failed")
    # Additional real lane/interface/hidden-state/fault evidence is required, not inferred.
    if not (ops.PRIMARY / "qualification/interfaces.json").exists():
        dispatch(["interfaces"], 900, "scripts/generalist_extra.py")
    extra = ops.get("qualification/interfaces.json")
    if extra["status"] != "PASS":
        raise ValueError("interface/generation/native qualification missing")
    if not (ops.PRIMARY / "qualification/micro/result.json").exists():
        dispatch([], 600, "scripts/generalist_micro_qual.py")
    micro = ops.get("qualification/micro/result.json")
    if micro["status"] != "PASS":
        raise ValueError("real Mayor/storage micro recovery missing")
    ops.put(
        "control/qualification.json",
        dict(
            status="PASS", arms=list(spec.ARMS), interfaces=extra, micro=micro, production_samples=0
        ),
    )


def evaluation_tasks() -> list[tuple[str, str, str, int]]:
    final = [f"{a}_s{s}" for a in spec.ARMS for s in range(3)]
    anchors = list(spec.P) + ["E6", "Strategic"]
    tasks = []
    for table in (f"D{i}" for i in range(1, 9)):
        for i in range(spec.scenarios(table)):
            for name in final + anchors:
                tasks.append((name, "H_role", table, i))
    sensitivity = (
        final + list(spec.P) if ops.get("control/manifest.json").get("paired_old_modes") else final
    )
    for mode in ("sample", "argmax"):
        for table in ("D1", "D2", "D3", "D7"):
            for i in range(4):
                for name in sensitivity:
                    tasks.append((name, mode, table, i))
    if len(tasks) * 4 + 192 != ops.get("control/manifest.json")["dev_games"]:
        raise ValueError("fixed development count differs from approved manifest")
    return tasks


def pipeline() -> None:
    if ops.get("control/qualification.json")["status"] != "PASS":
        raise ValueError("qualification absent")
    if ops.get("control/heartbeat_trigger.json")["origin"] != "scheduled_heartbeat":
        raise ValueError("real heartbeat trigger absent")
    if ops.get("control/manifest.json").get("paired_old_modes") is not True:
        raise ValueError("paired baseline evaluation clarification not resolved")
    for u in range(1, 97):
        for s in range(3):
            for arm in spec.ARMS:
                row = ops.latest(arm, s)
                if row and row["update"] >= u:
                    continue
                if row and row["update"] != u - 1:
                    raise ValueError("round-robin cursor gap")
                ops.put(
                    "control/status.json",
                    dict(
                        status="TRAINING",
                        next=dict(arm=arm, seed=s, update=u),
                        completed_updates=(u - 1) * 12 + s * 4 + spec.ARMS.index(arm),
                    ),
                )
                dispatch(["train", arm, str(s)])
    tasks = evaluation_tasks()
    for index, (condition, mode, table, i) in enumerate(tasks):
        path = f"evaluation/{condition}/{mode}/{table}/{i:03}.json"
        if (ops.PRIMARY / path).exists():
            ops.get(path)
            continue
        ops.put(
            "control/status.json",
            dict(status="EVALUATING", block=index, total_blocks=len(tasks), completed_updates=1152),
        )
        dispatch(["evaluate", condition, mode, table, str(i)], 300)
    for s in range(3):
        for i in range(16):
            name = f"crossplay/s{s}/{i:03}.json"
            if not (ops.PRIMARY / name).exists():
                dispatch(["crossplay", str(s), str(i)], 300, "scripts/generalist_extra.py")
    dispatch([], 900, "scripts/generalist_analysis.py")
    selection = ops.get("analysis/selection.json")
    if selection["eligible"]:
        names = [f"{selection['arm']}_s{s}" for s in range(3)] + list(spec.P) + ["E6"]
        for table in ("X1", "X2", "X3"):
            for i in range(spec.scenarios(table)):
                for name in names:
                    path = f"evaluation/{name}/H_role/{table}/{i:03}.json"
                    if not (ops.PRIMARY / path).exists():
                        dispatch(["evaluate", name, "H_role", table, str(i)], 300)
        dispatch(["test-analysis"], 900, "scripts/generalist_extra.py")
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


def main() -> None:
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


if __name__ == "__main__":
    main()
