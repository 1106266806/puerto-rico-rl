"""A native F35 watchdog owns each bounded maintenance command and its children."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from scripts import train_stage_f34 as runner  # noqa: E402
from scripts import training_process_safety as native  # noqa: E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa: E402
from scripts.training_window_safety import bind_window  # noqa: E402

MAXIMUMS = {
    "audit": 1800,
    "report": 120,
    "backup": 75,
    "delivery": 120,
    "unit": 900,
    "verify": 900,
    "source_gate": 900,
}


def _process_handle(process: Any) -> Any:
    """Popen retains this Windows-only handle; the native adapter rejects other OSes."""
    return process._handle


class _Basic(ctypes.Structure):
    _fields_ = [
        ("user", ctypes.c_longlong),
        ("job_user", ctypes.c_longlong),
        ("flags", wintypes.DWORD),
        ("minimum", ctypes.c_size_t),
        ("maximum", ctypes.c_size_t),
        ("active", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _Extended(ctypes.Structure):
    _fields_ = [
        ("basic", _Basic),
        ("io", ctypes.c_ulonglong * 6),
        ("process_memory", ctypes.c_size_t),
        ("job_memory", ctypes.c_size_t),
        ("peak_process", ctypes.c_size_t),
        ("peak_job", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_longlong * 4),
        ("faults", wintypes.DWORD),
        ("total", wintypes.DWORD),
        ("active", wintypes.DWORD),
        ("terminated", wintypes.DWORD),
    ]


class _Thread(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("usage", wintypes.DWORD),
        ("tid", wintypes.DWORD),
        ("pid", wintypes.DWORD),
        ("priority", wintypes.LONG),
        ("delta", wintypes.LONG),
        ("flags", wintypes.DWORD),
    ]


class JobScope:
    """Assign a suspended direct child before it can create unobserved orphans.

    Structures and kill-on-close flag follow Microsoft Win32 job documentation:
    https://learn.microsoft.com/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information
    """

    def __init__(self) -> None:
        self.kernel = native._kernel()
        k = self.kernel
        k.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        )
        k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k.QueryInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_void_p,
        )
        k.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self.handle = k.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _Extended()
        limits.basic.flags = 0x2000
        if not k.SetInformationJobObject(
            self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            k.CloseHandle(self.handle)
            raise ctypes.WinError(ctypes.get_last_error())

    def assign_and_resume(self, child: subprocess.Popen[Any]) -> None:
        k = self.kernel
        if not k.AssignProcessToJobObject(self.handle, _process_handle(child)):
            child.kill()
            child.wait(timeout=5)
            raise ctypes.WinError(ctypes.get_last_error())
        k.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.Thread32First.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Thread))
        k.Thread32Next.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Thread))
        k.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k.OpenThread.restype = wintypes.HANDLE
        k.ResumeThread.argtypes = (wintypes.HANDLE,)
        k.ResumeThread.restype = wintypes.DWORD
        snapshot = k.CreateToolhelp32Snapshot(4, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        resumed = False
        try:
            entry = _Thread()
            entry.size = ctypes.sizeof(entry)
            present = k.Thread32First(snapshot, ctypes.byref(entry))
            while present:
                if entry.pid == child.pid:
                    thread = k.OpenThread(2, False, entry.tid)
                    if not thread:
                        raise ctypes.WinError(ctypes.get_last_error())
                    try:
                        if k.ResumeThread(thread) != 1:
                            raise RuntimeError("new suspended thread count differs")
                        resumed = True
                    finally:
                        k.CloseHandle(thread)
                    break
                present = k.Thread32Next(snapshot, ctypes.byref(entry))
        finally:
            k.CloseHandle(snapshot)
        if not resumed:
            raise RuntimeError("new suspended primary thread not found")

    def close(self, deadline: float) -> None:
        k = self.kernel
        value = _Accounting()
        try:
            if not k.TerminateJobObject(self.handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
            while True:
                if not k.QueryInformationJobObject(
                    self.handle, 1, ctypes.byref(value), ctypes.sizeof(value), None
                ):
                    raise ctypes.WinError(ctypes.get_last_error())
                if value.active == 0:
                    return
                if time.time() >= deadline:
                    raise TimeoutError("maintenance job still has active processes")
                time.sleep(0.05)
        finally:
            k.CloseHandle(self.handle)


def remember(directory: Path, owner: ProcessIdentity, child: ProcessIdentity) -> None:
    runner.write_once(
        directory / "processes" / f"{child.pid}_{child.created_ticks}.json",
        {
            "pid": child.pid,
            "created_ticks": child.created_ticks,
            "owner_pid": owner.pid,
            "owner_created_ticks": owner.created_ticks,
        },
    )


def reap(directory: Path, deadline: float, exclude: set[int]) -> list[dict[str, Any]]:
    rows = [runner.read_json(path) for path in (directory / "processes").glob("*.json")]
    for row in sorted(rows, key=lambda item: item["created_ticks"], reverse=True):
        expected = ProcessIdentity(row["pid"], row["created_ticks"])
        if expected.pid not in exclude and native.identity(expected.pid) == expected:
            native.terminate(expected, deadline)
    return [
        row
        for row in rows
        if row["pid"] not in exclude
        and native.identity(row["pid"]) == ProcessIdentity(row["pid"], row["created_ticks"])
    ]


def watchdog(root: Path, request_path: Path) -> int:
    bound = bind_window(root)
    bound.verify()
    request = runner.read_json(request_path)
    owner = ProcessIdentity(request["owner_pid"], request["owner_created_ticks"])
    directory = root / "maintenance" / f"{owner.pid}_{owner.created_ticks}"
    if request_path.resolve() != (directory / "request.json").resolve() or request[
        "window_hash"
    ] != runner.window_hash(root):
        raise ValueError("maintenance request binding differs")
    deadline = float(request["deadline_at"])
    if deadline > bound.window["stop_at"] or time.time() >= deadline:
        raise TimeoutError("maintenance request expired")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("watchdog native identity unavailable")
    runner.write_once(
        bound.directory / "watchdogs" / f"{own.pid}_{own.created_ticks}.json",
        {
            "pid": own.pid,
            "created_ticks": own.created_ticks,
            "created_at": native.unix_time(own),
            "controller_pid": owner.pid,
            "owner_created_ticks": owner.created_ticks,
            "purpose": "bounded_maintenance",
        },
    )
    remember(directory, owner, owner)
    logfile = directory / "command.log"
    timed_out = False
    owner_dead = native.identity(owner.pid) != owner
    began = time.time()
    if owner_dead:
        code = 125
    else:
        job = JobScope()
        with logfile.open("xb") as stream:
            # Direct ownership retains the handle across wrapper-death races.
            child = subprocess.Popen(
                request["command"],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env={
                    **os.environ,
                    "PYTHONUTF8": "1",
                    "PYTHONPATH": str(ROOT / "src"),
                    "F35_CHECK_OWNER_PID": str(owner.pid),
                    "F35_CHECK_OWNER_TICKS": str(owner.created_ticks),
                    "F35_CHECK_DEADLINE": str(deadline),
                },
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | 4,
            )
            ticks = native._ticks(native._kernel(), _process_handle(child))
            if ticks is None:
                raise RuntimeError("maintenance child native handle unavailable")
            remember(directory, owner, ProcessIdentity(child.pid, ticks))
            job.assign_and_resume(child)
            while child.poll() is None:
                for pid, identity in native.descendants(own).items():
                    if pid != own.pid:
                        remember(directory, owner, identity)
                owner_dead = native.identity(owner.pid) != owner
                timed_out = time.time() >= deadline
                if owner_dead or timed_out:
                    reap(directory, bound.window["stop_at"], {own.pid})
                    break
                time.sleep(0.2)
            code = child.wait(timeout=5)
        job.close(min(time.time() + 5, bound.window["stop_at"]))
    survivors = reap(directory, bound.window["stop_at"], {own.pid, owner.pid})
    cleanup = {
        "owner_pid": owner.pid,
        "owner_created_ticks": owner.created_ticks,
        "ended_at": time.time(),
        "survivors": survivors,
        "deadline_at": deadline,
        "watchdog_pid": own.pid,
        "watchdog_created_ticks": own.created_ticks,
    }
    runner.write_once(
        bound.directory / "maintenance_cleanups" / f"{owner.pid}_{owner.created_ticks}.json",
        cleanup,
    )
    result = {
        "command": request["command"],
        "purpose": request["purpose"],
        "started_at": began,
        "ended_at": time.time(),
        "exit_code": code,
        "timed_out": timed_out,
        "owner_dead": owner_dead,
        "survivors": survivors,
        "log_path": str(logfile),
        "log_sha256": runner.file_sha256(logfile) if logfile.exists() else None,
        "owner_pid": owner.pid,
        "owner_created_ticks": owner.created_ticks,
        "watchdog_pid": own.pid,
        "watchdog_created_ticks": own.created_ticks,
    }
    runner.write_once(directory / "result.json", result)
    return code if not timed_out and not owner_dead and not survivors else 124


def run(root: Path, purpose: str, maximum: float, command: list[str]) -> dict[str, Any]:
    if purpose not in MAXIMUMS or not 0 < maximum <= MAXIMUMS[purpose] or not command:
        raise ValueError("invalid maintenance request")
    bound = bind_window(root)
    bound.verify()
    cutoff = (
        bound.window["network_finish_at"]
        if purpose == "backup"
        else bound.window["compute_finish_at"]
        if purpose in {"audit", "unit", "verify"}
        else bound.window["delivery_finish_at"]
    )
    deadline = min(time.time() + maximum, cutoff)
    if deadline <= time.time():
        raise TimeoutError("maintenance phase closed")
    owner = native.identity(os.getpid())
    if owner is None:
        raise RuntimeError("wrapper native identity unavailable")
    runner.register_process(root, owner.pid, f"maintenance/{purpose}", owner_pid=owner.pid)
    directory = root / "maintenance" / f"{owner.pid}_{owner.created_ticks}"
    request_path = directory / "request.json"
    runner.write_once(
        request_path,
        {
            "command": command,
            "purpose": purpose,
            "deadline_at": deadline,
            "window_hash": runner.window_hash(root),
            "owner_pid": owner.pid,
            "owner_created_ticks": owner.created_ticks,
        },
    )
    with (directory / "watchdog.log").open("xb") as stream:
        wd = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__)),
                "--root",
                str(root),
                "--watchdog-request",
                str(request_path),
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=stream,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        wd.wait(timeout=max(1, deadline - time.time()) + 5)
    value = runner.read_json(directory / "result.json")
    if (
        value["command"] != command
        or value["owner_pid"] != owner.pid
        or value["owner_created_ticks"] != owner.created_ticks
        or native.identity(wd.pid)
        == ProcessIdentity(value["watchdog_pid"], value["watchdog_created_ticks"])
    ):
        raise RuntimeError("watchdog result differs")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--purpose", choices=tuple(MAXIMUMS))
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--watchdog-request", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.watchdog_request is not None:
        return watchdog(args.root, args.watchdog_request)
    if args.purpose is None or args.seconds is None:
        parser.error("command requires --purpose and --seconds")
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    value = run(args.root, args.purpose, args.seconds, command)
    print(json.dumps(value))
    return (
        value["exit_code"]
        if not value["timed_out"] and not value["owner_dead"] and not value["survivors"]
        else 124
    )


if __name__ == "__main__":
    raise SystemExit(main())
