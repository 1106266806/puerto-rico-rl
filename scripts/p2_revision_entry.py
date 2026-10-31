"""Bounded native-Job entry and independent RAM witness for P2 revision qualification."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import psutil  # noqa: E402
from experiment_ops.core import checked, publish, publish_bytes, read  # noqa: E402
from experiment_ops.native import register  # noqa: E402

from scripts.p2_native import WindowBudget, run  # noqa: E402
from scripts.p2_startup import calibrated_requirement  # noqa: E402
from scripts.p2_timing import formal_enabled, training_times  # noqa: E402

ENTRY_SOURCE = Path(__file__).read_bytes()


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
            "night",
            "bridge-restore",
        ),
    )
    parser.add_argument("kind", choices=("A", "B"))
    parser.add_argument("session")
    parser.add_argument("--attempt", default="attempt01")
    parser.add_argument("--fault-case")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--night-role",
        choices=("task", "restore", "validate", "diagnose", "repair", "qualify", "qualify_eval"),
    )
    args = parser.parse_args()
    control = ROOT / "runs/engineering_validation/expert_pool_p2_01"
    manifest_sha = "385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5"
    checked(control / "manifest.json", manifest_sha)
    m = read(control / "manifest.json")
    cutoff = m["window"]["compute_end"]
    if args.phase == "night":
        if not args.night_role:
            raise ValueError("night role is required")
        cutoff = min(
            float(os.environ["NIGHT_DEADLINE"]),
            m["window"][
                "compute_end"
                if args.night_role in {"task", "qualify", "qualify_eval"}
                else "writer_end"
            ],
        )
    if time.time() >= cutoff:
        raise TimeoutError("P2 entry cutoff reached before any write")
    directory = (
        control
        / "revision03/qualification"
        / args.session
        / f"{args.kind}_{args.phase}"
        / args.attempt
    )
    if args.phase == "night":
        token = os.environ["NIGHT_TOKEN"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", token):
            raise ValueError("invalid night token")
        directory = control / "revision03/night_commands" / token / args.night_role
    directory.mkdir(parents=True, exist_ok=True)
    register(directory)
    publish_bytes(directory / "entry_source.py", ENTRY_SOURCE)
    # Hold one monotonic budget across all resource waits. Account for the
    # The largest accepted full-Job initialization/update/cold-restore peak
    # plus explicit headroom is added to the unchanged 6 GiB system reserve.
    # Waiting is read-only and does not count as a new repair attempt.
    command_limit = (
        max(1, cutoff - time.time())
        if args.phase == "night"
        else 2400
        if args.phase == "base"
        else 900
    )
    eligibility = WindowBudget(cutoff - (720 if args.phase == "night" else command_limit + 120))
    healthy = 0
    waits = 0
    startup_free = calibrated_requirement(control, ROOT)
    if args.night_role == "qualify_eval":
        startup_free = 8 * 2**30
    needs_startup = args.phase not in {"contracts", "fault", "night"} or (
        args.phase == "night"
        and (
            args.night_role in {"qualify", "qualify_eval"}
            or (
                args.night_role == "task"
                and os.environ.get("NIGHT_STAGE") in {"pilot", "formal", "test"}
            )
        )
    )
    asset_roots = (Path(m["primary"]), Path(m["backup"]))
    if args.phase == "night" and args.night_role == "task":
        stage = os.environ["NIGHT_STAGE"]
        if stage == "formal" and not formal_enabled(asset_roots):
            needs_startup = False
        if stage == "budget":
            # Budget decisions cannot rely on incomplete or unbound timing files.
            for kind in "AB":
                training_times(asset_roots, f"{kind}_pilot_0", 64)
    if needs_startup:
        while healthy < 2:
            eligibility.check()
            free = psutil.virtual_memory().available
            healthy = healthy + 1 if free >= startup_free else 0
            if healthy == 2:
                break
            if waits % 10 == 0:
                print(
                    json.dumps(
                        {
                            "status": "RESOURCE_WAIT",
                            "free_bytes": free,
                            "required_startup_free": startup_free,
                            "healthy_checks": healthy,
                        }
                    ),
                    flush=True,
                )
            waits += 1
            time.sleep(30)
    os.environ["PYTHONUTF8"] = "1"
    os.environ["P2_JOB_ROOT_PID"] = str(os.getpid())
    os.environ["P2_RESOURCE_SIGNAL"] = str(directory / "resource_trip.json")
    samples: list[dict[str, int | float]] = []
    stop = threading.Event()
    monitor_errors: list[str] = []

    def sample_loop() -> None:
        process = psutil.Process(os.getpid())
        while not stop.is_set():
            rss = process.memory_info().rss
            for child in process.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            sample = {
                "at": time.time(),
                "rss": rss,
                "system_free": psutil.virtual_memory().available,
            }
            samples.append(sample)
            if (rss > 6 * 2**30 or sample["system_free"] < 6 * 2**30) and not (
                directory / "resource_trip.json"
            ).exists():
                publish(
                    directory / "resource_trip.json",
                    {
                        "manifest_sha256": manifest_sha,
                        "status": "RESOURCE_TRIPPED",
                        **sample,
                    },
                )
            stop.wait(0.1)

    def monitor() -> None:
        try:
            sample_loop()
        except BaseException as error:
            monitor_errors.append(repr(error))
            try:
                if not (directory / "resource_trip.json").exists():
                    publish(
                        directory / "resource_trip.json",
                        {
                            "manifest_sha256": manifest_sha,
                            "status": "MONITOR_FAILED",
                            "error": repr(error),
                        },
                    )
            except BaseException as write_error:
                monitor_errors.append(repr(write_error))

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
            "tests/training/test_p2_emergency_memory.py",
            "tests/training/test_p2_window_budget.py",
            "tests/training/test_p2_startup.py",
            "tests/training/test_p2_timing.py",
            "-q",
            "--basetemp=" + str(directory / "tmp"),
            "--junitxml=" + str(directory / "junit.xml"),
        ]
    elif args.phase == "night":
        command = [sys.executable, "scripts/expert_pool_p2.py", args.night_role]
    elif args.phase == "fault":
        if not args.fault_case:
            raise ValueError("fault fixture case required")
        command = [
            sys.executable,
            "scripts/qualify_p2_process_faults.py",
            args.fault_case,
            args.session,
        ]
    elif args.phase == "bridge-restore":
        command = [sys.executable, "scripts/qualify_p2_repair_bridge.py", "restore"]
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
        if args.resume:
            command.append("--resume")
    try:
        result = run(command, ROOT, directory, cutoff, command_limit)
        publish(directory / "result.json", result)
        if result["exit_code"] == 0 and args.phase == "night":
            checks = []
            stage = os.environ["NIGHT_STAGE"]
            if args.night_role == "qualify":
                kind = stage.split("_")[1].upper()
                checks.append(
                    training_times(
                        tuple(p / "qualification/final_entry03" for p in asset_roots),
                        f"{kind}_qualification_0",
                        2 if stage.endswith("cold") else 1,
                    )
                )
            elif args.night_role == "task" and stage == "pilot":
                checks.extend(training_times(asset_roots, f"{kind}_pilot_0", 64) for kind in "AB")
            elif args.night_role == "task" and stage == "formal" and formal_enabled(asset_roots):
                checks.extend(
                    training_times(asset_roots, f"{kind}_formal_{repeat}", 128)
                    for kind in "AB"
                    for repeat in range(3)
                )
            if checks:
                publish(
                    directory / "complete_unit_timings.json", {"status": "PASS", "checks": checks}
                )
        print(json.dumps(result), flush=True)
    finally:
        stop.set()
        thread.join(timeout=2)
        external = {
            "scope": "native host plus launcher and all descendants",
            "period_seconds": 0.1,
            "samples": samples,
            "minimum_system_free": min((v["system_free"] for v in samples), default=None),
            "maximum_tree_rss": max((v["rss"] for v in samples), default=None),
            "monitor_errors": monitor_errors,
            "status": "PASS"
            if samples
            and not monitor_errors
            and thread.is_alive() is False
            and all(v["rss"] <= 6 * 2**30 and v["system_free"] >= 6 * 2**30 for v in samples)
            else "FAIL",
        }
        publish(directory / "external_resources.json", external)
        if external["status"] != "PASS":
            raise MemoryError("external whole-process resource qualification failed")
    if result["exit_code"] not in ({17} if args.fault_case == "owner-exit" else {0}):
        raise RuntimeError("native qualification command failed")


if __name__ == "__main__":
    main()
