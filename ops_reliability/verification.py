"""Independent receipt recounts and full-host native process exit observations."""

from __future__ import annotations

import ctypes
import hashlib
import os
import struct
import time
from pathlib import Path
from typing import Any

from ops_reliability.assets import verify_inputs, verify_transaction
from ops_reliability.common import BACKUP, EVIDENCE, PRIMARY, read, sha
from ops_reliability.evaluation import rows_from
from ops_reliability.statistics import summarize
from ops_reliability.training import compare_cases, progress


def verify_results(primary: Path = PRIMARY, backup: Path = BACKUP) -> dict[str, Any]:
    verify_inputs(primary, backup)
    results = []
    updates = 0
    for rep in range(3):
        cases = [
            primary / "runs/training" / f"s{rep}_cont",
            primary / "runs/training" / f"s{rep}_clean",
            primary / f"runs/fault_cases/s{rep}/runs/training/s{rep}_fault",
        ]
        results.append(compare_cases(cases, primary, backup))
        for case in cases:
            count, _ = progress(case, primary, backup)
            updates += count
        fault = read(primary / f"runs/fault_cases/s{rep}/runs/fault_result.json")
        if fault["status"] != "PASS" or fault["planned_fault_fixture"] is not True:
            raise ValueError("fault fixture incomplete")
    if updates != 72:
        raise ValueError("72 updates required")
    rows = rows_from(primary, backup)
    keys = {(r["policy"], r["table"], r["seed_index"], r["seat"]) for r in rows}
    if len(keys) != 512:
        raise ValueError("duplicate baseline observation")
    replay = read(primary / "runs/results/replay.json")
    if replay["status"] != "PASS" or replay["games"] != 128:
        raise ValueError("128 action replays required")
    recomputed = summarize(rows)
    if recomputed != read(primary / "runs/results/statistics.json"):
        raise ValueError("independent statistic recomputation differs")
    transactions = []
    for path in sorted((primary / "runs").rglob("receipt.json")):
        item = read(path)
        if set(item) == {"identity", "files"}:
            verify_transaction(path.parent, primary_root=primary, backup_root=backup)
            transactions.append({"path": str(path.relative_to(primary)), "sha256": sha(path)})
    return {
        "status": "PASS",
        "updates": updates,
        "update_samples": updates * 2048,
        "probe_samples": 9 * 2048,
        "baseline_games": len(rows),
        "baseline_transactions": 128,
        "replay_games": 128,
        "recoveries": results,
        "transaction_sha256": transactions,
        "promotion_status": "NOT_AUTHORIZED",
    }


def native_snapshot() -> tuple[dict[int, int], dict[str, Any]]:
    """64-bit SystemProcessInformation, including PID4 and unreadable processes."""
    from scripts import training_process_safety as native

    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("native snapshot layout requires 64-bit Windows")
    library = ctypes.WinDLL("ntdll")
    query = library.NtQuerySystemInformation
    query.argtypes = [
        ctypes.c_ulong,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
    ]
    query.restype = ctypes.c_long
    size = 1 << 20
    while True:
        data = ctypes.create_string_buffer(size)
        used = ctypes.c_ulong()
        status = query(5, data, size, ctypes.byref(used))
        if status == 0:
            break
        if (status & 0xFFFFFFFF) != 0xC0000004 or size >= 32 * 1024 * 1024:
            raise OSError(f"NtQuerySystemInformation failed: {status & 0xFFFFFFFF:08x}")
        size = max(size * 2, int(used.value) + 65536)
    raw = data.raw[: used.value]
    result: dict[int, int] = {}
    offset = 0
    while True:
        if offset + 96 > len(raw):
            raise ValueError("native snapshot record truncated")
        next_offset = struct.unpack_from("<I", raw, offset)[0]
        ticks = struct.unpack_from("<q", raw, offset + 32)[0]
        pid = struct.unpack_from("<Q", raw, offset + 80)[0]
        if pid in result:
            raise ValueError("duplicate native process ID")
        result[pid] = ticks
        if next_offset == 0:
            break
        if next_offset < 96:
            raise ValueError("native process record overlap")
        offset += next_offset
    own = native.identity(os.getpid())
    if 4 not in result or own is None or result.get(own.pid) != own.created_ticks:
        raise ValueError("native layout/PID4/GetProcessTimes cross-check failed")
    return result, {
        "at": time.time(),
        "processes": len(result),
        "system_pid4_visible": True,
        "self_GetProcessTimes_match": True,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
    }


def identities(scopes: tuple[Path, ...] = (EVIDENCE, PRIMARY)) -> set[tuple[int, int]]:
    population: set[tuple[int, int]] = set()
    for scope in scopes:
        for path in scope.rglob("*.json"):
            if path.name not in {"launch.json"} and path.parent.name != "native":
                continue
            row = read(path)
            pid, ticks = row.get("pid"), row.get("created_ticks")
            if type(pid) is int and isinstance(ticks, (int, str)) and not isinstance(ticks, bool):
                population.add((pid, int(ticks)))
    return population


def external_exit(population: set[tuple[int, int]] | None = None) -> dict[str, Any]:
    population = identities() if population is None else population
    first, a = native_snapshot()
    second, b = native_snapshot()
    survivors = []
    counts = []
    for processes in (first, second):
        absent = reused = 0
        for pid, ticks in sorted(population):
            if pid not in processes:
                absent += 1
            elif processes[pid] != ticks:
                reused += 1
            else:
                survivors.append({"pid": pid, "created_ticks": str(ticks)})
        counts.append({"ABSENT": absent, "PID_REUSED": reused})
    return {
        "status": "PASS" if not survivors else "PENDING",
        "registered": len(population),
        "snapshots": [a, b],
        "counts": counts,
        "survivors": survivors,
        "unknown": [],
        "exclusions": [],
    }
