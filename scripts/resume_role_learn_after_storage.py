"""Isolated operating wrapper: add F-drive reserve without changing frozen training."""

# ruff: noqa: E402
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish
from experiment_ops.native import controller_lock, register

from scripts import p2_diag_monitor, p2_native
from scripts import role_learn_ops as ops


def check_f_reserve() -> int:
    free = shutil.disk_usage("F:/").free
    if free < 15 * 2**30:
        raise OSError("F backup reserve violated")
    return free


def main() -> None:
    if ops.REVISION != "02":
        raise ValueError("explicit revision02 required")
    receipt = ops.get("control/storage_recovery03.json")
    checked(Path(receipt["plan"]), receipt["plan_sha256"])
    scope = ops.CONTROL / "storage_resume03"
    register(scope)
    with controller_lock(scope):
        ops.freeze_check()
        ops.input_check()
        if ops.BACKUP.resolve() != Path("F:/PuertoRicoArtifactBackup") / (ops.ID + "_REV02"):
            raise ValueError("backup compatibility path is not the verified F storage")
        original = p2_native.WindowBudget
        last = [0.0, 0]

        class WithFReserve(p2_native.WindowBudget):
            def check(self):  # type: ignore[no-untyped-def]
                super().check()
                free = check_f_reserve()
                now = time.monotonic()
                if now - last[0] >= 1:
                    publish(
                        scope / "f_reserve" / f"{int(last[1]):08}.json",
                        dict(free_bytes=free, minimum_bytes=15 * 2**30, at=time.time()),
                    )
                    last[0], last[1] = now, last[1] + 1

        vars(p2_native)["WindowBudget"] = WithFReserve
        try:
            result = p2_diag_monitor.run(  # type: ignore[no-untyped-call]
                [sys.executable, "scripts/role_learn_supervise.py", "run", receipt["plan"]],
                scope / "outer",
                ops.parent.cutoff("07:30"),
                ops.parent.cutoff("07:30") - time.time(),
            )
        finally:
            vars(p2_native)["WindowBudget"] = original
        ops.put("control/storage_resume03_result.json", result)
        print(json.dumps(result), flush=True)
        if result["exit_code"]:
            raise RuntimeError("storage recovery supervisor failed")


if __name__ == "__main__":
    main()
