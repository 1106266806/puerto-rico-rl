"""Native creation-time snapshots and held-handle command jobs for F55."""

from __future__ import annotations

import ctypes
import hashlib
import os
import struct
import subprocess
import time
from ctypes import wintypes as w
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f41_maintenance import JobScope, _Accounting, _process_handle
from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, fs_path, read
from scripts.f55_protocol import publish
from scripts.training_runtime_safety import ProcessIdentity


def decode_snapshot(raw: bytes, address: int) -> dict[int, dict[str, Any]]:
    """Bounds-check the current Windows x64 process header before dereferencing names."""
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("only validated Windows x64 layout is admitted")
    offset = 0
    rows: dict[int, dict[str, Any]] = {}
    while True:
        if offset + 96 > len(raw):
            raise RuntimeError("truncated native process header")
        step = struct.unpack_from("<I", raw, offset)[0]
        created = struct.unpack_from("<q", raw, offset + 32)[0]
        pid, parent = struct.unpack_from("<QQ", raw, offset + 80)
        length = struct.unpack_from("<H", raw, offset + 56)[0]
        pointer = struct.unpack_from("<Q", raw, offset + 64)[0]
        image = ""
        if length:
            if length % 2 or pointer < address or pointer + length > address + len(raw):
                raise RuntimeError("invalid native image bounds")
            image = raw[pointer - address : pointer - address + length].decode("utf-16-le")
        if pid in rows or created < 0:
            raise RuntimeError("duplicate native PID or invalid creation time")
        rows[pid] = {"pid": pid, "created_ticks": created, "parent_pid": parent, "image": image}
        if step == 0:
            return rows
        if step < 96 or step % 8 or offset + step >= len(raw):
            raise RuntimeError("invalid next native process offset")
        offset += step


def snapshot() -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    """Dynamically query the OS; verify the creation-time layout against a held self handle."""
    ntdll = ctypes.WinDLL("ntdll")
    query = ntdll.NtQuerySystemInformation
    query.argtypes = [w.ULONG, w.LPVOID, w.ULONG, ctypes.POINTER(w.ULONG)]
    query.restype = ctypes.c_long
    size = 1 << 20
    for _ in range(8):
        buffer = ctypes.create_string_buffer(size)
        used = w.ULONG()
        status = query(5, buffer, size, ctypes.byref(used)) & 0xFFFFFFFF
        if status == 0xC0000004:
            size = max(size * 2, used.value + 65536)
            if size > 1 << 27:
                raise RuntimeError("native process buffer exceeded bound")
            continue
        if status or used.value > size or used.value < 96:
            raise RuntimeError(f"native process query failed: {status:#x}")
        raw = buffer.raw[: used.value]
        rows = decode_snapshot(raw, ctypes.addressof(buffer))
        own = native.identity(os.getpid())
        if own is None or rows.get(own.pid, {}).get("created_ticks") != own.created_ticks:
            raise RuntimeError("native creation-time layout failed GetProcessTimes cross-check")
        if 4 not in rows or len(rows) < 16:
            raise RuntimeError("native host population unavailable; sandbox view cannot prove exit")
        return rows, {
            "method": "NtQuerySystemInformation_SystemProcessInformation",
            "self_crosscheck_GetProcessTimes": True,
            "host_System_PID4_visible": True,
            "query_status": status,
            "process_count": len(rows),
            "buffer_sha256": hashlib.sha256(raw).hexdigest().upper(),
            "at": time.time(),
        }
    raise RuntimeError("native process query exhausted bounded retries")


def state(expected: ProcessIdentity, rows: dict[int, dict[str, Any]]) -> str:
    current = rows.get(expected.pid)
    if current is None:
        return "ABSENT_NATIVE_SNAPSHOT"
    if current["created_ticks"] != expected.created_ticks:
        return "PID_REUSED_NATIVE_SNAPSHOT"
    return "MATCHING_ALIVE"


