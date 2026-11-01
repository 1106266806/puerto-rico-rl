"""Unique post-qualification coordinator; waits for real process exit before advancing."""

# ruff: noqa: E402
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, read
from experiment_ops.native import register, verify_exit

from scripts.followup_ops import CONTROL, check_freeze, manifest
from scripts.p2_native import WindowBudget


def main() -> None:
    scope = CONTROL / "prepare01"
    if scope.exists():
        raise ValueError("preparation identity already used")
    check_freeze()
    own = register(scope)
    publish(scope / "identity.json", own)
    budget = WindowBudget(manifest()["window"]["compute_end"] - 420)
    status = "WAITING_QUALIFIER"
    try:
        while not (CONTROL / "qualification_commands_complete.json").exists():
            budget.check()
            for result_path in (CONTROL / "commands").glob("*/monitor_result.json"):
                if read(result_path)["status"] == "FAIL":
                    raise RuntimeError("qualification native failure: " + str(result_path.parent))
            time.sleep(5)
        # The current coordinator is registered; qualify population is the commands subtree only.
        while verify_exit([CONTROL / "commands"], [])["status"] != "PASS":
            budget.check()
            time.sleep(2)
        for mode in ("extra", "schedule", "ready"):
            result = subprocess.run(
                [sys.executable, "scripts/followup_ready.py", mode],
                cwd=ROOT,
                creationflags=0x08000000,
                check=False,
            )
            if result.returncode:
                raise RuntimeError("public preparation " + mode + " failed")
        status = "QUALIFIED_PRODUCTION_READY"
        publish(CONTROL / "prepared_public.json", dict(status=status, at=time.time()))
    except BaseException as e:
        status = "NEEDS_DIAGNOSIS"
        publish(
            CONTROL / "agent_requests/preparation/request.json",
            dict(status=status, error=repr(e), at=time.time()),
        )
        raise
    finally:
        publish(scope / "closed.json", dict(status=status, identity=own, at=time.time()))
    # Hand ownership to one original native outer after preparation has returned its receipt.
    subprocess.run(
        [sys.executable, "scripts/followup_controller.py", "outer"],
        cwd=ROOT,
        creationflags=0x08000000,
        check=True,
    )


if __name__ == "__main__":
    main()
