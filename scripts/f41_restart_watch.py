"""An independent native-handle observer for the driver and final writer."""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from scripts import train_stage_f40 as r  # noqa:E402
from scripts import training_process_safety as native  # noqa:E402
from scripts.stage_f21 import ProtocolViolation, read_json  # noqa:E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa:E402


def inspect_native(expected: ProcessIdentity) -> tuple[str, ProcessIdentity | None]:
    """Never treat denied or unreadable native access as a verified exit."""
    kernel = native._kernel()
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, expected.pid)
    if not handle:
        return ("ABSENT" if ctypes.get_last_error() == 87 else "UNKNOWN"), None
    try:
        ticks = native._ticks(kernel, handle)
        wait = kernel.WaitForSingleObject(handle, 0)
        if ticks is None or wait not in (0, 0x102):
            return "UNKNOWN", None
        current = ProcessIdentity(expected.pid, ticks)
        if current != expected:
            return "PID_REUSED", current
        return ("MATCHING_ALIVE" if wait == 0x102 else "EXITED"), current
    finally:
        kernel.CloseHandle(handle)


def recorded_identities(root: Path, base: Path) -> set[ProcessIdentity]:
    identities: set[ProcessIdentity] = set()
    paths = (
        list((root / "windows/0001").glob("processes/*.json"))
        + list((root / "windows/0001").glob("launches/*.json"))
        + list((root / "windows/0001").glob("watchdogs/*.json"))
        + list((root / "maintenance").glob("*/processes/*.json"))
        + list(base.glob("*_native.json"))
    )
    for path in paths:
        row = read_json(path)
        if row.get("pid") and row.get("created_ticks"):
            identities.add(ProcessIdentity(int(row["pid"]), int(row["created_ticks"])))
    return identities


def forensic_snapshot(old: Path) -> dict[str, Any]:
    runtime = old / "runs/ppo_baseline/stage_f39_f41_retention_diagnostic"
    base = old / "runs/engineering_validation/stage_f39_f41/execution_01"
    records = recorded_identities(runtime, base)
    checks = []
    for identity in sorted(records, key=lambda p: (p.pid, p.created_ticks)):
        state, current = inspect_native(identity)
        checks.append(
            {
                "pid": identity.pid,
                "created_ticks": identity.created_ticks,
                "state": state,
                "observed_ticks": current.created_ticks if current else None,
            }
        )
    if any(row["state"] in {"MATCHING_ALIVE", "UNKNOWN"} for row in checks):
        raise ProtocolViolation("old owned process remains alive")
    paths = (
        list(base.glob("*.json"))
        + list(base.glob("*.log"))
        + [
            runtime / "execution_status.json",
            runtime / "controller.lock",
            runtime / "logs/g1_00_w0001_4449425d.log",
        ]
    )
    return {
        "status": "OBSERVED_ALL_OLD_IDENTITIES_ABSENT_OR_REUSED",
        "observed_at": time.time(),
        "old_exit_cause": "UNKNOWN",
        "old_normal_exit_verified": False,
        "old_lock_preserved": (runtime / "controller.lock").exists(),
        "processes": checks,
        "evidence": {str(p): r.file_sha256(p) for p in paths if p.exists()},
        "missing": [
            "validation_g1.json",
            "PREPARATION_READY.json",
            "source_gate.json",
            "night_driver_result.json",
            "terminal_postcheck_result.json",
        ],
        "pytest_cached_failure": "test_f21_spawned_wave_is_one_update_and_resumable",
        "isolated_reproduction": "PASS_33.81_SECONDS_NOT_A_FULL_G1",
        "model_switch_caused_assertion_failure": "UNPROVEN",
    }


