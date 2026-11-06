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


if __name__ == "__main__":
    {"prepare": prepare, "run": run}[sys.argv[1]]()
