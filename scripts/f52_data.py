"""F52 reads immutable F46 transactions; never evaluates a new scientific game."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from scripts.f52_context import CONDITIONS, INPUT_ROOT, ORIGIN_SOURCE_SHA, TABLES, read
from scripts.f52_protocol import canonical, check, publish, sha

ORIGIN_PROTOCOL = "stage_f46_bidirectional_role_swap_v1"
ORIGIN_SCOPE = "FROZEN_POLICY_MECHANISM_EVALUATION"
METRICS = ("rank", "first", "tied_last", "native_fourth")


def bindings(origin: Path = INPUT_ROOT) -> dict[str, Any]:
    from scripts.f46_policy import source_pair

    if sha(origin / "source_manifest.json") != ORIGIN_SOURCE_SHA:
        raise ValueError("origin.source_manifest SHA mismatch")
    inputs = read(origin / "input_manifest.json")
    sources = inputs["model_sources"]
    if set(sources) != {"H", "s0C", "s1C", "s2C"}:
        raise ValueError("origin.model_sources set differs")
    return {
        c: dict(
            role_source=sources[source_pair(c)[0]],
            other_source=sources[source_pair(c)[1]],
            routing_rule_version="CHOOSE_ROLE_ONLY_V1",
        )
        for c in CONDITIONS
    }


def expected_tasks(split: str, origin: Path = INPUT_ROOT) -> list[dict[str, Any]]:
    if split not in {"CAL", "DEV"}:
        raise ValueError("F52 only imports existing CAL/DEV")
    models = bindings(origin)
    seeds = read(origin / "seed_manifest.json")["namespaces"][split]
    count = 4 if split == "CAL" else 64
    if seeds["count"] != count or seeds["stride"] != 1 or type(seeds["base"]) is not int:
        raise ValueError("origin seed namespace differs")
    common = dict(
        source_hash=ORIGIN_SOURCE_SHA,
        input_hash=sha(origin / "input_manifest.json"),
        seed_hash=sha(origin / "seed_manifest.json"),
        window_hash=sha(origin / "implementation_window.json"),
        scope=ORIGIN_SCOPE,
        protocol=ORIGIN_PROTOCOL,
    )
    return [
        dict(
            task_id=f"{split}/{i:03d}/{table}/{model}",
            kind=split,
            model_id=model,
            table_id=table,
            seed_index=i,
            seed=seeds["base"] + i,
            focal_seats=[0, 1, 2, 3],
            model_binding=models[model],
            **common,
        )
        for i in range(count)
        for table in TABLES
        if split == "CAL" or table == "X01" or i < 32
        for model in CONDITIONS
    ]


def tasks(split: str, origin: Path = INPUT_ROOT) -> list[dict[str, Any]]:
    saved = read(origin / f"{split.lower()}_task_manifest.json")["tasks"]
    expected = expected_tasks(split, origin)
    if canonical(saved) != canonical(expected):
        raise ValueError(f"{split}.task_manifest: missing, duplicate, reordered, or changed task")
    return expected


def transaction(origin: Path, spec: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    from scripts.f46_evaluation import validate_rows

    folder = (
        origin
        / "evaluation"
        / spec["kind"]
        / spec["model_id"]
        / spec["table_id"]
        / f"seed_{spec['seed_index']:04d}"
    )
    receipt = read(folder / "commit.json")
    shard = read(folder / "shard.json")
    digest = sha(folder / "shard.json")
    if (
        receipt["task_id"] != spec["task_id"]
        or receipt["sha256"] != digest
        or canonical(shard["spec"]) != canonical(spec)
    ):
        raise ValueError(f"{spec['task_id']}.transaction identity/SHA differs")
    validate_rows(shard["rows"], spec)  # Pure structural validation; no old execution entrypoint.
    return shard["rows"], {
        str(folder / "shard.json"): digest,
        str(folder / "commit.json"): sha(folder / "commit.json"),
    }


def verify_inputs(finish: float) -> dict[str, Any]:
    from scripts.f52_context import ORIGIN_WORKSPACE, RUN_ROOT
    from scripts.stage_f39_f41 import model_identity

    new = read(RUN_ROOT / "input_manifest.json")
    for text, digest in new["origin_artifacts"].items():
        check(finish)
        if sha(Path(text)) != digest:
            raise ValueError(f"origin_artifacts.{text}: SHA differs")
    source = read(INPUT_ROOT / "source_manifest.json")
    for name, digest in source["files"].items():
        check(finish)
        if sha(ORIGIN_WORKSPACE / name) != digest:
            raise ValueError(f"origin.source.{name}: changed")
    inputs = read(INPUT_ROOT / "input_manifest.json")
    for text, digest in inputs["runtime_asset_hashes"].items():
        check(finish)
        if sha(Path(text)) != digest:
            raise ValueError(f"origin.runtime_asset.{text}: changed")
    for model, record in inputs["model_sources"].items():
        checkpoint, config = Path(record["checkpoint_path"]), Path(record["config_path"])
        if (
            sha(checkpoint) != record["checkpoint_sha256"]
            or sha(config) != record["config_sha256"]
            or model_identity(checkpoint, config) != record["identity"]
        ):
            raise ValueError(f"model.{model}: actual weight/config/schema identity differs")
        if model != "H":
            folder = checkpoint.parent.parent
            current = read(folder / "latest.json")["current"]
            if (current["added_samples"], current["update_count"], current["sha256"]) != (
                262144,
                128,
                record["checkpoint_sha256"],
            ):
                raise ValueError(f"model.{model}: F45 formal endpoint counters differ")
            receipts = sorted((folder / "receipts").glob("update_*.json"))
            if [p.name for p in receipts] != [f"update_{i:06d}.json" for i in range(1, 129)]:
                raise ValueError(f"model.{model}: F45 transaction chain coverage differs")
            for path in receipts:
                if inputs["runtime_asset_hashes"].get(str(path)) != sha(path):
                    raise ValueError(f"model.{model}.{path.name}: frozen transaction differs")
    return dict(
        status="PASS",
        original_source_sha256=ORIGIN_SOURCE_SHA,
        models=4,
        formal_C_receipts=384,
        scientific_updates=0,
    )


def integrity(finish: float, output: Path) -> dict[str, Any]:
    from scripts.f46_evaluation import OperationDeadline

    start = time.time()
    verify_inputs(finish)
    inventory: dict[str, str] = {}
    counts: dict[str, Any] = {}
    for split, expected_count in (("CAL", 160), ("DEV", 1600)):
        manifest = tasks(split)
        if len(manifest) != expected_count:
            raise ValueError(f"{split}.task count differs")
        inference = focal = traces = 0
        for spec in manifest:
            check(finish)
            with OperationDeadline(min(finish, time.time() + 900)):
                rows, hashes = transaction(INPUT_ROOT, spec)
            inventory.update(hashes)
            inference += sum(row["model_inference_calls"] for row in rows)
            focal += sum(row["focal_model_inference_calls"] for row in rows)
            traces += sum(row["trace"] is not None for row in rows)
        actual_receipts = list((INPUT_ROOT / "evaluation" / split).glob("*/*/seed_*/commit.json"))
        if len(actual_receipts) != expected_count:
            raise ValueError(f"{split}: unexpected extra transaction")
        original = read(INPUT_ROOT / f"{split.lower()}_result.json")
        if (
            original["games"] != expected_count * 4
            or original["model_inference_calls"] != inference
        ):
            raise ValueError(f"{split}.original totals differ")
        if traces != (320 if split == "CAL" else 1280):
            raise ValueError(f"{split}.fixed trace coverage differs")
        counts[split] = dict(
            tasks=expected_count,
            games=expected_count * 4,
            model_inference_calls=inference,
            focal_model_inference_calls=focal,
            trace_games=traces,
        )
    publish(output / "origin_transaction_index.json", inventory)
    result = dict(
        status="PASS",
        splits=counts,
        scientific_new_games=0,
        scientific_new_updates=0,
        wall_seconds=time.time() - start,
        transaction_index_sha256=sha(output / "origin_transaction_index.json"),
    )
    publish(output / "data_integrity.json", result)
    return result


def replay(finish: float, output: Path) -> dict[str, Any]:
    from scripts.f46_evaluation import OperationDeadline
    from scripts.f46_trace import verify_replay

    start = time.time()
    counts = {}
    for split in ("CAL", "DEV"):
        count = decisions = roles = 0
        for spec in tasks(split):
            if spec["seed_index"] >= (2 if split == "CAL" else 8):
                continue
            check(finish)
            with OperationDeadline(min(finish, time.time() + 900)):
                rows, _ = transaction(INPUT_ROOT, spec)
                for row in rows:
                    proof = verify_replay(row["trace"], min(finish, time.time() + 900))
                    if proof["status"] != "PASS":
                        raise ValueError(f"{spec['task_id']}: independent dual replay failed")
                    count += 1
                    decisions += row["decisions"]
                    roles += sum(row["role_counts"].values())
        if count != (320 if split == "CAL" else 1280):
            raise ValueError(f"{split}.independent replay count differs")
        counts[split] = dict(games=count, decisions=decisions, role_choices=roles)
    result = dict(
        status="PASS",
        counts=counts,
        validation_inference_calls=0,
        scientific_new_games=0,
        wall_seconds=time.time() - start,
        method="FROZEN_ACTION_STREAM_AND_INDEPENDENT_CORE_SEMANTIC_REPLAY",
    )
    publish(output / "fixed_replay.json", result)
    return result


def extract(finish: float) -> tuple[dict[str, Any], dict[str, Any]]:
    import numpy as np

    matrices = {
        t: {k: np.full((10, 64 if t == "X01" else 32, 4), -1, dtype=np.int64) for k in METRICS}
        for t in TABLES
    }
    behavior: dict[str, Any] = {t: {c: {} for c in CONDITIONS} for t in TABLES}
    for spec in tasks("DEV"):
        check(finish)
        rows, _ = transaction(INPUT_ROOT, spec)
        for row in rows:
            p = row["players"][row["focal"]]
            rank = p["rank"]
            if type(rank) is not int:
                raise ValueError("raw rank must be integer")
            values = (
                rank,
                int(p["first_place"]),
                int(rank == max(p["rank"] for p in row["players"])),
                int(rank == 4),
            )
            index = (CONDITIONS.index(spec["model_id"]), spec["seed_index"], row["focal"])
            for metric, value in zip(METRICS, values, strict=True):
                tensor = matrices[spec["table_id"]][metric]
                if tensor[index] != -1:
                    raise ValueError(f"{spec['task_id']}.{row['focal']}: duplicate tensor cell")
                tensor[index] = value
            target = behavior[spec["table_id"]][spec["model_id"]]
            for key, value in p["behavior"].items():
                entries = (
                    {"role_" + k: v for k, v in value.items()}
                    if key == "role_frequencies"
                    else {key: value}
                )
                for label, count in entries.items():
                    if type(count) is not int:
                        raise ValueError(f"behavior.{label}: noninteger count")
                    target[label] = target.get(label, 0) + count
    if any(np.any(x < 0) for table in matrices.values() for x in table.values()):
        raise ValueError("missing tensor cell")
    return matrices, behavior
