"""F32 four-seat evaluation and paired exploratory statistics."""

from __future__ import annotations

import math
import os
import sys
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import evaluate_stage_f23 as f23  # noqa: E402
from scripts import train_stage_f21 as f21_train  # noqa: E402
from scripts.stage_f20 import atomic_json, balanced_assignments, file_sha256  # noqa: E402
from scripts.stage_f21 import (  # noqa: E402
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.stage_f32 import PARENT_SHA256, PROTOCOL  # noqa: E402
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f32_frozen_state_rehearsal"
from scripts.f32_statistics import MODEL_ORDER  # noqa: E402

EVAL_MODELS = MODEL_ORDER
TABLE_ORDER = (*F4_PROTOCOL_TEMPLATES, *(name for name in f23.TABLE_ORDER if name != "D00"))
TABLE_TEMPLATES = {
    **F4_PROTOCOL_TEMPLATES,
    **{name: f23.TEMPLATES[name] for name in f23.TABLE_ORDER if name != "D00"},
}
POOL_TABLES = ("D01", "D02", "D03", "H01", "H02", "H03")
CONTROL_TABLES = ("M1_RRR", "M2_SSS", "M3_D0_3", "M4_ABC", "M13_EXPERT_TRIPLE")
GUARD_TABLES = (*CONTROL_TABLES, "X01")
MIXED_TABLES = tuple(
    name for name in F4_PROTOCOL_TEMPLATES if name.startswith(tuple(f"M{i}_" for i in range(7, 13)))
)
RETENTION_TABLES = tuple(name for name in TABLE_ORDER if name not in POOL_TABLES)
assert len(RETENTION_TABLES) == 22
EXPECTED_SHARDS = {"CALIBRATION": 840, "EVALUATION": 28224, "INSTRUMENT": 168}
assert len(TABLE_ORDER) == len(TABLE_TEMPLATES) == 28
assert F4_PROTOCOL_TEMPLATES["M3_D0_3"] == f23.TEMPLATES["D00"]
assert len(MIXED_TABLES) == 6


def config_path_for_model(model_id: str) -> Path:
    if model_id == "PARENT":
        return ROOT / "configs/ppo_stage_c.json"
    if model_id not in EVAL_MODELS:
        raise ProtocolViolation("unknown evaluation model")
    return ROOT / "configs/ppo_stage_f32.json"


def model_paths(root: Path, split: str) -> dict[str, tuple[Path, str]]:
    from scripts.f32_rehearsal import start_checkpoint
    from scripts.stage_f32 import RUN_IDS
    from scripts.train_stage_f32 import PARENT, validate_manifest

    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F32 evaluation split")
    if (split == "INSTRUMENT") != (validate_manifest(root)["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter evaluation")
    paths = {"PARENT": (PARENT, PARENT_SHA256)}
    for i in range(1) if split == "CALIBRATION" else range(5):
        paths[f"START_s{i}"] = start_checkpoint(i)
    if split == "EVALUATION":
        endpoints = read_json(root / "endpoint_models.json")
        for run in RUN_IDS:
            row = endpoints[run]
            if row["added_samples"] != 262144 or row["updates"] != 128:
                raise ProtocolViolation("F32 evaluation endpoint incomplete")
            paths[run] = (Path(row["path"]), row["sha256"])
    else:
        for run in ("s0U", "s0K", "s0T") if split == "CALIBRATION" else RUN_IDS:
            directory = root / ("pilot" if split == "CALIBRATION" else "instrument") / run
            current = read_json(directory / "latest.json")["current"]
            if int(current["added_samples"]) != (32768 if split == "CALIBRATION" else 4096):
                raise ProtocolViolation("F32 evaluation pilot/instrument endpoint incomplete")
            paths[run] = (directory / current["relative_path"], current["sha256"])
    for model, (path, digest) in paths.items():
        if file_sha256(path) != digest:
            raise ProtocolViolation(f"F32 checkpoint changed: {model}")
    return paths


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    from scripts.train_stage_f32 import validate_manifest, verify_source

    manifest = validate_manifest(root)
    if (split == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter formal evaluation tasks")
    source_hash = verify_source(root)
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    count = {"INSTRUMENT": 2, "CALIBRATION": 6, "EVALUATION": 48}[split]
    if (int(seeds["count"]), int(seeds["stride"])) != (count, 1):
        raise ProtocolViolation("F32 evaluation seed namespace differs")
    paths = model_paths(root, split)
    models = tuple(paths)
    tables = ("M2_SSS", "X01", "D03", "H03") if split == "INSTRUMENT" else TABLE_ORDER
    result = []
    for seed_index in range(count):
        seed = int(seeds["base"]) + seed_index
        for table_id in tables:
            for model_id in models:
                path, digest = paths[model_id]
                task_id = f"eval/{split}/{seed_index:03d}/{table_id}/{model_id}"
                result.append(
                    {
                        "task_id": task_id,
                        "execution_protocol": PROTOCOL,
                        "split": split,
                        "table_id": table_id,
                        "model_id": model_id,
                        "checkpoint_path": str(path),
                        "checkpoint_sha256": digest,
                        "seed_index": seed_index,
                        "seed": seed,
                        "effective_config_hash": file_sha256(config_path_for_model(model_id)),
                        "opponent_identity_hash": file_sha256(root / "input_manifest.json"),
                        "source_hash": source_hash,
                        "input_hash": file_sha256(root / "input_manifest.json"),
                        "seed_hash": file_sha256(root / "seed_manifest.json"),
                    }
                )
    if len(result) != EXPECTED_SHARDS[split] or len({x["task_id"] for x in result}) != len(result):
        raise ProtocolViolation("F32 evaluation task inventory differs")
    return result


def freeze_tasks(root: Path, split: str) -> dict[str, Any]:
    from scripts.train_stage_f32 import write_once

    value = {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}
    write_once(root / f"{split.lower()}_task_manifest.json", value)
    return value


def verify_tasks(root: Path, split: str) -> list[dict[str, Any]]:
    value = read_json(root / f"{split.lower()}_task_manifest.json")
    if value != {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}:
        raise ProtocolViolation("F32 frozen evaluation tasks differ")
    return list(value["tasks"])


def load_policies(root: Path, split: str) -> dict[str, dict[str, Any]]:
    import dataclasses

    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f32 import config_for_model, validate_core_config
    from scripts.train_stage_f32 import recovery_identity, runtime_inputs, verify_source

    verify_source(root)
    _inputs, parent_config, _updates = runtime_inputs(root)
    configure_torch_threads(1)
    source = f21_train.inputs()[1]
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
    all_paths = model_paths(root, split)
    for name, (path, _digest) in all_paths.items():
        if name == "PARENT" or name.startswith("START_"):
            continue
        kind = {"INSTRUMENT": "INSTRUMENT", "CALIBRATION": "PILOT", "EVALUATION": "FORMAL"}[split]
        identity = recovery_identity(root, name, kind)
        preview = require_torch().load(path, map_location="cpu", weights_only=False)
        state = preview.get("stage_f24_state", {})
        if state.get("recovery_identity") != dataclasses.asdict(identity):
            raise ProtocolViolation("F32 evaluation checkpoint identity differs before load")
        validate_core_config(preview, config_for_model(name, parent_config))
    payloads = [
        {
            "id": name,
            "checkpoint": str(path),
            "config": str(config_path_for_model(name)),
        }
        for name, (path, _digest) in all_paths.items()
    ]
    payloads.extend(
        {
            "id": f"P{i}",
            "checkpoint": endpoints[f"r{i}A"]["path"],
            "config": str(ROOT / "configs/ppo_stage_c.json"),
        }
        for i in range(3)
    )
    models = load_model_policies(payloads)
    if any(name in frozen for name in ("E", "P0", "P1", "P2")):
        raise ProtocolViolation("F32 reserved policy label in frozen registry")
    aliases = {f"P{i}": models[f"P{i}"] for i in range(3)}
    return {name: {**frozen, **aliases, "E": models[name]} for name in all_paths}


def execute_shard(
    spec: Mapping[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.evaluate_stage_f21 import play_f21_game

    table_id = str(spec["table_id"])
    if table_id not in TABLE_TEMPLATES:
        raise ProtocolViolation("F32 unknown evaluation table")
    assignments = balanced_assignments(TABLE_TEMPLATES[table_id], int(spec["seed_index"]))
    rows = []
    for focal, labels in enumerate(assignments):
        check_deadline(deadline)
        result = play_f21_game(
            seed=int(spec["seed"]),
            focal=focal,
            labels=labels,
            policies=policies,
            deadline_at=deadline,
            trace_enabled=True,
        )
        player = result["players"][focal]
        row = {
            key: spec[key]
            for key in (
                "task_id",
                "execution_protocol",
                "split",
                "table_id",
                "model_id",
                "checkpoint_sha256",
                "effective_config_hash",
                "opponent_identity_hash",
                "seed_index",
                "seed",
                "source_hash",
                "input_hash",
                "seed_hash",
            )
        }
        row.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "terminal": True,
                "players": result["players"],
                "terminal_rank": player["rank"],
                "first_place": bool(player["first_place"]),
                "terminal_score": player["score"],
                "score_margin": player["score_margin"],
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
    validate_shard(rows, spec)
    check_deadline(deadline)
    return rows


def validate_shard(rows: Sequence[Mapping[str, Any]], spec: Mapping[str, Any]) -> None:
    if (
        spec.get("execution_protocol") != PROTOCOL
        or spec.get("split") not in {*EXPECTED_SHARDS, "INSTRUMENT"}
        or spec.get("model_id") not in EVAL_MODELS
    ):
        raise ProtocolViolation("F32 shard execution identity differs")
    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F32 shard lacks exactly four distinct seats")
    if spec["table_id"] not in TABLE_TEMPLATES:
        raise ProtocolViolation("F32 shard unknown table")
    assignments = balanced_assignments(
        TABLE_TEMPLATES[str(spec["table_id"])], int(spec["seed_index"])
    )
    for row in rows:
        focal = int(row["focal"])
        expected = {
            key: spec[key]
            for key in (
                "task_id",
                "execution_protocol",
                "split",
                "table_id",
                "model_id",
                "checkpoint_sha256",
                "effective_config_hash",
                "opponent_identity_hash",
                "seed_index",
                "seed",
                "source_hash",
                "input_hash",
                "seed_hash",
            )
        }
        expected.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(assignments[focal]),
            }
        )
        if any(row.get(key) != value for key, value in expected.items()):
            raise ProtocolViolation("F32 shard identity/order differs")
        if (
            row.get("terminal") is not True
            or type(row.get("terminal_rank")) is not int
            or row.get("terminal_rank") not in (1, 2, 3, 4)
            or type(row.get("first_place")) is not bool
            or row["first_place"] != (row["terminal_rank"] == 1)
            or any(
                not math.isfinite(float(row.get(key, float("nan"))))
                for key in (
                    "terminal_score",
                    "score_margin",
                )
            )
        ):
            raise ProtocolViolation("F32 shard terminal outcome invalid")
        players = row.get("players")
        if (
            not isinstance(players, list)
            or len(players) != 4
            or {p.get("seat") for p in players} != {0, 1, 2, 3}
        ):
            raise ProtocolViolation("complete terminal players missing")
        focal_player = next(p for p in players if p["seat"] == focal)
        if any(
            focal_player.get(k) != row[r]
            for k, r in (
                ("rank", "terminal_rank"),
                ("first_place", "first_place"),
                ("score", "terminal_score"),
                ("score_margin", "score_margin"),
                ("behavior", "behavior"),
            )
        ):
            raise ProtocolViolation("focal terminal fields differ from players")
        for player in players:
            if (
                player.get("label") != assignments[focal][player["seat"]]
                or type(player.get("rank")) is not int
                or player["rank"] not in (1, 2, 3, 4)
                or type(player.get("first_place")) is not bool
                or player["first_place"] != (player["rank"] == 1)
                or any(
                    not math.isfinite(float(player.get(k, float("nan"))))
                    for k in ("score", "score_margin")
                )
            ):
                raise ProtocolViolation("terminal player identity/outcome invalid")
        for key in ("action_digest", "terminal_digest", "rng_state_digest"):
            digest = row.get(key)
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest.lower())
            ):
                raise ProtocolViolation(f"F32 shard {key} invalid")
        if (
            not isinstance(row.get("behavior"), dict)
            or not isinstance(row.get("public_opportunities"), dict)
            or not isinstance(row.get("role_counts"), dict)
        ):
            raise ProtocolViolation("F32 shard diagnostics missing")
        _validate_finite_json(row)


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ProtocolViolation("F32 shard nonfinite diagnostic")
    if isinstance(value, Mapping):
        for item in value.values():
            _validate_finite_json(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_finite_json(item)


def shard_dir(root: Path, spec: Mapping[str, Any]) -> Path:
    table_id = str(spec["table_id"])
    model_id = str(spec["model_id"])
    if table_id not in TABLE_TEMPLATES or model_id not in EVAL_MODELS:
        raise ProtocolViolation("F32 shard path identity differs")
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / model_id
        / table_id
        / f"seed_{int(spec['seed_index']):04d}"
    )


def validated_shard(
    root: Path, spec: Mapping[str, Any], authenticated_manifest_sha: str | None = None
) -> dict[str, Any] | None:
    directory = shard_dir(root, spec)
    commit = directory / "commit.json"
    shard = directory / "shard.json"
    if not commit.exists():
        return None
    if not shard.is_file():
        raise ProtocolViolation("F32 committed shard missing")
    pointer = read_json(commit)
    from scripts.train_stage_f32 import verify_receipt_window

    verify_receipt_window(root, pointer)
    if (
        pointer.get("task_id") != spec["task_id"]
        or pointer.get("sha256") != file_sha256(shard)
        or pointer.get("task_manifest_sha256")
        != (
            authenticated_manifest_sha
            or file_sha256(root / f"{spec['split'].lower()}_task_manifest.json")
        )
    ):
        raise ProtocolViolation("F32 committed shard hash/identity differs")
    record = read_json(shard)
    if record.get("spec") != dict(spec) or record.get("protocol") != PROTOCOL:
        raise ProtocolViolation("F32 shard provenance differs")
    validate_shard(record["rows"], spec)
    timing = directory / "timing.json"
    seconds = None
    if timing.exists():
        receipt = read_json(timing)
        if receipt.get("task_id") != spec["task_id"] or receipt.get("sha256") != pointer["sha256"]:
            raise ProtocolViolation("F32 shard timing receipt differs")
        seconds = float(receipt["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F32 shard timing nonfinite")
    return {"task_id": spec["task_id"], "sha256": pointer["sha256"], "seconds": seconds, "rows": 4}


def commit_shard(
    root: Path,
    spec: dict[str, Any],
    rows: list[dict[str, Any]],
    started_perf: float,
    deadline: float,
    lease: Mapping[str, Any],
) -> dict[str, Any]:
    from scripts.train_stage_f32 import validate_lease

    validate_lease(root, {**lease, "task_id": spec["task_id"]})
    directory = shard_dir(root, spec)
    directory.mkdir(parents=True, exist_ok=True)
    shard = directory / "shard.json"
    pointer = directory / "commit.json"
    if pointer.exists():
        raise ProtocolViolation("F32 shard already committed")
    if shard.exists():
        evidence = directory / f"uncommitted_{file_sha256(shard)[:16]}.json"
        os.replace(shard, evidence)
        atomic_json(
            directory / "uncommitted_evidence.json",
            {
                "path": str(evidence),
                "sha256": file_sha256(evidence),
            },
        )
    check_deadline(deadline)
    atomic_json(shard, {"protocol": PROTOCOL, "spec": spec, "rows": rows})
    loaded = read_json(shard)
    if loaded.get("spec") != spec:
        raise ProtocolViolation("F32 shard readback identity differs")
    validate_shard(loaded["rows"], spec)
    digest = file_sha256(shard)
    check_deadline(deadline)
    atomic_json(
        pointer,
        {
            "task_id": spec["task_id"],
            "window_id": lease["window_id"],
            "window_hash": lease["window_hash"],
            "deadline_at": lease["deadline"],
            "dispatched_at": lease["dispatched_at"],
            "sha256": digest,
            "task_manifest_sha256": file_sha256(
                root / f"{spec['split'].lower()}_task_manifest.json"
            ),
        },
    )
    # Timing is a derived receipt; a crash here retains a valid result but unknown time.
    seconds = time.perf_counter() - started_perf
    atomic_json(
        directory / "timing.json",
        {
            "task_id": spec["task_id"],
            "window_id": lease["window_id"],
            "window_hash": lease["window_hash"],
            "deadline_at": lease["deadline"],
            "sha256": digest,
            "seconds": seconds,
        },
    )
    return {"task_id": spec["task_id"], "sha256": digest, "seconds": seconds, "rows": 4}


def _eval_worker(channel: Any, root_text: str, split: str) -> None:
    try:
        from scripts.train_stage_f32 import validate_manifest, validate_ready, verify_source

        root = Path(root_text)
        from scripts.train_stage_f32 import register_process

        register_process(root, os.getpid(), "evaluation_worker")
        validate_manifest(root)
        if split == "EVALUATION":
            validate_ready(root)
        source_hash = verify_source(root)
        specs = verify_tasks(root, split)
        lookup = {spec["task_id"]: spec for spec in specs}
        started = time.perf_counter()
        policies = load_policies(root, split)
        channel.send({"status": "READY", "load_seconds": time.perf_counter() - started})
        while True:
            request = channel.recv()
            if request == "STOP":
                return
            if not isinstance(request, dict) or request.get("op") != "EVAL":
                raise ProtocolViolation("F32 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            from scripts.train_stage_f32 import validate_lease

            validate_lease(root, request)
            if lookup.get(spec["task_id"]) != spec or spec["source_hash"] != source_hash:
                raise ProtocolViolation("F32 worker task/source identity differs")
            began = time.perf_counter()
            rows = execute_shard(spec, policies[spec["model_id"]], deadline)
            check_deadline(deadline)
            receipt = commit_shard(root, spec, rows, began, deadline, request)
            channel.send({"status": "COMMITTED", "ack": receipt})
    except BaseException as error:
        try:
            channel.send(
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
        channel.close()


def run_evaluation(root: Path, split: str, workers: int, phase_finish: float) -> dict[str, Any]:
    from scripts.train_stage_f32 import (
        active_window,
        evaluation_finish_at,
        pause_requested,
        validate_manifest,
        validate_ready,
        verify_source,
        window_hash,
    )

    if split not in EXPECTED_SHARDS or not 1 <= workers <= 4:
        raise ValueError("invalid F32 evaluation split/workers")
    validate_manifest(root)
    verify_source(root)
    if split == "EVALUATION":
        validate_ready(root)
        phase_finish = min(phase_finish, evaluation_finish_at(root, split))
    phase_finish = min(phase_finish, float(active_window(root)["compute_finish_at"]))
    specs = verify_tasks(root, split)
    completed = {}
    pending = []
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            pending.append(spec)
        else:
            completed[spec["task_id"]] = receipt
    status_path = root / f"{split.lower()}_status.json"
    if status_path.exists():
        prior = read_json(status_path)
        if prior.get("status") == "PASS":
            if len(completed) != len(specs) or prior.get("complete") != len(specs):
                raise ProtocolViolation("F32 saved evaluation PASS lacks complete shards")
            return verify_finished_evaluation(root, split)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = pause_requested(root) or time.time() >= min(
        phase_finish - 900, active_window(root)["dispatch_stop_at"]
    )
    interval_path = root / f"{split.lower()}_activity.json"
    intervals = read_json(interval_path)["intervals"] if interval_path.exists() else []
    if intervals and intervals[-1].get("ended_at") is None:
        raise ProtocolViolation("F32 evaluation prior activity interval lacks end time")
    began = time.time()
    last_commit_at: float | None = None
    intervals.append({"started_at": began, "ended_at": None, "split": split})
    atomic_json(interval_path, {"intervals": intervals})

    def done() -> bool:
        return len(completed) == len(specs) or (closed and not inflight)

    def next_job(_index: int) -> WorkerJob | None:
        nonlocal closed
        now = time.time()
        if pause_requested(root) or now >= min(
            phase_finish - 900, active_window(root)["dispatch_stop_at"]
        ):
            closed = True
            return None
        spec = next(queue, None)
        if spec is None:
            return None
        deadline = min(now + 900, phase_finish)
        inflight.add(spec["task_id"])
        return WorkerJob(
            spec["task_id"],
            {
                "op": "EVAL",
                "spec": spec,
                "deadline": deadline,
                "dispatched_at": now,
                "window_id": active_window(root)["window_id"],
                "window_hash": window_hash(root),
            },
            deadline,
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return validated_shard(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        nonlocal last_commit_at
        if job.task_id not in inflight:
            raise ProtocolViolation("F32 duplicate evaluation task completion")
        completed[job.task_id] = receipt
        inflight.remove(job.task_id)
        last_commit_at = time.time()
        atomic_json(
            root / f"{split.lower()}_progress.json",
            {
                "complete": len(completed),
                "total": len(specs),
                "updated_at": time.time(),
            },
        )

    try:
        if pending and not closed:
            supervise_workers(
                root=root,
                targets=[
                    (_eval_worker, (str(root), split)) for _ in range(min(workers, len(pending)))
                ],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=done,
                phase_finish=phase_finish,
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=root
                / f"{split.lower()}_worker_events_w{active_window(root)['window_id']}.json",
            )
    finally:
        intervals[-1]["ended_at"] = time.time()
        atomic_json(interval_path, {"intervals": intervals})
    cumulative = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    result = {
        "status": "PASS" if len(completed) == len(specs) else "INCOMPLETE",
        "complete": len(completed),
        "total": len(specs),
        "wall_seconds": cumulative,
        "shutdown_seconds": (
            intervals[-1]["ended_at"] - last_commit_at if last_commit_at is not None else None
        ),
        "unknown_timing": any(row["seconds"] is None for row in completed.values()),
    }
    atomic_json(root / f"{split.lower()}_status.json", result)
    return result


def verify_finished_evaluation(root: Path, split: str) -> dict[str, Any]:
    """Validate a finished split without dispatching work or changing its timing."""
    if split not in EXPECTED_SHARDS:
        raise ValueError("invalid F32 evaluation split")
    specs = verify_tasks(root, split)
    status = read_json(root / f"{split.lower()}_status.json")
    if (
        len(specs) != EXPECTED_SHARDS[split]
        or status.get("status") != "PASS"
        or status.get("complete") != len(specs)
    ):
        raise ProtocolViolation("F32 saved evaluation status differs")
    manifest_path = root / f"{split.lower()}_task_manifest.json"
    manifest_sha = file_sha256(manifest_path)
    receipts = [validated_shard(root, spec, manifest_sha) for spec in specs]
    if file_sha256(manifest_path) != manifest_sha:
        raise ProtocolViolation("task manifest changed during full verification")
    if any(receipt is None for receipt in receipts):
        raise ProtocolViolation("F32 saved evaluation shard missing")
    unknown = any(receipt["seconds"] is None for receipt in receipts if receipt is not None)
    if status.get("unknown_timing") is not unknown:
        raise ProtocolViolation("F32 saved evaluation timing status differs")
    intervals = read_json(root / f"{split.lower()}_activity.json")["intervals"]
    if not intervals or any(
        row.get("ended_at") is None or float(row["ended_at"]) <= float(row["started_at"])
        for row in intervals
    ):
        raise ProtocolViolation("F32 saved evaluation activity interval differs")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if abs(float(status["wall_seconds"]) - wall) > 0.001:
        raise ProtocolViolation("F32 saved evaluation wall time differs")
    return status


def calibration_estimates(root: Path) -> list[float]:
    status = read_json(root / "calibration_status.json")
    specs = verify_tasks(root, "CALIBRATION")
    if status.get("status") != "PASS" or status.get("complete") != 840:
        raise ProtocolViolation("F32 calibration inventory incomplete")
    if status.get("unknown_timing"):
        raise ProtocolViolation("F32 calibration timing is unknown")
    durations: dict[tuple[str, str], list[float]] = {}
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None or receipt["seconds"] is None:
            raise ProtocolViolation("F32 calibration receipt absent")
        durations.setdefault((spec["model_id"], spec["table_id"]), []).append(
            float(receipt["seconds"])
        )
    if len(durations) != 140 or any(len(rows) != 6 for rows in durations.values()):
        raise ProtocolViolation("F32 calibration cell coverage differs")
    first = float(status["wall_seconds"]) * 28224 / 840
    events = [
        row
        for path in sorted(root.glob("calibration_worker_events_w*.json"))
        for row in read_json(path)["events"]
    ]
    startup_values = [row.get("load_seconds") for row in events if row["kind"] == "READY"]
    shutdown = status.get("shutdown_seconds")
    if (
        not startup_values
        or any(x is None or not math.isfinite(float(x)) or x <= 0 for x in startup_values)
        or shutdown is None
        or not math.isfinite(float(shutdown))
        or shutdown < 0
    ):
        raise ProtocolViolation("F32 calibration startup/shutdown timing missing")
    startup = sum(float(x) for x in startup_values)
    second = (
        sum(
            max(
                max(durations[(model, table)])
                for model in ("PARENT", "START_s0", "s0U", "s0K", "s0T")
            )
            for table in TABLE_ORDER
        )
        * 21
        * 48
        / 4
        + startup
        + float(shutdown)
    )
    third = 52683.15531320358 * 21 / 11
    values = [first, second, third]
    if not all(math.isfinite(x) and x > 0 for x in values):
        raise ProtocolViolation("F32 calibration projections invalid")
    return values


def summary_tensors(root: Path) -> tuple[Any, Any, Any, Any]:
    verify_finished_evaluation(root, "EVALUATION")
    arrays = [np.full((21, 28, 48, 4), np.nan) for _ in range(4)]
    coverage = np.zeros((21, 28, 48, 4), dtype=np.uint8)
    specs = verify_tasks(root, "EVALUATION")
    manifest_path = root / "evaluation_task_manifest.json"
    manifest_sha = file_sha256(manifest_path)
    for spec in specs:
        if validated_shard(root, spec, manifest_sha) is None:
            raise ProtocolViolation("F32 shard missing")
        record = read_json(shard_dir(root, spec) / "shard.json")
        m, t, seed = (
            EVAL_MODELS.index(spec["model_id"]),
            TABLE_ORDER.index(spec["table_id"]),
            spec["seed_index"],
        )
        for row in record["rows"]:
            seat = row["focal"]
            if coverage[m, t, seed, seat]:
                raise ProtocolViolation("duplicate F32 row")
            coverage[m, t, seed, seat] = 1
            for array, key in zip(
                arrays,
                ("terminal_rank", "first_place", "terminal_score", "score_margin"),
                strict=True,
            ):
                array[m, t, seed, seat] = row[key]
    if file_sha256(manifest_path) != manifest_sha:
        raise ProtocolViolation("task manifest changed during tensor reconstruction")
    if not np.all(coverage == 1) or any(not np.isfinite(a).all() for a in arrays):
        raise ProtocolViolation("F32 full tensor incomplete")
    return arrays[0], arrays[1], arrays[2], arrays[3]


def summarize_complete(root: Path) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner
    from scripts.f32_statistics import summarize_arrays

    deadline = runner.frozen_phase_schedule(root)["statistics_finish_at"]
    path = root / "summary.json"
    identity = {
        "source": runner.verify_source(root),
        "tasks": file_sha256(root / "evaluation_task_manifest.json"),
        "endpoints": file_sha256(root / "endpoint_models.json"),
    }
    if path.exists():
        saved = read_json(path)
        if saved.get("identity") != identity:
            raise ProtocolViolation("F32 saved summary identity differs")
        return saved
    arrays = summary_tensors(root)
    result = {
        "protocol": PROTOCOL,
        "identity": identity,
        **summarize_arrays(*arrays, deadline=deadline),
    }
    # Separate stage commits preserve successful statistics if mechanism fails.
    check_deadline(deadline)
    result["ended_at"] = time.time()
    runner.write_once(path, result)
    return result


def same_state_mechanism(root: Path, instrument: bool = False) -> dict[str, Any]:
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.rl.ppo import require_torch
    from scripts import train_stage_f32 as runner
    from scripts.f32_rehearsal import load_bank, load_readonly, start_checkpoint
    from scripts.stage_f29 import compare_same_states
    from scripts.stage_f32 import RUN_IDS, config_for_model
    from scripts.train_stage_f20 import _digest

    split = "INSTRUMENT" if instrument else "PROBE"
    if not instrument:
        verify_finished_evaluation(root, "EVALUATION")
    deadline = runner.active_window(root)["production_finish_at"]
    parent_config = runner.runtime_inputs(root)[1]
    output = root / "same_state_mechanism.json"
    identity = {
        "protocol": PROTOCOL,
        "source_hash": runner.verify_source(root),
        "banks": {f"s{i}": load_bank(root, split, i)["sha256"] for i in range(5)},
        "checkpoints": {},
    }
    paths = {}
    for i in range(5):
        paths[f"START_s{i}@0"] = start_checkpoint(i)
    for run in RUN_IDS:
        directory = root / ("instrument" if instrument else "formal") / run
        for samples in (2048, 4096) if instrument else (65536, 131072, 262144):
            current = read_json(directory / "receipts" / f"update_{samples // 2048:06d}.json")
            path = directory / f"milestone_{samples:09d}.pt"
            if instrument:
                path = directory / "checkpoints" / f"update_{samples // 2048:06d}.pt"
            if file_sha256(path) != current["sha256"]:
                raise ProtocolViolation("F32 mechanism checkpoint changed")
            paths[f"{run}@{samples}"] = (path, current["sha256"])
    identity["checkpoints"] = {name: digest for name, (_, digest) in paths.items()}
    if output.exists():
        saved = read_json(output)
        if saved.get("identity") != identity or saved.get("status") != "PASS":
            raise ProtocolViolation("F32 mechanism identity differs")
        return saved
    torch = require_torch()
    teacher = load_readonly(runner.PARENT, runner.PARENT_SHA256, parent_config)
    teacher_fingerprint = _digest(teacher.state_dict())
    role_index = list(DecisionKind).index(DecisionKind.CHOOSE_ROLE)
    summary: dict[str, Any] = {}
    for i in range(5):
        bank = load_bank(root, split, i)
        chosen = {
            name: value
            for name, value in paths.items()
            if name.startswith(f"s{i}") or name.startswith(f"START_s{i}")
        }
        summary[f"s{i}"] = {}
        for name, (path, digest) in chosen.items():
            check_deadline(deadline)
            model_id = name.split("@")[0]
            cfg = config_for_model(
                f"s{i}U" if model_id.startswith("START") else model_id, parent_config
            )
            model = load_readonly(path, digest, cfg)
            before = _digest(model.state_dict())
            parts: dict[str, list[Any]] = {key: [] for key in ("kl", "tv", "changed")}
            with torch.inference_mode():
                for start in range(0, len(bank["observations"]), 512):
                    check_deadline(deadline)
                    obs = torch.as_tensor(bank["observations"][start : start + 512])
                    mask = torch.as_tensor(bank["masks"][start : start + 512])
                    parent_logits, _ = teacher(obs)
                    logits, _ = model(obs)
                    compared = compare_same_states(parent_logits, logits, mask)
                    for key in parts:
                        parts[key].append(compared[key].numpy())
            metrics = {key: np.concatenate(value) for key, value in parts.items()}
            records = {}
            for table in RETENTION_TABLES:
                game_ids = [g for g, row in enumerate(bank["games"]) if row["table"] == table]
                groups = {}
                for group, selected in (
                    ("ALL", np.ones(len(bank["kind"]), dtype=bool)),
                    ("role", bank["kind"] == role_index),
                    ("other", bank["kind"] != role_index),
                ):
                    per_game = [selected & (bank["game"] == g) for g in game_ids]
                    mask = selected & np.isin(bank["game"], game_ids)
                    groups[group] = {
                        "samples": int(mask.sum()),
                        "source_games": len(game_ids),
                        "games_with_samples": sum(bool(row.any()) for row in per_game),
                        **{
                            key: {
                                "sample_mean": float(values[mask].mean()) if mask.any() else None,
                                "game_mean": float(
                                    np.mean([values[row].mean() for row in per_game if row.any()])
                                )
                                if mask.any()
                                else None,
                            }
                            for key, values in metrics.items()
                        },
                    }
                records[table] = groups
            if before != _digest(model.state_dict()) or any(
                p.grad is not None for p in model.parameters()
            ):
                raise ProtocolViolation("mechanism model changed")
            summary[f"s{i}"][name] = records
    if teacher_fingerprint != _digest(teacher.state_dict()) or any(
        p.grad is not None for p in teacher.parameters()
    ):
        raise ProtocolViolation("mechanism teacher changed")
    result = {
        "status": "PASS",
        "identity": identity,
        "new_games": 0,
        "training_consumed": False,
        "interpretation": "DESCRIPTIVE_HELDOUT_PARENT_STATES",
        "summary": summary,
    }
    check_deadline(deadline)
    result["ended_at"] = time.time()
    runner.write_once(output, result)
    return result


if __name__ == "__main__":
    from scripts.train_stage_f32 import main

    raise SystemExit(main())
