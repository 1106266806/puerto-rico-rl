"""F27 four-seat evaluation and paired exploratory statistics."""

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
from scripts.stage_f27 import PARENT_SHA256, PROTOCOL, crossed_ci  # noqa: E402
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f27_pool_ratio_retention"
EVAL_MODELS = ("PARENT", "s0P20", "s0P10", "s1P20", "s1P10", "s2P20", "s2P10")
TABLE_ORDER = (*F4_PROTOCOL_TEMPLATES, *(name for name in f23.TABLE_ORDER if name != "D00"))
TABLE_TEMPLATES = {
    **F4_PROTOCOL_TEMPLATES,
    **{name: f23.TEMPLATES[name] for name in f23.TABLE_ORDER if name != "D00"},
}
POOL_TABLES = ("D01", "D02", "D03", "H01", "H02", "H03")
CONTROL_TABLES = ("M1_RRR", "M2_SSS", "M3_D0_3", "M4_ABC", "M13_EXPERT_TRIPLE")
MIXED_TABLES = tuple(
    name for name in F4_PROTOCOL_TEMPLATES if name.startswith(tuple(f"M{i}_" for i in range(7, 13)))
)
RETENTION_TABLES = tuple(name for name in TABLE_ORDER if name not in POOL_TABLES)
assert len(RETENTION_TABLES) == 22
EXPECTED_SHARDS = {"CALIBRATION": 504, "EVALUATION": 4704, "INSTRUMENT": 8}
assert len(TABLE_ORDER) == len(TABLE_TEMPLATES) == 28
assert F4_PROTOCOL_TEMPLATES["M3_D0_3"] == f23.TEMPLATES["D00"]
assert len(MIXED_TABLES) == 6


def config_path_for_model(model_id: str) -> Path:
    if model_id == "PARENT":
        return ROOT / "configs/ppo_stage_c.json"
    if model_id not in EVAL_MODELS:
        raise ProtocolViolation("unknown evaluation model")
    return ROOT / "configs/ppo_stage_f27.json"


def evidence_label(status: str, ratio: Mapping[str, Any], parent: Mapping[str, Any]) -> str:
    if status != "COMPLETE":
        return "NOT_ASSESSED"
    for value in (ratio, parent):
        if set(value["tables"]) != set(TABLE_ORDER) or set(value["controls"]) != set(
            CONTROL_TABLES
        ):
            raise ProtocolViolation("incomplete comparison table groups")
        if len(value["replicate_retention"]) != 3:
            raise ProtocolViolation("wrong independent replicate count")
        _validate_finite_json(value)
    primary = primary_pass(ratio["retention_rank"])
    consistency = sum(x > 0 for x in ratio["replicate_retention"]) >= 2 and all(
        x >= -0.10 for x in ratio["replicate_retention"]
    )
    controls = {**parent["controls"], "X01": parent["tables"]["X01"]}
    retained = all(
        row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03
        for row in controls.values()
    )
    if (
        primary
        and consistency
        and primary_pass(parent["pool_rank"])
        and ratio["pool_rank"][1][0] >= -0.10
        and retained
        and all(row["rank"][0] >= -0.10 for row in parent["tables"].values())
        and parent["macro_rank"][1][0] >= 0
    ):
        return "REDUCED_POOL_RETENTION_FOLLOWUP_CANDIDATE"
    return "RETENTION_SIGNAL_WITH_TRADEOFFS" if primary else "NO_SUPPORTED_POOL_RATIO_REPAIR"


