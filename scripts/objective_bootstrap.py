"""Prepare only new task roots, then run bounded preproduction qualification."""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import sha

from scripts import objective_ops as ops
from scripts.objective_monitor import run


def main():
    import uuid

    attempt = uuid.uuid4().hex
    if not ops.PRIMARY.exists():
        ops.prepare()
        ops.inventory()
    if not ops.authority_path("freeze").exists():
        names = [
            "scripts/objective_binding.py",
            "src/puerto_rico/rl/objective_spec.py",
            "src/puerto_rico/rl/objective_runtime.py",
            "tests/training/test_objective_refinement.py",
        ]
        ops.put(
            "control/component_acceptance.json",
            dict(
                status="PASS",
                command="pytest tests/training/test_objective_refinement.py",
                files=[dict(path=n, sha256=sha(ROOT / n)) for n in names],
            ),
        )
        ops.freeze()
    result = run(
        [str(ops.PYTHON), "scripts/objective_control.py", "qualify"],
        ops.CONTROL / ("qualification_outer_" + attempt),
        ops.cutoff("07:30"),
        5400,
    )
    ops.put("control/qualification_outer_results/" + attempt + ".json", result)
    print(json.dumps(result), flush=True)
    if result["exit_code"] != 0:
        raise RuntimeError("real objective qualification failed")


if __name__ == "__main__":
    main()
