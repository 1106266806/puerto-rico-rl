"""A single driver, two bounded workers and nested native service envelopes."""

from __future__ import annotations

import subprocess
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read, sha
from experiment_ops.native import Job, controller_lock, register, run

from f21_lr_retention import storage
from f21_lr_retention.protocol import command, storage_budget, task_keys


def event(m: dict[str, Any], kind: str, **fields: Any) -> None:
    root = Path(m["evidence"]) / m["domain"] / "events"
    paths = sorted(root.glob("*.json"))
    publish(
        root / f"{len(paths):06}.json",
        {"at": time.time(), "kind": kind, "previous": sha(paths[-1]) if paths else None, **fields},
    )


def unit(m: dict[str, Any], path: Path, kind: str, *extra: str) -> dict[str, Any]:
    if time.time() + 900 + 30 >= m["window"]["compute_end"]:
        raise Refused("cannot fit complete 900-second unit and reclamation reserve")
    result = run(
        command(path, sha(path), "_worker", "--kind", kind, *extra),
        Path(m["repository"]),
        Path(m["evidence"]) / m["domain"] / "commands",
        m["window"]["compute_end"] - 30,
        900,
    )
    if result["exit_code"] != 0:
        raise Refused(f"scientific unit failed; no blind retry: {result}")
    return result


def batch(m: dict[str, Any], path: Path, tasks: list[tuple[str, list[str]]]) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(unit, m, path, kind, *args) for kind, args in tasks]
        failures = []
        for future in futures:
            try:
                future.result()
            except BaseException as exc:
                failures.append(exc)
        if failures:
            raise Refused(
                "dependent dispatch stopped after bounded workers closed: " + repr(failures)
            )


def preflight(m: dict[str, Any], path: Path, proof: Path | None = None) -> dict[str, Any]:
    from experiment_ops.revision import actual_context

    context = actual_context()
    result = unit(m, path, "assetcheck")
    details = read(Path(result["directory"]) / "stdout.log")
    budget = storage_budget(m, details["checkpoint_bytes"])
    if budget["status"] != "PASS":
        raise Refused(f"insufficient complete double-copy budget: {budget}")
    info: dict[str, Any] = {
        "status": "CANDIDATE_PASS",
        "context": context,
        "asset_restore": result,
        "storage": budget,
        "source_hashes": m["source_hashes"],
        "binding": m["binding"],
    }
    if proof is not None:
        q = read(proof)
        if q["status"] != "PASS" or q["source_hashes"] != m["source_hashes"]:
            raise Refused("same-source complete production qualification required")
        if q["science"] != m["science"] or q["inputs"] != m["inputs"]:
            raise Refused("qualification science/input differs")
        checks = read(Path(m["engineering_checks"]["path"]))
        if (
            sha(Path(m["engineering_checks"]["path"])) != m["engineering_checks"]["sha256"]
            or checks["status"] != "PASS"
        ):
            raise Refused("same-source engineering checks missing")
        if checks["source_hashes"] != m["source_hashes"]:
            raise Refused("engineering checks candidate differs")
        repo = Path(m["repository"])

        def git(args: list[str]) -> bytes:
            r = run(
                ["git", *args],
                repo,
                Path(m["evidence"]) / "admission_git",
                m["window"]["network_end"],
                30,
            )
            if r["exit_code"] != 0:
                raise Refused("local Git admission command failed")
            return (Path(r["directory"]) / "stdout.log").read_bytes()

        branch = git(["branch", "--show-current"]).decode().strip()
        if (
            branch != "codex/night-auto-recovery"
            or git(["diff", "--cached", "--name-only"]).strip()
        ):
            raise Refused("development branch/empty staging required")
        commit = git(["rev-parse", "HEAD"]).decode().strip()
        if commit != m["local_commit"]:
            raise Refused("local committed execution identity differs")
        for name, fingerprint in m["source_hashes"].items():
            import hashlib

            if hashlib.sha256(git(["show", "HEAD:" + name])).hexdigest() != fingerprint:
                raise Refused(f"uncommitted/different execution dependency: {name}")
        info.update(
            status="ACCEPTED",
            qualification={"path": str(proof), "sha256": sha(proof)},
            local_commit=commit,
        )
    return info