def descendants(owner: ProcessIdentity) -> dict[int, ProcessIdentity]:
    """Discover the exact creation-time subtree from one validated full-host snapshot.

    A Job still owns reclamation. The snapshot records each parent edge at one OS
    observation, so unrelated host processes need no individual OpenProcess call.
    The root is additionally checked with GetProcessTimes; an unreadable live
    root fails closed rather than becoming an empty, apparently healthy subtree.
    """
    rows, _ = snapshot()
    if state(owner, rows) != "MATCHING_ALIVE":
        return {}
    if native.identity(owner.pid) != owner:
        current, _ = snapshot()
        if state(owner, current) != "MATCHING_ALIVE":
            return {}  # An independently corroborated ordinary exit, not UNKNOWN.
        raise RuntimeError("live command owner GetProcessTimes identity unavailable")
    selected: dict[int, ProcessIdentity] = {}
    frontier = [owner]
    while frontier:
        parent = frontier.pop()
        for pid, row in rows.items():
            if pid == owner.pid or pid in selected or row["parent_pid"] != parent.pid:
                continue
            child = ProcessIdentity(pid, row["created_ticks"])
            if child.created_ticks < parent.created_ticks:
                continue  # The parent PID was reused after this unrelated child began.
            selected[pid] = child
            frontier.append(child)
    return selected


def register(identity: ProcessIdentity, purpose: str, owner: ProcessIdentity | None = None) -> None:
    from decimal import Decimal

    from scripts.f55_context import T0

    minimum_ticks = int((Decimal(str(T0)) + Decimal(11644473600)) * Decimal(10000000))
    if (
        type(identity.pid) is not int
        or type(identity.created_ticks) is not int
        or identity.created_ticks < minimum_ticks
    ):
        raise RuntimeError("native identity predates immutable F55 start")
    if owner is not None and identity != owner and identity.created_ticks < owner.created_ticks:
        raise RuntimeError("native child predates authenticated owner")
    path = ENGINEERING / "native" / f"{identity.pid}_{identity.created_ticks}.json"
    if path.exists():
        saved = read(path)
        if (saved["pid"], saved["created_ticks"]) != (identity.pid, identity.created_ticks):
            raise RuntimeError("native registration identity collision")
        return
    rows, _ = snapshot()
    observed = rows.get(identity.pid, {})
    value = {
        "image": observed.get("image")
        if observed.get("created_ticks") == identity.created_ticks
        else None,
        "job_owner_pid": owner.pid if owner else None,
        "job_owner_ticks": owner.created_ticks if owner else None,
        "job_membership": "OWNER_RECORDED_NOT_MEMBERSHIP_PROOF"
        if owner
        else "SUPERVISOR_OR_EXTERNAL_WRITER",
        "pid": identity.pid,
        "created_ticks": identity.created_ticks,
        "purpose": purpose,
        "owner_pid": owner.pid if owner else None,
        "owner_ticks": owner.created_ticks if owner else None,
        "registered_at": time.time(),
    }
    try:
        publish(path, value)
    except FileExistsError:
        saved = read(path)
        if (saved["pid"], saved["created_ticks"]) != (identity.pid, identity.created_ticks):
            raise RuntimeError("native registration identity collision") from None


def evidence_files() -> list[Path]:
    paths: list[Path] = []

    def failed(error: OSError) -> None:
        raise RuntimeError("native evidence enumeration unavailable") from error

    scope = (
        WORKSPACE / "runs"
        if ENGINEERING == WORKSPACE / "runs/engineering_validation/stage_f55r_admit_cli_recovery"
        else ENGINEERING
    )
    if scope.exists():
        for folder, _dirs, names in os.walk(fs_path(scope), onerror=failed):
            paths.extend(Path(folder) / name for name in names)
    return paths


