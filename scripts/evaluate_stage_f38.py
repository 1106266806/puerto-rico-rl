"""F35 four-seat evaluation and paired exploratory statistics."""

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
from scripts.f36_assets import ASSET_ROOT, F21_ROOT, P_PATH, P_SHA, pool_source  # noqa: E402
from scripts.stage_f20 import atomic_json, balanced_assignments, file_sha256  # noqa: E402
from scripts.stage_f21 import (  # noqa: E402
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.stage_f37 import PROTOCOL  # noqa: E402
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f36_f38_h_continuation"
import dataclasses  # noqa: E402

from scripts.stage_f36_f38 import OLD_TABLES, RUN_IDS, TABLE_ORDER, TABLE_TEMPLATES  # noqa: E402

EVAL_MODELS = ("P", "H", *RUN_IDS)
EXPECTED_SHARDS = {"CALIBRATION": 888, "DEV": 7168, "CONFIRM": 10656, "INSTRUMENT": 56}


def config_path_for_model(model_id: str) -> Path:
    if model_id == "P":
        return ASSET_ROOT / "configs/ppo_stage_c.json"
    if model_id == "H":
        return Path(read_json(RUN_ROOT / "historical_selection.json")["H"]["config_path"])
    if model_id in RUN_IDS:
        return ROOT / "configs/ppo_stage_f37.json"
    raise ProtocolViolation("unknown evaluation model")


def model_paths(root: Path, split: str) -> dict[str, tuple[Path, str]]:
    from scripts.stage_f36_f38 import model_identity
    from scripts.train_stage_f37 import validate_manifest

    if split not in EXPECTED_SHARDS or (split == "INSTRUMENT") != (
        validate_manifest(root)["run_kind"] == "INSTRUMENT"
    ):
        raise ProtocolViolation("invalid evaluation split/instrument context")
    historical = read_json(root / "historical_selection.json")
    paths = {"P": (P_PATH, P_SHA)}
    if split != "INSTRUMENT":
        h = historical["H"]
        paths["H"] = (Path(h["path"]), h["checkpoint_sha256"])
    if split == "CONFIRM":
        frozen = read_json(root / "confirmation_candidates.json")
        paths = {
            m: (Path(row["path"]), row["checkpoint_sha256"]) for m, row in frozen["models"].items()
        }
    elif split == "DEV":
        endpoints = read_json(root / "endpoint_models.json")
        for model in RUN_IDS:
            row = endpoints[model]
            if row["added_samples"] != 524288 or row["updates"] != 256:
                raise ProtocolViolation("new official endpoint incomplete")
            paths[model] = (Path(row["path"]), row["sha256"])
    elif (
        split == "CALIBRATION"
        and read_json(root / "pilot_admission.json")["decision"] == "RUN_PILOT"
    ):
        for model in ("s0C", "s0B"):
            directory = root / "pilot" / model
            current = read_json(directory / "latest.json")["current"]
            if current["added_samples"] != 32768:
                raise ProtocolViolation("calibration pilot endpoint incomplete")
            paths[model] = (directory / current["relative_path"], current["sha256"])
    elif split == "INSTRUMENT":
        for model in RUN_IDS:
            directory = root / "instrument" / model
            current = read_json(directory / "latest.json")["current"]
            if current["added_samples"] != 4096:
                raise ProtocolViolation("instrument endpoint incomplete")
            paths[model] = (directory / current["relative_path"], current["sha256"])
    result = {}
    identities = set()
    for model, (path, digest) in paths.items():
        if file_sha256(path) != digest:
            raise ProtocolViolation("checkpoint changed")
        identity = model_identity(path, config_path_for_model(model))["identity"]
        if identity not in identities:
            result[model] = (path, digest)
            identities.add(identity)
    return result


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    from scripts.train_stage_f37 import validate_manifest, verify_source

    manifest = validate_manifest(root)
    if (split == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("instrument cannot enter production tasks")
    source = verify_source(root)
    namespace = read_json(root / "seed_manifest.json")["namespaces"][split]
    count = {"INSTRUMENT": 2, "CALIBRATION": 6, "DEV": 32, "CONFIRM": 96}[split]
    if namespace["count"] != count or namespace["stride"] != 1:
        raise ProtocolViolation("evaluation seed namespace differs")
    models = model_paths(root, split)
    tables = (
        ("M2_SSS", "X01", "D03", "Z00")
        if split == "INSTRUMENT"
        else OLD_TABLES
        if split == "DEV"
        else TABLE_ORDER
    )
    result = []
    input_hash = file_sha256(root / "input_manifest.json")
    seed_hash = file_sha256(root / "seed_manifest.json")
    config_hashes = {m: file_sha256(config_path_for_model(m)) for m in models}
    for seed_index in range(count):
        for table in tables:
            for model, (path, digest) in models.items():
                result.append(
                    {
                        "task_id": f"eval/{split}/{seed_index:03d}/{table}/{model}",
                        "execution_protocol": PROTOCOL,
                        "split": split,
                        "table_id": table,
                        "model_id": model,
                        "checkpoint_path": str(path),
                        "checkpoint_sha256": digest,
                        "seed_index": seed_index,
                        "seed": namespace["base"] + seed_index,
                        "effective_config_hash": config_hashes[model],
                        "opponent_identity_hash": input_hash,
                        "source_hash": source,
                        "input_hash": input_hash,
                        "seed_hash": seed_hash,
                    }
                )
    if len(result) != len(models) * len(tables) * count or len(
        {x["task_id"] for x in result}
    ) != len(result):
        raise ProtocolViolation("dynamic full evaluation inventory differs")
    return result


def freeze_tasks(root: Path, split: str) -> dict[str, Any]:
    from scripts.train_stage_f37 import write_once

    predecessor = {
        "INSTRUMENT": "instrument_spec.json",
        "CALIBRATION": "pilot_spec.json",
        "DEV": "training_summary.json",
        "CONFIRM": "confirmation_candidates.json",
    }[split]
    if split == "CALIBRATION" and not (root / predecessor).exists():
        predecessor = "historical_selection.json"
    value = {
        "protocol": PROTOCOL,
        "split": split,
        "tasks": task_specs(root, split),
        "previous_stage": predecessor,
        "previous_stage_sha256": file_sha256(root / predecessor),
    }
    write_once(root / f"{split.lower()}_task_manifest.json", value)
    return value


def verify_tasks(root: Path, split: str) -> list[dict[str, Any]]:
    value = read_json(root / f"{split.lower()}_task_manifest.json")
    predecessor = {
        "INSTRUMENT": "instrument_spec.json",
        "CALIBRATION": "pilot_spec.json",
        "DEV": "training_summary.json",
        "CONFIRM": "confirmation_candidates.json",
    }[split]
    if split == "CALIBRATION" and not (root / predecessor).exists():
        predecessor = "historical_selection.json"
    if value != {
        "protocol": PROTOCOL,
        "split": split,
        "tasks": task_specs(root, split),
        "previous_stage": predecessor,
        "previous_stage_sha256": file_sha256(root / predecessor),
    }:
        raise ProtocolViolation("F35 frozen evaluation tasks differ")
    return list(value["tasks"])


def load_policies(root: Path, split: str) -> dict[str, dict[str, Any]]:
    import dataclasses

    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f37 import config_for_model, validate_core_config
    from scripts.train_stage_f37 import recovery_identity, runtime_inputs, verify_source

    verify_source(root)
    _inputs, parent, _updates = runtime_inputs(root)
    configure_torch_threads(1)
    source = pool_source()
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ASSET_ROOT, source)
    endpoints = read_json(F21_ROOT / "endpoint_models.json")
    paths = model_paths(root, split)
    for model, (path, _digest) in paths.items():
        if model not in RUN_IDS:
            continue
        kind = (
            "INSTRUMENT"
            if split == "INSTRUMENT"
            else "PILOT"
            if split == "CALIBRATION"
            else "FORMAL"
        )
        identity = recovery_identity(root, model, kind)
        preview = require_torch().load(path, map_location="cpu", weights_only=False)
        if preview.get("stage_f24_state", {}).get("recovery_identity") != dataclasses.asdict(
            identity
        ):
            raise ProtocolViolation("new checkpoint recovery identity differs before load")
        validate_core_config(preview, config_for_model(model, parent))
    payloads = [
        {"id": m, "checkpoint": str(p), "config": str(config_path_for_model(m))}
        for m, (p, _s) in paths.items()
    ]
    payloads += [
        {
            "id": f"P{i}",
            "checkpoint": endpoints[f"r{i}A"]["path"],
            "config": str(ROOT / "configs/ppo_stage_c.json"),
        }
        for i in range(3)
    ]
    models = load_model_policies(payloads)
    if any(m in frozen for m in ("E", "P0", "P1", "P2")):
        raise ProtocolViolation("reserved evaluation aliases collide")
    aliases = {f"P{i}": models[f"P{i}"] for i in range(3)}
    return {m: {**frozen, **aliases, "E": models[m]} for m in paths}


def execute_shard(
    spec: Mapping[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.evaluate_stage_f21 import play_f21_game

    table_id = str(spec["table_id"])
    if table_id not in TABLE_TEMPLATES:
        raise ProtocolViolation("F35 unknown evaluation table")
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
        raise ProtocolViolation("F35 shard execution identity differs")
    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F35 shard lacks exactly four distinct seats")
    if spec["table_id"] not in TABLE_TEMPLATES:
        raise ProtocolViolation("F35 shard unknown table")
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
            raise ProtocolViolation("F35 shard identity/order differs")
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
            raise ProtocolViolation("F35 shard terminal outcome invalid")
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
                raise ProtocolViolation(f"F35 shard {key} invalid")
        if (
            not isinstance(row.get("behavior"), dict)
            or not isinstance(row.get("public_opportunities"), dict)
            or not isinstance(row.get("role_counts"), dict)
        ):
            raise ProtocolViolation("F35 shard diagnostics missing")
        _validate_finite_json(row)


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ProtocolViolation("F35 shard nonfinite diagnostic")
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
        raise ProtocolViolation("F35 shard path identity differs")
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
        raise ProtocolViolation("F35 committed shard missing")
    pointer = read_json(commit)
    from scripts.train_stage_f37 import verify_receipt_window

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
        raise ProtocolViolation("F35 committed shard hash/identity differs")
    for key in (
        "source_hash",
        "input_hash",
        "seed_hash",
        "model_id",
        "checkpoint_sha256",
        "effective_config_hash",
        "seed",
    ):
        if pointer.get(key) != spec[key]:
            raise ProtocolViolation("committed evaluation receipt identity differs")
    record = read_json(shard)
    if record.get("spec") != dict(spec) or record.get("protocol") != PROTOCOL:
        raise ProtocolViolation("F35 shard provenance differs")
    validate_shard(record["rows"], spec)
    timing = directory / "timing.json"
    seconds = None
    if timing.exists():
        receipt = read_json(timing)
        if receipt.get("task_id") != spec["task_id"] or receipt.get("sha256") != pointer["sha256"]:
            raise ProtocolViolation("F35 shard timing receipt differs")
        seconds = float(receipt["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F35 shard timing nonfinite")
    return {"task_id": spec["task_id"], "sha256": pointer["sha256"], "seconds": seconds, "rows": 4}


def commit_shard(
    root: Path,
    spec: dict[str, Any],
    rows: list[dict[str, Any]],
    started_perf: float,
    deadline: float,
    lease: Mapping[str, Any],
) -> dict[str, Any]:
    from scripts.train_stage_f37 import validate_lease

    validate_lease(root, {**lease, "task_id": spec["task_id"]})
    directory = shard_dir(root, spec)
    directory.mkdir(parents=True, exist_ok=True)
    shard = directory / "shard.json"
    pointer = directory / "commit.json"
    if pointer.exists():
        raise ProtocolViolation("F35 shard already committed")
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
        raise ProtocolViolation("F35 shard readback identity differs")
    validate_shard(loaded["rows"], spec)
    digest = file_sha256(shard)
    check_deadline(deadline)
    atomic_json(
        pointer,
        {
            "task_id": spec["task_id"],
            **{
                k: spec[k]
                for k in (
                    "source_hash",
                    "input_hash",
                    "seed_hash",
                    "model_id",
                    "checkpoint_sha256",
                    "effective_config_hash",
                    "seed",
                )
            },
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
            **{
                k: spec[k]
                for k in (
                    "source_hash",
                    "input_hash",
                    "seed_hash",
                    "model_id",
                    "checkpoint_sha256",
                    "effective_config_hash",
                    "seed",
                )
            },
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
        from scripts.train_stage_f37 import validate_manifest, validate_ready, verify_source

        root = Path(root_text)
        from scripts.train_stage_f37 import register_process

        register_process(root, os.getpid(), "evaluation_worker")
        validate_manifest(root)
        if split in {"DEV", "CONFIRM"}:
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
                raise ProtocolViolation("F35 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            from scripts.train_stage_f37 import validate_lease

            validate_lease(root, request)
            if any(
                request.get(k) != request["spec"][k]
                for k in (
                    "source_hash",
                    "input_hash",
                    "seed_hash",
                    "model_id",
                    "checkpoint_sha256",
                    "effective_config_hash",
                    "seed",
                )
            ):
                raise ProtocolViolation("evaluation lease identity differs")
            if request.get("task_manifest_sha256") != file_sha256(
                root / f"{split.lower()}_task_manifest.json"
            ):
                raise ProtocolViolation("evaluation lease task manifest changed")
            if lookup.get(spec["task_id"]) != spec or spec["source_hash"] != source_hash:
                raise ProtocolViolation("F35 worker task/source identity differs")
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
    from scripts.train_stage_f37 import (
        active_window,
        evaluation_finish_at,
        pause_requested,
        validate_manifest,
        validate_ready,
        verify_source,
        window_hash,
    )

    if split not in EXPECTED_SHARDS or not 1 <= workers <= 4:
        raise ValueError("invalid F35 evaluation split/workers")
    validate_manifest(root)
    verify_source(root)
    if split in {"DEV", "CONFIRM"}:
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
                raise ProtocolViolation("F35 saved evaluation PASS lacks complete shards")
            return verify_finished_evaluation(root, split)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = pause_requested(root) or time.time() >= min(
        phase_finish - 900, active_window(root)["dispatch_stop_at"]
    )
    interval_path = root / f"{split.lower()}_activity.json"
    intervals = read_json(interval_path)["intervals"] if interval_path.exists() else []
    if intervals and intervals[-1].get("ended_at") is None:
        raise ProtocolViolation("F35 evaluation prior activity interval lacks end time")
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
                **{
                    k: spec[k]
                    for k in (
                        "source_hash",
                        "input_hash",
                        "seed_hash",
                        "model_id",
                        "checkpoint_sha256",
                        "effective_config_hash",
                        "seed",
                    )
                },
                "task_manifest_sha256": file_sha256(root / f"{split.lower()}_task_manifest.json"),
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
            raise ProtocolViolation("F35 duplicate evaluation task completion")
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
        raise ValueError("invalid F35 evaluation split")
    specs = verify_tasks(root, split)
    status = read_json(root / f"{split.lower()}_status.json")
    if (
        len(specs) != len(task_specs(root, split))
        or status.get("status") != "PASS"
        or status.get("complete") != len(specs)
    ):
        raise ProtocolViolation("F35 saved evaluation status differs")
    manifest_path = root / f"{split.lower()}_task_manifest.json"
    manifest_sha = file_sha256(manifest_path)
    receipts = [validated_shard(root, spec, manifest_sha) for spec in specs]
    if file_sha256(manifest_path) != manifest_sha:
        raise ProtocolViolation("task manifest changed during full verification")
    if any(receipt is None for receipt in receipts):
        raise ProtocolViolation("F35 saved evaluation shard missing")
    unknown = any(receipt["seconds"] is None for receipt in receipts if receipt is not None)
    if status.get("unknown_timing") is not unknown:
        raise ProtocolViolation("F35 saved evaluation timing status differs")
    intervals = read_json(root / f"{split.lower()}_activity.json")["intervals"]
    if not intervals or any(
        row.get("ended_at") is None or float(row["ended_at"]) <= float(row["started_at"])
        for row in intervals
    ):
        raise ProtocolViolation("F35 saved evaluation activity interval differs")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if abs(float(status["wall_seconds"]) - wall) > 0.001:
        raise ProtocolViolation("F35 saved evaluation wall time differs")
    return status


def calibration_estimates(root: Path) -> dict[str, list[float]]:
    status = verify_finished_evaluation(root, "CALIBRATION")
    if status.get("unknown_timing"):
        raise ProtocolViolation("unknown calibration time")
    specs = verify_tasks(root, "CALIBRATION")
    durations: dict[tuple[str, str], list[float]] = {}
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None or receipt["seconds"] is None:
            raise ProtocolViolation("missing calibrated timing")
        durations.setdefault((spec["model_id"], spec["table_id"]), []).append(receipt["seconds"])
    models = tuple(model_paths(root, "CALIBRATION"))
    if len(durations) != len(models) * 37 or any(len(v) != 6 for v in durations.values()):
        raise ProtocolViolation("incomplete calibration cell coverage")
    historical = read_json(root / "historical_selection.json")["evaluation_wall_seconds"]
    values = {}
    historical_selection = read_json(root / "historical_selection.json")
    h_count = (
        1 if historical_selection["P"]["identity"] == historical_selection["H"]["identity"] else 2
    )
    for split, tables, seeds, count in (
        ("DEV", OLD_TABLES, 32, 8),
        ("CONFIRM", TABLE_ORDER, 96, 3),
        ("CONFIRM_H", TABLE_ORDER, 96, h_count),
    ):
        shards = len(tables) * seeds * count
        slow = sum(max(max(durations[(m, t)]) for m in models) for t in tables) * seeds * count / 4
        values[split] = [
            float(status["wall_seconds"]) * shards / len(specs),
            slow + 300 * 4,
            (
                float(historical_selection["historical_dev_seconds"]) * shards / 3584
                if split == "DEV"
                else float(historical) * shards / 7104
            ),
        ]
        if not all(math.isfinite(v) and v > 0 for v in values[split]):
            raise ProtocolViolation("invalid evaluation timing projection")
    return values


def summary_tensors(root: Path, split: str = "CONFIRM") -> tuple[Any, Any]:
    verify_finished_evaluation(root, split)
    specs = verify_tasks(root, split)
    tables = (
        OLD_TABLES
        if split == "DEV"
        else TABLE_ORDER
        if split != "INSTRUMENT"
        else ("M2_SSS", "X01", "D03", "Z00")
    )
    seeds = {"DEV": 32, "CONFIRM": 96, "INSTRUMENT": 2}[split]
    models = tuple(model_paths(root, split))
    ranks = {m: np.full((len(tables), seeds, 4), np.nan) for m in models}
    first = {m: np.full((len(tables), seeds, 4), np.nan) for m in models}
    for spec in specs:
        value = read_json(shard_dir(root, spec) / "shard.json")
        for row in value["rows"]:
            index = (tables.index(spec["table_id"]), spec["seed_index"], row["focal"])
            if np.isfinite(ranks[spec["model_id"]][index]):
                raise ProtocolViolation("duplicate evaluation tensor cell")
            ranks[spec["model_id"]][index] = row["terminal_rank"]
            first[spec["model_id"]][index] = row["first_place"]
    if any(not np.isfinite(v).all() for v in (*ranks.values(), *first.values())):
        raise ProtocolViolation("incomplete evaluation tensor")
    return ranks, first


def summarize_complete(root: Path) -> dict[str, Any]:
    from scripts.f38_statistics import analyze_confirm

    candidates = read_json(root / "confirmation_candidates.json")
    if candidates["roles"].get("N") is None:
        return {
            "learning_evidence_status": "NO_NEW_CANDIDATE",
            "recommendation_role": "H",
            "recommendation_model": "H",
            "candidate_results": {},
            "method_evidence": read_json(root / "new_candidate_selection.json").get("method"),
            "confirmation_games": 0,
            "promotion_status": "NOT_AUTHORIZED",
        }
    ranks, first = summary_tensors(root, "CONFIRM")
    value = analyze_confirm(ranks, first, candidates["roles"])
    value.update(
        confirmation_candidates_sha256=file_sha256(root / "confirmation_candidates.json"),
        confirm_status_sha256=file_sha256(root / "confirm_status.json"),
        shape=[len(ranks), 37, 96, 4],
        games=len(ranks) * 37 * 96 * 4,
        method_evidence=read_json(root / "new_candidate_selection.json").get("method"),
        table_scope="KNOWN_37_COMBINATIONS_NEW_SEEDS_ONLY",
    )
    return value


if __name__ == "__main__":
    from scripts.train_stage_f37 import main

    raise SystemExit(main())


def select_new_candidate(root: Path) -> dict[str, Any]:
    from scripts.f38_statistics import absolute_tables, dev_method_screen, select_n
    from scripts.stage_f36_f38 import model_identity, score_candidate
    from scripts.train_stage_f37 import write_once

    began = time.time()
    ranks, first = summary_tensors(root, "DEV")
    method = dev_method_screen(
        np.stack([(ranks[f"s{i}C"] - ranks[f"s{i}B"]).mean(2) for i in range(3)])
    )
    absolute = {m: absolute_tables(ranks[m], first[m]) for m in ranks}
    paths = model_paths(root, "DEV")
    h_scores = {}
    p_scores = {}
    identities = {}
    for model in RUN_IDS:
        identity = model_identity(paths[model][0], config_path_for_model(model))
        identities[model] = identity
        h_scores[model] = score_candidate(
            model, identity["identity"], absolute["H"], absolute[model]
        )
        p_scores[model] = score_candidate(
            model, identity["identity"], absolute["P"], absolute[model]
        )
    selected = select_n(RUN_IDS, h_scores, p_scores, method["passed"])
    value = {
        "status": "PASS",
        "N": {"model_id": selected.model_id, **identities[selected.model_id]} if selected else None,
        "method": method,
        "scores_vs_h": [
            {**dataclasses.asdict(s), "eligible": s.eligible} for s in h_scores.values()
        ],
        "scores_vs_p": [
            {**dataclasses.asdict(s), "eligible": s.eligible} for s in p_scores.values()
        ],
        "scores": [
            {**dataclasses.asdict(s), "eligible": s.eligible and p_scores[s.model_id].eligible}
            for s in h_scores.values()
        ],
        "absolute": absolute,
        "dev_task_manifest_sha256": file_sha256(root / "dev_task_manifest.json"),
        "dev_status_sha256": file_sha256(root / "dev_status.json"),
        "promotion_status": "NOT_AUTHORIZED",
    }
    write_once(root / "new_candidate_selection.json", value)
    write_once(
        root / "new_candidate_selection_timing.json",
        {"started_at": began, "wall_seconds": time.time() - began},
    )
    return value


def freeze_confirmation(root: Path) -> dict[str, Any]:
    from scripts.train_stage_f37 import write_once

    historical = read_json(root / "historical_selection.json")
    new = read_json(root / "new_candidate_selection.json")
    input_models = {"P": historical["P"], "H": historical["H"]}
    if new["N"]:
        input_models[new["N"]["model_id"]] = new["N"]
    models, identity_to_model, roles = {}, {}, {}
    for model, row in input_models.items():
        identity = row["identity"]
        if identity not in identity_to_model:
            models[model] = row
            identity_to_model[identity] = model
        role = "N" if model not in {"P", "H"} else model
        roles[role] = identity_to_model[identity]
    value = {
        "status": "PASS",
        "models": models,
        "roles": roles,
        "historical_selection_sha256": file_sha256(root / "historical_selection.json"),
        "new_selection_sha256": file_sha256(root / "new_candidate_selection.json"),
        "comparison_slots": ["H-P", "N-P", "N-H"],
        "promotion_status": "NOT_AUTHORIZED",
    }
    write_once(root / "confirmation_candidates.json", value)
    return value
