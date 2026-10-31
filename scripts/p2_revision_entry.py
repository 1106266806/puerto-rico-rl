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
from experiment_ops.core import Deadline, publish, read  # noqa: E402
from experiment_ops.native import register, run  # noqa: E402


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
            "fault",
        ),
    )
    parser.add_argument("kind", choices=("A", "B"))
    parser.add_argument("session")
    parser.add_argument("--attempt", default="attempt01")
    parser.add_argument("--fault-case")
    args = parser.parse_args()
    control = ROOT / "runs/engineering_validation/expert_pool_p2_01"
    m = read(control / "manifest.json")
    directory = (
        control
        / "revision03/qualification"
        / args.session
        / f"{args.kind}_{args.phase}"
        / args.attempt
    )
    directory.mkdir(parents=True, exist_ok=True)
    register(directory)
    # Hold one monotonic budget across all resource waits. Account for the
    # measured ~4 GiB tree minus shared immutable worksheet/array baselines,
    # with 3.5 GiB startup allowance in addition to the 6 GiB system reserve.
    # Waiting is read-only and does not count as a new repair attempt.
    eligibility = Deadline(m["window"]["compute_end"] - 1020)
    healthy = 0
    waits = 0
    if args.phase not in {"contracts", "fault"}:
        while healthy < 2:
            eligibility.check()
            free = psutil.virtual_memory().available
            healthy = healthy + 1 if free >= int(9.5 * 2**30) else 0
            if healthy == 2:
                break
            if waits % 10 == 0:
                print(
                    json.dumps(
                        {
                            "status": "RESOURCE_WAIT",
                            "free_bytes": free,
                            "required_startup_free": int(9.5 * 2**30),
                            "healthy_checks": healthy,
                        }
                    ),
                    flush=True,
                )
            waits += 1
            time.sleep(30)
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
            "tests/training/test_expert_pool_p2_state.py",
            "tests/training/test_p2_transaction_identity.py",
            "-q",
            "--basetemp=" + str(directory / "tmp"),
            "--junitxml=" + str(directory / "junit.xml"),
        ]
    elif args.phase == "fault":
        if not args.fault_case:
            raise ValueError("fault fixture case required")
        command = [
            sys.executable,
            "scripts/qualify_p2_process_faults.py",
            args.fault_case,
            args.session,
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
        external = {
            "scope": "native host plus launcher and all descendants",
            "period_seconds": 0.1,
            "samples": samples,
            "minimum_system_free": min(v["system_free"] for v in samples),
            "maximum_tree_rss": max(v["rss"] for v in samples),
            "status": "PASS"
            if all(v["rss"] <= 6 * 2**30 and v["system_free"] >= 6 * 2**30 for v in samples)
            else "FAIL",
        }
        publish(directory / "external_resources.json", external)
        if external["status"] != "PASS":
            raise MemoryError("external whole-process resource qualification failed")
    if result["exit_code"] not in ({17} if args.fault_case == "owner-exit" else {0}):
        raise RuntimeError("native qualification command failed")


if __name__ == "__main__":
    main()