def driver(m: dict[str, Any], path: Path) -> int:
    root = Path(m["evidence"]) / "main"
    register(root)
    with controller_lock(root):
        if (root / "launch_claim.json").exists():
            raise Refused("unique driver already claimed; terminal is immutable")
        admission = read(Path(m["admission"]["path"]))
        if (
            admission["status"] != "ACCEPTED"
            or sha(Path(m["admission"]["path"])) != m["admission"]["sha256"]
        ):
            raise Refused("formal admission missing")
        if admission["source_hashes"] != m["source_hashes"]:
            raise Refused("admission source differs")
        publish(
            root / "launch_claim.json",
            {
                "manifest": str(path),
                "sha256": sha(path),
                "identity": register(root),
                "local_commit": m["local_commit"],
            },
        )
        try:
            for target in range(4, 513, 4):
                for rep in range(3):
                    tasks = []
                    for arm in ("A", "B"):
                        label = f"s{rep}{arm}"
                        count, _ = storage.progress(m, label)
                        if count > target:
                            raise Refused("fair update barrier exceeded")
                        if count < target:
                            tasks.append(
                                (
                                    "train",
                                    [
                                        "--label",
                                        label,
                                        "--arm",
                                        arm,
                                        "--rep",
                                        str(rep),
                                        "--target",
                                        str(target),
                                    ],
                                )
                            )
                    batch(m, path, tasks)
                event(m, "TRAINING_BARRIER", updates_each=target, samples_each=target * 2048)
            for split in ("DEV", "HOLDOUT"):
                event(m, "STAGE_STARTED", stage=split)
                tasks = [
                    (
                        "evaluate",
                        [
                            "--split",
                            split,
                            "--model",
                            model,
                            "--table",
                            table,
                            "--index",
                            str(index),
                        ],
                    )
                    for model, table, index in task_keys(split)
                ]
                # Only two commands are in flight; failures stop further pairs.
                for i in range(0, len(tasks), 2):
                    batch(m, path, tasks[i : i + 2])
                    if i % 32 == 0:
                        event(m, "EVALUATION_PROGRESS", split=split, transactions=i + 2)
                event(m, "STAGE_FINISHED", stage=split)
            unit(m, path, "replay")
            unit(m, path, "statistics")
            unit(m, path, "verify")
            event(
                m,
                "SCIENCE_COMPLETE",
                updates=3072,
                samples=6291456,
                dev_games=448,
                holdout_games=7168,
                replay_games=448,
                promotion_status="NOT_AUTHORIZED",
            )
            publish(
                root / "driver_result.json",
                {
                    "status": "COMPLETE",
                    "at": time.time(),
                    "binding": m["binding"],
                    "report_and_external_exit_pending": True,
                },
            )
            return 0
        except BaseException as exc:
            event(m, "DISPATCH_STOPPED", error=repr(exc), traceback=traceback.format_exc())
            publish(
                root / "driver_result.json",
                {
                    "status": "INCOMPLETE",
                    "error": repr(exc),
                    "at": time.time(),
                    "recoverable_state_preserved": True,
                },
            )
            return 2


def envelope(m: dict[str, Any], path: Path, action: str, cutoff: float) -> int:
    """Service lifetime bound, separate from each <=900-second scientific unit lease."""
    from scripts.training_process_safety import identity

    root = Path(m["evidence"]) / "main" / (action + "_envelope")
    register(root)
    job = Job()
    child = None
    code = None
    remaining = cutoff - time.time()
    mono_end = time.monotonic() + remaining
    if remaining <= 0:
        raise Refused("service envelope deadline expired")
    try:
        root.mkdir(parents=True, exist_ok=True)
        with (root / "stdout.log").open("xb") as out, (root / "stderr.log").open("xb") as err:
            child = subprocess.Popen(
                command(path, sha(path), action),
                cwd=m["repository"],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x08000004,
            )
            item = identity(child.pid)
            if item is None:
                raise Refused("suspended service identity unavailable")
            publish(
                root / "launch.json",
                {
                    "pid": item.pid,
                    "created_ticks": str(item.created_ticks),
                    "action": action,
                    "cutoff": cutoff,
                },
            )
            job.resume(child)
            while child.poll() is None:
                if time.time() >= cutoff or time.monotonic() >= mono_end:
                    raise TimeoutError("service deadline reached")
                time.sleep(0.05)
            code = int(child.returncode)
    finally:
        if child is not None and child.poll() is None:
            child.kill()
        job.close()
        if child is not None:
            child.wait(timeout=3)
        publish(root / "closed.json", {"all_job_processes_exited": True, "exit_code": code})
    return int(code) if code is not None else 2


def status(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"])
    events = sorted((root / m["domain"] / "events").glob("*.json"))
    pending = []
    for spec in (root / "repairs").glob("*/revision_spec.json"):
        for request in sorted((spec.parent / "controller/requests").glob("*/request.json")):
            if not (request.parent / "response.json").exists():
                pending.append(
                    {
                        "spec": str(spec),
                        "root": str(spec.parent / "controller"),
                        "request": str(request),
                        "role": read(request)["role"],
                    }
                )
    return {
        "status": "READONLY",
        "last_event": read(events[-1]) if events else None,
        "pending": pending,
        "driver_result": read(root / "main/driver_result.json")
        if (root / "main/driver_result.json").exists()
        else None,
    }
