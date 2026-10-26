"""Resume fixed-policy transactions; use authenticated original scientific functions."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from f55_posttrain import context as c
from f55_posttrain.authority import inherited, scientific_modules


def validate_transaction(path: Path, number: int, spec: dict[str, Any]) -> dict[str, Any]:
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f39_f41 import TABLE_TEMPLATES

    row = c.read(path)
    assignments = balanced_assignments(TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    if row.get("status") != "COMMITTED" or row["spec"] != spec or len(row["rows"]) != 4:
        raise ValueError("transaction incomplete or foreign")
    if {r["focal"] for r in row["rows"]} != {0, 1, 2, 3}:
        raise ValueError("transaction seat inventory differs")
    for r in row["rows"]:
        if (
            type(r["focal"]) is not int
            or r["spec"] != spec
            or r["labels"] != list(assignments[r["focal"]])
        ):
            raise ValueError("transaction row/rotation differs")
        if not 0 < r["focal_model_inference_calls"] <= r["model_inference_calls"]:
            raise ValueError("inference counters differ")
    binding = c.read(c.CONTROL / "source_manifest.json")
    if (
        row["scientific_source_sha256"] != c.CORE
        or row["execution_manifest_sha256"] != c.sha(c.CONTROL / "source_manifest.json")
        or row["binding_sha256"] != binding["binding_sha256"]
    ):
        raise ValueError("transaction execution authority differs")
    return row


def worker(index: int, attempt: str, finish: float) -> None:
    from scripts.f46_evaluation import OperationDeadline
    from scripts.f55_deadline import arm_native_deadline

    from f55_posttrain.runtime import register_own

    c.require_admission()
    if index not in range(4):
        raise ValueError("worker index outside the four-worker protocol")
    inherited()
    register_own("dev_worker")
    arm_native_deadline(finish)
    original = scientific_modules()["evaluation"]
    with OperationDeadline(min(time.time() + 300, finish)):
        common, models = original.policies("DEV")
        inventory = c.read(c.RUN / "dev_task_manifest.json")["tasks"]
        if inventory != original.tasks("DEV"):
            raise ValueError("worker task inventory differs")
    c.publish(
        c.CONTROL / "workers" / attempt / f"{index}.ready.json",
        dict(at=time.time(), status="READY"),
    )
    for number, spec in enumerate(inventory):
        if number % 4 != index:
            continue
        path = c.RUN / "dev/transactions" / f"{number:05d}.json"
        if path.exists():
            validate_transaction(path, number, spec)
            continue
        if time.time() + 900 > finish:
            raise TimeoutError("complete DEV unit no longer fits compute cutoff")
        began = time.time()
        with OperationDeadline(min(began + 900, finish)):
            rows = original.recorded(spec, common, models, min(began + 900, finish))
            c.publish(
                path,
                dict(
                    status="COMMITTED",
                    spec=spec,
                    rows=rows,
                    bank_records=[],
                    wall_seconds=time.time() - began,
                    at=time.time(),
                    scientific_source_sha256=c.CORE,
                    execution_manifest_sha256=os.environ["F55_POSTTRAIN_SHA256"],
                    binding_sha256=c.read(c.CONTROL / "source_manifest.json")["binding_sha256"],
                    attempt=attempt,
                ),
            )
        validate_transaction(path, number, spec)
        c.publish(
            c.CONTROL / "workers" / attempt / f"{index}.progress.json",
            dict(completed_task=number, at=time.time()),
            mutable=True,
        )


def evaluate(finish: float, runner: Any, command: Any, attempt: str) -> dict[str, Any]:
    original = scientific_modules()["evaluation"]
    inventory = original.tasks("DEV")
    if len(inventory) != 1120:
        raise ValueError("DEV full inventory differs")
    manifest = c.RUN / "dev_task_manifest.json"
    expected = dict(protocol=original.PROTOCOL, tasks=inventory)
    if manifest.exists():
        if c.read(manifest) != expected:
            raise ValueError("previous DEV task manifest differs")
    else:
        c.publish(manifest, expected)
    result = c.RUN / "dev_result.json"
    if result.exists():
        validate_dev()
        return c.read(result)
    start = time.time()
    receipts = []
    abort = c.CONTROL / "workers" / attempt / "abort.json"
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(
                runner,
                command("worker", str(i), attempt, str(finish)),
                "dev_" + attempt + "_" + str(i),
                finish,
                c.environment(),
                ready_record=c.CONTROL / "workers" / attempt / f"{i}.ready.json",
                abort_record=abort,
            )
            for i in range(4)
        ]
        try:
            for future in as_completed(futures):
                receipts.append(future.result())
        except BaseException as error:
            if not abort.exists():
                c.publish(abort, dict(error=str(error), at=time.time()))
            raise
    hashes = {}
    for number, spec in enumerate(inventory):
        path = c.RUN / "dev/transactions" / f"{number:05d}.json"
        validate_transaction(path, number, spec)
        hashes[str(number)] = c.sha(path)
    value = dict(
        status="PASS",
        tasks=1120,
        games=4480,
        wall_seconds=time.time() - start,
        commands=receipts,
        transaction_sha256=hashes,
        scientific_source_sha256=c.CORE,
        execution_manifest_sha256=os.environ["F55_POSTTRAIN_SHA256"],
    )
    c.publish(result, value)
    return value


def validate_dev() -> dict[str, Any]:
    inventory = c.read(c.RUN / "dev_task_manifest.json")["tasks"]
    original = scientific_modules()["evaluation"]
    if inventory != original.tasks("DEV"):
        raise ValueError("saved DEV tasks differ")
    result = c.read(c.RUN / "dev_result.json")
    if (result["status"], result["tasks"], result["games"]) != ("PASS", 1120, 4480):
        raise ValueError("DEV result incomplete")
    if set(result["transaction_sha256"]) != {str(i) for i in range(1120)}:
        raise ValueError("DEV result hash inventory differs")
    for number, spec in enumerate(inventory):
        p = c.RUN / "dev/transactions" / f"{number:05d}.json"
        validate_transaction(p, number, spec)
        if c.sha(p) != result["transaction_sha256"][str(number)]:
            raise ValueError("DEV raw SHA differs")
    return result


def stage(name: str, finish: float, runner: Any, command: Any, attempt: str) -> dict[str, Any]:
    c.authority()
    inherited()
    c.remaining_gate(name, time.time())
    modules = scientific_modules()
    data = modules["data"]
    if name == "dev":
        result = evaluate(finish, runner, command, attempt)
        if not (c.RUN / "data_integrity.json").exists():
            data.integrity(finish)
        return result
    if name == "v2":
        from f55_posttrain.qualification import qualify

        return qualify(finish, runner, attempt)
    if name == "replay":
        if not (c.RUN / "validation_v2.json").is_file():
            raise ValueError("full Q2 required")
        return (
            c.read(c.RUN / "fixed_replay.json")
            if (c.RUN / "fixed_replay.json").exists()
            else dict(data.replay(finish))
        )
    if name == "statistics":
        if c.read(c.RUN / "fixed_replay.json")["status"] != "PASS":
            raise ValueError("fixed replay required")
        p = c.RUN / "sealed/statistics.json"
        if p.exists():
            return c.read(p)
        from scripts.f55_statistics import calculate

        value = dict(
            status="COMPUTED_SEALED",
            statistics=calculate(data.extract(finish), c.OLD_R / "bootstrap_draws.npz"),
        )
        c.publish(p, value)
        return value
    if name == "audit":
        from scripts.f46_statistics import compare
        from scripts.f55_history import verify_history

        expected = c.read(c.RUN / "sealed/statistics.json")["statistics"]
        independent = modules["independent"]
        numeric = c.RUN / "independent_numeric_audit.json"
        if not numeric.exists():
            c.publish(
                numeric,
                dict(
                    **compare(
                        expected,
                        independent.recompute(
                            independent.extract_original(finish), c.OLD_R / "bootstrap_draws.npz"
                        ),
                    ),
                    method="INDEPENDENT_INTEGER_FRACTION_MULTIPLICITY",
                ),
            )
        history = c.RUN / "history_audit.json"
        if not history.exists():
            c.publish(history, verify_history(finish))
        if c.read(history).get("status") != "PASS":
            raise ValueError("complete historical audit failed")
        c.authority()
        inherited(fresh=True)
        validate_dev()
        value = dict(
            status="VERIFIED",
            statistics=expected,
            promotion_status="NOT_AUTHORIZED",
            scientific_source_sha256=c.CORE,
            execution_manifest_sha256=os.environ["F55_POSTTRAIN_SHA256"],
        )
        c.publish(c.RUN / "analysis_result.json", value)
        return value
    raise ValueError("unknown stage")
