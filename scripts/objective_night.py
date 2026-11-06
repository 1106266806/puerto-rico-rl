"""Existing schema-2 repair/restore adapter bound to the new objective state."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.rl import objective_spec as spec
from scripts import generalist_night as old
from scripts import objective_ops as ops
from scripts.objective_binding import adapted, bind

_night = bind(old, ops=ops, spec=spec)
inspect = adapted(
    old.inspect,
    vars(_night),
    [
        (
            "from puerto_rico.rl.generalist_runtime import Neural, Trainer",
            "from puerto_rico.rl.objective_runtime import Neural, Trainer",
        ),
    ],
)
_night.inspect = inspect
task = adapted(
    old.task,
    vars(_night),
    [
        ("from scripts.generalist_monitor import run", "from scripts.objective_monitor import run"),
        ('"scripts/generalist_control.py"', '"scripts/objective_control.py"'),
    ],
)
_night.task = task
restore, diagnose, repair, validate = (
    _night.restore,
    _night.diagnose,
    _night.repair,
    _night.validate,
)


if __name__ == "__main__":
    {
        "restore": restore,
        "task": task,
        "diagnose": diagnose,
        "repair": repair,
        "validate": validate,
    }[sys.argv[1]]()
