"""Bounded F29 admission, frozen diagnostics, pause and read-only status."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts import stage_f29 as s  # noqa: E402
from scripts.stage_f21 import NeedsHandoff, WorkerJob, read_json, supervise_workers  # noqa: E402
from scripts.train_stage_f28 import (  # noqa: E402
    process_children,
    process_running,
    process_start,
    terminate_registered,
)

RUN_ROOT = s.RUN_ROOT
TERMINAL = {"DIAGNOSTIC_COMPLETE", "INVALID", "NEEDS_HANDOFF"}


def window(root: Path) -> dict[str, Any]:
    paths = sorted((root / "windows").glob("*/window.json"))
    if not paths:
        raise s.ProtocolViolation("execution window absent")
    return read_json(paths[-1])


def resume_window(root: Path, stop_at: float) -> dict[str, Any]:
    """Append an explicitly authorized window after authenticated safe closure."""
    old = window(root)
    status = read_json(root / "status.json")["status"]
    if status not in {"PARTIAL", "PAUSED", "ENGINEERING_CHECKPOINT", "PREPARATION_READY"}:
        raise s.ProtocolViolation("state cannot resume")
    closure = read_json(root / "windows" / old["window_id"] / "closure.json")
    if not closure["safe_to_sleep"] or (root / "controller.lock").exists() or survivors(root):
        raise s.ProtocolViolation("previous window not safely closed")
    watch = read_json(root / "watchdog_launch.json")
    if process_running(watch["pid"], watch["created_at"]):
        raise s.ProtocolViolation("previous watchdog alive")
    now = time.time()
    if not np.isfinite(stop_at) or stop_at <= now + 1800:
        raise s.ProtocolViolation("insufficient new window")
    value: dict[str, Any] = {
        "window_id": f"{int(old['window_id']) + 1:04d}",
        "started_at": now,
        "stop_at": stop_at,
        "development_stop_at": stop_at - 3300,
        "admission_finish_at": stop_at - 2400,
        "dispatch_stop_at": stop_at - 1800,
        "compute_finish_at": stop_at - 1200,
        "validation_finish_at": stop_at - 600,
        "network_stop_at": stop_at - 300,
        "watchdog_reap_at": stop_at - 60,
        "manifest_sha256": s.file_sha256(root / "manifest.json"),
        "previous_closure_sha256": s.file_sha256(
            root / "windows" / old["window_id"] / "closure.json"
        ),
        "authorization": "EXPLICIT_RESUME_PAUSED_AND_STOP_AT",
    }
    s.publish(root / "windows" / old["window_id"] / "watchdog_launch.json", watch)
    s.publish(root / "windows" / value["window_id"] / "window.json", value)
    request = root / "pause_request.json"
    if request.exists():
        preserved = root / "windows" / old["window_id"] / "consumed_pause_request.json"
        if not request.resolve().is_relative_to(
            root.resolve()
        ) or not preserved.resolve().is_relative_to(root.resolve()):
            raise s.ProtocolViolation("unsafe pause preservation path")
        request.rename(preserved)
    set_status(root, "PREPARATION_READY" if (root / "admission.json").exists() else "ENGINEERING")
    child = subprocess.Popen(
        [sys.executable, str(Path(__file__)), "--watchdog"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=(root / "windows" / value["window_id"] / "watchdog.log").open("wb"),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    created = process_start(child.pid)
    if created is None:
        raise NeedsHandoff("new watchdog identity unavailable")
    s.publish(
        root / "watchdog_launch.json",
        {
            "pid": child.pid,
            "created_at": created,
            "window_id": value["window_id"],
            "command": [sys.executable, str(Path(__file__)), "--watchdog"],
        },
        immutable=False,
    )
    return value


def watchdog(root: Path) -> None:
    """Reap only identity-matched registrations using the shared window cutoff."""
    w = window(root)
    while time.time() < w["stop_at"]:
        for path in (root / "processes").glob("*.json"):
            node = read_json(path)
            if node["pid"] == os.getpid():
                continue
            owner = node.get("owner_pid")
            orphan = owner is not None and not process_running(owner, node["owner_created_at"])
            expired = time.time() >= node["deadline_at"]
            if (orphan or expired) and process_running(node["pid"], node["created_at"]):
                terminate_registered(node["pid"], node["created_at"], w["stop_at"])
                s.publish(
                    root / "cleanups" / f"{path.stem}.json",
                    {"node": node, "orphan": orphan, "expired": expired, "at": time.time()},
                )
        if (root / "windows" / w["window_id"] / "watchdog_stop.json").exists():
            break
        time.sleep(0.2)
    for node in survivors(root):
        terminate_registered(node["pid"], node["created_at"], w["stop_at"])
    s.publish(
        root / "windows" / w["window_id"] / "watchdog_exit.json",
        {"pid": os.getpid(), "ended_at": time.time(), "survivors": survivors(root)},
    )


def register(
    root: Path, pid: int, purpose: str, deadline: float, owner: int | None = None
) -> dict[str, Any] | None:
    created = process_start(pid)
    if created is None:
        return None
    path = root / "processes" / f"{pid}_{int(created * 1e6)}.json"
    if path.exists():
        saved = read_json(path)
        if saved["pid"] != pid or saved["created_at"] != created:
            raise s.ProtocolViolation("process identity conflict")
        return saved
    value = {
        "pid": pid,
        "created_at": created,
        "purpose": purpose,
        "deadline_at": min(deadline, window(root)["stop_at"]),
        "owner_pid": owner,
        "owner_created_at": process_start(owner) if owner else None,
    }
    s.publish(path, value)
    return value


def descendants(root: Path, parent: int, deadline: float) -> None:
    watchdog = read_json(root / "watchdog_launch.json")["pid"]
    for pid in process_children(parent) - {watchdog}:
        register(root, pid, "owned_child", deadline, parent)


def survivors(root: Path, *, exclude_self: bool = False) -> list[Any]:
    result = []
    for path in (root / "processes").glob("*.json"):
        node = read_json(path)
        if exclude_self and node["pid"] == os.getpid():
            continue
        if process_running(node["pid"], node["created_at"]):
            result.append(node)
    return result


def set_status(root: Path, status: str, **extra: Any) -> None:
    s.publish(root / "status.json", {"status": status, "at": time.time(), **extra}, immutable=False)


@contextmanager
def controller(root: Path, mode: str, deadline: float) -> Iterator[None]:
    if not (root / "manifest.json").exists():
        raise s.ProtocolViolation("pre-created F29 manifest required")
    status = read_json(root / "status.json")["status"]
    if status in TERMINAL:
        raise s.ProtocolViolation(f"execution forbidden in {status}")
    lock = root / "controller.lock"
    node = register(root, os.getpid(), "controller", deadline)
    assert node is not None
    data = s.json_bytes({**node, "mode": mode})
    try:
        with lock.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as error:
        raise NeedsHandoff("controller lock exists; do not restart") from error
    s.publish(
        root / "launches" / f"{os.getpid()}_{int(node['created_at'] * 1e6)}.json",
        {**node, "mode": mode, "command": sys.argv},
    )
    completed = False
    try:
        if status in {"PREFLIGHT", "DIAGNOSING", "SUMMARIZING"}:
            raise NeedsHandoff("previous controller has no verified normal exit")
        yield
        completed = True
    finally:
        deadline = min(time.time() + 10, window(root)["stop_at"])
        descendants(root, os.getpid(), deadline)
        for owned in survivors(root, exclude_self=True):
            if owned["owner_pid"] == os.getpid():
                terminate_registered(owned["pid"], owned["created_at"], deadline)
        s.publish(
            root / "exits" / f"{os.getpid()}_{int(node['created_at'] * 1e6)}.json",
            {
                "node": node,
                "normal": completed,
                "ended_at": time.time(),
                "status": read_json(root / "status.json"),
                "survivors": survivors(root, exclude_self=True),
            },
        )
        if lock.exists() and lock.read_bytes() == data:
            lock.unlink()


def bounded_command(
    root: Path, name: str, command: list[str], deadline: float, directory: Path
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    began = time.time()
    log = directory / f"{name}.log"
    with log.open("xb") as stream:
        child = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=stream,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        node = register(root, child.pid, name, deadline, os.getpid())
        timed_out = False
        while child.poll() is None:
            descendants(root, child.pid, deadline)
            if time.time() >= deadline or (root / "pause_request.json").exists():
                timed_out = True
                if node is not None:
                    terminate_registered(
                        node["pid"],
                        node["created_at"],
                        min(time.time() + 5, window(root)["stop_at"]),
                    )
                break
            time.sleep(0.1)
        code = child.wait(timeout=5)
    value = {
        "command": command,
        "started_at": began,
        "ended_at": time.time(),
        "seconds": time.time() - began,
        "exit_code": code,
        "timed_out": timed_out,
        "log_path": str(log),
        "log_sha256": s.file_sha256(log),
    }
    s.publish(directory / f"{name}.json", value)
    if code != 0 or timed_out:
        raise RuntimeError(f"validation command failed: {name}; evidence={log}")
    return value


def run_inventory(
    root: Path,
    specs: list[dict[str, Any]],
    workers: int,
    dispatch_stop: float,
    finish: float,
    *,
    registry_root: Path | None = None,
) -> dict[str, Any]:
    committed = {spec["task_id"] for spec in specs if s.validated_commit(root, spec) is not None}
    todo = iter(spec for spec in specs if spec["task_id"] not in committed)
    pending: set[str] = set()
    stopped = False
    registry = root if registry_root is None else registry_root

    def next_job(_index: int) -> WorkerJob | None:
        nonlocal stopped
        now = time.time()
        if now >= dispatch_stop or (registry / "pause_request.json").exists():
            stopped = True
            return None
        spec = next(todo, None)
        if spec is None:
            return None
        pending.add(spec["task_id"])
        deadline = min(now + 300, finish)
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return s.validated_commit(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, _receipt: dict[str, Any]) -> None:
        pending.discard(job.task_id)
        committed.add(job.task_id)
        s.publish(
            root / "progress.json",
            {
                "committed_shards": len(committed),
                "expected_shards": len(specs),
                "games": 4 * len(committed),
                "at": time.time(),
            },
            immutable=False,
        )

    def done() -> bool:
        return len(committed) == len(specs) or (stopped and not pending)

    def tick(_slots: Any) -> None:
        descendants(registry, os.getpid(), finish)

    if len(committed) == len(specs):
        return {"completed_this_controller": 0, "wall_seconds": 0, "already_complete": True}
    # F29 is diagnostic instrumentation. The frozen lifecycle explicitly allows
    # its 120s initialization bound and a process-registration observer here.
    return supervise_workers(
        root=root,
        targets=[(s.worker, (str(root),)) for _ in range(workers)],
        next_job=next_job,
        lookup_commit=lookup,
        on_commit=on_commit,
        done=done,
        phase_finish=finish,
        recovery_keys=[f"f29_{i}" for i in range(workers)],
        journal_path=root / f"lifecycle_{uuid.uuid4().hex}.json",
        instrument=True,
        startup_seconds=120,
        instrument_tick=tick,
    )


def instrument(root: Path, specs: list[dict[str, Any]], deadline: float) -> dict[str, Any]:
    """Compare one-process and fresh-worker replay archives, including all inputs."""
    directory = root / "engineering" / uuid.uuid4().hex
    first, second = directory / "same_process", directory / "fresh_workers"
    selected = [
        spec
        for spec in specs
        if spec["seed_index"] == 0
        and spec["table_id"] in s.TABLE_ORDER[:2]
        and spec["model_id"] in {"PARENT", "s0K"}
    ]
    for trial in (first, second):
        for name in ("manifest.json", "input_manifest.json", "task_manifest.json"):
            s.publish_bytes(trial / name, (root / name).read_bytes())
        s.publish(trial / "source_manifest.json", s.source_identity())
    policies = s.load_policies(first)
    for spec in selected:
        s.execute_shard(first, spec, policies, min(time.time() + 300, deadline))
    del policies
    command = [
        sys.executable,
        str(Path(__file__)),
        "--instrument-root",
        str(second),
        "--instrument-deadline",
        str(deadline),
    ]
    bounded_command(root, "fresh_replay", command, deadline, directory)
    for spec in selected:
        one, two = s.shard_directory(first, spec), s.shard_directory(second, spec)
        if read_json(one / "shard.json")["games"] != read_json(two / "shard.json")["games"]:
            raise s.ProtocolViolation("cross-process terminal result differs")
        with (
            np.load(one / "rows.npz", allow_pickle=False) as a,
            np.load(two / "rows.npz", allow_pickle=False) as b,
        ):
            if a.files != b.files:
                raise s.ProtocolViolation("cross-process archive keys differ")
            for key in a.files:
                equal = (
                    np.array_equal(a[key], b[key], equal_nan=True)
                    if a[key].dtype.kind == "f"
                    else np.array_equal(a[key], b[key])
                )
                if not equal:
                    raise s.ProtocolViolation(f"first cross-process input/score difference: {key}")
    value = {
        "status": "PASS",
        "shard_executions": 8,
        "games": 32,
        "scope": "PARENT/s0K x M2/X01 x original_seed_0 x four_seats x two_execution_modes",
        "evidence": str(directory),
        "ended_at": time.time(),
    }
    s.publish(root / "engineering_replay.json", value)
    return value


def preflight(root: Path, workers: int) -> None:
    deadline = window(root)["admission_finish_at"]
    if time.time() >= deadline:
        raise TimeoutError("engineering admission boundary passed")
    set_status(root, "PREFLIGHT")
    s.publish(root / "input_manifest.json", s.audit_inputs())
    specs = s.tasks(root)
    s.publish(root / "task_manifest.json", {"protocol": s.PROTOCOL, "tasks": specs})
    began = time.time()
    directory = root / "validation" / f"attempt_{uuid.uuid4().hex}"
    commands = [
        (
            "pytest",
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/training/test_stage_f29.py",
                "tests/training/test_checkpoint.py",
                "tests/training/test_stage_c5_crossplay.py",
                "--basetemp",
                str(directory / "pytest_tmp"),
                "-q",
            ],
        ),
        ("ruff", [sys.executable, "-m", "ruff", "check", "src", "scripts", "tests"]),
        (
            "format",
            [
                sys.executable,
                "-m",
                "ruff",
                "format",
                "--check",
                "scripts/stage_f29.py",
                "scripts/diagnose_stage_f29.py",
                "tests/training/test_stage_f29.py",
            ],
        ),
        (
            "mypy_src",
            [
                sys.executable,
                "-m",
                "mypy",
                "src",
            ],
        ),
        (
            "mypy_entries",
            [
                sys.executable,
                "-m",
                "mypy",
                "scripts/stage_f29.py",
                "scripts/diagnose_stage_f29.py",
                "--follow-imports=silent",
            ],
        ),
        (
            "compileall",
            [
                sys.executable,
                "-m",
                "compileall",
                "-q",
                "src",
                "scripts/stage_f29.py",
                "scripts/diagnose_stage_f29.py",
            ],
        ),
    ]
    identity = s.source_identity()
    results = []
    for name, command in commands:
        results.append(bounded_command(root, name, command, deadline, directory))
        if s.source_identity() != identity:
            raise s.ProtocolViolation("source changed during validation")
        if (root / "pause_request.json").exists():
            set_status(root, "ENGINEERING_CHECKPOINT", reason="USER_REQUEST")
            return
    replay = instrument(root, specs, deadline)
    s.verify_inputs(root)
    if s.source_identity() != identity:
        raise s.ProtocolViolation("source changed during replay")
    s.publish(root / "source_manifest.json", identity)
    value = {
        "status": "PASS",
        "protocol": s.PROTOCOL,
        "full_G1_G5": False,
        "commands": results,
        "engineering_replay": replay,
        "workers": workers,
        "source_sha256": s.file_sha256(root / "source_manifest.json"),
        "started_at": began,
        "ended_at": time.time(),
    }
    s.publish(root / "admission.json", value)
    set_status(root, "PREPARATION_READY")


def verify_local_commit(root: Path) -> dict[str, Any]:
    admission = read_json(root / "admission.json")
    if admission["status"] != "PASS" or s.source_identity() != read_json(
        root / "source_manifest.json"
    ):
        raise s.ProtocolViolation("admission/source mismatch")
    commit = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, timeout=10).decode().strip()
    )
    if (root / "local_backup.json").exists():
        commit = read_json(root / "local_backup.json")["commit"]
    branch = (
        subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, timeout=10)
        .decode()
        .strip()
    )
    if branch != "codex/stage-f29-frozen-retention-diagnostics":
        raise s.ProtocolViolation("wrong development branch")
    files = read_json(root / "source_manifest.json")["files"]
    for name in files:
        blob = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT, timeout=10)
        if blob.replace(b"\r\n", b"\n") != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise s.ProtocolViolation(f"uncommitted execution file: {name}")
    return {
        "status": "VERIFIED",
        "commit": commit,
        "branch": branch,
        "files": len(files),
        "source_sha256": admission["source_sha256"],
    }


def all_mode(root: Path, workers: int) -> None:
    w = window(root)
    if (root / "pause_request.json").exists() or read_json(root / "status.json")["status"] in {
        "PAUSED",
        "PARTIAL",
    }:
        raise s.ProtocolViolation("explicit new cutoff and resume required")
    s.publish(root / "local_backup.json", verify_local_commit(root))
    s.verify_inputs(root)
    set_status(root, "DIAGNOSING")
    specs = read_json(root / "task_manifest.json")["tasks"]
    timing = run_inventory(root, specs, workers, w["dispatch_stop_at"], w["compute_finish_at"])
    s.publish(root / "windows" / w["window_id"] / "execution_timing.json", timing)
    count = sum(s.validated_commit(root, spec) is not None for spec in specs)
    if count != 56:
        set_status(
            root,
            "PARTIAL",
            completed_shards=count,
            reason="USER_REQUEST" if (root / "pause_request.json").exists() else "WINDOW_END",
        )
        return
    set_status(root, "SUMMARIZING")
    value = s.summarize(root, w["validation_finish_at"])
    s.verify_inputs(root)
    if s.source_identity() != read_json(root / "source_manifest.json"):
        raise s.ProtocolViolation("source changed at final verification")
    s.publish(root / "summary.json", value)
    set_status(
        root,
        "DIAGNOSTIC_COMPLETE",
        shards=56,
        games=224,
        summary_sha256=s.file_sha256(root / "summary.json"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("preflight", "all", "status", "pause", "summarize"), default="status"
    )
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--stop-at")
    parser.add_argument("--resume-paused", action="store_true")
    parser.add_argument("--watchdog", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--instrument-root", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--instrument-deadline", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.watchdog:
        watchdog(RUN_ROOT)
        return
    if args.instrument_root is not None:
        specs = read_json(args.instrument_root / "task_manifest.json")["tasks"]
        selected = [
            spec
            for spec in specs
            if spec["seed_index"] == 0
            and spec["table_id"] in s.TABLE_ORDER[:2]
            and spec["model_id"] in {"PARENT", "s0K"}
        ]
        run_inventory(
            args.instrument_root,
            selected,
            2,
            args.instrument_deadline - 300,
            args.instrument_deadline,
            registry_root=RUN_ROOT,
        )
        return
    root = RUN_ROOT
    if args.mode == "status":
        print(
            json.dumps(
                read_json(root / "status.json")
                if (root / "status.json").exists()
                else {"status": "NOT_CREATED"}
            )
        )
        return
    if args.mode == "pause":
        if not (root / "manifest.json").exists():
            print('{"status":"NOT_CREATED"}')
            return
        if read_json(root / "status.json")["status"] not in TERMINAL:
            s.publish(
                root / "pause_request.json", {"requested_at": time.time(), "reason": "USER_REQUEST"}
            )
        return
    if args.resume_paused:
        if not args.stop_at:
            raise s.ProtocolViolation("new explicit cutoff required")
        resume_window(root, datetime.fromisoformat(args.stop_at).timestamp())
    if args.stop_at and datetime.fromisoformat(args.stop_at).timestamp() != window(root)["stop_at"]:
        raise s.ProtocolViolation("window cutoff cannot change")
    if read_json(root / "status.json")["status"] == "DIAGNOSTIC_COMPLETE":
        s.verify_inputs(root)
        print(json.dumps({"status": "DIAGNOSTIC_COMPLETE", "reentry": "READ_ONLY"}))
        return
    deadline = (
        window(root)["admission_finish_at"]
        if args.mode == "preflight"
        else window(root)["validation_finish_at"]
    )
    try:
        with controller(root, args.mode, deadline):
            if args.mode == "preflight":
                preflight(root, args.workers)
            elif args.mode == "all":
                all_mode(root, args.workers)
            else:
                verify_local_commit(root)
                s.publish(root / "summary.json", s.summarize(root, deadline))
    except Exception as error:
        attempt = root / "failures" / f"{time.time_ns()}.json"
        s.publish(
            attempt,
            {
                "type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
                "at": time.time(),
            },
        )
        if args.mode == "preflight":
            set_status(root, "ENGINEERING_CHECKPOINT", error=str(error), failure=str(attempt))
        elif not (root / "source_manifest.json").exists():
            set_status(root, "ENGINEERING_CHECKPOINT", error=str(error), failure=str(attempt))
        else:
            set_status(
                root,
                "NEEDS_HANDOFF" if isinstance(error, (NeedsHandoff, TimeoutError)) else "INVALID",
                error=str(error),
                failure=str(attempt),
            )
        raise
    print(json.dumps(read_json(root / "status.json")))


if __name__ == "__main__":
    main()
