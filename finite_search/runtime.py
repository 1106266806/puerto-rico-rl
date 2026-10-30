"""Read-only resource guards and manifest-bound native dispatch."""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, read


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong)
        for name in (
            "total",
            "available",
            "page",
            "available_page",
            "virtual",
            "available_virtual",
            "extended",
        )
    ]


def resources() -> dict[str, int]:
    m = MemoryStatus()
    m.length = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise ctypes.WinError()
    return {"total": m.total, "available": m.available, "logical_cpus": os.cpu_count() or 1}


def load(path: Path, fingerprint: str) -> dict[str, Any]:
    m = read(checked(path, fingerprint))
    if m["protocol"] != "F21_FINITE_SEARCH_01" or m["training_updates"] != 0:
        raise ValueError("unregistered protocol/training dispatch")
    root = Path(m["repository"])
    for name, h in m["source_hashes"].items():
        checked(root / name, h)
    for key in ("primary", "backup"):
        for name, h in m["inputs"].items():
            checked(Path(m[key]) / "inputs" / name, h)
    return m


def command(path: Path, fingerprint: str, *args: str) -> list[str]:
    return [
        r"C:\Python\Python314\python.exe",
        "-X",
        "utf8",
        "-B",
        "-m",
        "finite_search",
        *args,
        "--manifest",
        str(path),
        "--sha256",
        fingerprint,
    ]


def arm_resource_watch(cutoff: float) -> threading.Event:
    """Independent worker deadline and 2GiB working-set guard; no global state changes."""
    stop = threading.Event()

    def monitor() -> None:
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
                (n, ctypes.c_size_t)
                for n in (
                    "peak_rss",
                    "rss",
                    "peak_paged",
                    "paged",
                    "peak_nonpaged",
                    "nonpaged",
                    "page",
                    "peak_page",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        end = time.monotonic() + min(870, cutoff - time.time() - 30)
        while not stop.wait(0.25):
            if time.time() >= cutoff - 30 or time.monotonic() >= end:
                os._exit(124)
            if not query_memory(counters):
                os._exit(126)
            if counters.rss > 2 * 2**30 or resources()["available"] < 4 * 2**30:
                os._exit(127)

    threading.Thread(target=monitor, daemon=True).start()
    return stop


def query_memory(counters: Any) -> bool:
    """Win64 pseudo handles must retain pointer width at both ABI boundaries."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.argtypes = ()
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD)
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    return bool(
        psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    )
