"""Single native controller, shared bounded runner, and explicit scientific gates."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import publish, read, sha
from experiment_ops.native import controller_lock, register
from experiment_ops.revision import actual_context
from f21_mixed_repair_continuation.native_bound import CompleteJob, run

from finite_search.runtime import command, resources


def event(m: dict[str, Any], status: str, **extra: Any) -> None:
    publish(
        Path(m["evidence"]) / "events" / f"{time.time_ns()}.json",
        {"status": status, "at": time.time(), **extra},
    )
    root = Path(m["evidence"])
    temporary = root / f"control_index.{os.getpid()}.pending"
    import json

    temporary.write_text(
        json.dumps(
            {
                "protocol": m["protocol"],
                "status": "FORMAL_RUNNING",
                "phase": status,
                "manifest": str(root / "manifest.json"),
                "sha256": sha(root / "manifest.json"),
                "window": m["window"],
                "updated_at": time.time(),
                "launch_claim": str(root / "launch_claim.json"),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    os.replace(temporary, root / "control_index.json")


def preflight(m: dict[str, Any]) -> dict[str, Any]:
    context = actual_context()
    if time.time() + 930 >= m["window"]["compute_end"]:
        raise ValueError("unit maximum/save/reclaim cannot fit")
    r = resources()
    if r["available"] < 6 * 2**30:
        raise ValueError("one worker plus 4GiB system reserve unavailable")
    for key in ("primary", "backup"):
        if shutil.disk_usage(m[key]).free < 12 * 2**30:
            raise ValueError("input/output budget and 10GiB reserve unavailable")
    for name, h in m["source_hashes"].items():
        blob = subprocess.check_output(
            ["git", "show", m["local_commit"] + ":" + name], cwd=m["repository"], timeout=30
        )
        import hashlib

        if hashlib.sha256(blob).hexdigest() != h:
            raise ValueError("frozen source differs from local Git object")
    return {
        "status": "CANDIDATE_PASS",
        "context": context,
        "resources": r,
        "compute_workers": 1,
        "shared_resource_policy": "one worker leaves one slot for other chat",
    }


def unit(m: dict[str, Any], path: Path, fingerprint: str, kind: str, *args: str) -> None:
    if time.time() + 930 >= m["window"]["compute_end"]:
        raise TimeoutError("no complete unit lease")
    result = run(
        command(path, fingerprint, "_worker", "--kind", kind, *args),
        Path(m["repository"]),
        Path(m["evidence"]) / "commands",
        m["window"]["compute_end"] - 30,
        900,
    )
    event(m, "UNIT_FINISHED", kind=kind, args=args, result=result)
    if result["exit_code"] != 0:
        # Never automatically re-run unknown computation. Real evidence remains
        # available for main-agent isolation/revision, with inherited repair history.
        directory = Path(m["evidence"]) / "requests" / f"{time.time_ns()}"
        publish(
            directory / "request.json",
            {
                "impact": "UNKNOWN_PRESERVE",
                "failed": result,
                "kind": kind,
                "args": args,
                "controller": m["evidence"],
                "inherited_history": m["engineering_history"],
                "allow_hot_edit": False,
            },
        )
        raise ValueError("dependent dispatch preserved; real main-agent diagnosis required")


def qualification(m: dict[str, Any], path: Path, fingerprint: str) -> dict[str, Any]:
    preflight(m)
    q = Path(m["evidence"]) / "qualification.json"
    if q.exists():
        return read(q)
    checks = read(Path(m["engineering_checks"]))
    if checks["status"] != "PASS" or checks["source_hashes"] != m["source_hashes"]:
        raise ValueError("same-source engineering qualification absent")
    unit(m, path, fingerprint, "assets")
    result = {
        "status": "PASS",
        "source_hashes": m["source_hashes"],
        "inputs": m["inputs"],
        "manifest_sha256": fingerprint,
        "inherited_native_checks": m["native_qualification"],
        "new_checks": m["engineering_checks"],
        "production_admitted": False,
    }
    publish(q, result)
    return result


def launch(m: dict[str, Any], path: Path, fingerprint: str) -> dict[str, Any]:
    preflight(m)
    root = Path(m["evidence"])
    if read(root / "qualification.json")["manifest_sha256"] != fingerprint:
        raise ValueError("qualification binding differs")
    if not read(root / "heartbeat/qualification.json")["scheduled_trigger_verified"]:
        raise ValueError("first actual heartbeat not verified")
    proof = read(root / "prelaunch_external_exit.json")
    if proof["status"] != "PASS" or proof["survivors"] or proof["unknown"]:
        raise ValueError("external native prelaunch proof absent")
    claim = root / "launch_claim.json"
    if claim.exists():
        raise ValueError("terminal/claimed execution cannot restart")
    publish(
        claim,
        {
            "identity": register(root / "launch"),
            "manifest": str(path),
            "sha256": fingerprint,
            "at": time.time(),
        },
    )
    result = envelope(m, path, fingerprint)
    publish(root / "driver_external_exit.json", result)
    return {"status": "COMPLETE" if result["exit_code"] == 0 else "INCOMPLETE", "result": result}


def envelope(m: dict[str, Any], path: Path, fingerprint: str) -> dict[str, Any]:
    """Long-lived observer has an absolute boundary; compute units stay <=900s."""
    from scripts import training_process_safety as process

    root = Path(m["evidence"]) / "driver_envelope"
    register(root)
    end = m["window"]["writer_end"]
    monotonic_end = time.monotonic() + end - time.time()
    initial_wall, initial_mono = time.time(), time.monotonic()
    last_supervision_record = 0.0
    root.mkdir(parents=True, exist_ok=True)
    job = CompleteJob()
    child = None
    error = None
    code = None
    try:
        with (root / "stdout.log").open("xb") as out, (root / "stderr.log").open("xb") as err:
            child = subprocess.Popen(
                command(path, fingerprint, "_driver"),
                cwd=m["repository"],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x08000004,
            )
            identity = process.identity(child.pid)
            if identity is None:
                raise ValueError("suspended driver identity unavailable")
            publish(
                root / "launch.json",
                {"pid": child.pid, "created_ticks": str(identity.created_ticks), "cutoff": end},
            )
            job.resume(child)
            while child.poll() is None:
                for pid in job.pids():
                    item = process.identity(pid)
                    if item:
                        target = root / "native" / f"{item.pid}_{item.created_ticks}.json"
                        if not target.exists():
                            publish(
                                target, {"pid": item.pid, "created_ticks": str(item.created_ticks)}
                            )
                if time.time() >= end or time.monotonic() >= monotonic_end:
                    raise TimeoutError("absolute writer deadline")
                if abs((time.time() - initial_wall) - (time.monotonic() - initial_mono)) > 60:
                    raise TimeoutError("clock discontinuity; preserve")
                if time.monotonic() - last_supervision_record >= 60:
                    supervision(m, initial_wall)
                    last_supervision_record = time.monotonic()
                time.sleep(0.1)
            code = child.returncode
    except BaseException as exc:
        error = repr(exc)
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=3)
    result = {
        "exit_code": code,
        "error": error,
        "all_job_processes_exited": True,
        "at": time.time(),
    }
    publish(root / "closed.json", result)
    return result


def supervision(m: dict[str, Any], started: float) -> dict[str, Any]:
    root = Path(m["evidence"])
    successes = sorted((root / "heartbeat/success").glob("*.json"))
    latest = read(successes[-1])["at"] if successes else started
    age = max(0, time.time() - latest)
    row = {
        "at": time.time(),
        "age_seconds": age,
        "status": "LOST" if age > 3600 else "RISK" if age > 1800 else "CURRENT",
        "notification_delivery": "NOT_INDEPENDENTLY_VERIFIED",
    }
    publish(root / "supervision" / f"{time.time_ns()}.json", row)
    return row


def driver(m: dict[str, Any], path: Path, fingerprint: str) -> dict[str, Any]:
    from finite_search.work import TABLES, existing, required

    root = Path(m["evidence"])
    with controller_lock(root / "controller"):
        if (root / "driver_result.json").exists():
            raise ValueError("terminal driver cannot restart")
        event(m, "DEV_RUNNING")
        for name in m["models"]:
            for table in TABLES:
                for index in range(6):
                    for seat in range(4):
                        key = f"games/DEV/{name}_{table}_{index}_{seat}_0"
                        if existing(m, key) is None:
                            unit(
                                m,
                                path,
                                fingerprint,
                                "game",
                                "--model",
                                name,
                                "--table",
                                table,
                                "--index",
                                str(index),
                                "--seat",
                                str(seat),
                            )
                        unit(
                            m,
                            path,
                            fingerprint,
                            "replay",
                            "--model",
                            name,
                            "--table",
                            table,
                            "--index",
                            str(index),
                            "--seat",
                            str(seat),
                        )
        unit(m, path, fingerprint, "contexts")
        contexts = required(m, "contexts")
        event(m, "PERFORMANCE_RUNNING")
        for index in contexts["performance_indices"]:
            unit(m, path, fingerprint, "analysis", "--index", str(index))
        values = [
            required(m, f"analysis/{i:03}_10")["decision"] for i in contexts["performance_indices"]
        ]
        effective = sum(r["batches"] >= 2 for r in values)
        perf = {
            "status": "PASS"
            if effective >= 23 and all(r["elapsed"] <= 10 for r in values)
            else "PERFORMANCE_INSUFFICIENT",
            "effective": effective,
            "contexts": 24,
            "required": 23,
            "source": "24 balanced DEV roots",
        }
        publish(root / "performance_gate.json", perf)
        event(m, perf["status"], result=perf)
        for index in range(108):
            for seconds in (10, 30):
                if existing(m, f"analysis/{index:03}_{seconds}") is None:
                    unit(
                        m,
                        path,
                        fingerprint,
                        "analysis",
                        "--index",
                        str(index),
                        "--seconds",
                        str(seconds),
                    )
            unit(m, path, fingerprint, "independent", "--index", str(index))
        if perf["status"] != "PASS":
            result = {
                "status": "COMPLETE",
                "scientific": "PERFORMANCE_INSUFFICIENT",
                "holdout_games": 0,
                "dev_games": 216,
                "analyzed_contexts": 108,
            }
            publish(root / "driver_result.json", result)
            return result
        event(m, "HOLDOUT_RUNNING")
        for index in range(6):
            for name in m["models"]:
                for table in TABLES:
                    for seat in range(4):
                        for enhanced in (False, True):
                            args = [
                                "--model",
                                name,
                                "--table",
                                table,
                                "--split",
                                "HOLDOUT",
                                "--index",
                                str(index),
                                "--seat",
                                str(seat),
                            ]
                            if enhanced:
                                args += ["--enhanced"]
                            unit(m, path, fingerprint, "game", *args)
                            unit(m, path, fingerprint, "replay", *args)
        unit(m, path, fingerprint, "statistics")
        result = {
            "status": "COMPLETE",
            "scientific": "EXPLORATORY_VALIDATED",
            "dev_games": 216,
            "holdout_games": 432,
            "training_updates": 0,
        }
        publish(root / "driver_result.json", result)
        return result