def emergency_checkpoint(
    root: Path, base: Path, reason: str, *, deadline_at: float | None = None
) -> None:
    from scripts.f41_restart_delivery import failure_checkpoint

    finish = r.DEADLINE_AT if deadline_at is None else deadline_at
    failure_checkpoint(root, reason)
    identities = recorded_identities(root, base)
    if any(inspect_native(dat)[0] == "UNKNOWN" for dat in identities):
        raise ProtocolViolation("native ownership remains unreadable")
    survivors = [
        dat for dat in identities if native.identity(dat.pid) == dat and dat.pid != os.getpid()
    ]
    for identity in sorted(survivors, key=lambda x: x.created_ticks, reverse=True):
        native.terminate(identity, min(time.time() + 5, finish))
    if any(native.identity(p.pid) == p for p in survivors):
        raise ProtocolViolation("emergency checkpoint has survivors")
    lock = root / "controller.lock"
    archived = None
    if lock.exists():
        owner = read_json(lock)
        if inspect_native(ProcessIdentity(owner["pid"], owner["created_ticks"]))[0] in {
            "MATCHING_ALIVE",
            "UNKNOWN",
        }:
            raise ProtocolViolation("cannot archive live controller lock")
        archived = root / "unknown_exit_controller_lock.json"
        if archived.exists():
            raise ProtocolViolation("lock archive already exists")
        lock.replace(archived)
    history = "NOT_VERIFIED"
    try:
        if (root / "protected_inventory.json").exists():
            r.verify_history_inventory(root)
            history = "PASS"
    except BaseException as error:
        history = f"FAILED: {error}"
    report = root / "failure_delivery.json"
    r.write_once(
        report,
        {
            "status": "ENGINEERING_CHECKPOINT",
            "reason": reason,
            "survivors": [],
            "unknown_exit_lock_archive": str(archived) if archived else None,
            "history_status": history,
            "safe_to_sleep": False,
            "at": time.time(),
        },
    )

    from scripts.f41_restart_delivery import checkpoint_report

    checkpoint_report(root)


def observer_deadline(bootstrap: dict[str, Any]) -> float:
    """Only explicit short-lived engineering fixtures may supply a fresh deadline."""
    if bootstrap.get("run_kind") != "INSTRUMENT":
        return float(r.DEADLINE_AT)
    value: Any = bootstrap.get("deadline_at")
    now = time.time()
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not now < value <= now + 900
        or not now < bootstrap["engineering_deadline_at"] <= value
    ):
        raise ProtocolViolation("invalid explicit observer instrument deadline")
    return float(value)


