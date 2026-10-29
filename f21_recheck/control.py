"""One controller, two bounded workers, independently owned native envelopes."""

from __future__ import annotations

import subprocess
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from experiment_ops import revision
from experiment_ops.core import Refused, checked, publish, read, sha
from experiment_ops.native import controller_lock, register
from f21_mixed_repair_continuation.control import wait_revision
from f21_mixed_repair_continuation.native_bound import CompleteJob as Job
from f21_mixed_repair_continuation.native_bound import run
from f21_mixed_repair_continuation.recovery import production_spec

from f21_recheck import storage
from f21_recheck.protocol import MODELS, command, keys


def event(m: dict[str, Any], status: str, **extra: Any) -> None:
    publish(
        Path(m["evidence"]) / m["domain"] / "events" / f"{time.time_ns()}.json",
        {"status": status, "at": time.time(), **extra},
    )


def unit(
    m: dict[str, Any], path: Path, kind: str, *args: str, allow_failure: bool = False
) -> dict[str, Any]:
    if time.time() + 930 >= m["window"]["compute_end"]:
        raise Refused("unit maximum and save/reclaim reserve cannot fit")
    result = run(
        command(path, "_worker", "--kind", kind, *args),
        Path(m["repository"]),
        Path(m["evidence"]) / m["domain"] / "commands",
        m["window"]["compute_end"] - 30,
        900,
    )
    if result["exit_code"] and not allow_failure:
        recover_failure(m, path, kind, list(args), result)
        return unit(m, path, kind, *args)
    return result


def recover_failure(
    m: dict[str, Any], path: Path, kind: str, args: list[str], result: dict[str, Any]
) -> None:
    closed = read(Path(result["directory"]) / "closed.json")
    try:
        raw = read(Path(result["directory"]) / "stdout.log")
    except (ValueError, OSError):
        raw = {}
    if (
        not closed["all_job_processes_exited"]
        or raw.get("phase") != "SUPPORT_GATE"
        or raw.get("issue")
        not in ("output_encoding", "startup_argv", "control_inventory_namespace")
    ):
        raise Refused("NEEDS_REVIEW: science/unknown failure preserved: " + str(result))
    spec, root = production_spec(m, path, raw["issue"], kind, list(args), result)
    event(m, "DEPENDENT_DISPATCH_STOPPED", failed=result, spec=str(spec))
    repaired = wait_revision(m, spec, root)
    publish(Path(m["evidence"]) / "history" / f"{time.time_ns()}.json", repaired["history"])


def batch(m: dict[str, Any], path: Path, tasks: list[tuple[str, list[str]]]) -> None:
    # Join both complete Jobs before the next dependent pair is dispatched.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(unit, m, path, kind, *args, allow_failure=True) for kind, args in tasks
        ]
        results = [f.result() for f in futures]
    # Repair is serialized after both Jobs have closed, never inside either pool worker.
    for (kind, args), result in zip(tasks, results, strict=True):
        if result["exit_code"]:
            recover_failure(m, path, kind, args, result)
            unit(m, path, kind, *args)


def preflight(m: dict[str, Any], path: Path, proof: Path | None) -> dict[str, Any]:
    context = revision.actual_context()
    if proof is None:
        return {"status": "CANDIDATE_PASS", "context": context}
    q = read(proof)
    if (
        q["status"] != "PASS"
        or q["source_hashes"] != m["source_hashes"]
        or q["inputs"] != m["inputs"]
    ):
        raise Refused("same-source qualification absent")
    checks = read(checked(Path(m["engineering_checks"]["path"]), m["engineering_checks"]["sha256"]))
    if checks["status"] != "PASS" or checks["source_hashes"] != m["source_hashes"]:
        raise Refused("same-source engineering gates absent")
    for n, h in m["source_hashes"].items():
        data = subprocess.check_output(
            ["git", "show", m["local_commit"] + ":" + n], cwd=m["repository"]
        )
        import hashlib

        if hashlib.sha256(data).hexdigest() != h:
            raise Refused("committed source differs")
    if not read(Path(m["evidence"]) / "heartbeat/qualification.json")["scheduled_trigger_verified"]:
        raise Refused("first actual scheduled heartbeat not verified")
    return {
        "status": "ACCEPTED",
        "context": context,
        "binding": m["binding"],
        "qualification": {"path": str(proof), "sha256": sha(proof)},
        "local_commit": m["local_commit"],
    }