def registered() -> set[ProcessIdentity]:
    rows = set()
    for path in evidence_files():
        if path.suffix != ".json" or path.parent.name not in {
            "native",
            "processes",
            "launches",
            "watchdogs",
        }:
            continue
        try:
            row = read(path)
        except (ValueError, OSError) as error:
            raise RuntimeError(f"native registration unavailable/corrupt: {path}") from error
        if row.get("pid") and row.get("created_ticks"):
            if type(row["pid"]) is not int or type(row["created_ticks"]) is not int:
                raise RuntimeError(f"native registration integer identity required: {path}")
            rows.add(ProcessIdentity(int(row["pid"]), int(row["created_ticks"])))
        if row.get("owner_pid") and row.get("owner_ticks"):
            if type(row["owner_pid"]) is not int or type(row["owner_ticks"]) is not int:
                raise RuntimeError(f"native owner integer identity required: {path}")
            rows.add(ProcessIdentity(int(row["owner_pid"]), int(row["owner_ticks"])))
    return rows


def exit_population(
    population: set[ProcessIdentity], allowed: set[ProcessIdentity] | None = None
) -> dict[str, Any]:
    allowed = allowed or set()
    proofs = []
    for _ in range(2):
        rows, evidence = snapshot()
        observed = []
        for expected in sorted(population, key=lambda p: (p.pid, p.created_ticks)):
            status = state(expected, rows)
            if status == "MATCHING_ALIVE" and expected not in allowed:
                raise RuntimeError(f"registered native still alive: {expected}")
            observed.append(
                {
                    "pid": expected.pid,
                    "created_ticks": expected.created_ticks,
                    "state": status,
                    "allowed": expected in allowed,
                }
            )
        proofs.append({"snapshot": evidence, "identities": observed})
        time.sleep(0.1)
    return {
        "status": "PASS",
        "proofs": proofs,
        "registered_count": len(population),
        "survivors": [],
    }


def legacy_exit_proof(
    population: set[ProcessIdentity], allowed: set[ProcessIdentity]
) -> list[dict[str, Any]]:
    from scripts.f55_context import T0

    records = []
    for path in evidence_files():
        if path.suffix != ".json" or path.parent.name not in {
            "native",
            "processes",
            "launches",
            "watchdogs",
        }:
            continue
        row = read(path)
        if row.get("pid") and not row.get("created_ticks"):
            if type(row["pid"]) is not int or type(row.get("created_at")) not in (int, float):
                raise RuntimeError(f"legacy native identity unknown: {path}")
            records.append((path, row))
    proofs = []
    for _ in range(2):
        host, proof = snapshot()
        checked = []
        for path, row in records:
            candidates = [
                p
                for p in population
                if p.pid == row["pid"] and native.unix_time(p) == row["created_at"]
            ]
            actual = host.get(row["pid"])
            if len(candidates) == 1:
                expected = candidates[0]
                status = state(expected, host)
                if status == "MATCHING_ALIVE" and expected not in allowed:
                    raise RuntimeError("legacy corroborated native alive")
                decision = "CORROBORATED_NATIVE_TICKS"
            elif actual is None:
                decision = "ABSENT_FULL_HOST_SNAPSHOT"
            elif native.unix_time(ProcessIdentity(actual["pid"], actual["created_ticks"])) < T0:
                decision = "PREEXISTING_USER_PROCESS_NOT_ATTRIBUTABLE"
            else:
                raise RuntimeError(f"legacy identity requires independent reconciliation: {path}")
            checked.append(
                dict(
                    path=str(path),
                    sha256=__import__("hashlib").sha256(path.read_bytes()).hexdigest().upper(),
                    decision=decision,
                )
            )
        proofs.append(dict(snapshot=proof, records=checked))
        time.sleep(0.1)
    return proofs


def clear(allowed: set[ProcessIdentity] | None = None) -> dict[str, Any]:
    before = registered()
    proof = exit_population(before, allowed)
    proof["legacy_proofs"] = legacy_exit_proof(before, allowed or set())
    if registered() != before:
        raise RuntimeError("native registration changed during exit proof")
    locks = [p for p in evidence_files() if p.name == "controller.lock"]
    if locks or (RUN_ROOT / "controller.lock").exists():
        raise RuntimeError("controller lock remains")
    return proof


def probe(expected: ProcessIdentity) -> str:
    rows, _ = snapshot()
    return state(expected, rows)


def require_supervisors(identities: list[ProcessIdentity]) -> None:
    for expected in identities:
        if probe(expected) != "MATCHING_ALIVE":
            raise RuntimeError("independent supervisor unavailable")


