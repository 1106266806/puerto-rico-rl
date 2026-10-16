"""One authorized F39--F41 preflight/all sequence and bounded terminal delivery."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from scripts import train_stage_f40 as runner  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402
from scripts.f41_maintenance import JobScope, _process_handle  # noqa: E402
from scripts.stage_f21 import ProtocolViolation  # noqa: E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa: E402

BASE = ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart/execution_01"


def log_command(command: list[str], name: str, maximum: float) -> int:
    """Keep an independent kill-on-close job around this direct process tree."""
    job = JobScope()
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("driver native identity unavailable")
    with (BASE / f"{name}.log").open("xb") as stream:
        child = subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={
                **os.environ,
                "PYTHONUTF8": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": str(ROOT / "src"),
            },
            creationflags=subprocess.CREATE_NO_WINDOW | 4,
        )
        ticks = native._ticks(native._kernel(), _process_handle(child))
        if ticks is None:
            raise RuntimeError("direct child native handle unavailable")
        runner.write_once(
            BASE / f"{name}_native.json",
            {
                "pid": child.pid,
                "created_ticks": ticks,
                "owner_pid": own.pid,
                "owner_created_ticks": own.created_ticks,
                "command": command,
                "started_at": native.unix_time(ProcessIdentity(child.pid, ticks)),
                "deadline_at": time.time() + maximum,
            },
        )
        job.assign_and_resume(child)
        finish = time.time() + maximum
        last_pulse = 0.0
        try:
            while child.poll() is None:
                observer_path = BASE / "observer_native.json"
                if observer_path.exists():
                    observer = runner.read_json(observer_path)
                    if native.identity(observer["pid"]) != ProcessIdentity(
                        observer["pid"], observer["created_ticks"]
                    ):
                        raise RuntimeError("independent observer disappeared during command")
                if time.time() - last_pulse >= 5:
                    runner.atomic_json(
                        BASE / "driver_heartbeat.json",
                        {
                            "pid": own.pid,
                            "created_ticks": own.created_ticks,
                            "at": time.time(),
                            "phase": name,
                            "child_pid": child.pid,
                            "deadline_at": finish,
                        },
                    )
                    last_pulse = time.time()
                if time.time() >= finish:
                    raise TimeoutError(f"bounded command exceeded deadline: {name}")
                time.sleep(0.2)
            code = child.returncode
            assert code is not None
            # Allow independently registered watchdogs to record their normal exit.
            if name in {"preflight", "all"}:
                runner.wait_previous_controller_cleanup(runner.RUN_ROOT)
                watchdogs = [
                    runner.read_json(p)
                    for p in (runner.RUN_ROOT / "windows/0001/watchdogs").glob("*.json")
                ]
                relevant = [
                    ProcessIdentity(row["pid"], row["created_ticks"])
                    for row in watchdogs
                    if row.get("controller_pid") == child.pid
                ]
                wait_finish = min(time.time() + 10, finish)
                while any(native.identity(p.pid) == p for p in relevant):
                    if time.time() >= wait_finish:
                        raise RuntimeError("previous controller watchdog has not actually exited")
                    time.sleep(0.1)
            runner.write_once(
                BASE / f"{name}_result.json",
                {
                    "started_at": native.unix_time(ProcessIdentity(child.pid, ticks)),
                    "ended_at": time.time(),
                    "exit_code": code,
                    "log_sha256": runner.file_sha256(BASE / f"{name}.log"),
                },
            )
            return code
        finally:
            job.close(min(time.time() + 5, runner.DEADLINE_AT))
            child.wait(timeout=5)


def engineering_guardian() -> int:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("engineering guardian native identity unavailable")
    runner.write_once(
        BASE / "engineering_guardian_native.json",
        {"pid": own.pid, "created_ticks": own.created_ticks},
    )
    driver = runner.read_json(BASE / "night_driver_native.json")
    identity = ProcessIdentity(driver["pid"], driver["created_ticks"])
    deadline = runner.read_json(runner.RUN_ROOT / "implementation_window.json")[
        "engineering_deadline_at"
    ]
    while True:
        runner.atomic_json(
            BASE / "engineering_guardian_heartbeat.json",
            {
                "pid": own.pid,
                "created_ticks": own.created_ticks,
                "at": time.time(),
                "deadline_at": deadline,
            },
        )
        if (BASE / "engineering_guardian_stop.json").exists():
            runner.write_once(
                BASE / "engineering_guardian_result.json",
                {"status": "NORMAL_EXIT", "at": time.time()},
            )
            return 0
        if native.identity(identity.pid) != identity:
            runner.write_once(
                BASE / "engineering_guardian_result.json",
                {"status": "DRIVER_EXITED", "at": time.time()},
            )
            return 0
        if time.time() >= deadline:
            # Closing the driver's job handles also kills its outstanding preflight tree.
            native.terminate(identity, min(time.time() + 5, runner.DEADLINE_AT))
            runner.write_once(
                BASE / "engineering_guardian_result.json",
                {"status": "ENGINEERING_CUTOFF_REAPED", "at": time.time()},
            )
            return 124
        time.sleep(0.5)


def window_guardian() -> int:
    """Independently bound the driver and all of its private jobs to D-minus-one-minute."""
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("window guardian native identity unavailable")
    runner.write_once(
        BASE / "window_guardian_native.json", {"pid": own.pid, "created_ticks": own.created_ticks}
    )
    row = runner.read_json(BASE / "night_driver_native.json")
    driver = ProcessIdentity(row["pid"], row["created_ticks"])
    cutoff = runner.active_window(runner.RUN_ROOT)["watchdog_reap_at"]
    while True:
        runner.atomic_json(
            BASE / "window_guardian_heartbeat.json",
            {
                "pid": own.pid,
                "created_ticks": own.created_ticks,
                "at": time.time(),
                "deadline_at": cutoff,
            },
        )
        if (BASE / "window_guardian_stop.json").exists() or native.identity(driver.pid) != driver:
            runner.write_once(
                BASE / "window_guardian_result.json", {"status": "NORMAL_EXIT", "at": time.time()}
            )
            return 0
        if time.time() >= cutoff:
            native.terminate(driver, runner.DEADLINE_AT)
            runner.write_once(
                BASE / "window_guardian_result.json",
                {"status": "DEADLINE_REAPED", "at": time.time()},
            )
            return 124
        time.sleep(0.5)


def source_gate() -> dict[str, Any]:
    runner.verify_agent_configuration()
    root = runner.RUN_ROOT
    runner.verify_preflight(root)
    runner.verify_local_commit(root)
    if (root / "controller.lock").exists():
        raise RuntimeError("previous controller lock remains")
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=ROOT, text=True, timeout=10
    ).strip()
    remote = subprocess.check_output(
        ["git", "remote", "get-url", "origin"], cwd=ROOT, text=True, timeout=10
    ).strip()
    if (
        branch != "codex/stage-f39-f41-diagnostic-restart"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise RuntimeError("source gate branch/remote differs")
    attempts = []
    for index in range(1):
        if (
            time.time() + 30
            >= runner.read_json(root / "implementation_window.json")["engineering_deadline_at"]
        ):
            break
        from scripts.f41_backup_budget import claim_push_attempt

        push_slot = claim_push_attempt(root, "source")
        if push_slot is None:
            break
        began = time.time()
        try:
            result = subprocess.run(
                ["git", "push", "-u", "origin", branch],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            attempts.append(
                {
                    "attempt": index + 1,
                    "exit_code": result.returncode,
                    "started_at": began,
                    "seconds": time.time() - began,
                    "output": result.stdout + result.stderr,
                }
            )
            if result.returncode == 0:
                break
        except subprocess.TimeoutExpired:
            attempts.append(
                {"attempt": index + 1, "exit_code": None, "reason": "TIMEOUT_30_SECONDS"}
            )
    local_commit = runner.read_json(root / "local_backup.json")["local_commit"]
    remote_commit = None
    remote_check = None
    if (
        attempts
        and attempts[-1]["exit_code"] == 0
        and time.time() + 10
        < runner.read_json(root / "implementation_window.json")["engineering_deadline_at"]
    ):
        try:
            query = subprocess.run(
                ["git", "ls-remote", "origin", f"refs/heads/{branch}"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=10,
            )
            remote_check = {"exit_code": query.returncode, "output": query.stdout + query.stderr}
            if query.returncode == 0 and query.stdout.split():
                remote_commit = query.stdout.split()[0]
        except subprocess.TimeoutExpired:
            remote_check = {"exit_code": None, "reason": "REMOTE_CHECK_TIMEOUT"}
    value = {
        "status": "READY_FOR_ALL",
        "local_commit": local_commit,
        "backup_status": "SYNCED" if remote_commit == local_commit else "PUSH_PENDING",
        "remote_verified_commit": remote_commit,
        "remote_check": remote_check,
        "attempts": attempts,
        "at": time.time(),
    }
    runner.write_once(root / "source_gate.json", value)
    return value


def await_stopped(root: Path, maximum: float = 60) -> None:
    from scripts.f41_delivery import stopped

    finish = min(time.time() + maximum, runner.active_window(root)["delivery_finish_at"])
    while True:
        try:
            stopped(root)
            return
        except ProtocolViolation:
            if time.time() >= finish:
                raise
            time.sleep(0.5)


def verify_guardian_launch(process: subprocess.Popen[Any], name: str) -> None:
    finish = time.time() + 10
    path = BASE / name
    while not path.exists():
        if process.poll() is not None or time.time() >= finish:
            raise RuntimeError("independent native guardian did not register")
        time.sleep(0.1)
    row = runner.read_json(path)
    expected = ProcessIdentity(row["pid"], row["created_ticks"])
    if row["pid"] != process.pid or native.identity(process.pid) != expected:
        raise RuntimeError("independent native guardian launch identity differs")


def driver(preflight_attempt: int = 1) -> int:
    root = runner.RUN_ROOT
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("night driver native identity unavailable")
    BASE.mkdir(parents=True, exist_ok=True)
    runner.write_once(
        BASE / "night_background_launch_intent.json",
        {"pid": own.pid, "created_ticks": own.created_ticks},
    )
    runner.write_once(
        BASE / "night_driver_native.json", {"pid": own.pid, "created_ticks": own.created_ticks}
    )
    runner.verify_agent_configuration()
    from scripts.f41_restart import ExecutionContext

    context = ExecutionContext.load(root)
    if not BASE.is_relative_to(context.maintenance_root):
        raise RuntimeError("driver maintenance context differs")
    wait_observer = time.time() + 15
    while not (BASE / "observer_native.json").exists():
        if time.time() >= wait_observer:
            raise RuntimeError("independent native observer did not bind")
        time.sleep(0.1)
    observer = runner.read_json(BASE / "observer_native.json")
    if native.identity(observer["pid"]) != ProcessIdentity(
        observer["pid"], observer["created_ticks"]
    ):
        raise RuntimeError("independent observer has exited")
    runner.ensure_window(root, runner.DEADLINE_AT, False)
    guardian = subprocess.Popen(
        [sys.executable, str(Path(__file__)), "--mode", "guardian", "--base", str(BASE)],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    whole_window_guardian: subprocess.Popen[Any] | None = None
    try:
        verify_guardian_launch(guardian, "engineering_guardian_native.json")
        engineering_finish = runner.read_json(root / "implementation_window.json")[
            "engineering_deadline_at"
        ]
        remaining = engineering_finish - time.time()
        if remaining <= 0:
            raise TimeoutError("engineering window already expired")
        if log_command(
            [
                sys.executable,
                "scripts/run_stage_f39_f41.py",
                "--mode",
                "preflight",
                "--preflight-attempt",
                str(preflight_attempt),
            ],
            "preflight",
            remaining,
        ):
            raise RuntimeError(
                "full G1 preflight failed; preserve evidence for one authorized engineering repair"
            )
        runner.verify_preflight(root)
        # Do not start all until the engineering guardian and all preflight descendants exited.
        runner.write_once(
            BASE / "engineering_guardian_stop.json",
            {"at": time.time(), "reason": "FULL_G1_VERIFIED_PREVIOUS_NATIVE_EXIT"},
        )
        guardian.wait(timeout=10)
        record = runner.read_json(BASE / "engineering_guardian_native.json")
        if native.identity(record["pid"]) == ProcessIdentity(
            record["pid"], record["created_ticks"]
        ):
            raise RuntimeError("engineering guardian still alive")
        remaining = engineering_finish - time.time()
        if remaining <= 0:
            raise TimeoutError("source admission deadline expired")
        if log_command(
            [sys.executable, str(Path(__file__)), "--mode", "source-gate", "--base", str(BASE)],
            "source_gate",
            min(900, remaining),
        ):
            raise RuntimeError("source gate failed")
        if time.time() >= engineering_finish:
            raise TimeoutError("engineering admission deadline expired before all launch")
        whole_window_guardian = subprocess.Popen(
            [sys.executable, str(Path(__file__)), "--mode", "window-guardian", "--base", str(BASE)],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        verify_guardian_launch(whole_window_guardian, "window_guardian_native.json")
        runner.write_once(
            BASE / "all_background_launch_intent.json",
            {
                "at": time.time(),
                "source_gate_sha256": runner.file_sha256(root / "source_gate.json"),
            },
        )
        if log_command(
            [sys.executable, "scripts/run_stage_f39_f41.py", "--mode", "all"],
            "all",
            runner.active_window(root)["compute_finish_at"] - time.time(),
        ):
            raise RuntimeError("scientific controller failed; do not restart")
        final = runner.read_json(root / "final.json") if (root / "final.json").exists() else None
        if final is None or final.get("status") not in {"COMPLETE", "ENGINEERING_CHECKPOINT"}:
            raise RuntimeError(
                "scientific closure is not COMPLETE; deliver preserved checkpoint separately"
            )
        await_stopped(root)
        for mode, purpose, seconds in (
            ("verify", "verify", 900),
            ("report", "report", 120),
            ("backup", "backup", 75),
            ("deliver", "delivery", 120),
        ):
            command = [
                sys.executable,
                "scripts/f41_maintenance.py",
                "--root",
                str(root),
                "--purpose",
                purpose,
                "--seconds",
                str(seconds),
                "--",
                sys.executable,
                "scripts/f41_restart_delivery.py",
                mode,
                "--root",
                str(root),
            ]
            if log_command(command, f"terminal_{mode}", seconds + 10):
                raise RuntimeError(f"terminal maintenance failed: {mode}")
        # The independent postcheck outlives this driver and owns its deadline thread.
        runner.write_once(
            BASE / "window_guardian_stop.json", {"at": time.time(), "reason": "DELIVERY_WRITTEN"}
        )
        whole_window_guardian.wait(timeout=10)
        guard_identity = runner.read_json(BASE / "window_guardian_native.json")
        if native.identity(guard_identity["pid"]) == ProcessIdentity(
            guard_identity["pid"], guard_identity["created_ticks"]
        ):
            raise RuntimeError("window guardian has not actually exited")
        environment = {
            **os.environ,
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(ROOT / "src"),
            "F41_TERMINAL_DRIVER_PID": str(own.pid),
            "F41_TERMINAL_DRIVER_TICKS": str(own.created_ticks),
            "F41_TERMINAL_BASE": str(BASE),
        }
        with (BASE / "terminal_postcheck.log").open("xb") as stream:
            postcheck = subprocess.Popen(
                [
                    sys.executable,
                    "scripts/f41_restart_delivery.py",
                    "postcheck",
                    "--root",
                    str(root),
                ],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env=environment,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        identity = native.identity(postcheck.pid)
        if identity is None:
            raise RuntimeError("postcheck launch identity unavailable")
        runner.write_once(
            BASE / "terminal_postcheck_launch.json",
            {
                "pid": identity.pid,
                "created_ticks": identity.created_ticks,
                "deadline_at": min(
                    time.time() + 900, runner.active_window(root)["delivery_finish_at"]
                ),
            },
        )
        runner.write_once(
            BASE / "night_driver_result.json", {"status": "POSTCHECK_LAUNCHED", "at": time.time()}
        )
        return 0
    except BaseException as error:
        runner.write_once(
            BASE / "night_driver_failure.json",
            {
                "status": "FAILED",
                "at": time.time(),
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
            },
        )
        from scripts.f41_restart_delivery import failure_checkpoint

        failure_checkpoint(root, str(error))
        raise
    finally:
        if whole_window_guardian is not None and whole_window_guardian.poll() is None:
            runner.write_once(
                BASE / "window_guardian_stop.json", {"at": time.time(), "reason": "DRIVER_EXIT"}
            )
            whole_window_guardian.wait(timeout=10)
        if guardian.poll() is None:
            runner.write_once(
                BASE / "engineering_guardian_stop.json",
                {"at": time.time(), "reason": "DRIVER_EXIT"},
            )
            guardian.wait(timeout=10)


def main() -> int:
    global BASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("driver", "guardian", "window-guardian", "source-gate"), required=True
    )
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--preflight-attempt", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    BASE = args.base.resolve()
    if not BASE.is_relative_to(
        ROOT / "runs/engineering_validation/stage_f39_f41_diagnostic_restart"
    ):
        raise RuntimeError("maintenance directory escapes authorized F35 workspace")
    if args.mode == "guardian":
        return engineering_guardian()
    if args.mode == "window-guardian":
        return window_guardian()
    if args.mode == "source-gate":
        print(json.dumps(source_gate()))
        return 0
    return driver(args.preflight_attempt)


if __name__ == "__main__":
    raise SystemExit(main())