def qualification(m: dict[str, Any], path: Path) -> dict[str, Any]:
    root = Path(m["evidence"]) / "qualification"
    register(root)
    with controller_lock(root):
        if (root / "claim.json").exists():
            raise Refused("qualification already claimed; limited revision required")
        publish(
            root / "claim.json", {"manifest": str(path), "sha256": sha(path), "at": time.time()}
        )
        for i in range(0, len(MODELS), 2):
            batch(m, path, [("assetcheck", ["--model", n]) for n in MODELS[i : i + 2]])
        # Real interruption at both publication boundaries, then normal unchanged task.
        args = ["--split", "qualification", "--model", "F21", "--table", "E", "--index", "0"]
        before = unit(m, path, "evaluate", *args, "--fail-at", "before_commit", allow_failure=True)
        if (
            before["exit_code"] == 0
            or (storage.directory(m, "qualification", "F21", "E", 0) / "receipt.json").exists()
        ):
            raise Refused("precommit qualification did not fail cleanly")
        after = unit(m, path, "evaluate", *args, "--fail-at", "after_commit", allow_failure=True)
        if after["exit_code"] == 0:
            raise Refused("postcommit qualification did not fail")
        storage.verify(m, storage.directory(m, "qualification", "F21", "E", 0))
        for i in range(0, len(tasks := keys("qualification", qualified=True)), 2):
            batch(
                m,
                path,
                [
                    (
                        "evaluate",
                        ["--split", "qualification", "--model", n, "--table", t, "--index", str(k)],
                    )
                    for n, t, k in tasks[i : i + 2]
                ],
            )
        storage.exact(m, ("E", "M2", "S"), qualified=True)
        for t in ("E", "M2", "S"):
            unit(m, path, "replay", "--table", t)
        for i in range(24):
            batch(
                m,
                path,
                [("old_diagnostic", ["--table", t, "--index", str(i)]) for t in ("M2", "E")],
            )
        result = {
            "status": "PASS",
            "source_hashes": m["source_hashes"],
            "inputs": m["inputs"],
            "games": 288,
            "replay_games": 288,
            "optimizer_steps": 0,
            "inherited_components": m["inherited_qualification"],
        }
        publish(root / "qualification_result.json", result)
        return result


def evaluate_tables(m: dict[str, Any], path: Path, tables: tuple[str, ...]) -> None:
    for split in ("DEV", "HOLDOUT"):
        tasks = keys(split, tables)
        for i in range(0, len(tasks), 2):
            batch(
                m,
                path,
                [
                    ("evaluate", ["--split", split, "--model", n, "--table", t, "--index", str(k)])
                    for n, t, k in tasks[i : i + 2]
                ],
            )
            if i % 40 == 0:
                event(
                    m,
                    "EVALUATION_PROGRESS",
                    tables=tables,
                    split=split,
                    transactions=min(i + 2, len(tasks)),
                    total=len(tasks),
                )
    for t in tables:
        unit(m, path, "replay", "--table", t)
    label = ",".join(tables)
    unit(m, path, "statistics", "--table", label)
    unit(m, path, "verify", "--table", label)
    event(m, "TABLES_VALIDATED", tables=tables)


def driver(m: dict[str, Any], path: Path) -> int:
    root = Path(m["evidence"]) / "main"
    register(root)
    with controller_lock(root):
        if (root / "launch_claim.json").exists():
            raise Refused("driver already claimed; terminal is immutable")
        admission = read(checked(Path(m["admission"]["path"]), m["admission"]["sha256"]))
        if admission["status"] != "ACCEPTED" or admission["binding"] != m["binding"]:
            raise Refused("formal admission absent")
        publish(
            root / "launch_claim.json",
            {"identity": register(root), "manifest": str(path), "sha256": sha(path)},
        )
        try:
            evaluate_tables(m, path, ("E",))
            event(
                m,
                "EXPERT_STAGE_COMPLETE",
                result=str(storage.run_root(m) / "results/E_holdout.json"),
            )
            evaluate_tables(m, path, ("M2", "S"))
            unit(m, path, "diagnostics")
            unit(m, path, "statistics", "--table", "E,M2,S")
            unit(m, path, "verify", "--table", "E,M2,S")
            publish(
                root / "driver_result.json",
                {
                    "status": "COMPLETE",
                    "at": time.time(),
                    "games": 9360,
                    "replay_games": 720,
                    "training_updates": 0,
                    "external_exit_pending": True,
                },
            )
            event(m, "SCIENCE_COMPLETE", games=9360, replay_games=720, training_updates=0)
            return 0
        except BaseException as exc:
            event(m, "DISPATCH_STOPPED", error=repr(exc), traceback=traceback.format_exc())
            publish(
                root / "driver_result.json",
                {
                    "status": "INCOMPLETE",
                    "at": time.time(),
                    "error": repr(exc),
                    "state_preserved": True,
                },
            )
            return 2


def envelope(m: dict[str, Any], path: Path, action: str, cutoff: float) -> int:
    from scripts.training_process_safety import identity

    root = Path(m["evidence"]) / m["domain"] / (action + "_envelope")
    register(root)
    job, child, code = Job(), None, None
    wall = time.time()
    mono = time.monotonic()
    if cutoff <= wall:
        raise Refused("service deadline expired")
    try:
        with (root / "stdout.log").open("xb") as out, (root / "stderr.log").open("xb") as err:
            child = subprocess.Popen(
                command(path, action),
                cwd=m["repository"],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x08000004,
            )
            item = identity(child.pid)
            if item is None:
                raise Refused("suspended service identity absent")
            publish(
                root / "launch.json",
                {
                    "pid": item.pid,
                    "created_ticks": str(item.created_ticks),
                    "cutoff": cutoff,
                    "action": action,
                },
            )
            job.resume(child)
            while child.poll() is None:
                now = time.time()
                elapsed = time.monotonic() - mono
                if now >= cutoff or elapsed >= cutoff - wall or abs(now - wall - elapsed) > 2:
                    raise TimeoutError("absolute/monotonic cutoff or clock anomaly")
                time.sleep(0.05)
            code = int(child.returncode)
    finally:
        if child is not None and child.poll() is None:
            child.kill()
        job.close()
        if child is not None:
            child.wait(timeout=3)
        publish(root / "closed.json", {"exit_code": code, "all_job_processes_exited": True})
    return code if code is not None else 2