def observe(root: Path, base: Path) -> int:
    from scripts.f38_native_deadline import arm_native_deadline

    bootstrap = read_json(root / "implementation_window.json")
    deadline = observer_deadline(bootstrap)
    launch = read_json(base / "external_launch.json")
    owner = ProcessIdentity(launch["pid"], launch["created_ticks"])
    own = native.identity(os.getpid())
    if own is None:
        raise ProtocolViolation("observer native identity missing")
    kernel = native._kernel()
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, owner.pid)
    if not handle or native._ticks(kernel, handle) != owner.created_ticks:
        if handle:
            kernel.CloseHandle(handle)
        emergency_checkpoint(
            root, base, "DRIVER_ABSENT_BEFORE_NATIVE_OBSERVER_BOUND", deadline_at=deadline
        )
        return 125
    arm_native_deadline(min(time.time() + 86400, deadline - 300))
    r.write_once(
        base / "observer_native.json",
        {
            "pid": own.pid,
            "created_ticks": own.created_ticks,
            "driver_pid": owner.pid,
            "driver_created_ticks": owner.created_ticks,
            "holds_native_driver_handle": True,
            "at": time.time(),
        },
    )
    try:
        while kernel.WaitForSingleObject(handle, 0) == 0x102:
            stage = (
                r.read_json(root / "execution_status.json")
                if (root / "execution_status.json").exists()
                else {"phase": "INITIALIZING"}
            )
            cutoff = (
                deadline - 60
                if (base / "all_background_launch_intent.json").exists()
                else bootstrap["engineering_deadline_at"]
            )
            r.atomic_json(
                base / "observer_heartbeat.json",
                {
                    "pid": own.pid,
                    "created_ticks": own.created_ticks,
                    "at": time.time(),
                    "stage": stage,
                    "driver_alive": True,
                    "deadline_at": cutoff,
                },
            )
            for kind in ("engineering_guardian", "window_guardian"):
                guardian_path = base / f"{kind}_native.json"
                if guardian_path.exists():
                    guardian_record = read_json(guardian_path)
                    guardian_id = ProcessIdentity(
                        guardian_record["pid"], guardian_record["created_ticks"]
                    )
                    if (
                        native.identity(guardian_id.pid) != guardian_id
                        and not (base / f"{kind}_result.json").exists()
                    ):
                        r.write_once(
                            base / f"{kind}_unknown_exit.json",
                            {"status": "UNKNOWN_EXIT", "at": time.time()},
                        )
                        native.terminate(owner, min(time.time() + 5, deadline))
                        break
            if time.time() >= cutoff:
                native.terminate(owner, min(time.time() + 5, deadline))
                break
            time.sleep(2)
    finally:
        kernel.CloseHandle(handle)
    result_path = base / "night_driver_result.json"
    if not result_path.exists() or read_json(result_path).get("status") != "POSTCHECK_LAUNCHED":
        preflight_result = base / "preflight_result.json"
        known_error = False
        if preflight_result.exists() and (base / "night_driver_failure.json").exists():
            result = read_json(preflight_result)
            failures = [read_json(p) for p in (root / "failures").glob("*.json")]
            known_error = result.get("exit_code") == 1 and any(
                p.get("error_type") == "EngineeringValidationFailure" for p in failures
            )
        r.write_once(
            base
            / ("engineering_failure_observed.json" if known_error else "abnormal_driver_exit.json"),
            {
                "status": "RECORDED_ENGINEERING_FAILURE"
                if known_error
                else "UNKNOWN_EXIT_WITHOUT_SUCCESS_RECEIPT",
                "at": time.time(),
                "driver_pid": owner.pid,
                "driver_created_ticks": owner.created_ticks,
            },
        )
        emergency_checkpoint(
            root, base, "DRIVER_EXITED_WITHOUT_COMPLETE_DELIVERY_CHAIN", deadline_at=deadline
        )
        return 125
    post = read_json(base / "terminal_postcheck_launch.json")
    writer = ProcessIdentity(post["pid"], post["created_ticks"])
    finish = min(post["deadline_at"], deadline - 300)
    while native.identity(writer.pid) == writer:
        if time.time() >= finish:
            native.terminate(writer, min(time.time() + 5, deadline))
            emergency_checkpoint(root, base, "POSTCHECK_DEADLINE", deadline_at=deadline)
            return 124
        time.sleep(0.2)
    check = read_json(base / "terminal_postcheck_result.json")
    if (
        check["status"] != "PASS"
        or check["writer"] != {"pid": writer.pid, "created_ticks": writer.created_ticks}
        or check["receipt_sha256"] != r.file_sha256(root / "delivery_postcheck.json")
    ):
        raise ProtocolViolation("terminal postcheck identity or SHA differs")
    survivors = [
        p
        for p in recorded_identities(root, base)
        if p != own and inspect_native(p)[0] in {"MATCHING_ALIVE", "UNKNOWN"}
    ]
    if survivors or (root / "controller.lock").exists():
        raise ProtocolViolation("postcheck external verification has survivors")
    r.write_once(
        base / "external_postcheck_result.json",
        {
            "status": "PASS",
            "writer_actually_exited": True,
            "driver_actually_exited": True,
            "survivors": [],
            "delivery_postcheck_sha256": r.file_sha256(root / "delivery_postcheck.json"),
            "observer": {"pid": own.pid, "created_ticks": own.created_ticks},
            "safe_to_sleep": False,
            "requires_external_observer_exit_check": True,
            "at": time.time(),
        },
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    args = parser.parse_args()
    try:
        return observe(args.root, args.base)
    except BaseException as error:
        r.write_once(
            args.base / "observer_failure.json",
            {"status": "FAILED", "error": str(error), "at": time.time(), "safe_to_sleep": False},
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