def model_paths(root: Path, split: str) -> dict[str, tuple[Path, str]]:
    from scripts.train_stage_f27 import PARENT

    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F27 evaluation split")
    paths = {"PARENT": (PARENT, PARENT_SHA256)}
    if split == "INSTRUMENT":
        from scripts.train_stage_f27 import validate_manifest

        if validate_manifest(root)["run_kind"] != "INSTRUMENT":
            raise ProtocolViolation("instrument models cannot enter experiment")
        run = root / "instrument" / "s0P10"
        pointer = read_json(run / "latest.json")["current"]
        paths["s0P10"] = (run / pointer["relative_path"], pointer["sha256"])
    elif split == "CALIBRATION":
        for model_id in ("s0P20", "s0P10"):
            run = root / "pilot" / model_id
            pointer = read_json(run / "latest.json")["current"]
            if int(pointer["added_samples"]) != 16_384:
                raise ProtocolViolation("F27 calibration pilot endpoint incomplete")
            paths[model_id] = (run / pointer["relative_path"], pointer["sha256"])
    else:
        endpoints = read_json(root / "endpoint_models.json")
        for run_id in EVAL_MODELS[1:]:
            item = endpoints[run_id]
            paths[run_id] = (Path(item["path"]), item["sha256"])
    for name, (path, digest) in paths.items():
        if file_sha256(path) != digest:
            raise ProtocolViolation(f"F27 evaluation model hash differs: {name}")
    return paths


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    from scripts.train_stage_f27 import validate_manifest, verify_source

    manifest = validate_manifest(root)
    if (split == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter formal evaluation tasks")
    source_hash = verify_source(root)
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    count = {"INSTRUMENT": 1, "CALIBRATION": 6, "EVALUATION": 24}[split]
    if (int(seeds["count"]), int(seeds["stride"])) != (count, 1):
        raise ProtocolViolation("F27 evaluation seed namespace differs")
    paths = model_paths(root, split)
    models = (
        ("PARENT", "s0P10")
        if split == "INSTRUMENT"
        else (("PARENT", "s0P20", "s0P10") if split == "CALIBRATION" else EVAL_MODELS)
    )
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
        raise ProtocolViolation("F27 evaluation task inventory differs")
    return result


def freeze_tasks(root: Path, split: str) -> dict[str, Any]:
    from scripts.train_stage_f27 import write_once

    value = {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}
    write_once(root / f"{split.lower()}_task_manifest.json", value)
    return value


def verify_tasks(root: Path, split: str) -> list[dict[str, Any]]:
    value = read_json(root / f"{split.lower()}_task_manifest.json")
    if value != {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}:
        raise ProtocolViolation("F27 frozen evaluation tasks differ")
    return list(value["tasks"])


def load_policies(root: Path, split: str) -> dict[str, dict[str, Any]]:
    import dataclasses

    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f27 import config_for_model, validate_core_config
    from scripts.train_stage_f27 import recovery_identity, verify_inputs

    _inputs, parent_config, _updates = verify_inputs()
    configure_torch_threads(1)
    source = f21_train.inputs()[1]
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
    all_paths = model_paths(root, split)
    for name, (path, _digest) in all_paths.items():
        if name == "PARENT":
            continue
        kind = {"INSTRUMENT": "INSTRUMENT", "CALIBRATION": "PILOT", "EVALUATION": "FORMAL"}[split]
        identity = recovery_identity(root, name, kind)
        preview = require_torch().load(path, map_location="cpu", weights_only=False)
        state = preview.get("stage_f24_state", {})
        if state.get("recovery_identity") != dataclasses.asdict(identity):
            raise ProtocolViolation("F27 evaluation checkpoint identity differs before load")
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
        raise ProtocolViolation("F27 reserved policy label in frozen registry")
    aliases = {f"P{i}": models[f"P{i}"] for i in range(3)}
    return {name: {**frozen, **aliases, "E": models[name]} for name in all_paths}


def execute_shard(
    spec: Mapping[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.evaluate_stage_f21 import play_f21_game

    table_id = str(spec["table_id"])
    if table_id not in TABLE_TEMPLATES:
        raise ProtocolViolation("F27 unknown evaluation table")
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
        raise ProtocolViolation("F27 shard execution identity differs")
    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F27 shard lacks exactly four distinct seats")
    if spec["table_id"] not in TABLE_TEMPLATES:
        raise ProtocolViolation("F27 shard unknown table")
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
            raise ProtocolViolation("F27 shard identity/order differs")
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
            raise ProtocolViolation("F27 shard terminal outcome invalid")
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
                raise ProtocolViolation(f"F27 shard {key} invalid")
        if (
            not isinstance(row.get("behavior"), dict)
            or not isinstance(row.get("public_opportunities"), dict)
            or not isinstance(row.get("role_counts"), dict)
        ):
            raise ProtocolViolation("F27 shard diagnostics missing")
        _validate_finite_json(row)


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ProtocolViolation("F27 shard nonfinite diagnostic")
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
        raise ProtocolViolation("F27 shard path identity differs")
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / model_id
        / table_id
        / f"seed_{int(spec['seed_index']):04d}"
    )


def validated_shard(root: Path, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    directory = shard_dir(root, spec)
    commit = directory / "commit.json"
    shard = directory / "shard.json"
    if not commit.exists():
        return None
    if not shard.is_file():
        raise ProtocolViolation("F27 committed shard missing")
    pointer = read_json(commit)
    from scripts.train_stage_f27 import verify_receipt_window

    verify_receipt_window(root, pointer)
    if (
        pointer.get("task_id") != spec["task_id"]
        or pointer.get("sha256") != file_sha256(shard)
        or pointer.get("task_manifest_sha256")
        != file_sha256(root / f"{spec['split'].lower()}_task_manifest.json")
    ):
        raise ProtocolViolation("F27 committed shard hash/identity differs")
    record = read_json(shard)
    if record.get("spec") != dict(spec) or record.get("protocol") != PROTOCOL:
        raise ProtocolViolation("F27 shard provenance differs")
    validate_shard(record["rows"], spec)
    timing = directory / "timing.json"
    seconds = None
    if timing.exists():
        receipt = read_json(timing)
        if receipt.get("task_id") != spec["task_id"] or receipt.get("sha256") != pointer["sha256"]:
            raise ProtocolViolation("F27 shard timing receipt differs")
        seconds = float(receipt["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F27 shard timing nonfinite")
    return {"task_id": spec["task_id"], "sha256": pointer["sha256"], "seconds": seconds, "rows": 4}


def commit_shard(
    root: Path,
    spec: dict[str, Any],
    rows: list[dict[str, Any]],
    started_perf: float,
    deadline: float,
    lease: Mapping[str, Any],
) -> dict[str, Any]:
    from scripts.train_stage_f27 import validate_lease

    validate_lease(root, lease)
    directory = shard_dir(root, spec)
    directory.mkdir(parents=True, exist_ok=True)
    shard = directory / "shard.json"
    pointer = directory / "commit.json"
    if pointer.exists():
        raise ProtocolViolation("F27 shard already committed")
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
        raise ProtocolViolation("F27 shard readback identity differs")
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
        from scripts.train_stage_f27 import validate_manifest, validate_ready, verify_source

        root = Path(root_text)
        from scripts.train_stage_f27 import register_process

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
                raise ProtocolViolation("F27 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            from scripts.train_stage_f27 import validate_lease

            validate_lease(root, request)
            if lookup.get(spec["task_id"]) != spec or spec["source_hash"] != source_hash:
                raise ProtocolViolation("F27 worker task/source identity differs")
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
    from scripts.train_stage_f27 import (
        active_window,
        evaluation_finish_at,
        pause_requested,
        validate_manifest,
        validate_ready,
        verify_source,
        window_hash,
    )

    if split not in EXPECTED_SHARDS or not 1 <= workers <= 4:
        raise ValueError("invalid F27 evaluation split/workers")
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
                raise ProtocolViolation("F27 saved evaluation PASS lacks complete shards")
            return verify_finished_evaluation(root, split)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = pause_requested(root) or time.time() >= min(
        phase_finish - 900, active_window(root)["dispatch_stop_at"]
    )
    interval_path = root / f"{split.lower()}_activity.json"
    intervals = read_json(interval_path)["intervals"] if interval_path.exists() else []
    if intervals and intervals[-1].get("ended_at") is None:
        raise ProtocolViolation("F27 evaluation prior activity interval lacks end time")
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
            raise ProtocolViolation("F27 duplicate evaluation task completion")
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
        raise ValueError("invalid F27 evaluation split")
    specs = verify_tasks(root, split)
    status = read_json(root / f"{split.lower()}_status.json")
    if (
        len(specs) != EXPECTED_SHARDS[split]
        or status.get("status") != "PASS"
        or status.get("complete") != len(specs)
    ):
        raise ProtocolViolation("F27 saved evaluation status differs")
    receipts = [validated_shard(root, spec) for spec in specs]
    if any(receipt is None for receipt in receipts):
        raise ProtocolViolation("F27 saved evaluation shard missing")
    unknown = any(receipt["seconds"] is None for receipt in receipts if receipt is not None)
    if status.get("unknown_timing") is not unknown:
        raise ProtocolViolation("F27 saved evaluation timing status differs")
    intervals = read_json(root / f"{split.lower()}_activity.json")["intervals"]
    if not intervals or any(
        row.get("ended_at") is None or float(row["ended_at"]) <= float(row["started_at"])
        for row in intervals
    ):
        raise ProtocolViolation("F27 saved evaluation activity interval differs")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if abs(float(status["wall_seconds"]) - wall) > 0.001:
        raise ProtocolViolation("F27 saved evaluation wall time differs")
    return status


def calibration_estimates(root: Path) -> list[float]:
    status = read_json(root / "calibration_status.json")
    specs = verify_tasks(root, "CALIBRATION")
    if status.get("status") != "PASS" or status.get("complete") != 504:
        raise ProtocolViolation("F27 calibration inventory incomplete")
    if status.get("unknown_timing"):
        raise ProtocolViolation("F27 calibration timing is unknown")
    durations: dict[tuple[str, str], list[float]] = {}
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None or receipt["seconds"] is None:
            raise ProtocolViolation("F27 calibration receipt absent")
        durations.setdefault((spec["model_id"], spec["table_id"]), []).append(
            float(receipt["seconds"])
        )
    if len(durations) != 84 or any(len(rows) != 6 for rows in durations.values()):
        raise ProtocolViolation("F27 calibration cell coverage differs")
    first = float(status["wall_seconds"]) * 4704 / 504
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
        raise ProtocolViolation("F27 calibration startup/shutdown timing missing")
    startup = sum(float(x) for x in startup_values)
    second = (
        sum(
            max(max(durations[(model, table)]) for model in ("PARENT", "s0P20", "s0P10"))
            for table in TABLE_ORDER
        )
        * 7
        * 24
        / 4
        + startup
        + float(shutdown)
    )
    third = 14896.900481
    values = [first, second, third]
    if not all(math.isfinite(x) and x > 0 for x in values):
        raise ProtocolViolation("F27 calibration projections invalid")
    return values


def paired_gains(
    ranks: np.ndarray, first: np.ndarray
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    if ranks.shape != (7, 28, 24, 4) or first.shape != ranks.shape:
        raise ValueError("wrong F27 evaluation tensor shape")
    if (
        not np.isfinite(ranks).all()
        or not np.isin(ranks, (1, 2, 3, 4)).all()
        or not np.isin(first, (0, 1)).all()
    ):
        raise ValueError("invalid F27 rank or first-place tensor")
    comparisons = {
        "P10_minus_P20": ((1, 3, 5), (2, 4, 6)),
        "P10_minus_PARENT": ((0, 0, 0), (2, 4, 6)),
        "P20_minus_PARENT": ((0, 0, 0), (1, 3, 5)),
    }
    rank_gains = {}
    first_gains = {}
    for name, (baseline, candidate) in comparisons.items():
        rank_gains[name] = np.stack(
            [
                (ranks[b].astype(float) - ranks[c]).mean(axis=-1)
                for b, c in zip(baseline, candidate, strict=True)
            ]
        )
        first_gains[name] = np.stack(
            [
                (first[c].astype(float) - first[b]).mean(axis=-1)
                for b, c in zip(baseline, candidate, strict=True)
            ]
        )
    return rank_gains, first_gains


def primary_pass(stat: tuple[float, tuple[float, float]]) -> bool:
    return stat[0] >= 0.10 and stat[1][0] > 0.0


def controls_pass(rows: Mapping[str, Any]) -> bool:
    if set(rows) != set(CONTROL_TABLES):
        raise ValueError("F27 control table identity differs")
    return all(
        row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03 for row in rows.values()
    )


def broad_retention(comparison: Mapping[str, Any]) -> bool:
    if set(comparison["tables"]) != set(TABLE_ORDER):
        raise ValueError("F27 retention table identity differs")
    return (
        controls_pass(comparison["controls"])
        and all(row["rank"][0] >= -0.10 for row in comparison["tables"].values())
        and comparison["macro_rank"][1][0] >= 0.0
    )


def summarize_complete(root: Path) -> dict[str, Any]:
    from scripts.train_stage_f27 import run_validation

    run_validation(root, "G5")
    verify_finished_evaluation(root, "EVALUATION")
    specs = verify_tasks(root, "EVALUATION")
    if len(specs) != 4704:
        raise ProtocolViolation("F27 complete evaluation task count differs")
    ranks = np.full((7, 28, 24, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    margins = np.full_like(ranks, np.nan)
    scores = np.full_like(ranks, np.nan)
    diagnostics: dict[str, dict[str, list[dict[str, Any]]]] = {
        model: {table: [] for table in TABLE_ORDER} for model in EVAL_MODELS
    }
    coverage = np.zeros_like(ranks, dtype=np.int8)
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            raise ProtocolViolation("F27 evaluation shard missing")
        record = read_json(shard_dir(root, spec) / "shard.json")
        m = EVAL_MODELS.index(spec["model_id"])
        t = TABLE_ORDER.index(spec["table_id"])
        seed = int(spec["seed_index"])
        for row in record["rows"]:
            seat = int(row["focal"])
            if coverage[m, t, seed, seat]:
                raise ProtocolViolation("F27 evaluation row duplicated")
            coverage[m, t, seed, seat] = 1
            ranks[m, t, seed, seat] = int(row["terminal_rank"])
            first[m, t, seed, seat] = int(row["first_place"])
            scores[m, t, seed, seat] = float(row["terminal_score"])
            margins[m, t, seed, seat] = float(row["score_margin"])
            diagnostics[spec["model_id"]][spec["table_id"]].append(
                {
                    "seed_index": seed,
                    "focal": seat,
                    "role_counts": row["role_counts"],
                    "behavior": row["behavior"],
                    "public_opportunities": row["public_opportunities"],
                }
            )
    if not np.all(coverage == 1):
        raise ProtocolViolation("F27 evaluation tensor incomplete")
    rank_gains, first_gains = paired_gains(ranks, first)
    rng = np.random.default_rng(27027)
    rep_draws = rng.integers(0, 3, size=(10_000, 3))
    seed_draws = rng.integers(0, 24, size=(10_000, 24))
    group = [TABLE_ORDER.index(name) for name in POOL_TABLES]
    retention = [TABLE_ORDER.index(name) for name in RETENTION_TABLES]
    comparisons = {}
    for name in rank_gains:
        rank = rank_gains[name]
        first_gain = first_gains[name]
        tables = {
            table: {
                "rank": crossed_ci(rank, [index], rep_draws, seed_draws),
                "first_place": crossed_ci(first_gain, [index], rep_draws, seed_draws),
            }
            for index, table in enumerate(TABLE_ORDER)
        }
        comparisons[name] = {
            "pool_rank": crossed_ci(rank, group, rep_draws, seed_draws),
            "pool_first_place": crossed_ci(first_gain, group, rep_draws, seed_draws),
            "replicate_pool": rank[:, group, :].mean(axis=(1, 2)).tolist(),
            "retention_rank": crossed_ci(rank, retention, rep_draws, seed_draws),
            "retention_first_place": crossed_ci(first_gain, retention, rep_draws, seed_draws),
            "replicate_retention": rank[:, retention, :].mean(axis=(1, 2)).tolist(),
            "macro_rank": crossed_ci(rank, list(range(28)), rep_draws, seed_draws),
            "tables": tables,
            "controls": {key: tables[key] for key in CONTROL_TABLES},
            "original_mixed": {key: tables[key] for key in MIXED_TABLES},
            "expert_concentration": {
                key: tables[key] for key in TABLE_ORDER if key.startswith("X")
            },
        }
    absolute = {
        model: {
            table: {
                "mean_rank": float(ranks[m, t].mean()),
                "first_place_rate": float(first[m, t].mean()),
                "mean_terminal_score": float(scores[m, t].mean()),
                "mean_terminal_margin": float(margins[m, t].mean()),
                "seed_count": 24,
                "games": 96,
            }
            for t, table in enumerate(TABLE_ORDER)
        }
        for m, model in enumerate(EVAL_MODELS)
    }
    return {
        "protocol": PROTOCOL,
        "shape": list(ranks.shape),
        "shards": 4704,
        "games": 18_816,
        "comparisons": comparisons,
        "absolute": absolute,
        "descriptive_diagnostics": diagnostics,
        "diagnostics_seed_count": 24,
        "diagnostics_interpretation": "DESCRIPTIVE_ONLY_LESS_THAN_50_SEEDS",
        "learning_evidence_status": evidence_label(
            "COMPLETE",
            comparisons["P10_minus_P20"],
            comparisons["P10_minus_PARENT"],
        ),
        "promotion_status": "NOT_AUTHORIZED",
    }