def close_owned_process(job: JobScope, process: Any, finish: float) -> None:
    """Reap a held child even if registration failed before private-Job assignment."""
    try:
        job.close(finish)
    finally:
        if process is not None:
            kernel = native._kernel()
            handle = _process_handle(process)
            observed = kernel.WaitForSingleObject(handle, 0)
            if observed == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            if observed == 0x102:
                terminated = kernel.TerminateProcess(handle, 124)
                error = ctypes.get_last_error()
                milliseconds = max(0, min(5000, int((finish - time.time()) * 1000)))
                observed = kernel.WaitForSingleObject(handle, milliseconds)
                if observed == 0xFFFFFFFF:
                    raise ctypes.WinError(ctypes.get_last_error())
                if observed != 0:
                    if not terminated:
                        raise ctypes.WinError(error)
                    raise TimeoutError("held child did not signal within cleanup deadline")
            elif observed != 0:
                raise RuntimeError("unknown held process wait result")
            process.wait(timeout=0)


def run_command(
    command: list[str],
    label: str,
    finish: float,
    environment: dict[str, str],
    *,
    ready_record: Path | None = None,
    abort_record: Path | None = None,
) -> dict[str, Any]:
    owner = native.identity(os.getpid())
    if owner is None:
        raise RuntimeError("command owner native identity unavailable")
    if time.time() >= finish:
        raise TimeoutError("command deadline before launch")
    if abort_record is not None and abort_record.exists():
        raise RuntimeError("peer failure prevents dispatch")
    directory = ENGINEERING / "commands" / label
    directory.mkdir(parents=True, exist_ok=False)
    started = time.time()
    job = JobScope()
    process = None
    record: dict[str, Any] = {}
    try:
        with (directory / "output.log").open("xb") as stream:
            process = subprocess.Popen(
                command,
                cwd=Path(__file__).resolve().parents[1],
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env=environment,
                creationflags=subprocess.CREATE_NO_WINDOW | 4,
            )
            ticks = native._ticks(native._kernel(), _process_handle(process))
            if ticks is None:
                raise RuntimeError("child held native handle missing")
            child = ProcessIdentity(process.pid, ticks)
            register(child, label, owner)
            publish(
                directory / "launch.json",
                {
                    "pid": child.pid,
                    "created_ticks": child.created_ticks,
                    "command": command,
                    "started_at": started,
                    "deadline_at": finish,
                },
            )
            job.assign_and_resume(process)
            in_job = w.BOOL()
            job.kernel.IsProcessInJob.argtypes = (w.HANDLE, w.HANDLE, ctypes.POINTER(w.BOOL))
            job.kernel.IsProcessInJob.restype = w.BOOL
            if (
                not job.kernel.IsProcessInJob(
                    _process_handle(process), job.handle, ctypes.byref(in_job)
                )
                or not in_job.value
            ):
                raise RuntimeError("held child not in private Job")
            publish(
                directory / "job_assignment.json",
                {
                    "pid": child.pid,
                    "created_ticks": child.created_ticks,
                    "held_handle_IsProcessInJob": True,
                    "assigned_suspended_before_resume": True,
                    "owner_pid": owner.pid,
                    "owner_ticks": owner.created_ticks,
                },
            )
            while process.poll() is None:
                if (
                    ready_record is not None
                    and not ready_record.exists()
                    and time.time() >= started + 300
                ):
                    raise TimeoutError("worker initialization exceeded 300 seconds")
                if abort_record is not None and abort_record.exists():
                    raise RuntimeError("peer task failed; stop current private Job")
                driver_record = ENGINEERING / "driver_native.json"
                if driver_record.exists():
                    driver_row = read(driver_record)
                    if (owner.pid, owner.created_ticks) == (
                        driver_row["pid"],
                        driver_row["created_ticks"],
                    ):
                        supervisors = [
                            read(ENGINEERING / f"{role}_native.json")
                            for role in ("observer", "guardian")
                        ]
                        require_supervisors(
                            [ProcessIdentity(r["pid"], r["created_ticks"]) for r in supervisors]
                        )
                for identity in descendants(child).values():
                    if identity.created_ticks >= child.created_ticks:
                        register(identity, label + "/descendant", child)
                publish(
                    directory / "heartbeat.json",
                    {"at": time.time(), "pid": child.pid, "created_ticks": child.created_ticks},
                    mutable=True,
                )
                if time.time() >= finish:
                    raise TimeoutError("bounded command exceeded deadline")
                time.sleep(0.5)
            if native._kernel().WaitForSingleObject(_process_handle(process), 0) != 0:
                raise RuntimeError("child exit not native-confirmed")
            # Let ordinary controller watchdogs publish their real closure before closing the Job.
            grace = min(time.time() + 10, finish)
            while True:
                accounting = _Accounting()
                if not job.kernel.QueryInformationJobObject(
                    job.handle, 1, ctypes.byref(accounting), ctypes.sizeof(accounting), None
                ):
                    raise ctypes.WinError(ctypes.get_last_error())
                if accounting.active == 0:
                    break
                if time.time() >= grace:
                    raise RuntimeError("normal command left active private-Job descendants")
                time.sleep(0.1)
            record = {
                "command": command,
                "started_at": started,
                "ended_at": time.time(),
                "returncode": process.returncode,
                "exit_kind": "NATIVE_NORMAL_EXIT",
                "pid": child.pid,
                "created_ticks": child.created_ticks,
            }
    except BaseException as error:
        record = {
            "command": command,
            "started_at": started,
            "ended_at": time.time(),
            "exit_kind": "ERROR_OR_UNKNOWN",
            "error_type": type(error).__name__,
            "error": str(error),
        }
        raise
    finally:
        close_owned_process(job, process, time.time() + 10)
        publish(directory / "exit.json", record)
    if record["returncode"]:
        raise RuntimeError(f"ordinary command failure {label}: {record['returncode']}")
    return record


