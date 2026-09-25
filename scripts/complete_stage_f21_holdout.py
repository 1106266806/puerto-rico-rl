"""Complete the interrupted F21 v3 holdout without changing its training artifacts."""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import multiprocessing as mp
import queue as queue_module
import subprocess
import sys
import time
import traceback
import uuid
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads, require_torch  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import evaluate_stage_f21 as old_eval  # noqa: E402
from scripts import train_stage_f21 as old_train  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    atomic_json,
    balanced_assignments,
    crossed_paired_ci,
    evidence_label,
    file_sha256,
    focal_policy_map,
)
from scripts.stage_f21 import (  # noqa: E402
    RUN_IDS,
    TARGET_SAMPLES,
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

PROTOCOL = "stage_f21_v3_holdout_completion_v1"
ORIGIN_PROTOCOL = "stage_f21_role_exploration_v3"
ORIGIN = ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v3"
RUN_ROOT = ROOT / "runs/strategy_diagnostics/stage_f21_v3_holdout_completion"
EXPECTED_REFERENCED = 4395
EXPECTED_NEW = 4341
EXPECTED_TOTAL = 8736
TOTAL_SECONDS = 28 * 3600
FINALIZATION_SECONDS = 3600
MAX_SHARD_SECONDS = 900
MODEL_IDS = ("D0",) + RUN_IDS
ORIGIN_FILES = (
    "manifest.json",
    "input_manifest.json",
    "seed_manifest.json",
    "source_manifest.json",
    "frozen_plan.json",
    "READY_FOR_FORMAL.json",
    "endpoint_models.json",
    "training_summary.json",
    "checkpoints/G3.json",
    "evaluation/DEV/summary.json",
    "final_execution.json",
    "missing.json",
    "sleep_evidence.json",
    "poststop_holdout_integrity.json",
)
COMPLETION_SOURCE_FILES = (
    "scripts/complete_stage_f21_holdout.py",
    "tests/training/test_stage_f21_holdout_completion.py",
)


def compact_error(error: BaseException) -> dict[str, str]:
    return {
        "error_type": type(error).__name__,
        "error": str(error),
        "traceback": traceback.format_exc()[-8000:],
    }


def manifest(root: Path = RUN_ROOT) -> dict[str, Any]:
    value = read_json(root / "manifest.json")
    if (
        value.get("protocol") != PROTOCOL
        or value.get("origin_protocol") != ORIGIN_PROTOCOL
        or value.get("workers") != 4
        or value.get("torch_threads") != 1
        or value.get("expected_referenced") != EXPECTED_REFERENCED
        or value.get("expected_new") != EXPECTED_NEW
        or value.get("expected_total") != EXPECTED_TOTAL
        or abs(float(value["deadline_at"]) - float(value["started_at"]) - TOTAL_SECONDS) > 0.001
        or abs(
            float(value["eval_finish_at"])
            - float(value["started_at"])
            - TOTAL_SECONDS
            + FINALIZATION_SECONDS
        )
        > 0.001
    ):
        raise ProtocolViolation("F21.2 manifest identity or 28-hour clock changed")
    return value


def now_utc(value: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if value is None else value, UTC).isoformat()


def write_once(path: Path, value: Mapping[str, Any]) -> None:
    if path.exists():
        if read_json(path) != dict(value):
            raise ProtocolViolation(f"frozen artifact changed: {path}")
    else:
        atomic_json(path, value)


def validate_origin_code() -> dict[str, Any]:
    source = read_json(ORIGIN / "source_manifest.json")
    if source.get("protocol") != ORIGIN_PROTOCOL:
        raise ProtocolViolation("origin source protocol differs")
    for relative, expected in source["files"].items():
        path = ROOT / relative
        if not path.is_file() or file_sha256(path) != expected:
            raise ProtocolViolation(f"origin source changed: {relative}")
    runtime = old_train.source_identity()["runtime"]
    if source["runtime"] != runtime:
        raise ProtocolViolation("origin runtime versions changed")
    return source


def source_identity() -> dict[str, Any]:
    source = validate_origin_code()
    return {
        "protocol": PROTOCOL,
        "origin_source_sha256": file_sha256(ORIGIN / "source_manifest.json"),
        "origin_recorded_file_count": len(source["files"]),
        "files": {name: file_sha256(ROOT / name) for name in COMPLETION_SOURCE_FILES},
        "runtime": source["runtime"],
    }


def verify_frozen_source(root: Path) -> str:
    path = root / "source_manifest.json"
    if not path.is_file() or read_json(path) != source_identity():
        raise ProtocolViolation("completion execution source changed after freeze")
    return file_sha256(path)


def model_paths() -> dict[str, tuple[Path, str]]:
    input_data = read_json(ORIGIN / "input_manifest.json")
    endpoints = read_json(ORIGIN / "endpoint_models.json")
    output = {"D0": (ROOT / input_data["D0_path"], str(input_data["D0_sha256"]))}
    for run_id in RUN_IDS:
        row = endpoints[run_id]
        path = Path(row["path"])
        if not path.is_relative_to(ORIGIN) or path.name != f"milestone_{TARGET_SAMPLES:09d}.pt":
            raise ProtocolViolation(f"endpoint path differs: {run_id}")
        if (
            int(row["added_samples"]) != TARGET_SAMPLES
            or int(row["updates"]) != 512
            or row["sample_floors"]["status"] != "PASS"
        ):
            raise ProtocolViolation(f"endpoint sample/floor differs: {run_id}")
        output[run_id] = (path, str(row["sha256"]))
    for candidate, (path, expected) in output.items():
        if not path.is_file() or file_sha256(path) != expected:
            raise ProtocolViolation(f"endpoint/D0 hash differs: {candidate}")
    return output


def validate_training_endpoints() -> None:
    torch = require_torch()
    models = model_paths()
    namespaces = read_json(ORIGIN / "seed_manifest.json")["namespaces"]
    for run_id in RUN_IDS:
        path, expected_hash = models[run_id]
        run_dir = ORIGIN / "formal" / run_id
        pointer = read_json(run_dir / "latest.json")
        current = pointer["current"]
        if (
            current["sha256"] != expected_hash
            or int(current["added_samples"]) != TARGET_SAMPLES
            or int(current["update_count"]) != 512
            or file_sha256(run_dir / current["relative_path"]) != expected_hash
        ):
            raise ProtocolViolation(f"committed endpoint pointer differs: {run_id}")
        payload = torch.load(path, map_location="cpu", weights_only=False)
        identity = old_train.recovery_identity(
            ORIGIN, run_id, "FORMAL", int(namespaces[f"TRAIN_r{run_id[1]}"]["base"])
        )
        state = payload.get("stage_f21_state")
        if (
            not isinstance(state, dict)
            or state.get("recovery_identity") != dataclasses.asdict(identity)
            or int(state["added_samples"]) != TARGET_SAMPLES
            or int(state["added_updates"]) != 512
            or int(payload["global_env_steps"]) != 1_300_000 + TARGET_SAMPLES
        ):
            raise ProtocolViolation(f"endpoint recovery identity differs: {run_id}")


def origin_tasks() -> list[dict[str, Any]]:
    frozen = read_json(ORIGIN / "frozen_plan.json")
    if frozen["protocol"] != ORIGIN_PROTOCOL:
        raise ProtocolViolation("origin task plan protocol differs")
    rows = frozen["tasks"]["shards"]["HOLDOUT"]
    if len(rows) != EXPECTED_TOTAL:
        raise ProtocolViolation("origin holdout task count differs")
    paths = model_paths()
    input_data = read_json(ORIGIN / "input_manifest.json")
    source_hash = file_sha256(ORIGIN / "source_manifest.json")
    specs = []
    for candidate, samples, protocol, index, seed in rows:
        if candidate not in MODEL_IDS or protocol not in F4_PROTOCOL_TEMPLATES:
            raise ProtocolViolation("origin candidate/protocol unknown")
        if samples != (0 if candidate == "D0" else TARGET_SAMPLES):
            raise ProtocolViolation("origin checkpoint sample count differs")
        path, model_hash = paths[candidate]
        specs.append(
            {
                "split": "HOLDOUT",
                "candidate_id": candidate,
                "checkpoint_samples": samples,
                "protocol": protocol,
                "seed_index": index,
                "seed": seed,
                "checkpoint": str(path),
                "checkpoint_sha256": model_hash,
                "source_manifest_hash": source_hash,
                "opponent_registry_hash": input_data["opponent_registry_hash"],
                "task_id": f"eval/HOLDOUT/{candidate}/{protocol}/{index:04d}",
            }
        )
    keys = [spec["task_id"] for spec in specs]
    if len(set(keys)) != EXPECTED_TOTAL:
        raise ProtocolViolation("duplicate origin holdout task")
    counts = Counter((spec["candidate_id"], spec["protocol"]) for spec in specs)
    if len(counts) != 7 * 13 or any(value != 96 for value in counts.values()):
        raise ProtocolViolation("origin holdout grid differs")
    return specs


def origin_shard_path(spec: Mapping[str, Any]) -> Path:
    return old_eval.shard_path(ORIGIN, spec)


def new_shard_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "evaluation"
        / "HOLDOUT"
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def validate_origin_shard(spec: Mapping[str, Any], expected_hash: str | None = None) -> str | None:
    path = origin_shard_path(spec)
    if not path.is_file():
        return None
    record = read_json(path)
    if record.get("identity") != spec["task_id"]:
        raise ProtocolViolation(f"origin shard identity differs: {spec['task_id']}")
    old_eval.validate_complete_shard(record["rows"], spec)
    seconds = float(record["game_seconds"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ProtocolViolation("origin shard duration invalid")
    digest = file_sha256(path)
    if expected_hash is not None and digest != expected_hash:
        raise ProtocolViolation(f"origin shard hash changed: {spec['task_id']}")
    return digest


def inventory(root: Path, *, validate_all: bool = True) -> dict[str, Any]:
    tasks = origin_tasks()
    old_audit = read_json(ORIGIN / "poststop_holdout_integrity.json")
    audit_hashes = old_audit["complete_shard_sha256"]
    if (
        old_audit["checked_shards"] != EXPECTED_REFERENCED
        or len(audit_hashes) != EXPECTED_REFERENCED
    ):
        raise ProtocolViolation("origin poststop audit count differs")
    references: dict[str, dict[str, str]] = {}
    pending: list[str] = []
    for spec in tasks:
        task_id = spec["task_id"]
        path = origin_shard_path(spec)
        if path.is_file():
            digest = (
                validate_origin_shard(spec, audit_hashes.get(task_id))
                if validate_all
                else file_sha256(path)
            )
            if task_id not in audit_hashes or digest != audit_hashes[task_id]:
                raise ProtocolViolation(f"origin reference differs from audit: {task_id}")
            references[task_id] = {"path": str(path), "sha256": str(digest)}
        else:
            if task_id in audit_hashes:
                raise ProtocolViolation(f"origin audited shard missing: {task_id}")
            pending.append(task_id)
    if (
        len(references) != EXPECTED_REFERENCED
        or len(pending) != EXPECTED_NEW
        or set(references) & set(pending)
        or set(references) | set(pending) != {spec["task_id"] for spec in tasks}
        or "eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075" not in references
    ):
        raise ProtocolViolation("origin reference/pending partition differs")
    result: dict[str, Any] = {
        "protocol": PROTOCOL,
        "origin_protocol": ORIGIN_PROTOCOL,
        "all_tasks": tasks,
        "references": references,
        "pending_task_ids": pending,
        "counts": {"all": len(tasks), "referenced": len(references), "new": len(pending)},
    }
    write_once(root / "inventory.json", result)
    return result


def verify_origin_files(root: Path) -> None:
    path = root / "origin_files.json"
    recorded = read_json(path)
    for name, expected in recorded["files"].items():
        if file_sha256(ORIGIN / name) != expected:
            raise ProtocolViolation(f"protected origin file changed: {name}")
    validate_origin_code()
    model_paths()


def preflight(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    if time.time() >= float(state["deadline_at"]):
        raise TimeoutError("F21.2 28-hour deadline reached")
    if (ORIGIN / "controller.lock").exists():
        raise ProtocolViolation("origin controller lock still exists")
    old_final = read_json(ORIGIN / "final_execution.json")
    if (
        old_final.get("execution_status") != "INCOMPLETE"
        or old_final.get("error") != "UNIT_TIMEOUT"
        or old_final.get("resume_allowed") is not False
    ):
        raise ProtocolViolation("origin terminal state differs")
    if read_json(ORIGIN / "checkpoints/G3.json")["status"] != "PASS":
        raise ProtocolViolation("origin training checkpoint G3 is not PASS")
    dev_summary = read_json(ORIGIN / "evaluation/DEV/summary.json")
    if dev_summary["complete_shards"] != 1092 or dev_summary["games"] != 4368:
        raise ProtocolViolation("origin DEV incomplete")
    frozen = read_json(ORIGIN / "frozen_plan.json")
    for field, name in (
        ("input_manifest_hash", "input_manifest.json"),
        ("seed_manifest_hash", "seed_manifest.json"),
        ("source_manifest_hash", "source_manifest.json"),
        ("pilot_summary_sha256", "pilot_summary.json"),
    ):
        if frozen[field] != file_sha256(ORIGIN / name):
            raise ProtocolViolation(f"origin frozen plan input differs: {name}")
    ready = read_json(ORIGIN / "READY_FOR_FORMAL.json")
    if ready.get("status") != "PASS" or ready.get("missing") != []:
        raise ProtocolViolation("origin READY is not PASS")
    paths = model_paths()
    original_input = read_json(ORIGIN / "input_manifest.json")
    original_source_hash = file_sha256(ORIGIN / "source_manifest.json")
    dev_specs = []
    for candidate, samples, protocol, index, seed in frozen["tasks"]["shards"]["DEV"]:
        model_path, model_hash = paths[candidate]
        dev_specs.append(
            {
                "split": "DEV",
                "candidate_id": candidate,
                "checkpoint_samples": samples,
                "protocol": protocol,
                "seed_index": index,
                "seed": seed,
                "checkpoint": str(model_path),
                "checkpoint_sha256": model_hash,
                "source_manifest_hash": original_source_hash,
                "opponent_registry_hash": original_input["opponent_registry_hash"],
                "task_id": f"eval/DEV/{candidate}/{protocol}/{index:04d}",
            }
        )
    if len(dev_specs) != 1092:
        raise ProtocolViolation("origin DEV task manifest differs")
    for spec in dev_specs:
        path = old_eval.shard_path(ORIGIN, spec)
        record = read_json(path)
        if record.get("identity") != spec["task_id"]:
            raise ProtocolViolation(f"origin DEV shard identity differs: {spec['task_id']}")
        old_eval.validate_complete_shard(record["rows"], spec)
        if dev_summary["artifact_hashes"].get(spec["task_id"]) != file_sha256(path):
            raise ProtocolViolation(f"origin DEV shard hash differs: {spec['task_id']}")
    validate_origin_code()
    validate_training_endpoints()
    protected = {name: file_sha256(ORIGIN / name) for name in ORIGIN_FILES}
    write_once(root / "origin_files.json", {"files": protected})
    verify_origin_files(root)
    result = inventory(root)
    atomic_json(
        root / "checkpoints/G0.json",
        {"status": "PASS", "at": now_utc(), "counts": result["counts"]},
    )
    return result


def freeze_source(root: Path) -> str:
    value = source_identity()
    write_once(root / "source_manifest.json", value)
    return verify_frozen_source(root)


def completion_spec(origin: Mapping[str, Any], source_hash: str) -> dict[str, Any]:
    return {**origin, "source_manifest_hash": source_hash}


def execute_games(
    spec: Mapping[str, Any], policies: Mapping[str, Any], deadline: float
) -> list[dict[str, Any]]:
    assignments = balanced_assignments(
        F4_PROTOCOL_TEMPLATES[str(spec["protocol"])], int(spec["seed_index"])
    )
    rows = []
    for focal, labels in enumerate(assignments):
        check_deadline(deadline)
        result = old_eval.play_f21_game(
            seed=int(spec["seed"]),
            focal=focal,
            labels=labels,
            policies=dict(policies),
            deadline_at=deadline,
        )
        player = result["players"][focal]
        row = {
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "checkpoint_sha256",
                "source_manifest_hash",
                "opponent_registry_hash",
            )
        }
        row.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "terminal_rank": player["rank"],
                "terminal": True,
                "first_place": player["first_place"],
                "joint_first": player["joint_first"],
                "score_margin": player["score_margin"],
                "terminal_score": player["score"],
                "terminal_digest": result["terminal_digest"],
                "action_digest": result["action_digest"],
                "rng_state_digest": result["rng_state_digest"],
                "behavior": player["behavior"],
                "public_opportunities": result["public_opportunities"],
                "role_counts": result["role_counts"],
                "rounds": result["rounds"],
                "decisions": result["decisions"],
            }
        )
        rows.append(row)
    old_eval.validate_complete_shard(rows, spec)
    for row in rows:
        if not row.get("action_digest") or not row.get("rng_state_digest"):
            raise ProtocolViolation("evaluation action/RNG digest missing")
    return rows


def load_policies(spec: Mapping[str, Any]) -> dict[str, Any]:
    configure_torch_threads(1)
    source = old_train.inputs()[1]
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    models = load_model_policies(
        [
            {
                "id": "E",
                "checkpoint": spec["checkpoint"],
                "config": str(ROOT / "configs/ppo_stage_c.json"),
            }
        ]
    )
    return focal_policy_map(frozen, models["E"])


def validated_new_record(root: Path, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    path = new_shard_path(root, spec)
    if not path.is_file():
        return None
    record = read_json(path)
    if (
        record.get("execution_protocol") != PROTOCOL
        or record.get("origin_protocol") != ORIGIN_PROTOCOL
        or record.get("origin_task_id") != spec["task_id"]
        or record.get("execution_source_hash") != spec["source_manifest_hash"]
        or record.get("origin_source_hash") != file_sha256(ORIGIN / "source_manifest.json")
    ):
        raise ProtocolViolation(f"new shard provenance differs: {spec['task_id']}")
    old_eval.validate_complete_shard(record["rows"], spec)
    seconds = float(record["game_seconds"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ProtocolViolation("new shard duration invalid")
    if any(
        not row.get("action_digest") or not row.get("rng_state_digest") for row in record["rows"]
    ):
        raise ProtocolViolation("new shard action/RNG digest missing")
    return {"task_id": spec["task_id"], "sha256": file_sha256(path), "seconds": seconds, "rows": 4}


def _worker(conn: Any, root_text: str) -> None:
    try:
        root = Path(root_text)
        source_hash = verify_frozen_source(root)
        verify_origin_files(root)
        configure_torch_threads(1)
        source = old_train.inputs()[1]
        frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
        cached: tuple[str, str] | None = None
        policies: dict[str, Any] | None = None
        conn.send({"status": "READY"})
        while True:
            request = conn.recv()
            if request == "STOP":
                break
            if not isinstance(request, dict) or request.get("op") != "EVAL":
                raise ProtocolViolation("completion worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if (
                spec["source_manifest_hash"] != source_hash
                or file_sha256(Path(spec["checkpoint"])) != spec["checkpoint_sha256"]
            ):
                raise ProtocolViolation("completion worker identity differs")
            key = (spec["checkpoint"], spec["checkpoint_sha256"])
            if key != cached:
                model = load_model_policies(
                    [
                        {
                            "id": "E",
                            "checkpoint": spec["checkpoint"],
                            "config": str(ROOT / "configs/ppo_stage_c.json"),
                        }
                    ]
                )["E"]
                policies = focal_policy_map(frozen, model)
                cached = key
            if policies is None:
                raise ProtocolViolation("completion policy missing")
            started = time.perf_counter()
            rows = execute_games(spec, policies, deadline)
            seconds = time.perf_counter() - started
            check_deadline(deadline)
            path = new_shard_path(root, spec)
            if path.exists():
                raise ProtocolViolation("new shard already committed")
            atomic_json(
                path,
                {
                    "execution_protocol": PROTOCOL,
                    "execution_source_hash": source_hash,
                    "origin_protocol": ORIGIN_PROTOCOL,
                    "origin_source_hash": file_sha256(ORIGIN / "source_manifest.json"),
                    "origin_task_id": spec["task_id"],
                    "rows": rows,
                    "game_seconds": seconds,
                },
            )
            conn.send(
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
            conn.send({"status": "ERROR", **compact_error(error)})
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        conn.close()


def replay_specs(inv: Mapping[str, Any]) -> list[dict[str, Any]]:
    refs = inv["references"]
    candidates = sorted(
        (task for task in inv["all_tasks"] if task["task_id"] in refs),
        key=lambda row: row["task_id"],
    )
    selected: dict[str, dict[str, Any]] = {}
    for protocol in F4_PROTOCOL_TEMPLATES:
        row = next((item for item in candidates if item["protocol"] == protocol), None)
        if row is None:
            raise ProtocolViolation(f"no old replay shard for {protocol}")
        selected[row["task_id"]] = row
    boundary = "eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075"
    selected[boundary] = next(item for item in candidates if item["task_id"] == boundary)
    for item in candidates:
        if len(selected) == 20:
            break
        selected.setdefault(item["task_id"], item)
    if len(selected) != 20:
        raise ProtocolViolation("replay inventory is not 20 shards")
    return list(selected.values())


def _replay_child(queue: Any, spec: dict[str, Any]) -> None:
    try:
        rows = execute_games(spec, load_policies(spec), time.time() + 300)
        queue.put({"status": "PASS", "rows": rows})
    except BaseException as error:
        queue.put({"status": "FAIL", **compact_error(error)})


def cross_process_rows(spec: dict[str, Any]) -> list[dict[str, Any]]:
    context = mp.get_context("spawn")
    queue = context.Queue(maxsize=1)
    process = context.Process(target=_replay_child, args=(queue, spec))
    process.start()
    try:
        try:
            message = queue.get(timeout=300)
        except queue_module.Empty as error:
            raise TimeoutError("cross-process replay produced no result") from error
        process.join(timeout=5)
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
            if process.is_alive():
                process.kill()
                process.join(timeout=5)
            raise TimeoutError("cross-process replay timed out")
        if process.exitcode != 0:
            raise ProtocolViolation(f"cross-process replay worker exit: {process.exitcode}")
        if message["status"] != "PASS":
            raise ProtocolViolation(str(message))
        return cast(list[dict[str, Any]], message["rows"])
    finally:
        queue.close()


def comparable_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {key: value for key, value in row.items() if key != "source_manifest_hash"} for row in rows
    ]


def replay(root: Path = RUN_ROOT) -> dict[str, Any]:
    frozen_hash = verify_frozen_source(root)
    verify_origin_files(root)
    old = root / "replay.json"
    if old.exists():
        result = read_json(old)
        if result.get("source_sha256") != frozen_hash or result.get("status") != "PASS":
            raise ProtocolViolation("saved replay identity differs")
        return result
    inv = read_json(root / "inventory.json")
    cases = replay_specs(inv)
    start = time.perf_counter()
    per_protocol: dict[str, list[float]] = {}
    tested_models: set[str] = set()
    for origin_spec in cases:
        spec = completion_spec(origin_spec, frozen_hash)
        began = time.perf_counter()
        same = execute_games(spec, load_policies(spec), time.time() + 300)
        other = cross_process_rows(spec)
        existing = read_json(origin_shard_path(origin_spec))["rows"]
        if comparable_rows(same) != comparable_rows(existing) or comparable_rows(
            other
        ) != comparable_rows(existing):
            raise ProtocolViolation(f"first replay difference: {spec['task_id']}")
        per_protocol.setdefault(spec["protocol"], []).append(time.perf_counter() - began)
        tested_models.add(spec["candidate_id"])
    for candidate in MODEL_IDS:
        if candidate in tested_models:
            continue
        row = next(task for task in inv["all_tasks"] if task["candidate_id"] == candidate)
        spec = completion_spec(row, frozen_hash)
        same = execute_games(spec, load_policies(spec), time.time() + 300)
        other = cross_process_rows(spec)
        if same != other:
            raise ProtocolViolation(f"new-model same/cross-process replay differs: {candidate}")
        tested_models.add(candidate)
    if tested_models != set(MODEL_IDS):
        raise ProtocolViolation("not all seven models loaded in replay")
    result = {
        "status": "PASS",
        "source_sha256": frozen_hash,
        "old_shard_count": len(cases),
        "models": sorted(tested_models),
        "per_protocol_seconds": per_protocol,
        "seconds": time.perf_counter() - start,
        "completed_at": now_utc(),
    }
    write_once(old, result)
    return result


def budget(root: Path, replay_result: Mapping[str, Any]) -> dict[str, Any]:
    old = root / "budget.json"
    if old.exists():
        result = read_json(old)
        if result.get("source_sha256") != verify_frozen_source(root):
            raise ProtocolViolation("saved budget source differs")
        return result
    inv = read_json(root / "inventory.json")
    by_protocol = Counter(
        item["protocol"] for item in inv["all_tasks"] if item["task_id"] in inv["pending_task_ids"]
    )
    per_protocol: Mapping[str, list[float]] = replay_result["per_protocol_seconds"]
    replay_estimate = sum(
        max(per_protocol[name]) * count / 4 for name, count in by_protocol.items()
    )
    origin_estimate = (
        float(read_json(ORIGIN / "frozen_plan.json")["budget"]["estimated_holdout_seconds"])
        * EXPECTED_NEW
        / EXPECTED_TOTAL
    )
    remaining = max(replay_estimate, origin_estimate)
    wall = time.time()
    state = manifest(root)
    feasible = wall + 1.25 * remaining <= float(state["eval_finish_at"])
    result = {
        "status": "PASS" if feasible else "BUDGET_INSUFFICIENT",
        "source_sha256": verify_frozen_source(root),
        "origin_estimate_seconds": origin_estimate,
        "replay_estimate_seconds": replay_estimate,
        "selected_estimate_seconds": remaining,
        "frozen_at": wall,
        "eval_finish_at": state["eval_finish_at"],
        "deadline_at": state["deadline_at"],
    }
    write_once(old, result)
    return result


def pause_requested(root: Path) -> bool:
    request = root / "pause_request.json"
    if not request.exists():
        return False
    value = read_json(request)
    ack = root / "pause_ack.json"
    return not ack.exists() or read_json(ack).get("request_id") != value.get("request_id")


def evaluate(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("workers must be 1..4")
    state = manifest(root)
    if time.time() >= float(state["eval_finish_at"]):
        raise TimeoutError("evaluation dispatch deadline reached")
    verify_frozen_source(root)
    verify_origin_files(root)
    if (
        read_json(root / "replay.json").get("status") != "PASS"
        or read_json(root / "budget.json").get("status") != "PASS"
    ):
        raise ProtocolViolation("replay or budget not PASS")
    inv = read_json(root / "inventory.json")
    source_hash = file_sha256(root / "source_manifest.json")
    tasks = {item["task_id"]: item for item in inv["all_tasks"]}
    new_specs = [completion_spec(tasks[key], source_hash) for key in inv["pending_task_ids"]]
    completed: dict[str, dict[str, Any]] = {}
    pending: list[dict[str, Any]] = []
    for spec in new_specs:
        item = validated_new_record(root, spec)
        if item is None:
            pending.append(spec)
        else:
            completed[spec["task_id"]] = item
    queue = iter(pending)
    inflight: set[str] = set()

    def next_job(_index: int) -> WorkerJob | None:
        if pause_requested(root) or time.time() >= float(state["eval_finish_at"]):
            return None
        spec = next(queue, None)
        if spec is None:
            return None
        inflight.add(spec["task_id"])
        deadline = min(time.time() + MAX_SHARD_SECONDS, float(state["eval_finish_at"]))
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return validated_new_record(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        prior = completed.get(job.task_id)
        if prior is not None and prior != receipt:
            raise ProtocolViolation("conflicting duplicate completion")
        completed[job.task_id] = receipt
        inflight.discard(job.task_id)
        atomic_json(
            root / "progress.json",
            {
                "referenced": EXPECTED_REFERENCED,
                "new_complete": len(completed),
                "new_missing": EXPECTED_NEW - len(completed),
                "updated_at": time.time(),
            },
        )

    if pending:
        supervise_workers(
            root=root,
            targets=[(_worker, (str(root),)) for _ in range(min(workers, len(pending)))],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=on_commit,
            done=lambda: len(completed) == EXPECTED_NEW or (pause_requested(root) and not inflight),
            phase_finish=float(state["eval_finish_at"]),
            recovery_keys=["eval/HOLDOUT"] * min(workers, len(pending)),
            journal_path=root / "evaluation/HOLDOUT/worker_events.json",
        )
    if pause_requested(root) and len(completed) < EXPECTED_NEW:
        request = read_json(root / "pause_request.json")
        atomic_json(
            root / "pause_ack.json",
            {"request_id": request["request_id"], "status": "PAUSED", "completed_at": time.time()},
        )
        result = {
            "status": "PAUSED",
            "new_complete": len(completed),
            "new_missing": EXPECTED_NEW - len(completed),
        }
    elif len(completed) == EXPECTED_NEW:
        result = {"status": "PASS", "new_complete": EXPECTED_NEW, "new_missing": 0}
    else:
        raise ProtocolViolation("evaluation stopped with unaccounted missing shards")
    atomic_json(root / "evaluation_status.json", result)
    return result


def request_pause(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    if time.time() >= float(state["deadline_at"]):
        raise TimeoutError("completion deadline reached")
    if not (root / "controller.lock").exists():
        previous = root / "pause_ack.json"
        if (
            previous.exists()
            and (root / "final.json").exists()
            and read_json(root / "final.json").get("status") == "PAUSED"
        ):
            return {
                "status": "PAUSED",
                "message": "已安全暂停，可以合盖。",
                "request_id": read_json(previous)["request_id"],
            }
        raise ProtocolViolation("no active completion controller to pause")
    request = root / "pause_request.json"
    if pause_requested(root):
        identifier = read_json(request)["request_id"]
    else:
        identifier = uuid.uuid4().hex
        atomic_json(request, {"request_id": identifier, "requested_at": time.time()})
    limit = min(time.time() + MAX_SHARD_SECONDS + 90, float(state["deadline_at"]))
    while time.time() < limit:
        ack_path = root / "pause_ack.json"
        lock_path = root / "controller.lock"
        if (
            ack_path.exists()
            and read_json(ack_path).get("request_id") == identifier
            and not lock_path.exists()
        ):
            return {
                "status": "PAUSED",
                "message": "已安全暂停，可以合盖。",
                "request_id": identifier,
            }
        time.sleep(0.5)
    raise TimeoutError("safe pause not acknowledged; do not close the laptop")


def validate_complete_inventory(root: Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    verify_frozen_source(root)
    verify_origin_files(root)
    inv = read_json(root / "inventory.json")
    source_hash = file_sha256(root / "source_manifest.json")
    all_rows: list[dict[str, Any]] = []
    missing: list[str] = []
    for origin in inv["all_tasks"]:
        key = origin["task_id"]
        if key in inv["references"]:
            if new_shard_path(root, completion_spec(origin, source_hash)).exists():
                raise ProtocolViolation(f"duplicate new/old shard: {key}")
            digest = validate_origin_shard(origin, inv["references"][key]["sha256"])
            if digest is None:
                raise ProtocolViolation(f"old reference missing: {key}")
            record = read_json(origin_shard_path(origin))
        else:
            spec = completion_spec(origin, source_hash)
            if origin_shard_path(origin).exists():
                raise ProtocolViolation(f"old shard appeared after freeze: {key}")
            if validated_new_record(root, spec) is None:
                missing.append(key)
                continue
            record = read_json(new_shard_path(root, spec))
        all_rows.extend(record["rows"])
    if missing:
        raise ProtocolViolation(f"holdout still missing {len(missing)} shards; first={missing[0]}")
    if len(all_rows) != EXPECTED_TOTAL * 4:
        raise ProtocolViolation("holdout game row count differs")
    return all_rows, {
        "referenced": EXPECTED_REFERENCED,
        "new": EXPECTED_NEW,
        "shards": EXPECTED_TOTAL,
        "games": len(all_rows),
    }


def compute_statistics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    protocols = tuple(F4_PROTOCOL_TEMPLATES)
    model_index = {name: index for index, name in enumerate(MODEL_IDS)}
    protocol_index = {name: index for index, name in enumerate(protocols)}
    ranks = np.full((7, 13, 96, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    roles: Counter[tuple[str, str, str]] = Counter()
    opportunities: Counter[tuple[str, str, str]] = Counter()
    opportunity_seeds: dict[tuple[str, str, str], set[int]] = {}
    for row in rows:
        candidate = row["candidate_id"]
        protocol = row["protocol"]
        seed = int(row["seed_index"])
        seat = int(row["focal"])
        position = (model_index[candidate], protocol_index[protocol], seed, seat)
        if np.isfinite(ranks[position]):
            raise ProtocolViolation("duplicate holdout row key")
        ranks[position] = float(row["terminal_rank"])
        first[position] = float(row["first_place"])
        for key, value in row["public_opportunities"].items():
            identity = (candidate, protocol, key)
            opportunities[identity] += int(value)
            if int(value) > 0:
                opportunity_seeds.setdefault(identity, set()).add(seed)
        for role, count in row["role_counts"].items():
            roles[(candidate, protocol, role)] += int(count)
    if (
        ranks.shape != (7, 13, 96, 4)
        or not np.isfinite(ranks).all()
        or not np.isfinite(first).all()
    ):
        raise ProtocolViolation("holdout paired tensor incomplete")
    rank_gain, first_gain = old_eval.paired_gains(ranks, first)
    mixed = [
        index
        for index, name in enumerate(protocols)
        if name.split("_")[0] in {"M7", "M8", "M9", "M10", "M11", "M12"}
    ]
    controls = [
        index
        for index, name in enumerate(protocols)
        if name.split("_")[0] in {"M1", "M2", "M3", "M4", "M13"}
    ]
    if len(mixed) != 6 or len(controls) != 5:
        raise ProtocolViolation("holdout ecology groups differ")
    primary = {name: crossed_paired_ci(value[:, mixed, :]) for name, value in rank_gain.items()}
    macro = {name: crossed_paired_ci(value) for name, value in rank_gain.items()}
    control_results: dict[str, Any] = {}
    control_pass: dict[str, bool] = {}
    for name, value in rank_gain.items():
        entries = {}
        for index in controls:
            rank_stat = crossed_paired_ci(value[:, index : index + 1, :])
            first_stat = crossed_paired_ci(first_gain[name][:, index : index + 1, :])
            entries[protocols[index]] = {
                "rank": rank_stat,
                "first_place": first_stat,
                "pass": old_eval.retained_control(rank_stat, first_stat),
            }
        control_results[name] = entries
        control_pass[name] = all(item["pass"] for item in entries.values())
    bd = rank_gain["B_minus_D0"]
    ad = rank_gain["A_minus_D0"]
    ba_replicates = [float(rank_gain["B_minus_A"][index, mixed, :].mean()) for index in range(3)]
    gates = {
        "ba_primary": old_eval.supported_primary(primary["B_minus_A"]),
        "bd_primary": old_eval.supported_primary(primary["B_minus_D0"]),
        "ad_primary": old_eval.supported_primary(primary["A_minus_D0"]),
        "b_consistency": sum(value > 0 for value in ba_replicates) >= 2
        and all(value >= -0.10 for value in ba_replicates),
        "b_retention": control_pass["B_minus_A"]
        and control_pass["B_minus_D0"]
        and all(float(bd[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["B_minus_D0"][1][0] >= 0,
        "a_retention": control_pass["A_minus_D0"]
        and all(float(ad[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["A_minus_D0"][1][0] >= 0,
    }
    return {
        "rank_tensor_shape": list(ranks.shape),
        "main_comparisons": primary,
        "all_ecology_macro": macro,
        "controls": control_results,
        "gates": gates,
        "training_replicate_B_minus_A": ba_replicates,
        "role_counts": {":".join(key): count for key, count in roles.items()},
        "public_opportunity_descriptives": {
            ":".join(key): {
                "decision_count": count,
                "original_seed_count": len(opportunity_seeds.get(key, set())),
                "mechanism_inference_allowed": len(opportunity_seeds.get(key, set())) >= 50,
            }
            for key, count in opportunities.items()
        },
        "learning_evidence_status": evidence_label("COMPLETE", **gates),
    }


def summarize(root: Path = RUN_ROOT) -> dict[str, Any]:
    validation = read_json(root / "validation.json")
    if validation.get("status") != "PASS":
        raise ProtocolViolation("G5 validation not PASS")
    rows, counts = validate_complete_inventory(root)
    value = {
        "origin_execution_status": "INCOMPLETE",
        "completion_execution_status": "COMPLETE",
        "evaluation_complete": True,
        "promotion_status": "NOT_AUTHORIZED",
        "counts": counts,
        **compute_statistics(rows),
    }
    write_once(root / "summary.json", value)
    return value


def run_validation(root: Path) -> dict[str, Any]:
    old = root / "validation.json"
    if old.exists():
        value = read_json(old)
        if (
            value.get("source_sha256") != verify_frozen_source(root)
            or value.get("status") != "PASS"
        ):
            raise ProtocolViolation("saved G5 validation differs")
        return value
    commands = [
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--basetemp",
            "runs/f21_2_pytest_tmp",
            "-o",
            "cache_dir=runs/f21_2_pytest_cache",
        ],
        [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/complete_stage_f21_holdout.py",
            "tests/training/test_stage_f21_holdout_completion.py",
        ],
        [sys.executable, "-m", "mypy", "src", "--cache-dir", "runs/f21_2_mypy_cache"],
        [
            sys.executable,
            "-m",
            "mypy",
            "scripts/complete_stage_f21_holdout.py",
            "--follow-imports=silent",
            "--cache-dir",
            "runs/f21_2_mypy_cache",
        ],
        [sys.executable, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [sys.executable, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [sys.executable, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]
    results = []
    for command in commands:
        begin = time.perf_counter()
        proc = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
        row = {
            "command": command,
            "exit_code": proc.returncode,
            "seconds": time.perf_counter() - begin,
            "output_tail": (proc.stdout + proc.stderr)[-3000:],
        }
        results.append(row)
        atomic_json(root / "validation_progress.json", {"results": results})
        if proc.returncode != 0:
            raise ProtocolViolation(f"G5 command failed: {command}")
    value = {
        "status": "PASS",
        "source_sha256": verify_frozen_source(root),
        "results": results,
        "completed_at": now_utc(),
    }
    write_once(old, value)
    verify_origin_files(root)
    model_paths()
    return value


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    state = manifest(root)
    progress = (
        read_json(root / "progress.json")
        if (root / "progress.json").exists()
        else {"new_complete": 0, "new_missing": EXPECTED_NEW}
    )
    return {
        "protocol": PROTOCOL,
        "status": read_json(root / "final.json")["status"]
        if (root / "final.json").exists()
        else (
            "PAUSED"
            if (root / "pause_ack.json").exists() and pause_requested(root) is False
            else "RUNNING"
        ),
        "new_complete_display": progress["new_complete"],
        "new_missing_display": progress["new_missing"],
        "deadline_at": state["deadline_at"],
        "seconds_remaining": max(0, float(state["deadline_at"]) - time.time()),
    }


def all_modes(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    with old_train.exclusive_controller_lock(root):
        previous = read_json(root / "final.json") if (root / "final.json").exists() else None
        if previous and previous.get("status") in {
            "INVALID",
            "COMPLETE",
            "BUDGET_INSUFFICIENT",
            "NEEDS_HANDOFF",
            "INCOMPLETE",
        }:
            if previous["status"] == "COMPLETE":
                verify_frozen_source(root)
                validate_complete_inventory(root)
                if read_json(root / "summary.json")["completion_execution_status"] != "COMPLETE":
                    raise ProtocolViolation("completed summary differs")
            return previous
        start = time.time()
        phase = "PREFLIGHT"
        result: dict[str, Any]
        try:
            preflight(root)
            phase = "SOURCE_FREEZE"
            freeze_source(root)
            phase = "REPLAY"
            replay_result = replay(root)
            phase = "BUDGET"
            budget_result = budget(root, replay_result)
            if budget_result["status"] != "PASS":
                result = {
                    "status": "BUDGET_INSUFFICIENT",
                    "learning_evidence_status": "NOT_ASSESSED",
                }
            else:
                phase = "HOLDOUT"
                evaluation = evaluate(root, workers)
                if evaluation["status"] == "PAUSED":
                    result = {
                        "status": "PAUSED",
                        "learning_evidence_status": "NOT_ASSESSED",
                        "resume_allowed": True,
                    }
                else:
                    phase = "VALIDATION"
                    run_validation(root)
                    phase = "SUMMARIZE"
                    summary = summarize(root)
                    result = {
                        "status": "COMPLETE",
                        "learning_evidence_status": summary["learning_evidence_status"],
                        "promotion_status": "NOT_AUTHORIZED",
                    }
        except NeedsHandoff as error:
            result = {
                "status": "NEEDS_HANDOFF",
                "learning_evidence_status": "NOT_ASSESSED",
                "resume_allowed": False,
                **compact_error(error),
            }
        except TimeoutError as error:
            result = {
                "status": "INCOMPLETE",
                "learning_evidence_status": "NOT_ASSESSED",
                "resume_allowed": False,
                **compact_error(error),
            }
        except BaseException as error:
            result = {
                "status": "INVALID",
                "learning_evidence_status": "NOT_ASSESSED",
                "resume_allowed": False,
                **compact_error(error),
            }
        result.update(
            {
                "phase": phase,
                "started_this_controller_at": start,
                "ended_this_controller_at": time.time(),
                "wall_this_controller_seconds": time.time() - start,
                "promotion_status": "NOT_AUTHORIZED",
            }
        )
        atomic_json(root / "final.json", result)
        return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("preflight", "replay", "evaluate", "pause", "status", "summarize", "all"),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.mode == "preflight":
        value: Any = preflight()
        value = {"status": "PASS", "counts": value["counts"]}
    elif args.mode == "replay":
        freeze_source(RUN_ROOT)
        value = replay()
    elif args.mode == "evaluate":
        value = evaluate(workers=args.workers)
    elif args.mode == "pause":
        value = request_pause()
    elif args.mode == "status":
        value = status()
    elif args.mode == "summarize":
        value = summarize()
    else:
        value = all_modes(workers=args.workers)
    if args.mode == "preflight":
        print(json.dumps(value, ensure_ascii=False))
    elif args.mode == "status":
        print(json.dumps(value, ensure_ascii=False))
    else:
        print(
            json.dumps(
                {
                    k: v
                    for k, v in value.items()
                    if k
                    not in {"all_tasks", "references", "pending_task_ids", "complete_shard_sha256"}
                },
                ensure_ascii=False,
            )
        )
    return 0 if value.get("status") in {"PASS", "PAUSED", "COMPLETE"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
