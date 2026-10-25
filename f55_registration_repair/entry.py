"""One separately qualified continuation controller over the unchanged accepted core."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f41_maintenance import JobScope, _Accounting, _process_handle
from scripts.f55_context import (
    COMPUTE_END,
    DEADLINE,
    DELIVERY_END,
    OBSERVER_END,
    PROTOCOL,
    RUN_ROOT,
    WORKSPACE,
    WRITER_END,
    read,
)
from scripts.f55_context import (
    ENGINEERING as BASE_ENGINEERING,
)
from scripts.f55_deadline import arm_native_deadline
from scripts.f55_native import clear as global_clear
from scripts.f55_native import (
    close_owned_process,
    descendants,
    exit_population,
    probe,
    registered,
    require_supervisors,
)
from scripts.f55_native import register as global_register
from scripts.f55_protocol import env as accepted_env
from scripts.f55_protocol import phase_deadline as accepted_phase_deadline
from scripts.f55_protocol import publish, sha
from scripts.training_runtime_safety import ProcessIdentity

from f55_registration_repair import policy

ENGINEERING = policy.CONTROL
DEVELOPMENT_END = policy.LAUNCH_END
w = wintypes
_FIXTURE = os.environ.get("F55_CONT_FIXTURE")
if _FIXTURE:
    candidate = Path(_FIXTURE).resolve()
    if not candidate.is_relative_to((policy.CONTROL / "development").resolve()):
        raise ValueError("engineering fixture path escaped continuation scope")
    ENGINEERING = candidate
    RUN_ROOT = candidate
    seconds = float(os.environ.get("F55_CONT_FIXTURE_SECONDS", "8"))
    if not 0.5 <= seconds <= 20:
        raise ValueError("engineering fixture deadline outside bound")
    _start = time.time()
    COMPUTE_END = _start + 10 + seconds
    DELIVERY_END = COMPUTE_END + 10
    WRITER_END = COMPUTE_END + 20
    OBSERVER_END = COMPUTE_END + 30
    DEVELOPMENT_END = _start + 60


BOOT_LOADER = (
    "import hashlib,pathlib,sys;"
    "p=pathlib.Path(sys.argv.pop(1));h=sys.argv.pop(1);b=p.read_bytes();"
    "sys.exit(78) if hashlib.sha256(b).hexdigest().upper()!=h else None;"
    "exec(compile(b,str(p),'exec'),{'__name__':'__main__','__file__':str(p)})"
)


def command(mode: str, *arguments: str) -> list[str]:
    manifest = (
        Path(os.environ["F55_CONT_FIXTURE_MANIFEST"])
        if _FIXTURE
        else (policy.CONTROL / "source_manifest.json")
    )
    literal = os.environ["F55_CONT_ENTRY_SHA256"]
    if sha(manifest) != literal:
        raise ValueError("continuation manifest literal differs before dispatch")
    value = read(manifest)
    bootstrap = WORKSPACE / "f55_registration_repair/bootstrap.py"
    expected = value["files"]["f55_registration_repair/bootstrap.py"]
    if sha(bootstrap) != expected:
        raise ValueError("continuation bootstrap source differs before dispatch")
    return [
        sys.executable,
        "-B",
        "-c",
        BOOT_LOADER,
        str(bootstrap),
        expected,
        str(manifest),
        literal,
        mode,
        *arguments,
    ]


def env() -> dict[str, str]:
    return accepted_env()


def phase_deadline(stage: str, fixed: float) -> float:
    return fixed if _FIXTURE else accepted_phase_deadline(stage, fixed)


def register(identity: ProcessIdentity, purpose: str, owner: ProcessIdentity | None = None) -> None:
    """Publish once; accept a concurrent winner only for the exact native identity."""
    global_register(identity, "REGFIX01/" + purpose, owner)
    path = ENGINEERING / "native" / f"{identity.pid}_{identity.created_ticks}.json"
    if not path.exists():
        try:
            publish(
                path,
                dict(
                    pid=identity.pid,
                    created_ticks=identity.created_ticks,
                    purpose=purpose,
                    owner_pid=owner.pid if owner else None,
                    owner_ticks=owner.created_ticks if owner else None,
                ),
            )
        except FileExistsError:
            pass  # Another registrar won exclusive publication; authenticate its bytes below.
    saved = read(path)
    if (
        type(saved.get("pid")) is not int
        or type(saved.get("created_ticks")) is not int
        or (saved["pid"], saved["created_ticks"]) != (identity.pid, identity.created_ticks)
    ):
        raise RuntimeError("local native registration identity collision")


def clear(allowed: set[ProcessIdentity] | None = None) -> dict[str, Any]:
    if not _FIXTURE:
        return global_clear(allowed)
    population = {
        ProcessIdentity(v["pid"], v["created_ticks"])
        for p in (ENGINEERING / "native").glob("*.json")
        for v in [read(p)]
    }
    proof = exit_population(population, allowed)
    if (RUN_ROOT / "controller.lock").exists():
        raise RuntimeError("engineering fixture controller lock remains")
    return {**proof, "scope": "ENGINEERING_ONLY_NOT_SCIENTIFIC_EXIT"}


def state(phase: str, **extra: Any) -> None:
    publish(ENGINEERING / "status.json", dict(phase=phase, at=time.time(), **extra), mutable=True)


def report(error: str | None = None) -> dict[str, Any]:
    if not _FIXTURE:
        return policy.deliver(error)
    result = dict(
        status="ENGINEERING_CONTENT_DELIVERED",
        scientific_samples=0,
        error=error,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(ENGINEERING / "report_receipt.json", result)
    return result


def postcheck() -> dict[str, Any]:
    if not _FIXTURE:
        return policy.postcheck()
    read(ENGINEERING / "report_receipt.json")
    value = dict(status="ENGINEERING_CONTENT_VERIFIED", scientific_samples=0, safe_to_sleep=False)
    publish(ENGINEERING / "delivery_postcheck.json", value)
    return value


def prelaunch() -> None:
    if _FIXTURE:
        ENGINEERING.mkdir(parents=True, exist_ok=True)
        return
    policy.verify_extension()
    request = read(BASE_ENGINEERING / "quota_requests/CONT01_launch.json")
    value = read(BASE_ENGINEERING / "quota_observations/CONT01_launch.json")
    policy.validate_observation(request, value, time.time())
    if request["entry_source_sha256"] != sha(ENGINEERING / "source_manifest.json"):
        raise ValueError("launch observation belongs to another entry")
    policy.schedule(time.time())
    absent = (
        "pilot_cal_schedule.json",
        "bank_result.json",
        "pilot_result.json",
        "cal_result.json",
        "budget.json",
        "formal_admission.json",
        "formal_result.json",
        "validation_v2.json",
    )
    if any((RUN_ROOT / n).exists() for n in absent):
        raise ValueError("continuation refuses a previously started scientific stage")
    old = read(BASE_ENGINEERING / "driver_external_exit.json")
    if old["held_handle_wait"] != 0 or old["private_job_all_exited"] is not True:
        raise ValueError("closed driver private Job exit not proven")
    if (ENGINEERING / "launch_claim.json").exists():
        raise FileExistsError("CONT01 launch has already been claimed")


def identity_file(path: Path) -> ProcessIdentity:
    value = read(path)
    return ProcessIdentity(value["pid"], value["created_ticks"])


def own_record(name: str, **extra: Any) -> ProcessIdentity:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("native own identity unavailable")
    register(own, name)
    publish(
        ENGINEERING / f"{name}_native.json",
        dict(pid=own.pid, created_ticks=own.created_ticks, **extra),
    )
    return own


def start(mode: str, *, flags: int = subprocess.CREATE_NO_WINDOW) -> subprocess.Popen[Any]:
    with (
        (ENGINEERING / f"{mode}_stdout.log").open("xb") as out,
        (ENGINEERING / f"{mode}_stderr.log").open("xb") as err,
    ):
        return subprocess.Popen(
            command(mode),
            cwd=WORKSPACE,
            env=env(),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            creationflags=flags,
        )


def authenticated_handle(identity: ProcessIdentity, access: int = 0x1000 | 0x100000) -> Any:
    kernel = native._kernel()
    handle = kernel.OpenProcess(access, False, identity.pid)
    if not handle:
        raise RuntimeError("native handle unavailable")
    if native._ticks(kernel, handle) != identity.created_ticks:
        kernel.CloseHandle(handle)
        raise RuntimeError("native creation ticks mismatch")
    return handle


def wait_file(path: Path, finish: float) -> None:
    while not path.exists():
        if time.time() >= finish:
            raise TimeoutError(f"initialization deadline: {path.name}")
        time.sleep(0.1)


def guardian() -> int:
    own = own_record("guardian")
    arm_native_deadline(WRITER_END)
    driver_id = identity_file(ENGINEERING / "driver_native.json")
    handle = authenticated_handle(driver_id)
    kernel = native._kernel()
    try:
        while time.time() < phase_deadline("deliver", DELIVERY_END):
            if (RUN_ROOT / "budget.json").exists() and read(RUN_ROOT / "budget.json").get("fits"):
                arm_native_deadline(min(WRITER_END, phase_deadline("safety", WRITER_END) - 60))
            if (ENGINEERING / "guardian_stop.json").exists() or kernel.WaitForSingleObject(
                handle, 0
            ) == 0:
                break
            publish(
                ENGINEERING / "guardian_heartbeat.json",
                dict(at=time.time(), driver=driver_id.pid),
                mutable=True,
            )
            time.sleep(0.5)
        if not (ENGINEERING / "guardian_stop.json").exists():
            observer = identity_file(ENGINEERING / "observer_native.json")
            for identity in sorted(registered(), key=lambda p: p.created_ticks, reverse=True):
                if identity not in {own, observer} and probe(identity) == "MATCHING_ALIVE":
                    native.terminate(identity, min(WRITER_END, time.time() + 5))
            publish(
                ENGINEERING / "guardian_intervention.json",
                dict(reason="DRIVER_EXIT_OR_HARD_REAP", at=time.time()),
            )
        return 0
    finally:
        kernel.CloseHandle(handle)


def observer() -> int:
    arm_native_deadline(OBSERVER_END)
    job = JobScope()
    process = None
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("observer identity missing")
    register(own, "observer")
    interrupted = False
    closed = False
    try:
        process = start("driver", flags=subprocess.CREATE_NO_WINDOW | 4)
        ticks = native._ticks(native._kernel(), _process_handle(process))
        if ticks is None:
            raise RuntimeError("suspended driver held handle unavailable")
        driver_id = ProcessIdentity(process.pid, ticks)
        register(driver_id, "driver_at_suspended_launch", own)
        own_record(
            "observer",
            holds_driver_handle=True,
            driver_pid=driver_id.pid,
            driver_ticks=driver_id.created_ticks,
            owns_private_job=True,
        )
        job.assign_and_resume(process)
        member = wintypes.BOOL()
        job.kernel.IsProcessInJob.argtypes = (
            wintypes.HANDLE,
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.BOOL),
        )
        job.kernel.IsProcessInJob.restype = wintypes.BOOL
        if (
            not job.kernel.IsProcessInJob(
                _process_handle(process), job.handle, ctypes.byref(member)
            )
            or not member.value
        ):
            raise RuntimeError("driver private Job membership unverified")
        publish(
            ENGINEERING / "root_job_binding.json",
            dict(
                observer_pid=own.pid,
                observer_ticks=own.created_ticks,
                driver_pid=driver_id.pid,
                driver_ticks=driver_id.created_ticks,
                assigned_suspended_before_resume=True,
                held_handle_IsProcessInJob=True,
                kill_on_close=True,
                at=time.time(),
            ),
        )
        while process.poll() is None:
            if (RUN_ROOT / "budget.json").exists() and read(RUN_ROOT / "budget.json").get("fits"):
                arm_native_deadline(phase_deadline("safety", OBSERVER_END))
            for identity in native.descendants(driver_id).values():
                if identity.created_ticks >= driver_id.created_ticks:
                    register(identity, "root_job_descendant", driver_id)
            if time.time() >= phase_deadline("deliver", DELIVERY_END):
                job.close(min(phase_deadline("safety", WRITER_END), time.time() + 15))
                closed = True
                process.wait(timeout=5)
                break
            if time.time() >= COMPUTE_END and not interrupted:
                # Only terminate the authenticated active top-level compute phase;
                # the original driver remains able to run its failure delivery.
                phase = read(ENGINEERING / "status.json").get("phase", "").lower()
                if phase in {
                    "v1",
                    "admit",
                    "bank",
                    "pilot",
                    "cal",
                    "train",
                    "dev",
                    "replay",
                    "v2",
                    "statistics",
                    "audit",
                    "release",
                }:
                    launch = ENGINEERING / "commands" / phase / "launch.json"
                    if launch.exists():
                        target = identity_file(launch)
                        if probe(target) == "MATCHING_ALIVE":
                            native.terminate(target, min(DELIVERY_END, time.time() + 5))
                            publish(
                                ENGINEERING / "compute_stop_intervention.json",
                                dict(
                                    phase=phase,
                                    pid=target.pid,
                                    created_ticks=target.created_ticks,
                                    at=time.time(),
                                ),
                            )
                            interrupted = True
            publish(
                ENGINEERING / "observer_heartbeat.json",
                dict(at=time.time(), driver_pid=driver_id.pid),
                mutable=True,
            )
            time.sleep(0.5)
        if native._kernel().WaitForSingleObject(_process_handle(process), 0) != 0:
            raise RuntimeError("driver exit not confirmed by held handle")
        if not closed:
            job.close(min(WRITER_END, time.time() + 15))
            closed = True
        publish(
            ENGINEERING / "driver_external_exit.json",
            dict(
                pid=driver_id.pid,
                created_ticks=driver_id.created_ticks,
                held_handle_wait=0,
                private_job_all_exited=True,
                returncode=process.returncode,
                at=time.time(),
            ),
        )
        # Remove only this dead driver's own lock, retaining its content as evidence.
        lock = RUN_ROOT / "controller.lock"
        if lock.exists():
            value = read(lock)
            if value != dict(pid=driver_id.pid, created_ticks=driver_id.created_ticks):
                raise RuntimeError("unknown controller lock owner")
            publish(ENGINEERING / "reaped_driver_lock.json", dict(original=value, at=time.time()))
            lock.unlink()
        launch_record = read(ENGINEERING / "launch_claim.json")
        launcher = ProcessIdentity(launch_record["pid"], launch_record["created_ticks"])
        launch_finish = min(float(launch_record["at"]) + 310, OBSERVER_END)
        while probe(launcher) == "MATCHING_ALIVE":
            if time.time() >= launch_finish:
                raise TimeoutError("launcher did not exit within its native deadline")
            time.sleep(0.1)
        before = clear({own})
        publish(ENGINEERING / "pre_postcheck_native_proof.json", before)
        if not (ENGINEERING / "report_receipt.json").exists():
            report("Original driver exited without full content receipt; safety handoff only")

        postcheck()
        proof = clear({own})
        publish(
            ENGINEERING / "external_postcheck_result.json",
            dict(
                status="PASS",
                native_proof=proof,
                driver_job_exited=True,
                delivery_postcheck_sha256=sha(ENGINEERING / "delivery_postcheck.json"),
                observer=dict(pid=own.pid, created_ticks=own.created_ticks),
                requires_external_observer_exit=True,
                safe_to_sleep=False,
                at=time.time(),
            ),
        )
        return 0
    except BaseException as exc:
        from scripts.f55_delivery import atomic_once

        atomic_once(
            ENGINEERING / "observer_failure.json",
            dict(
                error_type=type(exc).__name__,
                error=str(exc),
                traceback=traceback.format_exc(),
                safe_to_sleep=False,
                at=time.time(),
            ),
        )
        return 1
    finally:
        if not closed:
            close_owned_process(job, process, min(OBSERVER_END, time.time() + 15))
        elif process is not None:
            process.wait(timeout=5)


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


def driver() -> int:
    own = own_record("driver")
    arm_native_deadline(WRITER_END)
    if not _FIXTURE:
        policy.verify_extension()
    wait_file(ENGINEERING / "observer_native.json", min(time.time() + 300, DEVELOPMENT_END))
    observer = read(ENGINEERING / "observer_native.json")
    if (
        not observer.get("holds_driver_handle")
        or probe(identity_file(ENGINEERING / "observer_native.json")) != "MATCHING_ALIVE"
    ):
        raise RuntimeError("new observer did not bind held driver before dispatch")
    publish(RUN_ROOT / "controller.lock", dict(pid=own.pid, created_ticks=own.created_ticks))
    guardian_proc = start("guardian")
    try:
        wait_file(ENGINEERING / "guardian_native.json", time.time() + 300)
        if _FIXTURE:
            case = os.environ.get("F55_CONT_CASE", "normal")
            if case == "foreign":
                original = read(ENGINEERING / "guardian_native.json")
                publish(ENGINEERING / "original_guardian_native.json", original)
                changed = dict(original, created_ticks=original["created_ticks"] + 1)
                publish(ENGINEERING / "guardian_native.json", changed, mutable=True)
            code = {
                "foreign": "import time;time.sleep(0.1)",
                "normal": "import time;time.sleep(0.1)",
                "failure": "raise SystemExit(7)",
                "hang": "import time;time.sleep(60)",
            }[case]
            state("BANK")
            run_command(
                [sys.executable, "-B", "-c", code],
                "fixture",
                min(time.time() + seconds, COMPUTE_END),
                env(),
            )
        else:
            for stage in policy.STAGES:
                policy.verify_extension()
                if time.time() >= COMPUTE_END:
                    raise TimeoutError("immutable compute stop reached")
                if stage in {"bank", "pilot", "cal"}:
                    finish = read(RUN_ROOT / "pilot_cal_schedule.json")[stage + "_finish_at"]
                elif stage == "admit":
                    finish = policy.DATA_END
                else:
                    finish = phase_deadline(stage, COMPUTE_END)
                if (RUN_ROOT / "budget.json").exists():
                    value = read(RUN_ROOT / "budget.json")
                    if value.get("fits"):
                        arm_native_deadline(min(WRITER_END, value["leases"]["safety"] - 60))
                state(stage.upper())
                environment = env()
                environment["F55_PHASE_FINISH"] = str(finish)
                run_command(
                    command("stage", stage),
                    stage,
                    finish,
                    environment,
                )
        receipt = report()
        if not _FIXTURE and receipt["scientific_status"] != "VERIFIED":
            raise RuntimeError("complete scientific delivery was not qualified")
        publish(ENGINEERING / "driver_result.json", dict(status="PASS", at=time.time()))
        state("DELIVERED_PENDING_EXTERNAL_EXIT")
        return 0
    except BaseException as exc:
        failure = dict(
            error_type=type(exc).__name__,
            error=str(exc),
            traceback=traceback.format_exc(),
            at=time.time(),
        )
        from scripts.f55_delivery import minimal_failure

        minimal_failure(
            ENGINEERING / "delivery",
            failure=failure,
            deadline=DEADLINE,
            receipts={},
            missing=["QUALIFIED_AND_EXTERNAL_EXIT"],
        )
        publish(ENGINEERING / "driver_failure.json", failure)
        state("INCOMPLETE_PENDING_SAFE_DELIVERY", error=str(exc))
        try:
            if not (ENGINEERING / "report_receipt.json").exists():
                report(str(exc))
        except BaseException as error:
            publish(
                ENGINEERING / "failure_delivery_error.json",
                dict(error_type=type(error).__name__, error=str(error), at=time.time()),
            )
        return 1
    finally:
        lock = RUN_ROOT / "controller.lock"
        if lock.exists() and read(lock) == dict(pid=own.pid, created_ticks=own.created_ticks):
            lock.unlink()
        publish(ENGINEERING / "guardian_stop.json", dict(at=time.time(), driver=own.pid))
        guardian_proc.wait(timeout=15)
        held = int(native._kernel().WaitForSingleObject(_process_handle(guardian_proc), 0))
        if held != 0:
            raise RuntimeError("new guardian held-handle exit not proven")
        publish(
            ENGINEERING / "guardian_external_exit.json",
            dict(
                pid=guardian_proc.pid,
                held_handle_wait=held,
                returncode=guardian_proc.returncode,
                at=time.time(),
            ),
        )


def launch() -> int:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("continuation launcher identity missing")
    register(own, "launcher")
    arm_native_deadline(min(DEVELOPMENT_END, time.time() + 300))
    prelaunch()
    clear({own})
    if not _FIXTURE:
        publish(RUN_ROOT / "pilot_cal_schedule.json", policy.schedule(time.time()))
    publish(
        ENGINEERING / "launch_claim.json",
        dict(
            at=time.time(),
            protocol=PROTOCOL,
            continuation="CONT01",
            source_sha256=policy.CORE_SHA,
            pid=own.pid,
            created_ticks=own.created_ticks,
            entry_source_sha256=sha(ENGINEERING / "source_manifest.json")
            if not _FIXTURE
            else "ENGINEERING_ONLY",
        ),
    )
    flags = subprocess.CREATE_NO_WINDOW | 0x00000200 | 0x00000008
    # The engineering pytest already owns an outer non-breakaway Job.
    # The production observer must outlive the launcher tool's Job.
    if not _FIXTURE:
        flags |= 0x01000000
    process = start("observer", flags=flags)
    until = min(time.time() + 300, DEVELOPMENT_END)
    wait_file(ENGINEERING / "guardian_native.json", until)
    roles = {
        role: read(ENGINEERING / f"{role}_native.json")
        for role in ("driver", "observer", "guardian")
    }
    for role in roles:
        if probe(identity_file(ENGINEERING / f"{role}_native.json")) != "MATCHING_ALIVE":
            if not _FIXTURE:
                raise RuntimeError(f"new {role} failed launch")
    if process.poll() is not None and not _FIXTURE:
        raise RuntimeError("new observer exited during launch")
    publish(
        ENGINEERING / "launch.json",
        dict(
            status="STARTED",
            identities=roles,
            deadline_at=DEADLINE,
            continuation="CONT01",
            at=time.time(),
        ),
    )
    print(json.dumps({"status": "STARTED", "fixture": bool(_FIXTURE)}, ensure_ascii=True))
    return 0


def stage_main(name: str) -> int:
    if _FIXTURE or name not in policy.STAGES:
        raise ValueError("engineering fixture cannot enter scientific stages")
    policy.verify_extension()
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("stage native identity unknown")
    register(own, "stage/" + name)
    finish = float(os.environ["F55_PHASE_FINISH"])
    arm_native_deadline(finish)
    result = policy.stage(name, finish, run_command)
    print(json.dumps(dict(stage=name, status=result["status"])))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("launch", "driver", "observer", "guardian", "stage", "request")
    )
    parser.add_argument("stage", nargs="?")
    args = parser.parse_args()
    if not _FIXTURE:
        raise PermissionError("repair assessment only; scientific launch is not authorized")
    if args.mode == "stage":
        return stage_main(args.stage or "")
    if args.mode == "request":
        if _FIXTURE:
            raise ValueError("engineering cannot request a scientific launch")
        own_record("launch_request")
        arm_native_deadline(min(time.time() + 120, DEVELOPMENT_END))
        print(json.dumps(policy.request_launch()))
        return 0
    return {"launch": launch, "driver": driver, "observer": observer, "guardian": guardian}[
        args.mode
    ]()


if __name__ == "__main__":
    raise SystemExit(main())
