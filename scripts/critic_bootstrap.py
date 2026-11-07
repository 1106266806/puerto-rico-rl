"""Prepare only new task roots, then run bounded preproduction qualification."""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import sha

from scripts import critic_ops as ops
from scripts.critic_monitor import run


def main():
    import time
    import uuid

    import psutil

    for i in range(2):
        if psutil.virtual_memory().available < 11.25 * 2**30:
            raise MemoryError("initial 11.25GiB headroom not available")
        if i == 0:
            time.sleep(30)

    attempt = uuid.uuid4().hex
    if not ops.PRIMARY.exists():
        ops.prepare()
        ops.inventory()
    if not ops.authority_path("freeze").exists():
        import subprocess

        names = [
            "scripts/critic_binding.py",
            "src/puerto_rico/rl/critic_spec.py",
            "src/puerto_rico/rl/critic_runtime.py",
            "tests/training/test_critic_separation.py",
        ]
        command = [
            str(ops.PYTHON),
            "-m",
            "pytest",
            "tests/training/test_critic_separation.py",
            "-q",
        ]
        tested = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        ops.put(
            "control/component_test_execution.json",
            dict(
                command=command,
                exit_code=tested.returncode,
                stdout=tested.stdout,
                stderr=tested.stderr,
            ),
        )
        if tested.returncode:
            raise RuntimeError("critic component tests failed")
        ops.put(
            "control/component_acceptance.json",
            dict(
                status="PASS",
                command=command,
                files=[dict(path=n, sha256=sha(ROOT / n)) for n in names],
            ),
        )
        ops.freeze()
    result = run(
        [str(ops.PYTHON), "scripts/critic_control.py", "qualify"],
        ops.CONTROL / ("qualification_outer_" + attempt),
        ops.cutoff("07:30"),
        5400,
    )
    ops.put("control/qualification_outer_results/" + attempt + ".json", result)
    print(json.dumps(result), flush=True)
    if result["exit_code"] != 0:
        raise RuntimeError("real critic qualification failed")


if __name__ == "__main__":
    main()
