"""One native-owned launcher waits for a genuine scheduled-heartbeat receipt."""

# ruff: noqa: E402
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, sha
from experiment_ops.native import controller_lock, register

from scripts import p2_diag_monitor
from scripts import role_confirm_runtime as ops
from scripts.role_window_control import outer


def wait_and_launch() -> None:
    register(ops.CONTROL / "launcher")
    with controller_lock(ops.CONTROL / "launcher"):
        launch = ops.get("control/launch_freeze.json")
        checked(Path(__file__), launch["sha256"])
        if ops.git("rev-parse", launch["commit"]) != launch["commit"]:
            raise ValueError("launcher local backup missing")
        while not (ops.PRIMARY / "control/heartbeat_trigger.json").exists():
            if not ops.dispatch_allowed(time.time()):
                raise TimeoutError("no heartbeat before complete confirmation launch cutoff")
            time.sleep(1)
        trigger = ops.get("control/heartbeat_trigger.json")
        if trigger["origin"] != "scheduled_heartbeat" or trigger.get("manifest_sha256") != sha(
            ops.PRIMARY / "control/manifest.json"
        ):
            raise ValueError("heartbeat origin or manifest binding mismatch")
        ops.freeze_check()
        checked(Path(__file__), launch["sha256"])
        sys.argv = [sys.argv[0], "outer", "run"]
        outer()


if __name__ == "__main__":
    if sys.argv[1] == "wait":
        wait_and_launch()
    elif sys.argv[1] == "launch":
        result = p2_diag_monitor.run(  # type: ignore[no-untyped-call]
            [sys.executable, "scripts/role_window_launch.py", "wait"],
            ops.CONTROL / "launcher_outer",
            ops.cutoff("07:30"),
            ops.cutoff("07:30") - time.time(),
        )
        if result["exit_code"] != 0:
            raise RuntimeError("confirmation launcher failed")
    else:
        raise ValueError("unknown launcher operation")
