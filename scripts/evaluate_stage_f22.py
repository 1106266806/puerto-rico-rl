"""Select one F21 standard-PPO endpoint and confirm it on fresh games.

This module deliberately has no training imports or checkpoint-writing path.  All
game execution uses the frozen F21 evaluator; F22 owns only provenance, task
selection, scheduling, and fixed-checkpoint statistics.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import traceback
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads, require_torch  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import complete_stage_f21_holdout as prior  # noqa: E402
from scripts import evaluate_stage_f21 as old_eval  # noqa: E402
from scripts import train_stage_f21 as old_train  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    atomic_json,
    file_sha256,
    focal_policy_map,
    progression_intersects,
)
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

PROTOCOL = "stage_f22_candidate_confirmation_v1"
ORIGIN = prior.ORIGIN
PRIOR = prior.RUN_ROOT
RUN_ROOT = ROOT / "runs/strategy_diagnostics/stage_f22_candidate_confirmation"
CANDIDATES = ("r0A", "r1A", "r2A")
DEV_MODELS = ("D0",) + CANDIDATES
TARGET_ADDED_SAMPLES = 1_048_576
TOTAL_SECONDS = 12 * 3600
FINALIZATION_SECONDS = 3600
MAX_SHARD_SECONDS = 900
SAFETY_FACTOR = 1.25
CALIBRATION_SEEDS = 6
CONFIRMATION_SEEDS = 192
BOOTSTRAP_REPETITIONS = 10_000
BOOTSTRAP_SEED = 22022
EXPECTED_SHARDS = {"CALIBRATION": 156, "CONFIRM": 4992}
SOURCE_FILES = (
    "scripts/evaluate_stage_f22.py",
    "tests/training/test_stage_f22_evaluation.py",
    "docs/stage-f22-candidate-confirmation.md",
)
PROTOCOLS = tuple(F4_PROTOCOL_TEMPLATES)
MIXED_NAMES = frozenset(f"M{i}" for i in range(7, 13))
CONTROL_NAMES = frozenset(("M1", "M2", "M3", "M4", "M13"))


def now_utc(stamp: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if stamp is None else stamp, UTC).isoformat()


def write_once(path: Path, value: Mapping[str, Any]) -> None:
    if path.exists():
        if read_json(path) != dict(value):
            raise ProtocolViolation(f"frozen artifact differs: {path}")
    else:
        atomic_json(path, value)


def manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    if (
        value.get("protocol") != PROTOCOL
        or value.get("workers") != 4
        or value.get("torch_threads") != 1
        or float(value["deadline_at"]) != float(value["started_at"]) + TOTAL_SECONDS
        or float(value["eval_finish_at"]) != float(value["deadline_at"]) - FINALIZATION_SECONDS
    ):
        raise ProtocolViolation("F22 immutable identity or 12-hour clock changed")
    return value


def checkpoint(root: Path, name: str, *, status: str, evidence: Any, next_command: str) -> None:
    atomic_json(
        root / "checkpoints" / f"{name}.json",
        {"status": status, "at": now_utc(), "evidence": evidence, "next_command": next_command},
    )


def protocol_groups() -> tuple[list[int], list[int]]:
    if len(PROTOCOLS) != 13 or len(set(PROTOCOLS)) != 13:
        raise ProtocolViolation("F4 protocol inventory differs")
    names = [name.split("_")[0] for name in PROTOCOLS]
    mixed = [i for i, name in enumerate(names) if name in MIXED_NAMES]
    controls = [i for i, name in enumerate(names) if name in CONTROL_NAMES]
    if (
        len(mixed) != 6
        or len(controls) != 5
        or {names[i] for i in mixed} != MIXED_NAMES
        or {names[i] for i in controls} != CONTROL_NAMES
        or set(mixed) & set(controls)
    ):
        raise ProtocolViolation("F4 named ecology groups differ")
    return mixed, controls


def select_candidate(
    ranks: np.ndarray, first: np.ndarray, mixed: Sequence[int], controls: Sequence[int]
) -> tuple[str | None, dict[str, Any]]:
    if ranks.shape != (4, 13, 12, 4) or first.shape != ranks.shape:
        raise ValueError("wrong DEV tensor shape")
    if (
        not np.isfinite(ranks).all()
        or not np.isin(ranks, (1, 2, 3, 4)).all()
        or not np.isin(first, (0, 1)).all()
    ):
        raise ValueError("invalid DEV outcome")
    if (
        len(mixed) != 6
        or len(controls) != 5
        or any(not isinstance(i, int) or not 0 <= i < 13 for i in (*mixed, *controls))
        or len(set((*mixed, *controls))) != 11
    ):
        raise ValueError("invalid protocol indices")
    eligible: list[tuple[int, int, str]] = []
    table: dict[str, Any] = {}
    games_per_protocol = 12 * 4
    for index, run_id in enumerate(CANDIDATES, start=1):
        rank_sum = (ranks[0] - ranks[index]).sum(axis=(1, 2)).astype(np.int64)
        first_sum = (first[index] - first[0]).sum(axis=(1, 2)).astype(np.int64)
        mixed_sum = int(rank_sum[list(mixed)].sum())
        macro_sum = int(rank_sum.sum())
        checks = {
            "primary": 10 * mixed_sum >= 6 * games_per_protocol,
            "control_rank": bool(np.all(10 * rank_sum[list(controls)] >= -games_per_protocol)),
            "control_first": bool(
                np.all(100 * first_sum[list(controls)] >= -3 * games_per_protocol)
            ),
            "mixed_floor": bool(np.all(10 * rank_sum[list(mixed)] >= -games_per_protocol)),
            "macro": macro_sum >= 0,
        }
        table[run_id] = {
            "checks": checks,
            "rank_sum_by_protocol": rank_sum.tolist(),
            "first_sum_by_protocol": first_sum.tolist(),
            "mixed_rank_gain": mixed_sum / (6 * games_per_protocol),
            "macro_rank_gain": macro_sum / (13 * games_per_protocol),
        }
        if all(checks.values()):
            eligible.append((-mixed_sum, -macro_sum, run_id))
    return (min(eligible)[2] if eligible else None), table


def source_identity() -> dict[str, Any]:
    previous = prior.validate_origin_code()
    prior.verify_frozen_source(PRIOR)
    return {
        "protocol": PROTOCOL,
        "origin_source_sha256": file_sha256(ORIGIN / "source_manifest.json"),
        "prior_source_sha256": file_sha256(PRIOR / "source_manifest.json"),
        "origin_recorded_file_count": len(previous["files"]),
        "files": {name: file_sha256(ROOT / name) for name in SOURCE_FILES},
        "runtime": previous["runtime"],
    }


def freeze_source(root: Path = RUN_ROOT) -> str:
    write_once(root / "source_manifest.json", source_identity())
    return verify_source(root)


def verify_source(root: Path = RUN_ROOT) -> str:
    path = root / "source_manifest.json"
    if read_json(path) != source_identity():
        raise ProtocolViolation("F22 source changed after freeze")
    return file_sha256(path)


def dev_specs() -> list[dict[str, Any]]:
    frozen = read_json(ORIGIN / "frozen_plan.json")
    models = prior.model_paths()
    origin_input = read_json(ORIGIN / "input_manifest.json")
    source_hash = file_sha256(ORIGIN / "source_manifest.json")
    output: list[dict[str, Any]] = []
    for model, samples, protocol, index, seed in frozen["tasks"]["shards"]["DEV"]:
        path, digest = models[model]
        output.append(
            {
                "split": "DEV",
                "candidate_id": model,
                "checkpoint_samples": samples,
                "protocol": protocol,
                "seed_index": index,
                "seed": seed,
                "checkpoint": str(path),
                "checkpoint_sha256": digest,
                "source_manifest_hash": source_hash,
                "opponent_registry_hash": origin_input["opponent_registry_hash"],
                "task_id": f"eval/DEV/{model}/{protocol}/{index:04d}",
            }
        )
    if len(output) != 1092:
        raise ProtocolViolation("original DEV plan count differs")
    return output


def verify_dev() -> dict[str, Any]:
    summary = read_json(ORIGIN / "evaluation/DEV/summary.json")
    specs = dev_specs()
    if summary.get("complete_shards") != 1092 or summary.get("games") != 4368:
        raise ProtocolViolation("original DEV summary incomplete")
    hashes = summary["artifact_hashes"]
    if set(hashes) != {spec["task_id"] for spec in specs}:
        raise ProtocolViolation("original DEV artifact inventory differs")
    for spec in specs:
        path = old_eval.shard_path(ORIGIN, spec)
        if file_sha256(path) != hashes[spec["task_id"]]:
            raise ProtocolViolation(f"original DEV hash differs: {spec['task_id']}")
        record = read_json(path)
        if record.get("identity") != spec["task_id"]:
            raise ProtocolViolation("original DEV task identity differs")
        old_eval.validate_complete_shard(record["rows"], spec)
    return {"summary_sha256": file_sha256(ORIGIN / "evaluation/DEV/summary.json"), "shards": 1092}


def preflight(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    if time.time() >= float(state["deadline_at"]):
        raise TimeoutError("F22 12-hour deadline reached")
    if (ORIGIN / "controller.lock").exists() or (PRIOR / "controller.lock").exists():
        raise ProtocolViolation("historical controller remains locked")
    previous_final = read_json(PRIOR / "final.json")
    if previous_final.get("status") != "COMPLETE":
        raise ProtocolViolation("F21.2 is not COMPLETE")
    if read_json(PRIOR / "validation.json").get("status") != "PASS":
        raise ProtocolViolation("F21.2 engineering validation not PASS")
    prior.verify_frozen_source(PRIOR)
    prior.verify_origin_files(PRIOR)
    prior.validate_training_endpoints()
    origin_final = read_json(ORIGIN / "final_execution.json")
    if origin_final.get("execution_status") != "INCOMPLETE":
        raise ProtocolViolation("F21 v3 historical status differs")
    dev = verify_dev()
    prior.validate_complete_inventory(PRIOR)
    protected = {
        "origin": {name: file_sha256(ORIGIN / name) for name in prior.ORIGIN_FILES},
        "prior": {
            name: file_sha256(PRIOR / name)
            for name in (
                "manifest.json",
                "source_manifest.json",
                "inventory.json",
                "validation.json",
                "summary.json",
                "final.json",
            )
        },
        "dev": dev,
        "models": {name: digest for name, (_path, digest) in prior.model_paths().items()},
    }
    write_once(root / "input_manifest.json", protected)
    checkpoint(
        root, "G0", status="PASS", evidence="input_manifest.json", next_command="--mode select"
    )
    return {"status": "PASS", "dev": dev}


def select(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "selection.json"
    if saved.exists():
        value = read_json(saved)
        if value["dev_summary_sha256"] != file_sha256(ORIGIN / "evaluation/DEV/summary.json"):
            raise ProtocolViolation("saved DEV selection source changed")
        return value
    verify_dev()
    specs = [spec for spec in dev_specs() if spec["candidate_id"] in DEV_MODELS]
    if len(specs) != 624:
        raise ProtocolViolation("selection DEV shard count differs")
    tensor = np.full((4, 13, 12, 4), np.nan)
    first = np.full_like(tensor, np.nan)
    for spec in specs:
        record = read_json(old_eval.shard_path(ORIGIN, spec))
        for row in record["rows"]:
            key = (
                DEV_MODELS.index(spec["candidate_id"]),
                PROTOCOLS.index(spec["protocol"]),
                int(spec["seed_index"]),
                int(row["focal"]),
            )
            if np.isfinite(tensor[key]):
                raise ProtocolViolation("duplicate DEV selection row")
            tensor[key] = row["terminal_rank"]
            first[key] = row["first_place"]
    mixed, controls = protocol_groups()
    selected, table = select_candidate(tensor, first, mixed, controls)
    paths = prior.model_paths()
    value = {
        "protocol": PROTOCOL,
        "selected": selected,
        "table": table,
        "dev_shards": len(specs),
        "dev_summary_sha256": file_sha256(ORIGIN / "evaluation/DEV/summary.json"),
        "selected_checkpoint": str(paths[selected][0]) if selected else None,
        "selected_sha256": paths[selected][1] if selected else None,
        "rules": (
            "DEV point-estimate primary, controls, mixed floor, macro; mixed then macro then run_id"
        ),
    }
    write_once(saved, value)
    checkpoint(root, "G1", status="PASS", evidence="selection.json", next_command="--mode replay")
    return value


def _progressions_and_values() -> tuple[list[tuple[int, int, int]], set[int], dict[str, Any]]:
    """Read the historical audit, then prove v3's executed training bounds."""
    history_path = ROOT / "runs/engineering_validation/stage_f21_v3/seed_history.json"
    history = read_json(history_path)
    progressions: list[tuple[int, int, int]] = [
        (int(item[0]), int(item[1]), int(item[2])) for item in history["progressions"]
    ]
    values = {int(item) for item in history["values"]}
    origin_seeds = read_json(ORIGIN / "seed_manifest.json")
    if origin_seeds.get("protocol") != prior.ORIGIN_PROTOCOL:
        raise ProtocolViolation("v3 seed manifest protocol differs")
    namespaces = origin_seeds["namespaces"]
    torch = require_torch()
    cursors: dict[str, int] = {}
    evidence: dict[str, Any] = {}
    for kind, expected_samples in (("formal", TARGET_ADDED_SAMPLES), ("pilot", 16_384)):
        for replicate in range(3):
            pair = []
            for arm in ("A", "B"):
                run_id = f"r{replicate}{arm}"
                directory = ORIGIN / kind / run_id
                pointer = read_json(directory / "latest.json")
                current = pointer["current"]
                path = directory / current["relative_path"]
                if (
                    int(current["added_samples"]) != expected_samples
                    or int(current["update_count"]) != expected_samples // 2048
                    or file_sha256(path) != current["sha256"]
                ):
                    raise ProtocolViolation(
                        f"v3 {kind} committed training pointer differs: {run_id}"
                    )
                payload = torch.load(path, map_location="cpu", weights_only=False)
                stage = payload["stage_f21_state"]
                identity = stage["recovery_identity"]
                namespace = f"{'TRAIN' if kind == 'formal' else 'PILOT_TRAIN'}_r{replicate}"
                base = int(namespaces[namespace]["base"])
                cursor = int(stage["collector_state"]["episode_cursor"])
                if (
                    identity["protocol"] != prior.ORIGIN_PROTOCOL
                    or int(identity["training_seed"]) != base
                    or int(stage["added_samples"]) != expected_samples
                    or not 0 < cursor <= int(namespaces[namespace]["count"])
                ):
                    raise ProtocolViolation(f"v3 {kind} cursor/namespace differs: {run_id}")
                cursors[f"{kind}/{run_id}"] = cursor
                evidence[f"{kind}/{run_id}"] = {
                    "path": str(path),
                    "sha256": current["sha256"],
                    "cursor": cursor,
                    "namespace": namespace,
                }
                pair.append(cursor)
            progressions.append((base, 1_000_003, max(pair)))
    # Historical reservations remain conservative exclusions, separately labeled.
    reservations = []
    for name, item in namespaces.items():
        triplet = (int(item["base"]), int(item["stride"]), int(item["count"]))
        progressions.append(triplet)
        reservations.append({"name": name, "progression": triplet})
    for entry in read_json(PRIOR / "inventory.json")["all_tasks"]:
        values.add(int(entry["seed"]))
    return (
        progressions,
        values,
        {
            "history_path": str(history_path),
            "history_sha256": file_sha256(history_path),
            "origin_seed_sha256": file_sha256(ORIGIN / "seed_manifest.json"),
            "checkpoint_cursors": cursors,
            "checkpoint_evidence": evidence,
            "reserved_not_necessarily_used": reservations,
        },
    )


