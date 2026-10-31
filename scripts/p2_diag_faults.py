"""Real monitor persistence failure: the sleeping native worker must be reclaimed."""

# ruff: noqa: E402 -- repository bootstrap.
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import read

from scripts.p2_diag import CONTROL, manifest, put
from scripts.p2_diag_monitor import run
from scripts.training_process_safety import identity


def main():
    m = manifest()
    root = CONTROL / "qualification/real_monitor_failure01"
    root.mkdir(parents=True, exist_ok=True)
    (root / "monitor").write_text("injected non-directory to interrupt durable flush")
    try:
        run(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            root,
            m["window"]["compute_end"],
            10,
        )
    except Exception as error:
        expected = repr(error)
    else:
        raise AssertionError("monitor failure did not stop worker")
    result = read(root / "monitor_result.json")
    if result["status"] != "FAIL" or not result["errors"]:
        raise AssertionError("failure hidden")
    closed = list((root / "native_scope").glob("command_*/closed.json"))
    if len(closed) != 1:
        raise AssertionError("missing native closure")
    population = read(closed[0])["population"]
    if not population:
        raise AssertionError("no actual worker was launched")
    for row in population:
        actual = identity(row["pid"])
        if actual is not None and actual.created_ticks == int(row["created_ticks"]):
            raise AssertionError("worker survived monitor failure")
    put(
        m,
        "qualification/monitor_failure_rehearsal01.json",
        dict(status="PASS", expected=expected, raw_result=result, verified_exited=population),
    )
    print("REAL_MONITOR_FAILURE_RECLAIM_PASS", flush=True)


if __name__ == "__main__":
    main()
