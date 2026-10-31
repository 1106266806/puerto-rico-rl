"""Single-owner diagnostic controller; native command Jobs enforce the absolute cutoff."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import register

from scripts.p2_diag import CONDITIONS, CONTROL, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.p2_native import WindowBudget


def resources_ready():
    # Diagnostic-only calibration: 6GiB reserve + 1.38GiB accepted peak + .5GiB,
    # rounded upward to 8GiB. Training retains its separate 10.2GiB requirement.
    return psutil.virtual_memory().available >= 8 * 2**30 and all(
        psutil.disk_usage(drive).free >= reserve * 2**30
        for drive, reserve in [("C:/", 15), ("D:/", 30)]
    )


def wait_resources(budget):
    healthy = 0
    while healthy < 2:
        budget.check()
        healthy = healthy + 1 if resources_ready() else 0
        if healthy < 2:
            time.sleep(30)


def freeze_check(require_admission=True):
    execution = read(CONTROL / "execution.json")
    for name, fingerprint in execution["files"].items():
        checked(ROOT / name, fingerprint)
    ready = read(CONTROL / "qualification_ready.json")
    if ready["execution_sha256"] != sha(CONTROL / "execution.json"):
        raise ValueError("qualification source identity changed")
    if require_admission:
        admission = read(CONTROL / "production_admission.json")
        if (
            admission["status"],
            admission["execution_sha256"],
            admission["qualification_sha256"],
            admission["heartbeat_sha256"],
        ) != (
            "PASS",
            sha(CONTROL / "execution.json"),
            sha(CONTROL / "qualification_ready.json"),
            sha(CONTROL / "heartbeat_trigger.json"),
        ):
            raise ValueError("admission binding mismatch")
    return execution


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", default="revision01")
    parser.add_argument("--parent-closed", type=Path)
    parser.add_argument("--parent-sha")
    args = parser.parse_args()
    if not args.revision.startswith("revision") or not args.revision[8:].isdigit():
        raise ValueError("invalid operational revision")
    scope = CONTROL / "operational" / args.revision
    scope.mkdir(parents=True, exist_ok=False)
    if args.revision != "revision01":
        if args.parent_closed is None or args.parent_sha is None:
            raise ValueError("new revision requires preserved parent terminal")
        checked(args.parent_closed, args.parent_sha)
    m = manifest()
    budget = WindowBudget(m["window"]["compute_end"] - 420)
    freeze_check(require_admission=False)
    lock = CONTROL / "controller.lock"
    with lock.open("x", encoding="utf-8") as stream:
        json.dump(dict(pid=os.getpid(), started=time.time()), stream)
        stream.flush()
        os.fsync(stream.fileno())
    own = register(scope / "controller_scope")
    publish(scope / "controller_identity.json", own)
    os.environ["P2_DIAG_ROOT_PID"] = str(os.getpid())
    os.environ["P2_JOB_ROOT_PID"] = str(os.getpid())
    status = "INCOMPLETE"
    try:
        # Wait for this task's real scheduled identity receipt. No fabricated manual trigger.
        publish(
            scope / "waiting_for_heartbeat.json",
            dict(status="WAITING_REAL_SCHEDULED_TRIGGER", identity=own),
        )
        while (
            not (CONTROL / "heartbeat_trigger.json").exists()
            or not (CONTROL / "production_admission.json").exists()
        ):
            budget.check()
            time.sleep(5)
        trigger = read(CONTROL / "heartbeat_trigger.json")
        if (trigger["manifest_sha256"], trigger["origin"], trigger["model"], trigger["effort"]) != (
            sha(CONTROL / "manifest.json"),
            "scheduled_heartbeat",
            "gpt-6.1-sol",
            "xhigh",
        ):
            raise ValueError("invalid real trigger receipt")
        for condition in CONDITIONS:
            freeze_check()
            wait_resources(budget)
            evidence = scope / "night" / condition
            result = run(
                [sys.executable, "scripts/p2_diag.py", "condition", "--condition", condition],
                evidence,
                m["window"]["compute_end"] - 120,
                max(1, m["window"]["compute_end"] - time.time() - 120),
            )
            publish(evidence / "result.json", result)
            if result["exit_code"] != 0:
                request = CONTROL / "agent_requests" / ("failure_" + uuid.uuid4().hex)
                publish(
                    request / "request.json",
                    dict(
                        condition=condition,
                        result=result,
                        frozen_execution_sha256=sha(CONTROL / "execution.json"),
                        status="PENDING_DIAGNOSIS",
                    ),
                )
                raise RuntimeError("real pending engineering request: " + str(request))
            publish(evidence / "resource_audit.json", audit(evidence))
            publish(
                scope / "events" / f"{condition}.json",
                dict(condition=condition, status="COMPLETE", at=time.time()),
            )
        result = run(
            [sys.executable, "scripts/p2_diag_analysis.py"],
            scope / "night/analysis",
            m["window"]["compute_end"] - 120,
            420,
        )
        if result["exit_code"] != 0:
            raise RuntimeError("complete manifest analysis failed")
        decision = read(Path(m["primary"]) / "analysis/diagnostic.json")
        if decision["gate"]["eligible"]:
            publish(
                CONTROL / "agent_requests/extension/request.json",
                dict(
                    status="PENDING_EXTENSION_QUALIFICATION",
                    diagnostic_sha256=sha(Path(m["primary"]) / "analysis/diagnostic.json"),
                    scope=(
                        "Both arms +64 updates and 384 fixed reassessment after "
                        "full-state migration qualification and budget gate"
                    ),
                ),
            )
            status = "DIAGNOSTIC_COMPLETE_EXTENSION_QUALIFICATION_PENDING"
        else:
            status = "DIAGNOSTIC_COMPLETE_EXTENSION_NOT_ELIGIBLE"
        put(
            m, "control/controller_complete.json", dict(status=status, at=time.time(), identity=own)
        )
    except BaseException as error:
        publish(
            scope / "controller_failure.json",
            dict(error=repr(error), at=time.time(), identity=own),
        )
        raise
    finally:
        publish(scope / "controller_closed.json", dict(status=status, at=time.time(), identity=own))
        lock.unlink()
    print(status, flush=True)


if __name__ == "__main__":
    main()
