"""Bounded native-Job entry and independent RAM witness for P2 revision qualification."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import publish, read  # noqa: E402
from experiment_ops.native import run  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase",
        choices=(
            "contracts",
            "base",
            "cold",
            "probe",
            "collect-stop",
            "collect-resume",
            "update-stop",
            "update-resume",
        ),
    )
    parser.add_argument("kind", choices=("A", "B"))
    parser.add_argument("session")
    parser.add_argument("--attempt", default="attempt01")
    args = parser.parse_args()
    control = ROOT / "runs/engineering_validation/expert_pool_p2_01"
    m = read(control / "manifest.json")
    directory = (
        control
        / "revision02/qualification"
        / args.session
        / f"{args.kind}_{args.phase}"
        / args.attempt
    )
    directory.mkdir(parents=True, exist_ok=True)
    os.environ["PYTHONUTF8"] = "1"
    os.environ["P2_JOB_ROOT_PID"] = str(os.getpid())
    samples: list[dict[str, int | float]] = []
    stop = threading.Event()

    def monitor() -> None:
        process = psutil.Process(os.getpid())
        while not stop.is_set():
            rss = process.memory_info().rss
            for child in process.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            samples.append(
                {"at": time.time(), "rss": rss, "system_free": psutil.virtual_memory().available}
            )
            stop.wait(0.1)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    if args.phase == "contracts":
        command = [
            sys.executable,
            "-m",
            "pytest",
            "tests/training/test_expert_pool_p2.py",
            "tests/training/test_expert_pool_p2_revision.py",
            "tests/training/test_p2_domain_audit.py",
            "-q",
            "--basetemp=" + str(directory / "tmp"),
            "--junitxml=" + str(directory / "junit.xml"),
        ]
    elif "-" in args.phase:
        location, phase = args.phase.split("-")
        command = [
            sys.executable,
            "scripts/qualify_p2_interruptions.py",
            phase,
            args.kind,
            args.session,
            "collection" if location == "collect" else "optimization",
        ]
    else:
        command = [
            sys.executable,
            "scripts/qualify_expert_pool_p2.py",
            args.phase,
            args.kind,
            args.session,
        ]
    try:
        result = run(command, ROOT, directory, m["window"]["compute_end"] - 120, 900)
        publish(directory / "result.json", result)
        print(json.dumps(result), flush=True)
    finally:
        stop.set()
        thread.join(timeout=2)
        publish(
            directory / "external_resources.json",
            {
                "scope": "native host plus launcher and all descendants",
                "period_seconds": 0.1,
                "samples": samples,
                "minimum_system_free": min(v["system_free"] for v in samples),
                "maximum_tree_rss": max(v["rss"] for v in samples),
                "status": "PASS"
                if all(v["rss"] <= 6 * 2**30 and v["system_free"] >= 6 * 2**30 for v in samples)
                else "FAIL",
            },
        )


if __name__ == "__main__":
    main()
