"""Windows process identity adapters for authenticated training supervision."""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from typing import Any

from scripts.training_runtime_safety import (
    ProcessIdentity,
    ProcessNode,
    RuntimeEvidenceError,
    authenticated_descendants,
)


class _Entry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _kernel() -> Any:
    if os.name != "nt":
        raise RuntimeError("native training supervision requires Windows")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel.TerminateProcess.restype = wintypes.BOOL
    return kernel


def _ticks(kernel: Any, handle: Any) -> int | None:
    values = [wintypes.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
        return None
    return (int(values[0].dwHighDateTime) << 32) | int(values[0].dwLowDateTime)


def unix_time(identity: ProcessIdentity) -> float:
    """Display-compatible timestamp; native authorization always uses ticks."""
    return identity.created_ticks / 10_000_000 - 11_644_473_600


def identity(pid: int) -> ProcessIdentity | None:
    """Read creation and liveness on a single held process handle."""
    kernel = _kernel()
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        return None
    try:
        ticks = _ticks(kernel, handle)
        if ticks is None or kernel.WaitForSingleObject(handle, 0) != 0x102:
            return None
        return ProcessIdentity(pid, ticks)
    finally:
        kernel.CloseHandle(handle)


def snapshot() -> dict[int, ProcessNode]:
    """Collect OS parent IDs and native identities, pruning unreadable nodes."""
    kernel = _kernel()
    kernel.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Entry))
    kernel.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Entry))
    handle = kernel.CreateToolhelp32Snapshot(2, 0)
    if handle == ctypes.c_void_p(-1).value or not handle:
        raise OSError("native process snapshot failed")
    parents: dict[int, int] = {}
    try:
        entry = _Entry()
        entry.dwSize = ctypes.sizeof(entry)
        present = kernel.Process32FirstW(handle, ctypes.byref(entry))
        while present:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            present = kernel.Process32NextW(handle, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(handle)
    nodes = {}
    for pid, parent in parents.items():
        current = identity(pid)
        if current is not None:
            nodes[pid] = ProcessNode(current, parent)
    return nodes


def descendants(owner: ProcessIdentity) -> dict[int, ProcessIdentity]:
    """An exit racing an OS snapshot adds no new ownership claims."""
    for _ in range(2):
        if identity(owner.pid) != owner:
            return {}
        try:
            return authenticated_descendants(owner, snapshot(), identity)
        except RuntimeEvidenceError:
            continue
    return {}


def terminate(owned: ProcessIdentity, deadline_at: float) -> bool:
    """Authenticate and terminate through the same handle, never by name."""
    if owned.pid == os.getpid():
        raise ValueError("supervisor cannot terminate itself")
    kernel = _kernel()
    handle = kernel.OpenProcess(0x1000 | 0x100000 | 1, False, owned.pid)
    if not handle:
        return False
    try:
        if _ticks(kernel, handle) != owned.created_ticks:
            raise RuntimeEvidenceError("PID was reused; termination refused")
        if kernel.WaitForSingleObject(handle, 0) != 0x102:
            return False
        if not kernel.TerminateProcess(handle, 1):
            error = ctypes.get_last_error()
            # An exiting process may refuse termination before its handle signals.
            # Recheck the same authenticated handle; never reinterpret a live denial
            # as successful cleanup or extend the caller's shared deadline.
            remaining = max(0, min(50, int((deadline_at - time.time()) * 1000)))
            if kernel.WaitForSingleObject(handle, remaining) == 0:
                return False
            raise ctypes.WinError(error)
        remaining = max(0, min(5000, int((deadline_at - time.time()) * 1000)))
        kernel.WaitForSingleObject(handle, remaining)
        return True
    finally:
        kernel.CloseHandle(handle)
