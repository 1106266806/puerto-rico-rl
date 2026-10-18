"""One F45 driver, an independent native guardian and a held-handle terminal observer."""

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

from scripts import training_process_safety as native
from scripts.f38_native_deadline import arm_native_deadline
from scripts.f41_maintenance import _process_handle
from scripts.f45_context import (
    DEADLINE,
    ENGINEERING,
    PROTOCOL,
    RUN_ROOT,
    SCOPE,
    WORKSPACE,
    read,
    window,
)
from scripts.f45_native import clear, probe, register, run_command
from scripts.f45_protocol import agent_configuration, env, publish, sha, state, verify_source
from scripts.training_runtime_safety import ProcessIdentity


def identity_file(path: Path) -> ProcessIdentity:
    r = read(path)
    return ProcessIdentity(int(r["pid"]), int(r["created_ticks"]))


def start_child(mode: str) -> subprocess.Popen[Any]:
    return subprocess.Popen(
        [sys.executable, "-m", "scripts.f45_night", mode],
        cwd=WORKSPACE,
        env=env(),
        stdin=subprocess.DEVNULL,
        stdout=(ENGINEERING / f"{mode}_stdout.log").open("xb"),
        stderr=(ENGINEERING / f"{mode}_stderr.log").open("xb"),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def own_record(name: str, **extra: Any) -> ProcessIdentity:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("own native identity missing")
    register(own, name)
    publish(
        ENGINEERING / f"{name}_native.json",
        {"pid": own.pid, "created_ticks": own.created_ticks, **extra},
    )
    return own


def driver() -> int:
    own = own_record("driver")
    arm_native_deadline(DEADLINE - 60)
    agent_configuration()
    wait = time.time() + 30
    while not (ENGINEERING / "observer_native.json").exists():
        if time.time() >= wait:
            raise RuntimeError("observer failed to bind")
        time.sleep(0.1)
    obs = read(ENGINEERING / "observer_native.json")
    if (
        not obs["holds_driver_handle"]
        or probe(ProcessIdentity(obs["pid"], obs["created_ticks"])) != "MATCHING_ALIVE"
    ):
        raise RuntimeError("independent observer not alive")
    publish(RUN_ROOT / "controller.lock", {"pid": own.pid, "created_ticks": own.created_ticks})
    guard = start_child("guardian")
    try:
        finish = time.time() + 15
        while not (ENGINEERING / "guardian_native.json").exists():
            if time.time() >= finish:
                raise RuntimeError("guardian failed to start")
            time.sleep(0.1)
        if probe(identity_file(ENGINEERING / "guardian_native.json")) != "MATCHING_ALIVE":
            raise RuntimeError("guardian not native alive")
        limits = window()
        stages = [
            ("preflight", limits["engineering_finish_at"]),
            ("source_gate", limits["engineering_finish_at"]),
        ]
        for stage, finish in stages:
            state(stage.upper())
            run_command([sys.executable, "-m", "scripts.f45_run", stage], stage, finish, env())
        for stage, key in (
            ("supplement", "supplement_finish_at"),
            ("pilot", "cal_finish_at"),
            ("cal", "cal_finish_at"),
            ("budget", "cal_finish_at"),
        ):
            state(stage.upper())
            run_command([sys.executable, "-m", "scripts.f45_run", stage], stage, limits[key], env())
        schedule = read(RUN_ROOT / "phase_schedule.json")
        for stage, key in (
            ("train", "train_finish_at"),
            ("dev", "dev_finish_at"),
            ("g5", "g5_finish_at"),
            ("analyze", "numeric_finish_at"),
            ("audit", "audit_finish_at"),
            ("deliver", "delivery_finish_at"),
        ):
            state(stage.upper())
            run_command(
                [sys.executable, "-m", "scripts.f45_run", stage], stage, schedule[key], env()
            )
        publish(
            RUN_ROOT / "final.json",
            {
                "status": "SCIENCE_AND_DELIVERY_COMPLETE_PENDING_NATIVE_EXIT",
                "protocol": PROTOCOL,
                "scope": SCOPE,
                "analysis_result_sha256": sha(RUN_ROOT / "analysis_result.json"),
                "g1_sha256": sha(RUN_ROOT / "validation_g1.json"),
                "g5_sha256": sha(RUN_ROOT / "validation_g5.json"),
                "independent_audit_sha256": sha(RUN_ROOT / "independent_numeric_audit.json"),
                "history_audit_sha256": sha(RUN_ROOT / "history_audit.json"),
                "report_receipt_sha256": sha(RUN_ROOT / "report_receipt.json"),
                "analysis_scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON",
                "candidate_status": "NOT_SELECTED_BY_DESIGN",
                "confirmation_status": "NOT_PLANNED",
                "recommendation_role": "H",
                "default_model": "F21",
                "scientific_evaluation_games": 31360,
                "scientific_evaluation_model_inference_calls": read(RUN_ROOT / "cal_result.json")[
                    "model_inference_calls"
                ]
                + read(RUN_ROOT / "dev_result.json")["model_inference_calls"],
                "extra_shadow_inference": {
                    k: v
                    for k, v in read(RUN_ROOT / "dev_trace_summary.json").items()
                    if k != "analysis_index"
                },
                "scientific_training_samples": 1572864,
                "pilot_samples": 196608,
                "scientific_ppo_updates": 768,
                "pilot_updates": 96,
                "formal_training_status": "COMPLETE",
                "learning_effect_status": "EXPLORATORY_COMPLETE",
                "promotion_status": "NOT_AUTHORIZED",
                "at": time.time(),
            },
        )
        state("DELIVERED_PENDING_EXTERNAL_EXIT")
        publish(ENGINEERING / "driver_result.json", {"status": "PASS", "at": time.time()})
        return 0
    except BaseException as error:
        failure = {
            "status": "ENGINEERING_OR_ANALYSIS_CHECKPOINT",
            "error": str(error),
            "error_type": type(error).__name__,
            "traceback": traceback.format_exc(),
            "at": time.time(),
            "committed_scientific_tasks": len(
                list((RUN_ROOT / "evaluation").glob("*/*/*/seed_*/commit.json"))
            ),
        }
        publish(ENGINEERING / "driver_failure.json", failure)
        state("FAILED_PENDING_SAFE_DELIVERY", error=str(error))
        # Failure delivery is a distinct checkpoint, never a fake complete result.
        try:
            from scripts.f45_run import report

            report("ENGINEERING_CHECKPOINT", str(error))
        except BaseException as delivery_error:
            publish(
                ENGINEERING / "failure_delivery_error.json",
                {
                    "error": str(delivery_error),
                    "traceback": traceback.format_exc(),
                    "at": time.time(),
                },
            )
        return 1
    finally:
        lock = RUN_ROOT / "controller.lock"
        if lock.exists() and read(lock) == {"pid": own.pid, "created_ticks": own.created_ticks}:
            lock.unlink()
        publish(ENGINEERING / "guardian_stop.json", {"at": time.time(), "driver": own.pid})
        guard.wait(timeout=15)
        publish(
            ENGINEERING / "guardian_external_exit.json",
            {
                "pid": guard.pid,
                "held_handle_wait": int(
                    native._kernel().WaitForSingleObject(_process_handle(guard), 0)
                ),
                "returncode": guard.returncode,
                "at": time.time(),
            },
        )


def guardian() -> int:
    own_record("guardian")
    arm_native_deadline(DEADLINE)
    driver_id = identity_file(ENGINEERING / "driver_native.json")
    k = native._kernel()
    handle = k.OpenProcess(0x1000 | 0x100000, False, driver_id.pid)
    if not handle or native._ticks(k, handle) != driver_id.created_ticks:
        raise RuntimeError("guardian driver handle mismatch")
    try:
        while time.time() < DEADLINE - 60:
            if (ENGINEERING / "guardian_stop.json").exists() or k.WaitForSingleObject(
                handle, 0
            ) == 0:
                break
            publish(
                ENGINEERING / "guardian_heartbeat.json",
                {"at": time.time(), "driver_pid": driver_id.pid},
                mutable=True,
            )
            time.sleep(1)
        if not (ENGINEERING / "guardian_stop.json").exists():
            from scripts.f45_native import registered

            own = native.identity(os.getpid())
            observer = (
                identity_file(ENGINEERING / "observer_native.json")
                if (ENGINEERING / "observer_native.json").exists()
                else None
            )
            for item in sorted(registered(), key=lambda i: i.created_ticks, reverse=True):
                if item not in {own, observer} and native.identity(item.pid) == item:
                    native.terminate(item, min(DEADLINE, time.time() + 10))
            publish(
                ENGINEERING / "guardian_intervention.json",
                {"reason": "DRIVER_EXIT_OR_HARD_REAP", "at": time.time()},
            )
        publish(ENGINEERING / "guardian_result.json", {"status": "EXITED", "at": time.time()})
        return 0
    finally:
        k.CloseHandle(handle)


def observer() -> int:
    driver_id = identity_file(ENGINEERING / "driver_native.json")
    k = native._kernel()
    handle = k.OpenProcess(0x1000 | 0x100000, False, driver_id.pid)
    if not handle or native._ticks(k, handle) != driver_id.created_ticks:
        raise RuntimeError("observer driver held handle mismatch")
    own = own_record(
        "observer",
        holds_driver_handle=True,
        driver_pid=driver_id.pid,
        driver_ticks=driver_id.created_ticks,
    )
    arm_native_deadline(DEADLINE - 300)
    try:
        while k.WaitForSingleObject(handle, 1000) == 0x102:
            publish(
                ENGINEERING / "observer_heartbeat.json",
                {
                    "at": time.time(),
                    "driver_pid": driver_id.pid,
                    "driver_ticks": driver_id.created_ticks,
                },
                mutable=True,
            )
        publish(
            ENGINEERING / "driver_external_exit.json",
            {
                "pid": driver_id.pid,
                "created_ticks": driver_id.created_ticks,
                "held_handle_wait": 0,
                "at": time.time(),
            },
        )
        # The bounded postcheck runs after driver and guardian, never self-certifies.
        for _ in range(100):
            if (
                not (ENGINEERING / "guardian_native.json").exists()
                or probe(identity_file(ENGINEERING / "guardian_native.json")) != "MATCHING_ALIVE"
            ):
                break
            time.sleep(0.1)
        if not (RUN_ROOT / "report_receipt.json").exists():
            raise RuntimeError("driver exited without delivery receipt")
        # Snapshot the entire pre-writer population. No descendant exemptions.
        until = min(time.time() + 30, DEADLINE - 300)
        while True:
            try:
                before = clear({own})
                break
            except RuntimeError:
                if time.time() >= until:
                    raise
                time.sleep(0.2)
        publish(ENGINEERING / "pre_postcheck_native_proof.json", before)
        run_command(
            [sys.executable, "-m", "scripts.f45_run", "postcheck"],
            "terminal_postcheck",
            min(time.time() + 900, DEADLINE - 300),
            env(),
        )
        proof = clear({own})
        receipt = read(RUN_ROOT / "delivery_postcheck.json")
        if receipt["status"] != "CONTENT_VERIFIED_PENDING_EXIT":
            raise RuntimeError("terminal writer content receipt differs")
        publish(
            ENGINEERING / "external_postcheck_result.json",
            {
                "status": "PASS",
                "delivery_postcheck_sha256": sha(RUN_ROOT / "delivery_postcheck.json"),
                "postcheck_writer_actually_exited": True,
                "writer": receipt["writer"],
                "native_proof": proof,
                "observer": {"pid": own.pid, "created_ticks": own.created_ticks},
                "requires_external_observer_exit": True,
                "safe_to_sleep": False,
                "at": time.time(),
            },
        )
        return 0
    except BaseException as error:
        publish(
            ENGINEERING / "observer_failure.json",
            {
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
                "at": time.time(),
            },
        )
        return 1
    finally:
        k.CloseHandle(handle)


def launch() -> int:
    agent_configuration()
    verify_source()
    for name in ("driver_native.json", "observer_native.json"):
        if (ENGINEERING / name).exists():
            raise RuntimeError("F45 driver/observer launch already consumed")
    flags = subprocess.CREATE_NO_WINDOW | 0x01000000 | 0x00000200 | 0x00000008
    driver_proc = subprocess.Popen(
        [sys.executable, "-m", "scripts.f45_night", "driver"],
        cwd=WORKSPACE,
        env=env(),
        stdin=subprocess.DEVNULL,
        stdout=(ENGINEERING / "driver_stdout.log").open("xb"),
        stderr=(ENGINEERING / "driver_stderr.log").open("xb"),
        creationflags=flags,
    )
    until = time.time() + 10
    while not (ENGINEERING / "driver_native.json").exists():
        if driver_proc.poll() is not None or time.time() >= until:
            raise RuntimeError("driver launch failed")
        time.sleep(0.1)
    observer_proc = subprocess.Popen(
        [sys.executable, "-m", "scripts.f45_night", "observer"],
        cwd=WORKSPACE,
        env=env(),
        stdin=subprocess.DEVNULL,
        stdout=(ENGINEERING / "observer_stdout.log").open("xb"),
        stderr=(ENGINEERING / "observer_stderr.log").open("xb"),
        creationflags=flags,
    )
    until = time.time() + 20
    while not (ENGINEERING / "guardian_native.json").exists():
        if (
            driver_proc.poll() is not None
            or observer_proc.poll() is not None
            or time.time() >= until
        ):
            raise RuntimeError("driver/observer/guardian did not become ready")
        time.sleep(0.1)
    identities = {
        name: read(ENGINEERING / f"{name}_native.json")
        for name in ("driver", "observer", "guardian")
    }
    publish(
        ENGINEERING / "launch.json",
        {"status": "STARTED", "identities": identities, "at": time.time(), "deadline_at": DEADLINE},
    )
    print(json.dumps(identities))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("launch", "driver", "guardian", "observer"))
    mode = p.parse_args().mode
    return {"launch": launch, "driver": driver, "guardian": guardian, "observer": observer}[mode]()


if __name__ == "__main__":
    raise SystemExit(main())
