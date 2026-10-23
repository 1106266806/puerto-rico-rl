"""F55 complete integer data extraction, fixed replay and training receipt integrity."""

from __future__ import annotations

from typing import Any

import numpy as np

from scripts.f55_context import CONDITIONS, RUN_ROOT, TABLES, read
from scripts.f55_protocol import check, publish, sha

METRICS = ("rank", "first", "tied_last", "native_fourth")


def integrity(finish: float) -> dict[str, Any]:
    from scripts.f55_evaluation import tasks
    from scripts.f55_training import (
        GenerationStore,
        recovery_identity,
        validate_update_metrics,
    )

    first = read(RUN_ROOT / "formal_result.json")
    if (
        first.get("samples") != 1572864
        or first.get("updates") != 768
        or first.get("status") != "PASS"
    ):
        raise ValueError("formal training incomplete")
    for run in CONDITIONS[1:]:
        check(finish)
        identity = recovery_identity(RUN_ROOT, run, "FORMAL")
        store = GenerationStore(RUN_ROOT / "formal" / run, identity)
        if store.committed_samples() != 262144:
            raise ValueError("formal endpoint sample mismatch")
        checkpoint = store.committed_checkpoint()
        if checkpoint is None or sha(checkpoint) != first["endpoints"][run]["sha256"]:
            raise ValueError("formal endpoint source differs")
        previous = None
        for count in range(1, 129):
            receipt = read(store.receipt_path(count))
            validate_update_metrics(receipt["update_metrics"])
            if (
                receipt["added_samples"] != count * 2048
                or receipt["update_count"] != count
                or receipt["model_id"] != run
                or receipt["previous_receipt_sha256"] != previous
                or receipt["source_hash"] != identity.source_hash
                or receipt["execution_identity_hash"]
                != __import__("scripts.stage_f21", fromlist=["sha256_json"]).sha256_json(
                    __import__("dataclasses").asdict(identity)
                )
            ):
                raise ValueError("formal update receipt chain differs")
            expected_exposures = 8192 if run.endswith("R") else 0
            if receipt["update_metrics"]["replay_exposures"] != expected_exposures:
                raise ValueError("replay exposures differ")
            previous = sha(store.receipt_path(count))
    counts = {}
    for split in ("CAL", "DEV"):
        expected = tasks(split)
        saved = read(RUN_ROOT / f"{split.lower()}_task_manifest.json")["tasks"]
        result = read(RUN_ROOT / f"{split.lower()}_result.json")
        if saved != expected:
            raise ValueError("frozen task identity differs")
        seen = set()
        for number, spec in enumerate(expected):
            check(finish)
            path = RUN_ROOT / split.lower() / "transactions" / f"{number:05d}.json"
            if result["transaction_sha256"].get(str(number)) != sha(path):
                raise ValueError("raw transaction SHA differs")
            value = read(path)
            if value["spec"] != spec or len(value["rows"]) != 4 or value["status"] != "COMMITTED":
                raise ValueError("transaction incomplete")
            from scripts.stage_f20 import balanced_assignments
            from scripts.stage_f39_f41 import TABLE_TEMPLATES

            assignments = balanced_assignments(
                TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"]
            )
            for row in value["rows"]:
                seat = row["focal"]
                key = (number, seat)
                if (
                    type(seat) is not int
                    or seat not in range(4)
                    or key in seen
                    or row["spec"] != spec
                    or row["labels"] != list(assignments[seat])
                ):
                    raise ValueError("seat/rotation/row binding differs")
                seen.add(key)
                if (
                    type(row["model_inference_calls"]) is not int
                    or not 0 < row["focal_model_inference_calls"] <= row["model_inference_calls"]
                ):
                    raise ValueError("inference count differs")
        if len(seen) != len(expected) * 4:
            raise ValueError("incomplete game inventory")
        counts[split] = dict(tasks=len(expected), games=len(seen))
    value = dict(
        status="PASS",
        splits=counts,
        formal_samples=1572864,
        formal_updates=768,
        replay_exposures=3145728,
    )
    publish(RUN_ROOT / "data_integrity.json", value)
    return value


def extract(finish: float) -> dict[str, Any]:
    tensors = {
        t: {m: np.full((7, 64 if t == "X01" else 32, 4), -1, dtype=np.int64) for m in METRICS}
        for t in TABLES
    }
    tasks = read(RUN_ROOT / "dev_task_manifest.json")["tasks"]
    hashes = read(RUN_ROOT / "dev_result.json")["transaction_sha256"]
    for number, spec in enumerate(tasks):
        check(finish)
        path = RUN_ROOT / "dev/transactions" / f"{number:05d}.json"
        if sha(path) != hashes[str(number)]:
            raise ValueError("statistics raw SHA differs")
        for row in read(path)["rows"]:
            p = row["players"][row["focal"]]
            rank = p["rank"]
            if type(rank) is not int or type(p["first_place"]) is not bool:
                raise ValueError("noninteger terminal metric")
            values = (
                rank,
                int(p["first_place"]),
                int(rank == max(v["rank"] for v in row["players"])),
                int(rank == 4),
            )
            index = (CONDITIONS.index(spec["model_id"]), spec["seed_index"], row["focal"])
            for metric, value in zip(METRICS, values, strict=True):
                if tensors[spec["table_id"]][metric][index] != -1:
                    raise ValueError("duplicate raw cell")
                tensors[spec["table_id"]][metric][index] = value
    if any((a < 0).any() for m in tensors.values() for a in m.values()):
        raise ValueError("missing raw cells")
    return tensors


def replay(finish: float) -> dict[str, Any]:
    from scripts.f46_trace import verify_replay

    counts = {}
    for split in ("CAL", "DEV"):
        inventory = read(RUN_ROOT / f"{split.lower()}_task_manifest.json")["tasks"]
        hashes = read(RUN_ROOT / f"{split.lower()}_result.json")["transaction_sha256"]
        count = 0
        for number, spec in enumerate(inventory):
            if spec["seed_index"] >= (2 if split == "CAL" else 8):
                continue
            check(finish)
            path = RUN_ROOT / split.lower() / "transactions" / f"{number:05d}.json"
            if sha(path) != hashes[str(number)]:
                raise ValueError("fixed replay source SHA differs")
            for row in read(path)["rows"]:
                trace = row["trace"]
                if (
                    trace is None
                    or trace["seed"] != spec["seed"]
                    or trace["focal"] != row["focal"]
                    or trace["terminal_digest"] != row["terminal_digest"]
                ):
                    raise ValueError("fixed replay trace identity differs")
                if verify_replay(trace, min(time_limit(finish), finish))["status"] != "PASS":
                    raise ValueError("fixed dual replay failed")
                count += 1
        if count != (224 if split == "CAL" else 896):
            raise ValueError("fixed replay count differs")
        counts[split] = count
    result = dict(status="PASS", games=counts, validation_inference_calls=0)
    publish(RUN_ROOT / "fixed_replay.json", result)
    return result


def time_limit(finish: float) -> float:
    import time

    return min(time.time() + 900, finish)
