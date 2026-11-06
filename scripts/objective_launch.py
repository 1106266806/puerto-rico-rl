"""Schema-2 plan with real same-chat scheduled identity, not fabricated triggers."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from scripts import generalist_launch as old
from scripts import objective_ops as ops
from scripts.objective_binding import adapted, bind

AUTOMATION = "p-11-9-08-30"
_launch = bind(old, ops=ops)
prepare = adapted(
    old.prepare,
    vars(_launch),
    [
        (
            'current=ops.get("control/preproduction_history.json")',
            'current=dict(base=ops.get("control/preproduction_history.json"), '
            "failures=ops.failure_history())",
        ),
        ('"scripts/generalist_night.py"', '"scripts/objective_night.py"'),
        ('"generalist_factorial_20261106_0830_02"', '"objective_refinement_20261109_0830_01"'),
        ("command_seconds=200000", "command_seconds=300000"),
        ('automation_id="11-6-08-30"', 'automation_id="p-11-9-08-30"'),
    ],
)
trigger = adapted(
    old.trigger,
    vars(_launch),
    [
        ('"11-6-08-30" in text', '"p-11-9-08-30" in text'),
        ('automation_id="11-6-08-30"', 'automation_id="p-11-9-08-30"'),
    ],
)
_launch.trigger = trigger
run = adapted(
    old.run,
    vars(_launch),
    [
        (
            "from scripts.generalist_monitor import run as monitored",
            "from scripts.objective_monitor import run as monitored",
        ),
    ],
)


def resume():
    """Restart only a verified engineering revision, retaining the real trigger."""
    from experiment_ops.native import controller_lock, register

    from scripts.objective_monitor import run as monitored

    ops.configure()
    ops.freeze_check()
    evidence = ops.get("control/supervision_revision03.json")
    if evidence["status"] != "PASS" or evidence["production_updates"] != 0:
        raise ValueError("verified zero-update engineering revision required")
    proof = ops.get("control/heartbeat_trigger.json")
    if proof["origin"] != "scheduled_heartbeat" or proof["automation_id"] != AUTOMATION:
        raise ValueError("real scheduled trigger missing")
    register(ops.CONTROL / "launcher03")
    with controller_lock(ops.CONTROL / "launcher"):
        plan = ops.get("control/night_plan.json")
        result = monitored(
            [str(ops.PYTHON), "scripts/role_learn_supervise.py", "run", plan["path"]],
            ops.CONTROL / "launcher_outer03",
            ops.cutoff("07:30"),
            ops.cutoff("07:30") - __import__("time").time(),
        )
        ops.put("control/launcher03_result.json", result)
        if result["exit_code"] != 0:
            raise RuntimeError("revised objective supervision needs attention")


if __name__ == "__main__":
    {"prepare": prepare, "run": run, "resume": resume}[sys.argv[1]]()