def capture_command(
    command: list[str],
    timeout: float,
    environment: dict[str, str],
    *,
    input_bytes: bytes | None = None,
) -> tuple[int, bytes, bytes]:
    """Bound and register even short-lived Git helpers before their first instruction."""
    import uuid

    from scripts.f55_context import WORKSPACE

    owner = native.identity(os.getpid())
    if owner is None:
        raise RuntimeError("capture owner identity unavailable")
    register(owner, "captured_command_owner")
    if not 0 < timeout <= 120:
        raise ValueError("capture timeout outside bound")
    directory = ENGINEERING / "captured_commands" / uuid.uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    finish = time.time() + timeout
    job = JobScope()
    process = None
    result: dict[str, Any] = dict(status="UNKNOWN", command=command, deadline_at=finish)
    try:
        process = subprocess.Popen(
            command,
            cwd=WORKSPACE,
            env=environment,
            stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW | 4,
        )
        ticks = native._ticks(native._kernel(), _process_handle(process))
        if ticks is None:
            raise RuntimeError("capture held handle identity unknown")
        child = ProcessIdentity(process.pid, ticks)
        register(child, "captured_command", owner)
        publish(
            directory / "launch.json",
            dict(
                pid=child.pid,
                created_ticks=child.created_ticks,
                command=command,
                owner_pid=owner.pid,
                owner_ticks=owner.created_ticks,
            ),
        )
        job.assign_and_resume(process)
        stdout, stderr = process.communicate(input_bytes, timeout=max(0.001, finish - time.time()))
        if native._kernel().WaitForSingleObject(_process_handle(process), 0) != 0:
            raise RuntimeError("capture child exit unknown")
        result = dict(
            status="EXITED",
            returncode=process.returncode,
            pid=child.pid,
            created_ticks=child.created_ticks,
            held_handle_wait=0,
            stdout_sha256=hashlib.sha256(stdout).hexdigest().upper(),
            stderr=stderr.decode("utf-8", errors="replace")[-65536:],
            at=time.time(),
        )
        return process.returncode, stdout, stderr
    except BaseException as error:
        result.update(status="UNAVAILABLE", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        close_owned_process(job, process, time.time() + 10)
        publish(directory / "exit.json", result)
