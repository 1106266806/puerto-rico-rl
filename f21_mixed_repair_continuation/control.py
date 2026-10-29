"""Bounded control; failed scientific workers never qualify as transport faults."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from experiment_ops import revision
from experiment_ops.core import Refused, checked, publish, read, sha
from experiment_ops.native import controller_lock, register
from f21_mixed_repair import storage
from f21_mixed_repair.control import event, required_storage
from f21_mixed_repair.protocol import digest, keys

from f21_mixed_repair_continuation import supervision
from f21_mixed_repair_continuation.native_bound import CompleteJob as Job
from f21_mixed_repair_continuation.native_bound import run
from f21_mixed_repair_continuation.protocol import command


def raw_unit(m: dict[str, Any], path: Path, kind: str, *args: str) -> dict[str, Any]:
    if time.time() + 930 >= m["window"]["compute_end"]:
        raise Refused("900-second unit and reclamation reserve cannot fit")
    return run(
        command(path, "_worker", "--kind", kind, *args),
        Path(m["repository"]),
        Path(m["evidence"]) / m["domain"] / "commands",
        m["window"]["compute_end"] - 30,
        900,
    )


def unit(
    m: dict[str, Any], path: Path, kind: str, *args: str, allow_failure: bool = False
) -> dict[str, Any]:
    result = raw_unit(m, path, kind, *args)
    if result["exit_code"] != 0 and not allow_failure:
        raise Refused("closed failed worker retained; no blind retry: " + str(result))
    return result


def batch(m: dict[str, Any], path: Path, tasks: list[tuple[str, list[str]]]) -> None:
    # Complete both native Jobs before diagnosing any affected pair.
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(raw_unit, m, path, kind, *args) for kind, args in tasks]
        results = [future.result() for future in futures]
    for (kind, args), result in zip(tasks, results, strict=True):
        if result["exit_code"]:
            # Only a failure of the registered, isolated entry gate can be repaired here.
            # A worker that reached science and failed remains a preservation/escalation case.
            if m["domain"] != "main":
                raise Refused("qualification worker failed: " + str(result))
            recover_transport(m, path, kind, args, result)


def wait_revision(m: dict[str, Any], spec_path: Path, root: Path) -> dict[str, Any]:
    spec = read(spec_path)
    with controller_lock(root):
        result = revision.start(spec, root)
    while result["status"] == "PENDING_AGENT":
        supervision.record(m)
        if time.time() >= m["window"]["network_end"]:
            raise Refused("new-window response cutoff; state preserved")
        requests = sorted((root / "requests").glob("*/request.json"))
        if requests and (requests[-1].parent / "response.json").exists():
            with controller_lock(root):
                result = revision.advance(root)
        else:
            time.sleep(1)
    if result["status"] != "COMPLETE":
        raise Refused("repair incomplete or per-root escalation: " + str(result))
    prior = read(Path(spec["inherited_history"]["path"]))
    history = result["history"]
    history["historical_repair_seconds"] = prior.get("historical_repair_seconds", 0)
    history["historical_sources"] = prior.get("historical_sources", [])
    history["repair_seconds_total"] = (
        history["repair_seconds"] + history["historical_repair_seconds"]
    )
    publish(root / "complete.json", result)
    return result


def recover_transport(
    m: dict[str, Any], path: Path, kind: str, args: list[str], failed: dict[str, Any]
) -> None:
    closed = read(Path(failed["directory"]) / "closed.json")
    raw = read(Path(failed["directory"]) / "stdout.log")
    if not closed["all_job_processes_exited"] or raw.get("phase") != "SUPPORT_GATE":
        raise Refused("NEEDS_ASTRA: scientific/unknown failure; original Job closed")
    issue = raw.get("issue")
    if issue not in ("output_encoding", "startup_argv", "control_inventory_namespace"):
        raise Refused("NEEDS_ASTRA: unclassified dependency")
    from f21_mixed_repair_continuation.recovery import production_spec

    spec, root = production_spec(m, path, issue, kind, args, failed)
    event(m, "DEPENDENT_DISPATCH_STOPPED", failed=failed, repair=str(spec))
    result = wait_revision(m, spec, root)
    publish(Path(m["evidence"]) / "history" / f"{time.time_ns()}.json", result["history"])
    # The failed gate never entered science. Restore/recheck first, then consume the exact
    # original task; committed transactions are independently skipped by the worker.
    retried = raw_unit(m, path, kind, *args)
    if retried["exit_code"]:
        raise Refused("post-validation continuation failed; preserve for independent diagnosis")


def preflight(m: dict[str, Any], path: Path, proof: Path | None) -> dict[str, Any]:
    context = revision.actual_context()
    restored = unit(m, path, "assetcheck")
    measured = read(proof)["storage"]["max_state_bytes"] if proof else 0
    required = required_storage(m["domain"], measured)
    free = {key: shutil.disk_usage(m[key]).free for key in ("primary", "backup")}
    if min(free.values()) < required + 10 * 1024**3:
        raise Refused("retained double-copy budget/reserve insufficient")
    value = {
        "status": "CANDIDATE_PASS",
        "context": context,
        "asset_restore": restored,
        "execution_sources": m["execution_sources"],
        "source_hashes": m["source_hashes"],
        "execution_binding": m["execution_binding"],
        "science": m["science"],
        "inputs": m["inputs"],
        "storage": {"free": free, "required": required},
    }
    if proof:
        q = read(proof)
        for key in ("source_hashes", "execution_sources", "science", "inputs"):
            if q[key] != m[key]:
                raise Refused("final qualification differs: " + key)
        if q["status"] != "PASS" or q["qualification_updates"] != 162:
            raise Refused("complete inherited plus new qualification required")
        checks = read(
            checked(Path(m["engineering_checks"]["path"]), m["engineering_checks"]["sha256"])
        )
        if checks["status"] != "PASS" or checks["sources"] != (
            m["source_hashes"] | m["execution_sources"]
        ):
            raise Refused("same-source engineering checks absent")
        code = (
            "import sys,json,hashlib,subprocess; from pathlib import Path; "
            "p=Path(sys.argv[1]); assert hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[3]; "
            "m=json.loads(p.read_bytes()); d=m['source_hashes']|m['execution_sources']; "
            "assert subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()"
            "==sys.argv[2]; "
            "assert all(hashlib.sha256(subprocess.check_output(['git','show','HEAD:'+n]))"
            ".hexdigest()==v for n,v in d.items()); print('PASS')"
        )
        git = run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-B",
                "-c",
                code,
                str(path),
                m["local_commit"],
                sha(path),
            ],
            Path(m["repository"]),
            Path(m["evidence"]) / "admission_git",
            m["window"]["compute_end"],
            120,
        )
        if git["exit_code"]:
            raise Refused("reliable committed frozen bytes differ")
        heartbeat = read(Path(m["evidence"]) / "heartbeat" / "qualification.json")
        if heartbeat["status"] != "PASS" or not heartbeat["scheduled_trigger_verified"]:
            raise Refused("actual scheduled heartbeat not qualified")
        value.update(
            status="ACCEPTED",
            qualification={"path": str(proof), "sha256": sha(proof)},
            git_binding=git,
            local_commit=m["local_commit"],
        )
    return value


def source_fingerprint(m: dict[str, Any]) -> str:
    return digest(m["source_hashes"] | m["execution_sources"])


def resume_barrier(counts: dict[str, int]) -> int:
    expected = {f"s{r}{a}" for r in range(3) for a in ("C", "M")}
    if set(counts) != expected or any(
        type(x) is not int or not 0 <= x <= 64 for x in counts.values()
    ):
        raise Refused("complete six-path resume counters required")
    start = (min(counts.values()) // 4 + 1) * 4
    if max(counts.values()) > start or max(counts.values()) - min(counts.values()) > 4:
        raise Refused("unfair or inconsistent restored barrier")
    return start


def resume_start(m: dict[str, Any]) -> int:
    item = m.get("formal_resume")
    if item is None:
        return 4
    proof = read(checked(Path(item["path"]), item["sha256"]))
    if proof["status"] != "PASS" or proof["binding"] != m["binding"]:
        raise Refused("authenticated formal recovery differs")
    if proof["science"] != m["science"] or proof["inputs"] != m["inputs"]:
        raise Refused("formal scientific identity differs")
    counts = {}
    for label, row in proof["rows"].items():
        count, state = storage.progress(m, label, full=True)
        if state is None or count != row["updates"] or sha(state) != row["sha256"]:
            raise Refused("restored formal cursor/state differs")
        counts[label] = count
    for row in proof["committed_units"]:
        checked(Path(row["path"]), row["sha256"])
    total = sum(counts.values())
    if (
        proof["total_updates"] != total
        or proof["samples"] != total * 2048
        or len(proof["committed_units"]) != total
    ):
        raise Refused("authenticated formal recovery totals differ")
    return resume_barrier(counts)


def driver(m: dict[str, Any], path: Path) -> int:
    root = Path(m["evidence"]) / "main"
    register(root)
    with controller_lock(root):
        if (root / "launch_claim.json").exists():
            raise Refused("unique driver/immutable terminal already claimed")
        item = m["admission"]
        admission = read(checked(Path(item["path"]), item["sha256"]))
        if (
            admission["status"] != "ACCEPTED"
            or admission["execution_sources"] != m["execution_sources"]
            or admission["source_hashes"] != m["source_hashes"]
        ):
            raise Refused("final admission source differs")
        publish(
            root / "launch_claim.json",
            {
                "manifest": str(path),
                "sha256": sha(path),
                "identity": register(root),
                "binding": m["binding"],
            },
        )
        try:
            first = resume_start(m)
            event(m, "RESUME_POSITION_VALIDATED", first_unfinished_barrier=first)
            for target in range(first, 65, 4):
                supervision.record(m)
                for rep in range(3):
                    tasks = []
                    from f21_mixed_repair.storage import progress

                    for arm in ("C", "M"):
                        label = f"s{rep}{arm}"
                        count, _ = progress(m, label)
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
                    for model, table, index in keys(split)
                ]
                for i in range(0, len(tasks), 2):
                    batch(m, path, tasks[i : i + 2])
                    if i % 40 == 0:
                        event(
                            m,
                            "EVALUATION_PROGRESS",
                            split=split,
                            transactions=min(i + 2, len(tasks)),
                            total=len(tasks),
                        )
                event(m, "STAGE_FINISHED", stage=split)
            for table in ("M2", "E", "S", "U"):
                unit(m, path, "replay", "--table", table)
            unit(m, path, "statistics", "--table", "all")
            unit(m, path, "verify", "--table", "all")
            event(
                m,
                "SCIENCE_COMPLETE",
                updates=384,
                samples=786432,
                dev_games=960,
                holdout_games=3840,
                replay_games=960,
                promotion_status="NOT_AUTHORIZED",
            )
            publish(
                root / "driver_result.json",
                {
                    "status": "COMPLETE",
                    "at": time.time(),
                    "binding": m["binding"],
                    "external_exit_pending": True,
                },
            )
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
    mono_end = time.monotonic() + cutoff - time.time()
    if cutoff <= time.time():
        raise Refused("service deadline expired")
    try:
        root.mkdir(parents=True, exist_ok=True)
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
                raise Refused("suspended service native identity unavailable")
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
                if time.time() >= cutoff or time.monotonic() >= mono_end:
                    raise TimeoutError("service hard cutoff")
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
