"""Windows job trees and read-only external witnesses, without scientific imports."""

from __future__ import annotations

import ctypes
import hashlib
import os
import struct
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any

from scripts import training_process_safety as process

from experiment_ops.core import Deadline, Refused, checked, io, publish, read, sha


@contextmanager
def controller_lock(root: Path) -> Iterator[None]:
    """Kernel lock serializes mutations; a dead owner cannot retain it."""
    import msvcrt

    root = io(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "controller.lock"
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise Refused("another revision controller owns the lock") from error
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class Basic(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong),
        ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD),
        ("minimum", ctypes.c_size_t),
        ("maximum", ctypes.c_size_t),
        ("active", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class Extended(ctypes.Structure):
    _fields_ = [
        ("basic", Basic),
        ("io", ctypes.c_ulonglong * 6),
        ("process_memory", ctypes.c_size_t),
        ("job_memory", ctypes.c_size_t),
        ("peak_process", ctypes.c_size_t),
        ("peak_job", ctypes.c_size_t),
    ]


class Job:
    """Private kill-on-close Job, assigned while the direct child is suspended."""

    def __init__(self) -> None:
        self.kernel = process._kernel()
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
        k.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        k.QueryInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_void_p,
        )
        self.handle = k.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.basic.flags = 0x2000
        if not k.SetInformationJobObject(
            self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            k.CloseHandle(self.handle)
            raise ctypes.WinError(ctypes.get_last_error())

    def pids(self) -> list[int]:
        data = ctypes.create_string_buffer(8 + 8 * 65536)
        if not self.kernel.QueryInformationJobObject(self.handle, 3, data, len(data), None):
            raise ctypes.WinError(ctypes.get_last_error())
        assigned, count = struct.unpack_from("II", data.raw)
        if assigned != count or count > 65536:
            raise Refused("incomplete native Job population")
        return list(struct.unpack_from(f"{count}Q", data.raw, 8))

    def resume(self, child: subprocess.Popen[bytes]) -> None:
        handle = popen_handle(child)
        if not self.kernel.AssignProcessToJobObject(self.handle, handle):
            raise ctypes.WinError(ctypes.get_last_error())
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)
        ntdll.NtResumeProcess.restype = ctypes.c_long
        if ntdll.NtResumeProcess(handle) != 0:
            raise Refused("native resume refused")

    def close(self) -> None:
        try:
            if not self.kernel.TerminateJobObject(self.handle, 125):
                raise ctypes.WinError(ctypes.get_last_error())
            end = time.monotonic() + 3
            while self.pids():
                if time.monotonic() >= end:
                    raise Refused("native Job did not empty")
                time.sleep(0.01)
        finally:
            self.kernel.CloseHandle(self.handle)


def popen_handle(child: Any) -> Any:
    """CPython's Windows Popen handle; isolated from cross-platform stubs."""
    return child._handle


def register(root: Path) -> dict[str, Any]:
    """Register this writer and its native parent; both remain due for external proof."""
    own = process.identity(os.getpid())
    parent = process.identity(os.getppid())
    if own is None or parent is None:
        raise Refused("writer/parent native identity unavailable")
    for role, identity in (("writer", own), ("parent", parent)):
        publish(
            root / "native" / f"{identity.pid}_{identity.created_ticks}_{role}.json",
            {"pid": identity.pid, "created_ticks": str(identity.created_ticks), "role": role},
        )
    return {"pid": own.pid, "created_ticks": str(own.created_ticks)}


