"""Reuse the qualified held-handle observer/Job lifecycle for one new production chain."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from f55_continuation import entry as life
from scripts import training_process_safety as nt
from scripts.f55_context import RUN_ROOT, WORKSPACE, read
from scripts.f55_deadline import arm_native_deadline
from scripts.f55_native import probe
from scripts.f55_native import register as global_register
from scripts.f55_protocol import agent_configuration, env, publish, sha
from scripts.training_runtime_safety import ProcessIdentity

from f55_measured_production import policy

runtime: Any = life
SCIENCE = RUN_ROOT
CONTROL = policy.CONTROL
FIXTURE = os.environ.get("F55_PRODUCTION_FIXTURE")
if FIXTURE:
    CONTROL = Path(FIXTURE).resolve()
    if not CONTROL.is_relative_to((policy.CONTROL / "development").resolve()):
        raise ValueError("production fixture escaped engineering scope")
    began = time.time()
    runtime._FIXTURE = str(CONTROL)
    runtime.seconds = float(os.environ.get("F55_PRODUCTION_FIXTURE_SECONDS", "5"))
    if not 1 <= runtime.seconds <= 15:
        raise ValueError("fixture unit duration differs")
    runtime.COMPUTE_END = began + 30
    runtime.DELIVERY_END = began + 45
    runtime.WRITER_END = began + 55
    runtime.OBSERVER_END = began + 65
else:
    runtime._FIXTURE = None
    runtime.COMPUTE_END = policy.WORK_END
    runtime.DELIVERY_END = policy.DELIVERY_END
    runtime.WRITER_END = policy.WRITER_END
    runtime.OBSERVER_END = policy.OBSERVER_END
runtime.ENGINEERING = CONTROL
runtime.RUN_ROOT = CONTROL
runtime.DEVELOPMENT_END = time.time() + 300
runtime.DEADLINE = policy.HARD_END
_original_fixture_driver = runtime.driver
_original_report = runtime.report
_original_postcheck = runtime.postcheck


def register(identity: ProcessIdentity, purpose: str, owner: ProcessIdentity | None = None) -> None:
    global_register(identity, "MEASURED01/" + purpose, owner)
    path = CONTROL / "native" / f"{identity.pid}_{identity.created_ticks}.json"
    row = dict(
        pid=identity.pid,
        created_ticks=identity.created_ticks,
        purpose=purpose,
        owner_pid=owner.pid if owner else None,
        owner_ticks=owner.created_ticks if owner else None,
    )
    try:
        publish(path, row)
    except FileExistsError:
        saved = read(path)
        if (
            type(saved.get("pid")) is not int
            or type(saved.get("created_ticks")) is not int
            or (saved["pid"], saved["created_ticks"]) != (identity.pid, identity.created_ticks)
        ):
            raise ValueError("production registration identity collision") from None


def command(mode: str, *args: str) -> list[str]:
    manifest = Path(os.environ["F55_PRODUCTION_MANIFEST"])
    literal = os.environ["F55_PRODUCTION_SHA256"]
    value = read(manifest)
    if sha(manifest) != literal:
        raise ValueError("production dispatch literal differs")
    boot = WORKSPACE / "f55_measured_production/bootstrap.py"
    if sha(boot) != value["files"]["f55_measured_production/bootstrap.py"]:
        raise ValueError("production bootstrap differs")
    return [sys.executable, "-B", str(boot), str(manifest), literal, mode, *args]


def prelaunch() -> None:
    if FIXTURE:
        CONTROL.mkdir(parents=True, exist_ok=True)
    else:
        agent_configuration()
        policy.authority()
        policy.verify_quota()
        if (SCIENCE / "formal_result.json").exists() or (SCIENCE / "budget.json").exists():
            raise ValueError("formal execution already claimed")
    if (CONTROL / "launch_claim.json").exists():
        raise FileExistsError("production launch already claimed")


def launch() -> int:
    own = nt.identity(os.getpid())
    if own is None:
        raise RuntimeError("launcher identity unavailable")
    register(own, "launcher")
    arm_native_deadline(time.time() + 300)
    prelaunch()
    runtime.clear({own})
    if not FIXTURE:
        policy.make_admission()
    publish(
        CONTROL / "launch_claim.json",
        dict(
            protocol="F55S_MEASURED_PRODUCTION01",
            pid=own.pid,
            created_ticks=own.created_ticks,
            at=time.time(),
            control_sha256=os.environ["F55_PRODUCTION_SHA256"],
            fixture=bool(FIXTURE),
        ),
    )
    flags = subprocess.CREATE_NO_WINDOW | 0x00000200 | 0x00000008
    if not FIXTURE:
        flags |= 0x01000000
    child = runtime.start("observer", flags=flags)
    runtime.wait_file(CONTROL / "guardian_native.json", time.time() + 120)
    roles = {
        name: read(CONTROL / f"{name}_native.json") for name in ("observer", "driver", "guardian")
    }
    if not FIXTURE and (
        child.poll() is not None
        or any(
            probe(ProcessIdentity(r["pid"], r["created_ticks"])) != "MATCHING_ALIVE"
            for r in roles.values()
        )
    ):
        raise RuntimeError("production role failed launch")
    publish(
        CONTROL / "launch.json",
        dict(status="STARTED", identities=roles, fixture=bool(FIXTURE), at=time.time()),
    )
    print(json.dumps(dict(status="STARTED", fixture=bool(FIXTURE))))
    return 0


def deliver(error: str | None = None) -> dict[str, Any]:
    if FIXTURE:
        return dict(_original_report(error))
    policy.authority()
    names = (
        "validation_v1.json",
        "bank_result.json",
        "pilot_result.json",
        "cal_result.json",
        "formal_result.json",
        "dev_result.json",
        "data_integrity.json",
        "validation_v2.json",
        "fixed_replay.json",
        "sealed/statistics.json",
        "independent_numeric_audit.json",
        "history_audit.json",
        "analysis_result.json",
    )
    receipts = {name: sha(SCIENCE / name) for name in names if (SCIENCE / name).is_file()}
    missing = [name for name in names if name not in receipts]
    qualified = (
        not error and not missing and read(SCIENCE / "analysis_result.json")["status"] == "VERIFIED"
    )
    closing: dict[str, Any] = dict(status="UNAVAILABLE_AFTER_NETWORK_CUTOFF")
    from scripts.f55_context import NETWORK_END

    if time.time() < NETWORK_END:
        try:
            from scripts.f55_run import quota_gate

            closing = quota_gate(
                "MEASURED01_closing", min(NETWORK_END, float(runtime.DELIVERY_END))
            )
        except Exception as e:
            closing = dict(status="UNAVAILABLE", error=str(e))
    publish(CONTROL / "closing_quota_result.json", closing)
    number = (
        max(
            int(p.name.split("_")[0])
            for p in (WORKSPACE / "reports").glob("*.md")
            if p.name.split("_")[0].isdigit()
        )
        + 1
    )
    report = (
        WORKSPACE / "reports" / f"{number:03d}_STAGE_F55S_MEASURED_PRODUCTION_OUTCOME_REPORT.md"
    )
    summary = dict(
        protocol="F55S_MEASURED_PRODUCTION01",
        scientific_status="VERIFIED" if qualified else "NOT_ASSESSED",
        error=error,
        missing=missing,
        receipts=receipts,
        core_sha256=policy.CORE,
        control_sha256=os.environ["F55_PRODUCTION_SHA256"],
        deadline_at=policy.HARD_END,
        safe_to_sleep=False,
        promotion_status="NOT_AUTHORIZED",
        interpretation=read(SCIENCE / "analysis_result.json")["statistics"]["interpretation"]
        if qualified
        else None,
        retained_qualification_is_not_new_Q1=True,
        recovery_attempts_inherited=2,
        remaining_repair_attempts=0,
    )
    text = (
        "# F55S measured continuation outcome\n\n"
        "H remains recommended; F21 default; no promotion.\n\n"
    )
    text += (
        "All original failures and qualification receipts remain immutable. "
        "Complete physical native exit requires independent external proof.\n\n"
    )
    fence = chr(96) * 3
    text += (
        fence + "json\n" + json.dumps(summary, ensure_ascii=False, indent=2) + "\n" + fence + "\n"
    )
    with report.open("x", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    result = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(report),
        report_sha256=sha(report),
        scientific_status=summary["scientific_status"],
        receipts=receipts,
        missing=missing,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(CONTROL / "report_receipt.json", result)
    from scripts.f55_native import capture_command

    def git(*args: str) -> str:
        code, out, err = capture_command(["git", *args], 30, env())
        if code:
            raise RuntimeError(err.decode("utf-8", errors="replace"))
        return out.decode("utf-8").strip()

    try:
        if git("branch", "--show-current") != "codex/f55s-independent-migration" or git(
            "diff", "--cached", "--name-only"
        ):
            raise ValueError("report commit Git identity/index differs")
        git("add", "--", str(report.relative_to(WORKSPACE)))
        if git("diff", "--cached", "--name-only") != report.relative_to(WORKSPACE).as_posix():
            raise ValueError("report staged scope differs")
        git("commit", "-m", "docs: record F55 measured continuation outcome")
        publish(
            CONTROL / "report_local_commit.json",
            dict(status="COMMITTED", commit=git("rev-parse", "HEAD")),
        )
    except Exception as e:
        publish(CONTROL / "report_commit_failure.json", dict(error=str(e), at=time.time()))
    return result


def postcheck() -> dict[str, Any]:
    if FIXTURE:
        return dict(_original_postcheck())
    row = read(CONTROL / "report_receipt.json")
    if sha(Path(row["report"])) != row["report_sha256"]:
        raise ValueError("report SHA differs")
    for name, digest in row["receipts"].items():
        if sha(SCIENCE / name) != digest:
            raise ValueError("delivery result SHA differs: " + name)
    result = dict(
        status="CONTENT_VERIFIED_PENDING_EXIT",
        report_receipt_sha256=sha(CONTROL / "report_receipt.json"),
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(CONTROL / "delivery_postcheck.json", result)
    return result


def driver() -> int:
    if FIXTURE:
        return int(_original_fixture_driver())
    own = runtime.own_record("driver")
    arm_native_deadline(float(runtime.WRITER_END))
    policy.authority()
    runtime.wait_file(CONTROL / "observer_native.json", time.time() + 300)
    observer = read(CONTROL / "observer_native.json")
    if (
        not observer.get("holds_driver_handle")
        or probe(runtime.identity_file(CONTROL / "observer_native.json")) != "MATCHING_ALIVE"
    ):
        raise RuntimeError("held observer unavailable")
    publish(CONTROL / "controller.lock", dict(pid=own.pid, created_ticks=own.created_ticks))
    guardian = runtime.start("guardian")
    try:
        runtime.wait_file(CONTROL / "guardian_native.json", time.time() + 300)
        admission = read(CONTROL / "budget.json")
        for name in policy.STAGES:
            policy.remaining_gate(name, admission, time.time())
            runtime.state(name.upper())
            environment = env()
            environment["F55_PHASE_FINISH"] = str(policy.WORK_END)
            runtime.run_command(command("stage", name), name, policy.WORK_END, environment)
        receipt = deliver()
        if receipt["scientific_status"] != "VERIFIED":
            raise ValueError("full scientific delivery incomplete")
        publish(CONTROL / "driver_result.json", dict(status="PASS", at=time.time()))
        runtime.state("DELIVERED_PENDING_EXTERNAL_EXIT")
        return 0
    except BaseException as error:
        failure = dict(
            error=str(error),
            type=type(error).__name__,
            traceback=traceback.format_exc(),
            at=time.time(),
        )
        publish(CONTROL / "driver_failure.json", failure)
        runtime.state("INCOMPLETE_PENDING_SAFE_DELIVERY", error=str(error))
        try:
            if not (CONTROL / "report_receipt.json").exists():
                deliver(str(error))
        except BaseException as e:
            publish(CONTROL / "failure_delivery_error.json", dict(error=str(e), at=time.time()))
        return 1
    finally:
        lock = CONTROL / "controller.lock"
        if lock.exists() and read(lock) == dict(pid=own.pid, created_ticks=own.created_ticks):
            lock.unlink()
        publish(CONTROL / "guardian_stop.json", dict(at=time.time(), driver=own.pid))
        guardian.wait(timeout=15)
        if nt._kernel().WaitForSingleObject(runtime._process_handle(guardian), 0) != 0:
            raise RuntimeError("guardian held exit unknown")
        publish(
            CONTROL / "guardian_external_exit.json",
            dict(
                pid=guardian.pid, returncode=guardian.returncode, held_handle_wait=0, at=time.time()
            ),
        )


runtime.register = register
runtime.command = command
runtime.env = env
runtime.prelaunch = prelaunch
runtime.phase_deadline = lambda stage, fixed: fixed
runtime.report = deliver
runtime.postcheck = postcheck


def main() -> int:
    mode = sys.argv[1]
    if mode == "launch":
        return launch()
    if mode == "driver":
        return driver()
    if mode == "observer":
        return int(runtime.observer())
    if mode == "guardian":
        return int(runtime.guardian())
    if mode == "stage":
        if FIXTURE:
            raise ValueError("engineering cannot enter production")
        own = nt.identity(os.getpid())
        if own is None:
            raise RuntimeError("stage identity unavailable")
        register(own, "stage/" + sys.argv[2])
        arm_native_deadline(policy.WORK_END)
        result = policy.stage(sys.argv[2], policy.WORK_END, runtime.run_command)
        print(json.dumps(dict(status=result["status"], stage=sys.argv[2])))
        return 0
    raise ValueError("unknown mode")


if __name__ == "__main__":
    raise SystemExit(main())