def allocate_fresh_seeds(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "seed_manifest.json"
    if saved.exists():
        value = read_json(saved)
        if value["protocol"] != PROTOCOL:
            raise ProtocolViolation("saved F22 seeds have wrong protocol")
        return value
    progressions, values, provenance = _progressions_and_values()
    allocations: dict[str, Any] = {}
    for name, count in (("CALIBRATION", 6), ("CONFIRM", 192)):
        for base in range(260_000_000, 260_010_000):
            candidate = (base, 1, count)
            if any(base + offset in values for offset in range(count)):
                continue
            if any(progression_intersects(*candidate, *old) for old in progressions):
                continue
            allocations[name] = {"base": base, "stride": 1, "count": count}
            progressions.append(candidate)
            values.update(range(base, base + count))
            break
        else:
            raise ProtocolViolation(f"no isolated F22 namespace in 10,000 candidates: {name}")
    value = {
        "protocol": PROTOCOL,
        "namespaces": allocations,
        "provenance": provenance,
        "historical_progression_count": len(progressions) - 2,
        "historical_literal_count": len(values) - 198,
    }
    write_once(saved, value)
    return value


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F22 split")
    selected = read_json(root / "selection.json")["selected"]
    if selected not in CANDIDATES:
        raise ProtocolViolation("no frozen eligible candidate")
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    source_hash = verify_source(root)
    input_data = read_json(ORIGIN / "input_manifest.json")
    models = prior.model_paths()
    count = CALIBRATION_SEEDS if split == "CALIBRATION" else CONFIRMATION_SEEDS
    if int(seeds["count"]) != count or int(seeds["stride"]) != 1:
        raise ProtocolViolation("F22 seed namespace differs")
    specs = []
    for index in range(count):
        seed = int(seeds["base"]) + index
        for protocol in PROTOCOLS:
            for candidate in ("D0", selected):
                checkpoint_path, checkpoint_hash = models[candidate]
                specs.append(
                    {
                        "split": split,
                        "candidate_id": candidate,
                        "checkpoint_samples": 0 if candidate == "D0" else TARGET_ADDED_SAMPLES,
                        "protocol": protocol,
                        "seed_index": index,
                        "seed": seed,
                        "checkpoint": str(checkpoint_path),
                        "checkpoint_sha256": checkpoint_hash,
                        "source_manifest_hash": source_hash,
                        "opponent_registry_hash": input_data["opponent_registry_hash"],
                        "task_id": f"eval/{split}/{candidate}/{protocol}/{index:04d}",
                    }
                )
    keys = [item["task_id"] for item in specs]
    if len(specs) != EXPECTED_SHARDS[split] or len(set(keys)) != len(keys):
        raise ProtocolViolation("F22 task count/uniqueness differs")
    return specs


def freeze_tasks(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = {
        "protocol": PROTOCOL,
        "manifest_sha256": file_sha256(root / "manifest.json"),
        "input_sha256": file_sha256(root / "input_manifest.json"),
        "source_sha256": verify_source(root),
        "selection_sha256": file_sha256(root / "selection.json"),
        "seed_sha256": file_sha256(root / "seed_manifest.json"),
        "tasks": {split: task_specs(root, split) for split in EXPECTED_SHARDS},
    }
    write_once(root / "task_manifest.json", value)
    return value


def verify_tasks(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "task_manifest.json")
    if value["protocol"] != PROTOCOL:
        raise ProtocolViolation("F22 task protocol differs")
    for name, path in (
        ("manifest_sha256", root / "manifest.json"),
        ("input_sha256", root / "input_manifest.json"),
        ("source_sha256", root / "source_manifest.json"),
        ("selection_sha256", root / "selection.json"),
        ("seed_sha256", root / "seed_manifest.json"),
    ):
        if value[name] != file_sha256(path):
            raise ProtocolViolation(f"F22 task input changed: {name}")
    for split in EXPECTED_SHARDS:
        if value["tasks"][split] != task_specs(root, split):
            raise ProtocolViolation(f"F22 frozen {split} inventory differs")
    return value


def replay(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "replay.json"
    if saved.exists():
        value = read_json(saved)
        if value.get("status") != "PASS" or value.get("source_sha256") != verify_source(root):
            raise ProtocolViolation("saved F22 replay identity differs")
        return value
    selected = read_json(root / "selection.json")["selected"]
    if selected not in CANDIDATES:
        raise ProtocolViolation("replay requires selected A endpoint")
    original_specs = [
        spec
        for spec in dev_specs()
        if spec["candidate_id"] in ("D0", selected) and spec["seed_index"] == 0
    ]
    if len(original_specs) != 26:
        raise ProtocolViolation("fixed F22 replay needs 26 DEV shards")
    started = time.perf_counter()
    cases = []
    for spec in original_specs:
        existing = read_json(old_eval.shard_path(ORIGIN, spec))["rows"]
        same = prior.execute_games(spec, prior.load_policies(spec), time.time() + 300)
        other = prior.cross_process_rows(spec)
        if same != existing or other != existing:
            mismatch = next(
                (
                    i
                    for i, (a, b, c) in enumerate(zip(existing, same, other, strict=True))
                    if a != b or a != c
                ),
                None,
            )
            atomic_json(
                root / "replay_difference.json",
                {
                    "task_id": spec["task_id"],
                    "first_row": mismatch,
                    "expected": existing[mismatch] if mismatch is not None else None,
                    "same": same[mismatch] if mismatch is not None else None,
                    "cross": other[mismatch] if mismatch is not None else None,
                },
            )
            raise ProtocolViolation(f"F22 replay diverged: {spec['task_id']}")
        cases.append(
            {"task_id": spec["task_id"], "sha256": file_sha256(old_eval.shard_path(ORIGIN, spec))}
        )
    value = {
        "status": "PASS",
        "source_sha256": verify_source(root),
        "cases": cases,
        "shards": len(cases),
        "games_per_pass": 104,
        "seconds": time.perf_counter() - started,
        "completed_at": now_utc(),
    }
    write_once(saved, value)
    checkpoint(root, "G2", status="PASS", evidence="replay.json", next_command="--mode calibrate")
    return value


def new_shard_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def validated_shard(root: Path, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    path = new_shard_path(root, spec)
    if not path.exists():
        return None
    record = read_json(path)
    if any(
        record.get(key) != expected
        for key, expected in (
            ("execution_protocol", PROTOCOL),
            ("execution_source_hash", spec["source_manifest_hash"]),
            ("origin_protocol", prior.ORIGIN_PROTOCOL),
            ("origin_source_hash", file_sha256(ORIGIN / "source_manifest.json")),
            ("task_id", spec["task_id"]),
            ("task_manifest_sha256", file_sha256(root / "task_manifest.json")),
        )
    ):
        raise ProtocolViolation(f"F22 shard provenance differs: {spec['task_id']}")
    old_eval.validate_complete_shard(record["rows"], spec)
    if any(
        not row.get("action_digest") or not row.get("rng_state_digest") for row in record["rows"]
    ):
        raise ProtocolViolation(f"F22 shard action/RNG digest absent: {spec['task_id']}")
    seconds = float(record["game_seconds"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ProtocolViolation("F22 shard timing invalid")
    return {"task_id": spec["task_id"], "sha256": file_sha256(path), "seconds": seconds, "rows": 4}


def _eval_worker(connection: Any, root_text: str) -> None:
    try:
        root = Path(root_text)
        started = time.perf_counter()
        source_hash = verify_source(root)
        plan = verify_tasks(root)
        task_lookup = {
            spec["task_id"]: spec for split in EXPECTED_SHARDS for spec in plan["tasks"][split]
        }
        configure_torch_threads(1)
        source = old_train.inputs()[1]
        frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
        models = prior.model_paths()
        selected = read_json(root / "selection.json")["selected"]
        policies_by_candidate = {}
        for name in ("D0", selected):
            checkpoint_path, expected_hash = models[name]
            if file_sha256(checkpoint_path) != expected_hash:
                raise ProtocolViolation(f"F22 worker model hash changed: {name}")
            model = load_model_policies(
                [
                    {
                        "id": "E",
                        "checkpoint": str(checkpoint_path),
                        "config": str(ROOT / "configs/ppo_stage_c.json"),
                    }
                ]
            )["E"]
            policies_by_candidate[name] = focal_policy_map(frozen, model)
        connection.send({"status": "READY", "load_seconds": time.perf_counter() - started})
        while True:
            request = connection.recv()
            if request == "STOP":
                break
            if not isinstance(request, dict) or request.get("op") != "EVAL":
                raise ProtocolViolation("F22 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if (
                spec["source_manifest_hash"] != source_hash
                or task_lookup.get(spec["task_id"]) != spec
                or models[spec["candidate_id"]][1] != spec["checkpoint_sha256"]
            ):
                raise ProtocolViolation("F22 worker task/model identity differs")
            began = time.perf_counter()
            rows = prior.execute_games(spec, policies_by_candidate[spec["candidate_id"]], deadline)
            old_eval.validate_complete_shard(rows, spec)
            check_deadline(deadline)
            path = new_shard_path(root, spec)
            if path.exists():
                raise ProtocolViolation("F22 committed shard already exists")
            seconds = time.perf_counter() - began
            atomic_json(
                path,
                {
                    "execution_protocol": PROTOCOL,
                    "execution_source_hash": source_hash,
                    "origin_protocol": prior.ORIGIN_PROTOCOL,
                    "origin_source_hash": file_sha256(ORIGIN / "source_manifest.json"),
                    "task_id": spec["task_id"],
                    "task_manifest_sha256": file_sha256(root / "task_manifest.json"),
                    "rows": rows,
                    "game_seconds": seconds,
                },
            )
            connection.send(
                {
                    "status": "COMMITTED",
                    "task_id": spec["task_id"],
                    "sha256": file_sha256(path),
                    "seconds": seconds,
                    "rows": 4,
                }
            )
    except BaseException as error:
        try:
            connection.send(
                {
                    "status": "ERROR",
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        connection.close()


def pause_requested(root: Path) -> bool:
    path = root / "pause_request.json"
    if not path.exists():
        return False
    request = read_json(path)
    ack = root / "pause_ack.json"
    return not ack.exists() or read_json(ack).get("request_id") != request.get("request_id")


def run_split(root: Path, split: str, workers: int) -> dict[str, Any]:
    if split not in EXPECTED_SHARDS or not 1 <= workers <= 4:
        raise ValueError("invalid F22 split/workers")
    state = manifest(root)
    if time.time() >= float(state["eval_finish_at"]):
        raise TimeoutError("F22 evaluation cutoff reached")
    verify_source(root)
    task_plan = verify_tasks(root)
    if read_json(root / "replay.json").get("status") != "PASS":
        raise ProtocolViolation("fixed replay not PASS")
    if split == "CONFIRM" and read_json(root / "budget.json").get("status") != "PASS":
        raise ProtocolViolation("F22 budget not PASS")
    specs = task_plan["tasks"][split]
    completed: dict[str, dict[str, Any]] = {}
    pending = []
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            pending.append(spec)
        else:
            completed[spec["task_id"]] = receipt
    queue = iter(pending)
    inflight: set[str] = set()
    intervals = (
        read_json(root / "timing_ledger.json") if (root / "timing_ledger.json").exists() else {}
    )
    begun = time.time()

    def next_job(_index: int) -> WorkerJob | None:
        now = time.time()
        if pause_requested(root) or now >= float(state["eval_finish_at"]):
            return None
        spec = next(queue, None)
        if spec is None:
            return None
        inflight.add(spec["task_id"])
        deadline = min(now + MAX_SHARD_SECONDS, float(state["eval_finish_at"]))
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return validated_shard(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        old = completed.get(job.task_id)
        if old is not None and old != receipt:
            raise ProtocolViolation("F22 conflicting duplicate commit")
        completed[job.task_id] = receipt
        inflight.discard(job.task_id)
        atomic_json(
            root / "progress.json",
            {
                "split": split,
                "complete": len(completed),
                "missing": EXPECTED_SHARDS[split] - len(completed),
                "updated_at": time.time(),
            },
        )

    try:
        if pending:
            supervise_workers(
                root=root,
                targets=[(_eval_worker, (str(root),)) for _ in range(min(workers, len(pending)))],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=lambda: (
                    len(completed) == EXPECTED_SHARDS[split]
                    or (pause_requested(root) and not inflight)
                ),
                phase_finish=float(state["eval_finish_at"]),
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=root / "evaluation" / split / "worker_events.json",
            )
    finally:
        intervals.setdefault(split, []).append({"started_at": begun, "ended_at": time.time()})
        atomic_json(root / "timing_ledger.json", intervals)
    if pause_requested(root) and len(completed) < EXPECTED_SHARDS[split]:
        request = read_json(root / "pause_request.json")
        atomic_json(
            root / "pause_ack.json",
            {"request_id": request["request_id"], "status": "PAUSED", "completed_at": time.time()},
        )
        status = "PAUSED"
    elif len(completed) == EXPECTED_SHARDS[split]:
        status = "PASS"
    else:
        raise ProtocolViolation("F22 split stopped with unaccounted missing shards")
    result = {
        "status": status,
        "split": split,
        "complete": len(completed),
        "missing": EXPECTED_SHARDS[split] - len(completed),
    }
    atomic_json(root / f"{split.lower()}_status.json", result)
    return result


def budget_feasible(
    manifest_value: Mapping[str, Any], now: float, estimates: Sequence[float]
) -> dict[str, Any]:
    values = [float(value) for value in estimates]
    if not values or not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("missing or invalid F22 timing")
    estimated = max(values)
    finish = float(manifest_value["deadline_at"]) - FINALIZATION_SECONDS
    return {
        "estimated_seconds": estimated,
        "eval_finish_at": finish,
        "feasible": now + SAFETY_FACTOR * estimated <= finish,
        "estimates": values,
        "frozen_at": now,
    }


def freeze_budget(root: Path = RUN_ROOT) -> dict[str, Any]:
    saved = root / "budget.json"
    if saved.exists():
        result = read_json(saved)
        if result["source_sha256"] != verify_source(root):
            raise ProtocolViolation("saved F22 budget source differs")
        return result
    specs = verify_tasks(root)["tasks"]["CALIBRATION"]
    receipts = [validated_shard(root, spec) for spec in specs]
    if any(item is None for item in receipts):
        raise ProtocolViolation("calibration incomplete, cannot freeze budget")
    ledger = read_json(root / "timing_ledger.json")
    intervals = ledger.get("CALIBRATION", [])
    if not intervals:
        raise ProtocolViolation("calibration activity intervals absent")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if wall <= 0 or not math.isfinite(wall):
        raise ProtocolViolation("calibration wall timing invalid")
    by_cell: dict[tuple[str, str], list[float]] = {}
    for spec, receipt in zip(specs, receipts, strict=True):
        assert receipt is not None
        by_cell.setdefault((spec["candidate_id"], spec["protocol"]), []).append(
            float(receipt["seconds"])
        )
    if len(by_cell) != 26 or any(len(values) != 6 for values in by_cell.values()):
        raise ProtocolViolation("calibration cell coverage differs")
    # A conservative scheduling projection: six-shard maxima per model/protocol.
    worker_journal = read_json(root / "evaluation/CALIBRATION/worker_events.json")
    startup = (
        sum(
            float(event.get("load_seconds", 0))
            for event in worker_journal["events"]
            if event.get("kind") == "READY"
        )
        / 4
    )
    cell_estimate = (
        sum(max(values) * CONFIRMATION_SEEDS / 4 for values in by_cell.values()) + startup
    )
    old_estimate = 15134.097792 * 4992 / 4341
    decision = budget_feasible(
        manifest(root),
        time.time(),
        (wall * 4992 / 156, cell_estimate, old_estimate),
    )
    result = {
        **decision,
        "status": "PASS" if decision["feasible"] else "BUDGET_INSUFFICIENT",
        "source_sha256": verify_source(root),
        "calibration_wall_seconds": wall,
        "cell_max_projection_seconds": cell_estimate,
        "prior_projection_seconds": old_estimate,
    }
    write_once(saved, result)
    return result


def request_pause(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    if time.time() >= float(state["deadline_at"]):
        raise TimeoutError("F22 deadline reached")
    if not (root / "controller.lock").exists():
        ack = root / "pause_ack.json"
        if ack.exists() and (root / "final.json").exists():
            if read_json(root / "final.json").get("status") == "PAUSED":
                return {"status": "PAUSED", "message": "已安全暂停，可以合盖。"}
        raise ProtocolViolation("no F22 controller is active")
    request = root / "pause_request.json"
    if pause_requested(root):
        request_id = read_json(request)["request_id"]
    else:
        request_id = uuid.uuid4().hex
        atomic_json(request, {"request_id": request_id, "requested_at": time.time()})
    until = min(time.time() + MAX_SHARD_SECONDS + 90, float(state["deadline_at"]))
    while time.time() < until:
        ack = root / "pause_ack.json"
        if (
            ack.exists()
            and read_json(ack).get("request_id") == request_id
            and not (root / "controller.lock").exists()
        ):
            return {
                "status": "PAUSED",
                "message": "已安全暂停，可以合盖。",
                "request_id": request_id,
            }
        time.sleep(0.5)
    raise TimeoutError("pause not safely acknowledged; do not close the laptop")


def bootstrap_indices() -> np.ndarray:
    return np.random.default_rng(BOOTSTRAP_SEED).integers(
        0, CONFIRMATION_SEEDS, size=(BOOTSTRAP_REPETITIONS, CONFIRMATION_SEEDS)
    )


def paired_seed_ci(
    gain: np.ndarray, group_indices: Sequence[int], draws: np.ndarray
) -> tuple[float, tuple[float, float]]:
    if gain.shape != (13, 192) or not np.isfinite(gain).all():
        raise ValueError("invalid F22 paired gain")
    if draws.shape != (10_000, 192) or not np.issubdtype(draws.dtype, np.integer):
        raise ValueError("invalid F22 bootstrap schedule")
    if np.any((draws < 0) | (draws >= 192)):
        raise ValueError("F22 bootstrap index out of range")
    if (
        not group_indices
        or any(not isinstance(i, int) or not 0 <= i < 13 for i in group_indices)
        or len(set(group_indices)) != len(group_indices)
    ):
        raise ValueError("invalid F22 protocol group")
    by_seed = gain[list(group_indices)].mean(axis=0)
    bootstrap = by_seed[draws].mean(axis=1)
    low, high = np.quantile(bootstrap, [0.025, 0.975])
    return float(by_seed.mean()), (float(low), float(high))


def candidate_label(
    *,
    execution_status: str,
    primary: tuple[float, tuple[float, float]],
    controls: Mapping[str, Mapping[str, tuple[float, tuple[float, float]]]],
    mixed_points: Sequence[float],
    macro: tuple[float, tuple[float, float]],
) -> str:
    if execution_status != "COMPLETE":
        return "NOT_ASSESSED"
    primary_pass = primary[0] >= 0.10 and primary[1][0] > 0
    retention_pass = (
        all(
            row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03
            for row in controls.values()
        )
        and all(value >= -0.10 for value in mixed_points)
        and macro[1][0] >= 0
    )
    if primary_pass and retention_pass:
        return "CANDIDATE_ACCEPTANCE_PASS"
    if primary_pass:
        return "IMPROVEMENT_WITH_RETENTION_GAPS"
    return "NO_SUPPORTED_IMPROVEMENT"


def validate_inventory(root: Path, split: str) -> list[dict[str, Any]]:
    rows = []
    for spec in verify_tasks(root)["tasks"][split]:
        if validated_shard(root, spec) is None:
            raise ProtocolViolation(f"F22 {split} shard missing: {spec['task_id']}")
        rows.extend(read_json(new_shard_path(root, spec))["rows"])
    if len(rows) != EXPECTED_SHARDS[split] * 4:
        raise ProtocolViolation("F22 row inventory differs")
    return rows


def compute_statistics(rows: list[dict[str, Any]], selected: str) -> dict[str, Any]:
    ranks = np.full((2, 13, 192, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    role_counts: Counter[tuple[str, str, str]] = Counter()
    opportunities: Counter[tuple[str, str, str]] = Counter()
    opportunity_seeds: dict[tuple[str, str, str], set[int]] = {}
    for row in rows:
        model = row["candidate_id"]
        if model not in ("D0", selected):
            raise ProtocolViolation("unexpected F22 statistical model")
        key = (
            0 if model == "D0" else 1,
            PROTOCOLS.index(row["protocol"]),
            int(row["seed_index"]),
            int(row["focal"]),
        )
        if np.isfinite(ranks[key]):
            raise ProtocolViolation("duplicate F22 paired row")
        ranks[key] = row["terminal_rank"]
        first[key] = row["first_place"]
        for role, value in row["role_counts"].items():
            role_counts[(model, row["protocol"], role)] += int(value)
        for label, value in row["public_opportunities"].items():
            identity = (model, row["protocol"], label)
            opportunities[identity] += int(value)
            if int(value) > 0:
                opportunity_seeds.setdefault(identity, set()).add(int(row["seed_index"]))
    if not np.isfinite(ranks).all() or not np.isfinite(first).all():
        raise ProtocolViolation("incomplete F22 paired tensor")
    rank_gain = (ranks[0] - ranks[1]).mean(axis=-1)
    first_gain = (first[1] - first[0]).mean(axis=-1)
    mixed, controls = protocol_groups()
    draws = bootstrap_indices()
    primary = paired_seed_ci(rank_gain, mixed, draws)
    macro = paired_seed_ci(rank_gain, list(range(13)), draws)
    control_stats = {
        PROTOCOLS[i]: {
            "rank": paired_seed_ci(rank_gain, [i], draws),
            "first_place": paired_seed_ci(first_gain, [i], draws),
        }
        for i in controls
    }
    by_protocol = {
        PROTOCOLS[i]: {
            "rank": paired_seed_ci(rank_gain, [i], draws),
            "first_place": paired_seed_ci(first_gain, [i], draws),
        }
        for i in range(13)
    }
    mixed_points = [float(rank_gain[i].mean()) for i in mixed]
    return {
        "rank_tensor_shape": list(ranks.shape),
        "primary_M7_to_M12": primary,
        "macro_all_13": macro,
        "controls": control_stats,
        "by_protocol": by_protocol,
        "mixed_points": mixed_points,
        "bootstrap_repetitions": BOOTSTRAP_REPETITIONS,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "role_counts": {":".join(key): count for key, count in role_counts.items()},
        "public_opportunities": {
            ":".join(key): {
                "decision_count": count,
                "original_seed_count": len(opportunity_seeds.get(key, set())),
                "mechanism_inference_allowed": len(opportunity_seeds.get(key, set())) >= 50,
            }
            for key, count in opportunities.items()
        },
        "learning_evidence_status": candidate_label(
            execution_status="COMPLETE",
            primary=primary,
            controls=control_stats,
            mixed_points=mixed_points,
            macro=macro,
        ),
    }


def run_validation(root: Path, stage: str) -> dict[str, Any]:
    if stage not in ("G1", "G5"):
        raise ValueError("unknown F22 validation stage")
    saved = root / f"validation_{stage.lower()}.json"
    if saved.exists():
        value = read_json(saved)
        if value.get("status") != "PASS":
            raise ProtocolViolation(f"saved F22 {stage} validation failed")
        if stage == "G5" and value.get("source_sha256") != verify_source(root):
            raise ProtocolViolation("saved G5 validation source changed")
        return value
    commands = [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            f"runs/f22_{stage.lower()}_pytest_tmp",
            "-o",
            f"cache_dir=runs/f22_{stage.lower()}_pytest_cache",
        ],
        [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/evaluate_stage_f22.py",
            "tests/training/test_stage_f22_evaluation.py",
        ],
        [
            sys.executable,
            "-m",
            "mypy",
            "src",
            "--cache-dir",
            f"runs/f22_{stage.lower()}_mypy_cache",
        ],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/evaluate_stage_f22.py",
            "--follow-imports=silent",
            "--cache-dir",
            f"runs/f22_{stage.lower()}_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]
    results = []
    for command in commands:
        remaining = float(manifest(root)["deadline_at"]) - time.time()
        if remaining <= 0:
            raise TimeoutError("F22 validation reached total deadline")
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                command,
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
                timeout=remaining,
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError(f"F22 {stage} timed out: {command}") from error
        row: dict[str, Any] = {
            "command": command,
            "exit_code": proc.returncode,
            "seconds": time.perf_counter() - started,
            "output_tail": (proc.stdout + proc.stderr)[-3000:],
        }
        results.append(row)
        atomic_json(root / f"validation_{stage.lower()}_progress.json", {"results": results})
        if proc.returncode != 0:
            raise ProtocolViolation(
                f"F22 {stage} command failed: {command}; {row['output_tail'][-500:]}"
            )
    value = {
        "status": "PASS",
        "stage": stage,
        "source_sha256": verify_source(root) if stage == "G5" else None,
        "results": results,
        "completed_at": now_utc(),
    }
    write_once(saved, value)
    return value


def summarize(root: Path = RUN_ROOT) -> dict[str, Any]:
    if read_json(root / "validation_g5.json").get("status") != "PASS":
        raise ProtocolViolation("F22 G5 is not PASS")
    selected = read_json(root / "selection.json")["selected"]
    if selected not in CANDIDATES:
        raise ProtocolViolation("F22 summary has no eligible candidate")
    verify_source(root)
    validate_inventory(root, "CALIBRATION")
    rows = validate_inventory(root, "CONFIRM")
    value = {
        "execution_status": "COMPLETE",
        "training_started": False,
        "new_training_samples": 0,
        "referenced_training_samples_per_model": TARGET_ADDED_SAMPLES,
        "selected_candidate": selected,
        "calibration_shards": EXPECTED_SHARDS["CALIBRATION"],
        "confirmation_shards": EXPECTED_SHARDS["CONFIRM"],
        "confirmation_games": len(rows),
        "promotion_status": "NOT_AUTHORIZED",
        **compute_statistics(rows, selected),
    }
    write_once(root / "summary.json", value)
    checkpoint(root, "G5", status="PASS", evidence="summary.json", next_command="archive report")
    return value


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    if not (root / "manifest.json").exists():
        return {"status": "NOT_STARTED", "protocol": PROTOCOL}
    state = manifest(root)
    final_path = root / "final.json"
    progress = read_json(root / "progress.json") if (root / "progress.json").exists() else {}
    return {
        "status": read_json(final_path)["status"] if final_path.exists() else "RUNNING",
        "phase": read_json(final_path).get("phase")
        if final_path.exists()
        else progress.get("split"),
        "progress": progress,
        "deadline_at": state["deadline_at"],
        "seconds_remaining": max(0, float(state["deadline_at"]) - time.time()),
    }


def _missing(root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not (root / "task_manifest.json").exists():
        return {"task_manifest": "NOT_FROZEN"}
    plan = verify_tasks(root)
    for split in EXPECTED_SHARDS:
        missing = []
        for spec in plan["tasks"][split]:
            if validated_shard(root, spec) is None:
                missing.append(spec["task_id"])
        result[split] = {"count": len(missing), "task_ids": missing}
    return result


def all_modes(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    with old_train.exclusive_controller_lock(root):
        previous = read_json(root / "final.json") if (root / "final.json").exists() else None
        if previous and previous.get("status") in {
            "COMPLETE",
            "NO_ELIGIBLE_CANDIDATE",
            "BUDGET_INSUFFICIENT",
            "INCOMPLETE",
            "INVALID",
            "NEEDS_HANDOFF",
        }:
            if previous["status"] == "COMPLETE":
                verify_source(root)
                validate_inventory(root, "CONFIRM")
            return previous
        controller_start = time.time()
        phase = "PREFLIGHT"
        result: dict[str, Any]
        try:
            preflight(root)
            phase = "SELECT"
            selection = select(root)
            if selection["selected"] is None:
                result = {"status": "NO_ELIGIBLE_CANDIDATE"}
            else:
                phase = "G1_VALIDATION"
                run_validation(root, "G1")
                phase = "SOURCE_FREEZE"
                freeze_source(root)
                allocate_fresh_seeds(root)
                freeze_tasks(root)
                phase = "REPLAY"
                replay(root)
                phase = "CALIBRATION"
                calibration = run_split(root, "CALIBRATION", workers)
                if calibration["status"] == "PAUSED":
                    result = {"status": "PAUSED", "resume_allowed": True}
                else:
                    phase = "BUDGET"
                    budget = freeze_budget(root)
                    if budget["status"] != "PASS":
                        result = {"status": "BUDGET_INSUFFICIENT"}
                    else:
                        phase = "CONFIRM"
                        confirmation = run_split(root, "CONFIRM", workers)
                        if confirmation["status"] == "PAUSED":
                            result = {"status": "PAUSED", "resume_allowed": True}
                        else:
                            phase = "G5_VALIDATION"
                            run_validation(root, "G5")
                            phase = "SUMMARIZE"
                            summary = summarize(root)
                            result = {
                                "status": "COMPLETE",
                                "learning_evidence_status": summary["learning_evidence_status"],
                            }
        except NeedsHandoff as error:
            result = {
                "status": "NEEDS_HANDOFF",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        except TimeoutError as error:
            result = {
                "status": "INCOMPLETE",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        except BaseException as error:
            result = {
                "status": "INVALID",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc()[-8000:],
            }
        result.update(
            {
                "phase": phase,
                "learning_evidence_status": result.get("learning_evidence_status", "NOT_ASSESSED"),
                "promotion_status": "NOT_AUTHORIZED",
                "training_started": False,
                "controller_started_at": controller_start,
                "controller_ended_at": time.time(),
                "total_wall_seconds": time.time() - float(manifest(root)["started_at"]),
            }
        )
        atomic_json(root / "final.json", result)
        try:
            atomic_json(root / "missing.json", _missing(root))
        except (ProtocolViolation, ValueError, KeyError) as error:
            atomic_json(root / "missing_error.json", {"error": str(error)})
        return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=(
            "preflight",
            "select",
            "replay",
            "calibrate",
            "evaluate",
            "pause",
            "status",
            "summarize",
            "all",
        ),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = RUN_ROOT
    if args.mode == "status":
        value = status(root)
    elif args.mode == "pause":
        value = request_pause(root)
    elif args.mode == "all":
        value = all_modes(root, args.workers)
    else:
        with old_train.exclusive_controller_lock(root):
            if args.mode == "preflight":
                value = preflight(root)
            elif args.mode == "select":
                value = select(root)
            elif args.mode == "replay":
                value = replay(root)
            elif args.mode == "calibrate":
                value = run_split(root, "CALIBRATION", args.workers)
            elif args.mode == "evaluate":
                value = run_split(root, "CONFIRM", args.workers)
            else:
                value = summarize(root)
    print(json.dumps(value, ensure_ascii=False, default=str))
    if args.mode == "select" and value.get("selected") in CANDIDATES:
        return 0
    return 0 if value.get("status") in ("PASS", "COMPLETE", "RUNNING", "PAUSED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