def run(
    command: list[str], cwd: Path, root: Path, cutoff: float, maximum: float = 900
) -> dict[str, Any]:
    """Bounded argv command, immutable logs, complete child/descendant Job closure."""
    lease = Deadline(cutoff, maximum)
    directory = root / ("command_" + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    register(root)
    job = Job()
    child: subprocess.Popen[bytes] | None = None
    population: dict[tuple[int, int], dict[str, Any]] = {}
    code: int | None = None
    error: BaseException | None = None
    env = {k: v for k, v in os.environ.items() if k != "OPS_REGISTER_ROOT"}
    env.update(
        PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    try:
        with (
            (directory / "stdout.log").open("xb") as out,
            (directory / "stderr.log").open("xb") as err,
        ):
            child = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x08000004,
            )
            identity = process.identity(child.pid)
            if identity is None:
                raise Refused("suspended child identity unavailable")
            launch = {
                "pid": child.pid,
                "created_ticks": str(identity.created_ticks),
                "command": command,
                "cutoff": cutoff,
            }
            publish(directory / "launch.json", launch)
            job.resume(child)
            while True:
                for pid in job.pids():
                    item = process.identity(pid)
                    if item is not None:
                        key = (item.pid, item.created_ticks)
                        if key not in population:
                            row = {"pid": item.pid, "created_ticks": str(item.created_ticks)}
                            publish(root / "native" / f"{item.pid}_{item.created_ticks}.json", row)
                            population[key] = row
                if child.poll() is not None:
                    code = int(child.returncode)
                    break
                lease.check()
                time.sleep(0.01)
    except BaseException as exc:
        error = exc
    finally:
        if child is not None and child.poll() is None:
            child.kill()
        job.close()
        if child is not None:
            child.wait(timeout=3)
        publish(
            directory / "closed.json",
            {
                "all_job_processes_exited": True,
                "exit_code": code,
                "error": repr(error) if error else None,
                "population": list(population.values()),
            },
        )
    result = {
        "directory": str(directory),
        "exit_code": code,
        "closed_sha256": sha(directory / "closed.json"),
        "stdout_sha256": sha(directory / "stdout.log"),
        "stderr_sha256": sha(directory / "stderr.log"),
    }
    if error:
        raise Refused(f"bounded command failed: {directory}: {error}") from error
    return result


def snapshot() -> tuple[dict[int, int], dict[str, Any]]:
    """Full-host 64-bit Nt list; inaccessible processes are never silently excluded."""
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise Refused("64-bit Windows required")
    query = ctypes.WinDLL("ntdll").NtQuerySystemInformation
    query.argtypes = (
        ctypes.c_ulong,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
    )
    query.restype = ctypes.c_long
    size = 1 << 20
    while True:
        data = ctypes.create_string_buffer(size)
        used = ctypes.c_ulong()
        status = query(5, data, size, ctypes.byref(used))
        if status == 0:
            break
        if status & 0xFFFFFFFF != 0xC0000004 or size >= 32 << 20:
            raise Refused(f"Nt snapshot failed: {status & 0xFFFFFFFF:08x}")
        size = max(2 * size, used.value + 65536)
    raw, offset, rows = data.raw[: used.value], 0, {}
    while True:
        if offset + 96 > len(raw):
            raise Refused("truncated native record")
        step = struct.unpack_from("I", raw, offset)[0]
        ticks = struct.unpack_from("q", raw, offset + 32)[0]
        pid = struct.unpack_from("Q", raw, offset + 80)[0]
        if pid in rows:
            raise Refused("duplicate native PID")
        rows[pid] = ticks
        if not step:
            break
        if step < 96:
            raise Refused("native record overlap")
        offset += step
    own = process.identity(os.getpid())
    if 4 not in rows or own is None or rows.get(own.pid) != own.created_ticks:
        raise Refused("PID4/GetProcessTimes full-host cross-check failed")
    return rows, {
        "processes": len(rows),
        "pid4": True,
        "GetProcessTimes": True,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "at": time.time(),
    }


def identities(
    roots: list[Path], fixture_inputs: list[dict[str, str]] | None = None
) -> set[tuple[int, int]]:
    import xml.etree.ElementTree as xml

    def key(path: Path) -> str:
        return os.path.normcase(str(path.resolve()).removeprefix("\\\\?\\"))

    fixtures = {key(Path(item["path"])): item for item in fixture_inputs or []}
    if len(fixtures) != len(fixture_inputs or []):
        raise Refused("duplicate nonprocess fixture declaration")
    seen = set()
    result: set[tuple[int, int]] = set()
    for root in roots:
        if not root.is_dir():
            raise Refused(f"missing registered process scope: {root}")
        for path in io(root).rglob("*.json"):
            if path.name == "launch.json" or path.parent.name == "native":
                row = read(path)
                pid, ticks = row.get("pid"), row.get("created_ticks")
                if path.name == "closed.json" and "pid" not in row:
                    if row.get("all_job_processes_exited") is not True:
                        raise Refused(f"unclosed native Job receipt: {path}")
                    # A Job closure receipt is a different record type, not an identity exclusion.
                    continue
                if (
                    type(pid) is not int
                    or not isinstance(ticks, (str, int))
                    or isinstance(ticks, bool)
                ):
                    fixture = fixtures.get(key(path))
                    if fixture is not None:
                        if fixture["kind"] != "INVALID_REGISTRATION_FIXTURE":
                            raise Refused("unsupported nonprocess fixture kind")
                        checked(path, fixture["sha256"])
                        evidence = checked(Path(fixture["test_receipt"]), fixture["test_sha256"])
                        cases = [
                            case
                            for case in xml.fromstring(io(evidence).read_bytes()).iter("testcase")
                            if case.get("name") == fixture["test_node"]
                        ]
                        if len(cases) != 1 or any(
                            cases[0].find(n) is not None for n in ("failure", "error", "skipped")
                        ):
                            raise Refused("nonprocess fixture lacks actual passed test receipt")
                        seen.add(key(path))
                        continue
                    raise Refused(f"unknown/corrupt native registration: {path}")
                if key(path) in fixtures:
                    raise Refused("a valid native identity cannot be declared a test input")
                result.add((pid, int(ticks)))
    if seen != fixtures.keys():
        raise Refused("nonprocess fixture declaration not found in complete scopes")
    if not result:
        raise Refused("empty process inventory cannot prove exit")
    return result


def lock_check(path: Path, fingerprint: str) -> None:
    import msvcrt

    checked(path, fingerprint)
    with io(path).open("r+b") as stream:
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    checked(path, fingerprint)


def verify_exit(
    roots: list[Path],
    locks: list[dict[str, str]],
    fixture_inputs: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """No disk output/registration; current writer in scope makes the proof fail."""
    population = identities(roots, fixture_inputs)
    first, a = snapshot()
    second, b = snapshot()
    survivors, counts = set(), []
    for observed in (first, second):
        absent = reused = 0
        for pid, ticks in population:
            if pid not in observed:
                absent += 1
            elif observed[pid] != ticks:
                reused += 1
            else:
                survivors.add((pid, ticks))
        counts.append({"ABSENT": absent, "PID_REUSED": reused})
    if population != identities(roots, fixture_inputs):
        raise Refused("process registrations changed during external proof")
    for lock in locks:
        lock_check(Path(lock["path"]), lock["sha256"])
    return {
        "status": "PASS" if not survivors else "PENDING",
        "registered": len(population),
        "snapshots": [a, b],
        "counts": counts,
        "survivors": [{"pid": p, "created_ticks": str(t)} for p, t in sorted(survivors)],
        "unknown": [],
        "exclusions": [],
        "locks_verified": len(locks),
        "verified_nonprocess_test_inputs": len(fixture_inputs or []),
        "witness_requires_host_exit_receipt": True,
    }
