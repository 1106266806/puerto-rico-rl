"""Sequential bounded parity qualification; never opens G1 or supervision updates."""

# ruff: noqa: E402 -- standalone controller bootstrap.
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil
from experiment_ops.native import controller_lock, register

from scripts import e6_student_rev02_monitor as monitor
from scripts import e6_student_rev02_ops as ops


def main(attempt=4):
    if type(attempt) is not int or attempt not in range(10):
        raise ValueError("invalid parity attempt")
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        ops.freeze_check()
        readings = []
        while time.time() + 840 < ops.cutoff("07:30"):
            free = psutil.virtual_memory().available
            readings.append(dict(at=time.time(), available=free))
            if len(readings) >= 2 and all(r["available"] >= 11.25 * 2**30 for r in readings[-2:]):
                break
            ops.put(
                "control/status.json",
                dict(
                    stage="STARTUP_RESOURCE_WAIT",
                    dispatch_allowed=False,
                    observed_available=free,
                    required=11.25 * 2**30,
                    formal_updates=0,
                ),
            )
            time.sleep(30)
        else:
            raise TimeoutError("parity startup resource wait reached unit dispatch boundary")
        ops.put(
            f"control/parity_startup_headroom_attempt{attempt:02}.json",
            dict(readings=readings, required=11.25 * 2**30),
        )
        completed = []
        for index in range(16):
            if time.time() + 840 >= ops.cutoff("07:30"):
                ops.put(
                    "control/status.json",
                    dict(
                        stage="PARTIAL_DEADLINE",
                        completed_parity=completed,
                        dispatch_allowed=False,
                        formal_updates=0,
                    ),
                )
                return 0
            name = f"qualification/parity/attempt{attempt:02}/{index:02}.json"
            if (ops.PRIMARY / name).exists():
                row = ops.get(name)
                if row["status"] != "PASS":
                    raise ValueError("preserved failed case requires explicit repair attempt")
            else:
                ops.put(
                    "control/status.json",
                    dict(
                        stage="G0_PARITY_RUNNING",
                        index=index,
                        completed_parity=completed,
                        dispatch_allowed=False,
                        formal_updates=0,
                    ),
                )
                result = monitor.run(
                    [
                        str(ops.PYTHON),
                        "-m",
                        "scripts.e6_student_rev02_parity",
                        str(index),
                        str(attempt),
                    ],
                    ops.CONTROL / f"parity_outer_attempt{attempt:02}_{index:02}",
                    ops.cutoff("07:30"),
                    720,
                )
                if result["exit_code"] != 0:
                    print(
                        json.dumps(dict(status="NEEDS_REPAIR", index=index, entry=result)),
                        flush=True,
                    )
                    return 2
                row = ops.get(name)
            if row["status"] != "PASS" or row["completed_games"] != 2:
                raise ValueError("parity result did not complete two independent games")
            completed.append(
                dict(index=index, receipt=name, sha256=row["sha256"], seconds=row["seconds"])
            )
            print(
                json.dumps(dict(stage="G0_PARITY", completed=len(completed), total=16, last=row)),
                flush=True,
            )
        summary = f"qualification/parity_complete_attempt{attempt:02}.json"
        summary_sha = ops.put(
            summary,
            dict(
                status="PASS",
                units=16,
                completed_games=32,
                receipts=completed,
                freeze_sha256=ops.authority_sha("freeze"),
                other_G0_qualified=False,
                G1_admitted=False,
                formal_updates=0,
                ppo_updates=0,
            ),
        )
        ops.put(
            "control/status.json",
            dict(
                stage="G0_PARITY_COMPLETE",
                dispatch_allowed=False,
                completed_parity=completed,
                parity_receipt=summary,
                parity_receipt_sha256=summary_sha,
                next_action="24 student games and full remaining G0",
                formal_updates=0,
            ),
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) == 2 else 4))
