"""One F55 observer owns the driver's private Job from the first instruction."""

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
from scripts.f41_maintenance import JobScope, _process_handle
from scripts.f55_context import (
    AUDIT_END,
    COMPUTE_END,
    DATA_END,
    DEADLINE,
    DELIVERY_END,
    DEVELOPMENT_END,
    ENGINEERING,
    OBSERVER_END,
    PROTOCOL,
    R1_END,
    R2_END,
    RUN_ROOT,
    STATS_END,
    WORKSPACE,
    WRITER_END,
    read,
)
from scripts.f55_deadline import arm_native_deadline
from scripts.f55_native import clear, close_owned_process, probe, register, registered, run_command
from scripts.f55_protocol import (
    agent_configuration,
    env,
    phase_deadline,
    publish,
    sha,
    state,
    verify_source,
)
from scripts.training_runtime_safety import ProcessIdentity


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
            [sys.executable, "-m", "scripts.f55_night", mode],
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


def driver() -> int:
    own = own_record("driver")
    arm_native_deadline(WRITER_END)
    agent_configuration()
    wait_file(ENGINEERING / "observer_native.json", min(time.time() + 300, DEVELOPMENT_END))
    observer = read(ENGINEERING / "observer_native.json")
    if (
        not observer.get("holds_driver_handle")
        or probe(identity_file(ENGINEERING / "observer_native.json")) != "MATCHING_ALIVE"
    ):
        raise RuntimeError("observer did not bind driver before dispatch")
    publish(RUN_ROOT / "controller.lock", dict(pid=own.pid, created_ticks=own.created_ticks))
    guardian_proc = start("guardian")
    try:
        wait_file(ENGINEERING / "guardian_native.json", time.time() + 300)
        stages = (
            ("v1", R1_END),
            ("bank", DATA_END),
            ("pilot", DATA_END),
            ("cal", DATA_END),
            ("admit", DATA_END),
            ("train", COMPUTE_END),
            ("dev", COMPUTE_END),
            ("v2", R2_END),
            ("replay", COMPUTE_END),
            ("statistics", STATS_END),
            ("audit", AUDIT_END),
            ("deliver", DELIVERY_END),
        )
        for stage, finish in stages:
            if (RUN_ROOT / "budget.json").exists() and read(RUN_ROOT / "budget.json").get("fits"):
                arm_native_deadline(min(WRITER_END, phase_deadline("safety", WRITER_END) - 60))
            if stage != "deliver" and time.time() >= COMPUTE_END:
                raise TimeoutError("F55 compute stop reached")
            finish = phase_deadline(stage, finish)
            environment = env()
            environment["F55_PHASE_FINISH"] = str(finish)
            state(stage.upper())
            run_command(
                [sys.executable, "-m", "scripts.f55_run", stage],
                stage,
                min(finish, COMPUTE_END) if stage != "deliver" else finish,
                environment,
            )
        publish(
            RUN_ROOT / "final.json",
            dict(
                execution_status="QUALIFIED_PENDING_EXTERNAL_EXIT",
                scientific_status="VERIFIED",
                previous_F55_status="INCOMPLETE_ADMIT_CLI_FAILURE_EFFECTS_SEALED",
                promotion_status="NOT_AUTHORIZED",
                safe_to_sleep=False,
                engineering_status="VERIFIED",
                data_integrity_status="VERIFIED",
                interpretation=read(RUN_ROOT / "analysis_result.json")["statistics"][
                    "interpretation"
                ],
                report_receipt_sha256=sha(RUN_ROOT / "report_receipt.json"),
                at=time.time(),
            ),
        )
        state("DELIVERED_PENDING_EXTERNAL_EXIT")
        publish(ENGINEERING / "driver_result.json", dict(status="PASS", at=time.time()))
        return 0
    except BaseException as exc:
        failure = dict(
            error_type=type(exc).__name__,
            error=str(exc),
            traceback=traceback.format_exc(),
            at=time.time(),
        )
        # Minimal standard-library evidence precedes optional imports/Git/report formatting.
        from scripts.f55_delivery import minimal_failure

        if not (ENGINEERING / "delivery/minimal_failure.json").exists():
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
            from scripts.f55_run import report

            if not (RUN_ROOT / "report_receipt.json").exists():
                report(str(exc))
        except BaseException as delivery_error:
            publish(
                ENGINEERING / "failure_delivery_error.json",
                dict(error=str(delivery_error), at=time.time()),
            )
        return 1
    finally:
        lock = RUN_ROOT / "controller.lock"
        if lock.exists() and read(lock) == dict(pid=own.pid, created_ticks=own.created_ticks):
            lock.unlink()
        publish(ENGINEERING / "guardian_stop.json", dict(at=time.time(), driver=own.pid))
        guardian_proc.wait(timeout=15)
        publish(
            ENGINEERING / "guardian_external_exit.json",
            dict(
                pid=guardian_proc.pid,
                held_handle_wait=int(
                    native._kernel().WaitForSingleObject(_process_handle(guardian_proc), 0)
                ),
                returncode=guardian_proc.returncode,
                at=time.time(),
            ),
        )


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
                phase = read(RUN_ROOT / "status.json").get("phase", "").lower()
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
        if not (RUN_ROOT / "report_receipt.json").exists():
            from scripts.f55_run import report

            report("Original driver exited without full content receipt; safety handoff only")
        from scripts.f55_run import postcheck

        postcheck()
        proof = clear({own})
        publish(
            ENGINEERING / "external_postcheck_result.json",
            dict(
                status="PASS",
                native_proof=proof,
                driver_job_exited=True,
                delivery_postcheck_sha256=sha(RUN_ROOT / "delivery_postcheck.json"),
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


def launch() -> int:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("launcher identity unavailable")
    register(own, "launcher")
    arm_native_deadline(min(DEVELOPMENT_END, time.time() + 300))
    if time.time() >= DEVELOPMENT_END:
        raise TimeoutError("V1 launch development cutoff passed")
    agent_configuration()
    verify_source()
    admission = read(RUN_ROOT / "v1_admission.json")
    if not admission["fits"] or time.time() >= admission["finish_at"]:
        raise TimeoutError("F55 V1 admission expired")
    from scripts.f55_protocol import verify_local_commit

    verify_local_commit()
    clear({own})
    publish(
        ENGINEERING / "launch_claim.json",
        dict(
            at=time.time(),
            protocol=PROTOCOL,
            source_sha256=sha(RUN_ROOT / "source_manifest.json"),
            pid=own.pid,
            created_ticks=own.created_ticks,
        ),
    )
    flags = subprocess.CREATE_NO_WINDOW | 0x01000000 | 0x00000200 | 0x00000008
    process = start("observer", flags=flags)
    until = min(time.time() + 300, DEVELOPMENT_END)
    wait_file(ENGINEERING / "guardian_native.json", until)
    roles = {
        role: read(ENGINEERING / f"{role}_native.json")
        for role in ("driver", "observer", "guardian")
    }
    for role in roles:
        if probe(identity_file(ENGINEERING / f"{role}_native.json")) != "MATCHING_ALIVE":
            raise RuntimeError(f"{role} failed launch")
    if process.poll() is not None:
        raise RuntimeError("observer exited during launch")
    publish(
        ENGINEERING / "launch.json",
        dict(status="STARTED", identities=roles, deadline_at=DEADLINE, at=time.time()),
    )
    print(json.dumps(roles))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("launch", "driver", "guardian", "observer"))
    return {"launch": launch, "driver": driver, "guardian": guardian, "observer": observer}[
        parser.parse_args().mode
    ]()


if __name__ == "__main__":
    raise SystemExit(main())
