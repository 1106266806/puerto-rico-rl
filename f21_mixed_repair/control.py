"""Expert-first unique driver using the previously qualified native service architecture."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, publish, read, sha
from experiment_ops.native import Job, controller_lock, register, run
from experiment_ops.revision import actual_context

from f21_mixed_repair.protocol import command, keys


def event(m: dict[str, Any], kind: str, **fields: Any) -> None:
    root = Path(m["evidence"]) / m["domain"] / "events"
    paths = sorted(root.glob("*.json"))
    publish(
        root / f"{len(paths):06}.json",
        {"at": time.time(), "kind": kind, "previous": sha(paths[-1]) if paths else None, **fields},
    )


def unit(
    m: dict[str, Any], path: Path, kind: str, *extra: str, allow_failure: bool = False
) -> dict[str, Any]:
    if time.time() + 930 >= m["window"]["compute_end"]:
        raise Refused("complete 900-second unit plus reclamation reserve cannot fit")
    result = run(
        command(path, "_worker", "--kind", kind, *extra),
        Path(m["repository"]),
        Path(m["evidence"]) / m["domain"] / "commands",
        m["window"]["compute_end"] - 30,
        900,
    )
    if result["exit_code"] != 0 and not allow_failure:
        event(
            m,
            "DEPENDENT_DISPATCH_STOPPED",
            failed=result,
            required="closed Job and independent identity/state diagnosis before recovery",
        )
        raise Refused(f"failed unit preserved; no blind retry: {result}")
    return result


def batch(m: dict[str, Any], path: Path, tasks: list[tuple[str, list[str]]]) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(unit, m, path, kind, *args) for kind, args in tasks]
        failures = []
        for future in futures:
            try:
                future.result()
            except BaseException as exc:
                failures.append(repr(exc))
        if failures:
            raise Refused("affected pair fully closed: " + repr(failures))


def required_storage(domain: str, measured_state_bytes: int = 0) -> int:
    """Budget the pending phase, retaining all states and a separate 10GiB free reserve."""
    if domain == "qualification":
        return 4 * 1024**3
    if domain != "main" or measured_state_bytes <= 0:
        raise Refused("formal storage requires actual qualified state size")
    # 384 future states with 50% growth headroom, plus 4GiB transcripts/seals/evidence.
    return math.ceil(measured_state_bytes * 384 * 1.5) + 4 * 1024**3


def preflight(m: dict[str, Any], path: Path, proof: Path | None = None) -> dict[str, Any]:
    context = actual_context()
    result = unit(m, path, "assetcheck")
    details = read(Path(result["directory"]) / "stdout.log")
    free = {k: shutil.disk_usage(m[k]).free for k in ("primary", "backup")}
    measured = read(proof)["storage"]["max_state_bytes"] if proof is not None else 0
    required = required_storage(m["domain"], measured)
    if min(free.values()) < required + 10 * 1024**3:
        raise Refused("double-copy transcripts and 10GiB reserve do not fit")
    value: dict[str, Any] = {
        "status": "CANDIDATE_PASS",
        "context": context,
        "asset_restore": result,
        "loaded_weights": details["weights"],
        "binding": m["binding"],
        "source_hashes": m["source_hashes"],
        "science": m["science"],
        "inputs": m["inputs"],
        "storage": {
            "free_bytes": free,
            "required_bytes_each": required,
            "physical_device_independence": "NOT_PROVEN",
        },
    }
    if proof is not None:
        q = read(proof)
        if q["status"] != "PASS" or any(
            q[k] != m[k] for k in ("source_hashes", "inputs", "science")
        ):
            raise Refused("same-final-source complete qualification required")
        item = m["engineering_checks"]
        checks = read(checked(Path(item["path"]), item["sha256"]))
        if checks["status"] != "PASS" or checks["source_hashes"] != m["source_hashes"]:
            raise Refused("same-source engineering checks required")
        repo = Path(m["repository"])
        git = run(
            ["git", "rev-parse", "HEAD"],
            repo,
            Path(m["evidence"]) / "admission_git",
            m["window"]["network_end"],
            30,
        )
        commit = (Path(git["directory"]) / "stdout.log").read_text().strip()
        if git["exit_code"] != 0 or commit != m["local_commit"]:
            raise Refused("reliable local committed execution identity differs")
        # Local object verification is batched in one process; no working-tree normalization.
        request = json.dumps(m["source_hashes"], ensure_ascii=False)
        code = (
            "import hashlib,json,subprocess,sys; names=json.loads(sys.argv[1]); "
            "assert all(hashlib.sha256(subprocess.check_output(['git','show','HEAD:'+n]))."
            "hexdigest()==v for n,v in names.items()); print('PASS')"
        )
        import sys

        bound = run(
            [sys.executable, "-X", "utf8", "-B", "-c", code, request],
            repo,
            Path(m["evidence"]) / "admission_git",
            m["window"]["network_end"],
            120,
        )
        if bound["exit_code"] != 0:
            raise Refused("frozen bytes do not equal local Git objects")
        value.update(
            status="ACCEPTED",
            qualification={"path": str(proof), "sha256": sha(proof)},
            local_commit=commit,
            git_binding=bound,
        )
    return value


def driver(m: dict[str, Any], path: Path) -> int:
    root = Path(m["evidence"]) / "main"
    register(root)
    with controller_lock(root):
        if (root / "launch_claim.json").exists():
            raise Refused("unique driver/immutable terminal already claimed")
        item = m["admission"]
        admission = read(checked(Path(item["path"]), item["sha256"]))
        if admission["status"] != "ACCEPTED" or admission["source_hashes"] != m["source_hashes"]:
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
            for target in range(4, 65, 4):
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


def status(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"])
    paths = sorted((root / m["domain"] / "events").glob("*.json"))
    pending = [
        str(p)
        for p in root.rglob("requests/*/request.json")
        if not (p.parent / "response.json").exists()
    ]
    return {
        "status": "READONLY",
        "last_event": read(paths[-1]) if paths else None,
        "pending": pending,
        "driver_result": read(root / "main/driver_result.json")
        if (root / "main/driver_result.json").exists()
        else None,
    }
