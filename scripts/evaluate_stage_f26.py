"""F26 read-only fixed-checkpoint evaluation, bounded controller and handoff."""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import multiprocessing as mp
import os
import subprocess
import sys
import time
import traceback
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))
from puerto_rico.rl.crossplay import load_model_policies  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads, require_torch  # noqa: E402
from scripts import evaluate_stage_f23 as f23  # noqa: E402
from scripts import evaluate_stage_f25 as origin_eval  # noqa: E402
from scripts import stage_f24 as f24_component  # noqa: E402
from scripts import stage_f25 as origin_protocol  # noqa: E402
from scripts import train_stage_f21 as f21_train  # noqa: E402
from scripts import train_stage_f24 as legacy_runner  # noqa: E402
from scripts import train_stage_f25 as origin  # noqa: E402
from scripts.stage_f20 import atomic_json, balanced_assignments, file_sha256  # noqa: E402
from scripts.stage_f21 import (  # noqa: E402
    NeedsHandoff,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    sha256_json,
    supervise_workers,
)
from scripts.stage_f26 import (  # noqa: E402
    EXPECTED_SHAPE,
    EXPECTED_SHARDS,
    MODEL_ORDER,
    ORIGIN,
    PROTOCOL,
    RUN_ROOT,
    SOURCE_FILES,
    TABLE_ORDER,
    TABLE_TEMPLATES,
    allocate_namespaces,
    bootstrap_schedule,
    config_path_for_model,
    crossed_ci,
    evidence_label,
    freeze_budget,
    paired_gains,
    write_once,
)
from scripts.stage_f26 import (  # noqa: E402
    validate_manifest as validate_manifest,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

process_start = origin.process_start
process_running = origin.process_running
process_children = origin.process_children
terminate_registered = origin.terminate_registered
utc_now = origin.utc_now
pause_requested = origin.pause_requested


def execute_shard(
    spec: Mapping[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.evaluate_stage_f21 import play_f21_game

    table_id = str(spec["table_id"])
    if table_id not in TABLE_TEMPLATES:
        raise ProtocolViolation("F26 unknown evaluation table")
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
                "manifest_hash",
            )
        }
        row.update(
            {
                "players": result["players"],
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "terminal": True,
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


def _validate_basic_shard(rows: Sequence[Mapping[str, Any]], spec: Mapping[str, Any]) -> None:
    if (
        spec.get("execution_protocol") != PROTOCOL
        or spec.get("split") not in {*EXPECTED_SHARDS, "INSTRUMENT"}
        or spec.get("model_id") not in MODEL_ORDER
    ):
        raise ProtocolViolation("F26 shard execution identity differs")
    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F26 shard lacks exactly four distinct seats")
    if spec["table_id"] not in TABLE_TEMPLATES:
        raise ProtocolViolation("F26 shard unknown table")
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
                "manifest_hash",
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
            raise ProtocolViolation("F26 shard identity/order differs")
        if (
            row.get("terminal") is not True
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
            raise ProtocolViolation("F26 shard terminal outcome invalid")
        for key in ("action_digest", "terminal_digest", "rng_state_digest"):
            digest = row.get(key)
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest.lower())
            ):
                raise ProtocolViolation(f"F26 shard {key} invalid")
        if (
            not isinstance(row.get("behavior"), dict)
            or not isinstance(row.get("public_opportunities"), dict)
            or not isinstance(row.get("role_counts"), dict)
        ):
            raise ProtocolViolation("F26 shard diagnostics missing")
        _validate_finite_json(row)


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ProtocolViolation("F26 shard nonfinite diagnostic")
    if isinstance(value, Mapping):
        for item in value.values():
            _validate_finite_json(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_finite_json(item)


def shard_dir(root: Path, spec: Mapping[str, Any]) -> Path:
    table_id = str(spec["table_id"])
    model_id = str(spec["model_id"])
    if table_id not in TABLE_TEMPLATES or model_id not in MODEL_ORDER:
        raise ProtocolViolation("F26 shard path identity differs")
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
        raise ProtocolViolation("F26 committed shard missing")
    pointer = read_json(commit)
    if (
        pointer.get("task_id") != spec["task_id"]
        or pointer.get("sha256") != file_sha256(shard)
        or pointer.get("task_manifest_sha256")
        != file_sha256(root / f"{spec['split'].lower()}_task_manifest.json")
    ):
        raise ProtocolViolation("F26 committed shard hash/identity differs")
    record = read_json(shard)
    if record.get("spec") != dict(spec) or record.get("protocol") != PROTOCOL:
        raise ProtocolViolation("F26 shard provenance differs")
    validate_shard(record["rows"], spec)
    timing = directory / "timing.json"
    seconds = None
    if timing.exists():
        receipt = read_json(timing)
        if receipt.get("task_id") != spec["task_id"] or receipt.get("sha256") != pointer["sha256"]:
            raise ProtocolViolation("F26 shard timing receipt differs")
        seconds = float(receipt["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F26 shard timing nonfinite")
    return {"task_id": spec["task_id"], "sha256": pointer["sha256"], "seconds": seconds, "rows": 4}


def commit_shard(
    root: Path,
    spec: dict[str, Any],
    rows: list[dict[str, Any]],
    started_perf: float,
    deadline: float,
) -> dict[str, Any]:
    directory = shard_dir(root, spec)
    directory.mkdir(parents=True, exist_ok=True)
    shard = directory / "shard.json"
    pointer = directory / "commit.json"
    if pointer.exists():
        raise ProtocolViolation("F26 shard already committed")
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
        raise ProtocolViolation("F26 shard readback identity differs")
    validate_shard(loaded["rows"], spec)
    digest = file_sha256(shard)
    check_deadline(deadline)
    atomic_json(
        pointer,
        {
            "task_id": spec["task_id"],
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
            "sha256": digest,
            "seconds": seconds,
        },
    )
    return {"task_id": spec["task_id"], "sha256": digest, "seconds": seconds, "rows": 4}


def _eval_worker(channel: Any, root_text: str, split: str) -> None:
    try:
        from scripts.evaluate_stage_f26 import validate_manifest, validate_ready, verify_source

        root = Path(root_text)
        validate_manifest(root)
        if split == "CONFIRM":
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
                raise ProtocolViolation("F26 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if lookup.get(spec["task_id"]) != spec or spec["source_hash"] != source_hash:
                raise ProtocolViolation("F26 worker task/source identity differs")
            began = time.perf_counter()
            rows = execute_shard(spec, policies[spec["model_id"]], deadline)
            check_deadline(deadline)
            receipt = commit_shard(root, spec, rows, began, deadline)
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


def run_evaluation(
    root: Path, split: str, workers: int, phase_finish: float, *, instrument_worker: Any = None
) -> dict[str, Any]:
    from scripts.evaluate_stage_f26 import (
        pause_requested,
        validate_ready,
        verify_source,
    )
    from scripts.evaluate_stage_f26 import (
        validate_manifest as validate_manifest,
    )

    instrument = validate_manifest(root)["run_kind"] == "INSTRUMENT"
    if (
        split not in EXPECTED_SHARDS and not (instrument and split == "INSTRUMENT")
    ) or not 1 <= workers <= 4:
        raise ValueError("invalid F26 evaluation split/workers")
    if instrument_worker is not None and (not instrument or split != "INSTRUMENT"):
        raise ProtocolViolation("F26 fault workers require isolated INSTRUMENT identity")
    validate_manifest(root)
    verify_source(root)
    if split == "CONFIRM":
        validate_ready(root)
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
                raise ProtocolViolation("F26 saved evaluation PASS lacks complete shards")
            return verify_finished_evaluation(root, split)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = False
    interval_path = root / f"{split.lower()}_activity.json"
    intervals = read_json(interval_path)["intervals"] if interval_path.exists() else []
    if intervals and intervals[-1].get("ended_at") is None:
        raise ProtocolViolation("F26 evaluation prior activity interval lacks end time")
    began = time.time()
    last_commit_at: float | None = None
    intervals.append({"started_at": began, "ended_at": None, "split": split})
    atomic_json(interval_path, {"intervals": intervals})

    def done() -> bool:
        return len(completed) == len(specs) or (closed and not inflight)

    def next_job(_index: int) -> WorkerJob | None:
        nonlocal closed
        now = time.time()
        if pause_requested(root) or now >= phase_finish - 900:
            closed = True
            return None
        spec = next(queue, None)
        if spec is None:
            return None
        deadline = min(now + 900, phase_finish)
        inflight.add(spec["task_id"])
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return validated_shard(root, job.request["spec"])

    def on_commit(_index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        nonlocal last_commit_at
        if job.task_id not in inflight:
            raise ProtocolViolation("F26 duplicate evaluation task completion")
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
        if pending:
            supervise_workers(
                root=root,
                targets=[
                    (instrument_worker or _eval_worker, (str(root), split))
                    for _ in range(min(workers, len(pending)))
                ],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=done,
                phase_finish=phase_finish,
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=root / f"{split.lower()}_worker_events.json",
                instrument=instrument,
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
        raise ValueError("invalid F26 evaluation split")
    specs = verify_tasks(root, split)
    status = read_json(root / f"{split.lower()}_status.json")
    if (
        len(specs) != EXPECTED_SHARDS[split]
        or status.get("status") != "PASS"
        or status.get("complete") != len(specs)
    ):
        raise ProtocolViolation("F26 saved evaluation status differs")
    receipts = [validated_shard(root, spec) for spec in specs]
    if any(receipt is None for receipt in receipts):
        raise ProtocolViolation("F26 saved evaluation shard missing")
    unknown = any(receipt["seconds"] is None for receipt in receipts if receipt is not None)
    if status.get("unknown_timing") is not unknown:
        raise ProtocolViolation("F26 saved evaluation timing status differs")
    intervals = read_json(root / f"{split.lower()}_activity.json")["intervals"]
    if not intervals or any(
        row.get("ended_at") is None or float(row["ended_at"]) <= float(row["started_at"])
        for row in intervals
    ):
        raise ProtocolViolation("F26 saved evaluation activity interval differs")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if abs(float(status["wall_seconds"]) - wall) > 0.001:
        raise ProtocolViolation("F26 saved evaluation wall time differs")
    return status


def model_paths() -> dict[str, tuple[Path, str]]:
    endpoints = read_json(ORIGIN / "endpoint_models.json")
    result = {"PARENT": (origin.PARENT, origin_protocol.PARENT_SHA256)}
    for model in MODEL_ORDER[1:]:
        item = endpoints[model]
        if item["added_samples"] != 131072 or item["updates"] != 64:
            raise ProtocolViolation("F26 requires original F25 full endpoints")
        result[model] = (Path(item["path"]), item["sha256"])
    for model, (path, digest) in result.items():
        if file_sha256(path) != digest:
            raise ProtocolViolation(f"F26 checkpoint changed: {model}")
    return result


def verify_inputs() -> dict[str, Any]:
    if (ORIGIN / "controller.lock").exists():
        raise NeedsHandoff("F25 controller lock still exists")
    final = read_json(ORIGIN / "final.json")
    if final.get("protocol") != origin_protocol.PROTOCOL or final.get("status") != "COMPLETE":
        raise ProtocolViolation("F25 completion evidence differs")
    terminal = read_json(ORIGIN / "terminal_verification.json")
    if terminal.get("status") != "PASS" or not terminal.get("statistics_recomputed_equal"):
        raise ProtocolViolation("F25 independent terminal audit absent")
    for name, digest in terminal["hashes"].items():
        if file_sha256(ORIGIN / name) != digest:
            raise ProtocolViolation(f"F25 terminal evidence changed: {name}")
    source = read_json(ORIGIN / "source_manifest.json")
    for name, digest in source["files"].items():
        if file_sha256(ROOT / name) != digest:
            raise ProtocolViolation(f"F25 historical source changed: {name}")
    git("cat-file", "-e", "5544ad73b4389df9327c4b27d3598761b0bc807f^{commit}")
    git("diff", "--exit-code", "5544ad73b4389df9327c4b27d3598761b0bc807f", "--", *source["files"])
    prior, _config, _updates = origin.verify_inputs()
    if prior != read_json(ORIGIN / "input_manifest.json"):
        raise ProtocolViolation("F25 historical inputs differ")
    for stage in ("g1", "g5"):
        record = read_json(ORIGIN / f"validation_{stage}.json")
        if (
            record.get("status") != "PASS"
            or record.get("source") != source
            or [x["command"] for x in record["results"]]
            != origin.validation_commands(stage.upper())
            or any(x["exit_code"] != 0 for x in record["results"])
        ):
            raise ProtocolViolation("F25 cached validation evidence differs")
    delivery = read_json(ORIGIN / "delivery_receipt.json")
    if (
        delivery.get("report_commit") != "402d052bb63244dda24a7e01f58c769c019a5d15"
        or not delivery.get("lock_released")
        or not delivery.get("heartbeat_paused")
    ):
        raise ProtocolViolation("F25 delivery/safe exit identity differs")
    report = ROOT / "reports/65_STAGE_F25_POOL_LR_RETENTION_REPORT.md"
    prompt = ROOT / "prompts/61_STAGE_F25_POOL_LR_RETENTION_PROMPT.md"
    paths = model_paths()
    for model, (_path, digest) in paths.items():
        if digest not in report.read_text(encoding="utf-8"):
            raise ProtocolViolation(f"F25 report/model identity differs: {model}")
    artifacts = (*terminal["hashes"], "terminal_verification.json", "delivery_receipt.json")
    return dict(
        protocol=PROTOCOL,
        origin_protocol=origin_protocol.PROTOCOL,
        origin_artifacts={name: file_sha256(ORIGIN / name) for name in artifacts},
        origin_report_sha256=file_sha256(report),
        origin_prompt_sha256=file_sha256(prompt),
        historical_inputs=prior,
        models={
            key: dict(
                path=str(path), sha256=digest, config_sha256=file_sha256(config_path_for_model(key))
            )
            for key, (path, digest) in paths.items()
        },
        tables=TABLE_TEMPLATES,
        selection_reason="F25 original five controls plus X01 point estimate below -0.10",
    )


def source_identity() -> dict[str, Any]:
    import torch

    old = read_json(ORIGIN / "source_manifest.json")
    names = set(old["files"]) | set(SOURCE_FILES)
    return dict(
        protocol=PROTOCOL,
        files={name: file_sha256(ROOT / name) for name in sorted(names)},
        origin_source_sha256=file_sha256(ORIGIN / "source_manifest.json"),
        runtime=dict(python=sys.version, numpy=np.__version__, torch=str(torch.__version__)),
    )


def verify_source(root: Path) -> str:
    if read_json(root / "source_manifest.json") != source_identity():
        raise ProtocolViolation("F26 frozen source/runtime differs")
    return file_sha256(root / "source_manifest.json")


def verify_origin_inventory(root: Path) -> dict[str, Any]:
    """Verify committed historical evidence without executing old controllers."""
    origin.verify_history_inventory()
    files = {}
    for split, expected in (("CALIBRATION", 504), ("EVALUATION", 4704)):
        task = read_json(ORIGIN / f"{split.lower()}_task_manifest.json")
        state = read_json(ORIGIN / f"{split.lower()}_status.json")
        if (
            task["protocol"] != origin_protocol.PROTOCOL
            or len(task["tasks"]) != expected
            or state["status"] != "PASS"
            or state["complete"] != expected
        ):
            raise ProtocolViolation("F25 result inventory incomplete")
        for spec in task["tasks"]:
            receipt = origin_eval.validated_shard(ORIGIN, spec)
            if receipt is None or receipt["seconds"] is None:
                raise ProtocolViolation("F25 committed historical receipt missing")
            directory = origin_eval.shard_dir(ORIGIN, spec)
            for name in ("shard.json", "commit.json", "timing.json"):
                path = directory / name
                files[path.relative_to(ORIGIN).as_posix()] = file_sha256(path)
    record = dict(
        status="PASS", protocol=PROTOCOL, origin_protocol=origin_protocol.PROTOCOL, files=files
    )
    write_once(root / "protected_inventory.json", record)
    return record


def allocate_seeds(root: Path) -> dict[str, Any]:
    progressions, values, provenance = f23._progressions_and_values()
    # Original sources are verified by their historical checkers before all
    # actual and reserved spaces are conservatively excluded.
    origin.verify_v2_seed_evidence()
    seed_sources = (
        f23.RUN_ROOT,
        origin.LEGACY_ROOT,
        legacy_runner.V2_ROOT,
        legacy_runner.RUN_ROOT,
        ORIGIN,
    )
    hashes = {}
    for prior_root in seed_sources:
        path = prior_root / "seed_manifest.json"
        prior = read_json(path)
        if prior.get("protocol") != read_json(prior_root / "manifest.json").get("protocol"):
            raise ProtocolViolation("historical seed protocol differs")
        hashes[str(path)] = file_sha256(path)
        for item in prior["namespaces"].values():
            triple = (int(item["base"]), int(item["stride"]), int(item["count"]))
            if triple[1] <= 0 or triple[2] <= 0:
                raise ProtocolViolation("historical seed upper bound unknown")
            progressions.append(triple)
    progressions.append((origin.INSTRUMENT_BASE, origin.SEED_STRIDE, origin.INSTRUMENT_COUNT))
    record = dict(
        protocol=PROTOCOL,
        namespaces=allocate_namespaces(progressions, values),
        provenance=provenance,
        original_seed_files=hashes,
        exclusions=progressions,
        instrument_seed=read_json(ORIGIN / "seed_manifest.json")["namespaces"]["EVALUATION"][
            "base"
        ],
    )
    write_once(root / "seed_manifest.json", record)
    return record


def expected_origin_identity(model: str) -> dict[str, Any]:
    """Reconstruct the F25 expected identity from authenticated original files."""
    manifest = origin.validate_manifest(ORIGIN)
    plan = read_json(ORIGIN / "frozen_plan.json")
    seeds = read_json(ORIGIN / "seed_manifest.json")["namespaces"]
    _inputs, parent_config, parent_updates = origin.verify_inputs()
    config = origin_protocol.config_for_model(model, parent_config)
    curriculum = dict(
        targets=origin_protocol.B_TARGET_MIX,
        floors=origin_protocol.B_FLOORS,
        expected=origin_protocol.B_EXPECTED_SAMPLES,
        component_protocol=f24_component.PROTOCOL,
    )
    identity = origin_protocol.RecoveryIdentity(
        protocol=origin_protocol.PROTOCOL,
        learning_rate=config.learning_rate,
        effective_config_hash=sha256_json(config.to_dict()),
        optimizer_transition=origin_protocol.OPTIMIZER_TRANSITION,
        run_kind="FORMAL",
        run_id=model,
        arm="L",
        replicate=int(model[1]),
        parent_checkpoint_sha256=origin_protocol.PARENT_SHA256,
        parent_global_steps=origin_protocol.PARENT_GLOBAL_STEPS,
        parent_update_count=parent_updates,
        target_samples=plan["target_samples"],
        training_seed=int(seeds[f"TRAIN_s{model[1]}"]["base"]),
        curriculum_hash=sha256_json(curriculum),
        started_at=manifest["started_at"],
        deadline_at=manifest["deadline_at"],
        source_hash=file_sha256(ORIGIN / "source_manifest.json"),
        input_hash=file_sha256(ORIGIN / "input_manifest.json"),
        seed_hash=file_sha256(ORIGIN / "seed_manifest.json"),
        plan_hash=file_sha256(ORIGIN / "frozen_plan.json"),
    )
    identity.validate()
    return dataclasses.asdict(identity)


def validate_checkpoint_before_load(model: str, payload: Mapping[str, Any]) -> None:
    _inputs, parent_config, _updates = origin.verify_inputs()
    config = origin_protocol.config_for_model(model, parent_config)
    origin_protocol.validate_core_config(payload, config)
    if model == "PARENT":
        if payload["global_env_steps"] != 2348576 or payload["update_count"] != 1153:
            raise ProtocolViolation("F26 parent counters differ")
    else:
        state = payload.get("stage_f24_state", {})
        if (
            state.get("recovery_identity") != expected_origin_identity(model)
            or state.get("added_samples") != 131072
            or state.get("added_updates") != 64
        ):
            raise ProtocolViolation("F26 endpoint source recovery identity differs before load")


def load_policies(root: Path, split: str) -> dict[str, dict[str, Any]]:
    validate_manifest(root)
    verify_source(root)
    if split == "CONFIRM":
        validate_ready(root)
    source = f21_train.inputs()[1]
    configure_torch_threads(1)
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    paths = model_paths()
    for model, (path, _digest) in paths.items():
        validate_checkpoint_before_load(
            model, require_torch().load(path, map_location="cpu", weights_only=False)
        )
    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
    entries = [
        dict(id=name, checkpoint=str(path), config=str(config_path_for_model(name)))
        for name, (path, _digest) in paths.items()
    ]
    entries += [
        dict(
            id=f"P{i}",
            checkpoint=endpoints[f"r{i}A"]["path"],
            config=str(config_path_for_model("PARENT")),
        )
        for i in range(3)
    ]
    models = load_model_policies(entries)
    if any(key in frozen for key in ("E", "P0", "P1", "P2")):
        raise ProtocolViolation("reserved F26 evaluation alias exists")
    aliases = {f"P{i}": models[f"P{i}"] for i in range(3)}
    return {name: {**frozen, **aliases, "E": models[name]} for name in MODEL_ORDER}


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    manifest = validate_manifest(root)
    if split not in {*EXPECTED_SHARDS, "INSTRUMENT"}:
        raise ProtocolViolation("unknown F26 split")
    if (split == "INSTRUMENT") != (manifest["run_kind"] == "INSTRUMENT"):
        raise ProtocolViolation("F26 instrument/experiment task isolation differs")
    source = verify_source(root)
    seeds = read_json(root / "seed_manifest.json")
    tables: Sequence[str]
    if split == "INSTRUMENT":
        count, base, tables = 1, seeds["instrument_seed"], ("M2_SSS", "X01")
    else:
        namespace = seeds["namespaces"][split]
        count, base, tables = (4 if split == "CALIBRATION" else 64), namespace["base"], TABLE_ORDER
        if namespace["count"] != count or namespace["stride"] != 1:
            raise ProtocolViolation("F26 namespace differs")
    paths = model_paths()
    result = []
    for index in range(count):
        for table in tables:
            for model in MODEL_ORDER:
                path, digest = paths[model]
                result.append(
                    dict(
                        task_id=f"eval/{split}/{index:03d}/{table}/{model}",
                        execution_protocol=PROTOCOL,
                        split=split,
                        table_id=table,
                        model_id=model,
                        checkpoint_path=str(path),
                        checkpoint_sha256=digest,
                        seed_index=index,
                        seed=base + index,
                        effective_config_hash=file_sha256(config_path_for_model(model)),
                        opponent_identity_hash=file_sha256(root / "input_manifest.json"),
                        source_hash=source,
                        input_hash=file_sha256(root / "input_manifest.json"),
                        seed_hash=file_sha256(root / "seed_manifest.json"),
                        manifest_hash=file_sha256(root / "manifest.json"),
                    )
                )
    if len(result) != (8 if split == "INSTRUMENT" else EXPECTED_SHARDS[split]):
        raise ProtocolViolation("F26 task count differs")
    return result


def freeze_tasks(root: Path, split: str) -> dict[str, Any]:
    value = dict(protocol=PROTOCOL, split=split, tasks=task_specs(root, split))
    write_once(root / f"{split.lower()}_task_manifest.json", value)
    return value


def verify_tasks(root: Path, split: str) -> list[dict[str, Any]]:
    value = read_json(root / f"{split.lower()}_task_manifest.json")
    if value != dict(protocol=PROTOCOL, split=split, tasks=task_specs(root, split)):
        raise ProtocolViolation("F26 task manifest differs")
    return list(value["tasks"])


def validate_shard(rows: Sequence[Mapping[str, Any]], spec: Mapping[str, Any]) -> None:
    _validate_basic_shard(rows, spec)
    for row in rows:
        players = row.get("players", [])
        if len(players) != 4 or {x.get("seat") for x in players} != {0, 1, 2, 3}:
            raise ProtocolViolation("F26 terminal players incomplete")
        winners = [x for x in players if x.get("rank") == 1]
        if not winners:
            raise ProtocolViolation("F26 terminal first group absent")
        best = max(x["score"] for x in players)
        ranks = sorted({x["rank"] for x in players})
        expected = 1
        for rank in ranks:
            if rank != expected:
                raise ProtocolViolation("F26 terminal competition ranks invalid")
            expected += sum(x["rank"] == rank for x in players)
        for p in players:
            if (
                type(p["rank"]) is not int
                or p["rank"] not in (1, 2, 3, 4)
                or type(p["first_place"]) is not bool
                or p["first_place"] != (p["rank"] == 1)
                or p["label"] != row["labels"][p["seat"]]
                or p["score_margin"] != p["score"] - best
            ):
                raise ProtocolViolation("F26 terminal player semantics differ")
        focal = next(p for p in players if p["seat"] == row["focal"])
        if any(
            focal[a] != row[b]
            for a, b in (
                ("rank", "terminal_rank"),
                ("score", "terminal_score"),
                ("score_margin", "score_margin"),
                ("first_place", "first_place"),
                ("behavior", "behavior"),
            )
        ):
            raise ProtocolViolation("F26 focal terminal row disagrees with players")


def calibration_estimates(root: Path) -> list[float]:
    state = verify_finished_evaluation(root, "CALIBRATION")
    durations: dict[tuple[str, str], list[float]] = {}
    for spec in verify_tasks(root, "CALIBRATION"):
        receipt = validated_shard(root, spec)
        if receipt is None or receipt["seconds"] is None:
            raise ProtocolViolation("F26 calibration complete timing required")
        durations.setdefault((spec["model_id"], spec["table_id"]), []).append(receipt["seconds"])
    if len(durations) != 24 or any(len(x) != 4 for x in durations.values()):
        raise ProtocolViolation("F26 calibration cell coverage differs")
    events = read_json(root / "calibration_worker_events.json")["events"]
    loads = [x.get("load_seconds") for x in events if x["kind"] == "READY"]
    shutdown = state["shutdown_seconds"]
    if (
        not loads
        or any(x is None or not math.isfinite(x) or x <= 0 for x in loads)
        or shutdown is None
    ):
        raise ProtocolViolation("F26 startup/shutdown timing missing")
    return [
        state["wall_seconds"] * 1536 / 96,
        sum(max(x) for x in durations.values()) * 64 / 4 + sum(loads) + shutdown,
        13236.341174 * 1536 / 4704,
    ]


def freeze_plan(root: Path) -> dict[str, Any]:
    path = root / "budget.json"
    if path.exists():
        budget = read_json(path)
    else:
        now = time.time()
        decision = freeze_budget(validate_manifest(root), now, calibration_estimates(root))
        budget = dict(
            protocol=PROTOCOL,
            status="PASS" if decision["feasible"] else "BUDGET_INSUFFICIENT",
            decided_at=now,
            decision=decision,
            calibration_sha256=file_sha256(root / "calibration_status.json"),
            manifest_hash=file_sha256(root / "manifest.json"),
            source_hash=verify_source(root),
            input_hash=file_sha256(root / "input_manifest.json"),
            seed_hash=file_sha256(root / "seed_manifest.json"),
            task_hash=file_sha256(root / "confirm_task_manifest.json"),
        )
        write_once(path, budget)
    expected = dict(
        calibration_sha256=file_sha256(root / "calibration_status.json"),
        manifest_hash=file_sha256(root / "manifest.json"),
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        task_hash=file_sha256(root / "confirm_task_manifest.json"),
    )
    if any(budget.get(key) != value for key, value in expected.items()):
        raise ProtocolViolation("F26 frozen budget identity differs")
    if budget["status"] == "PASS":
        plan = dict(
            protocol=PROTOCOL,
            models=MODEL_ORDER,
            tables=TABLE_ORDER,
            seeds=64,
            shards=1536,
            budget_sha256=file_sha256(path),
            **expected,
        )
        write_once(root / "frozen_plan.json", plan)
        write_once(
            root / "READY_FOR_CONFIRM.json",
            dict(
                status="PASS",
                protocol=PROTOCOL,
                plan_hash=file_sha256(root / "frozen_plan.json"),
                **expected,
            ),
        )
    return budget


def validate_ready(root: Path) -> None:
    verify_preflight(root)
    verify_finished_evaluation(root, "CALIBRATION")
    budget = freeze_plan(root)
    if budget["status"] != "PASS":
        raise ProtocolViolation("F26 confirmation budget did not pass")
    ready = read_json(root / "READY_FOR_CONFIRM.json")
    if ready["status"] != "PASS" or ready["plan_hash"] != file_sha256(root / "frozen_plan.json"):
        raise ProtocolViolation("F26 confirmation READY differs")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout.strip()


def validation_commands(stage: str) -> list[list[str]]:
    if stage not in {"G1", "G5"}:
        raise ValueError("unknown validation stage")
    suffix = f"f26_{stage.lower()}"
    py = sys.executable
    return [
        [
            py,
            "-m",
            "pytest",
            "-p",
            "tests.training.f25_legacy_compat",
            "-q",
            "--basetemp",
            f"runs/{suffix}_pytest_tmp",
            "-o",
            f"cache_dir=runs/{suffix}_pytest_cache",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            "scripts/stage_f26.py",
            "scripts/evaluate_stage_f26.py",
            "tests/training/test_stage_f26_evaluation.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", f"runs/{suffix}_mypy_cache"],
        [
            py,
            "-m",
            "mypy",
            "scripts/stage_f26.py",
            "scripts/evaluate_stage_f26.py",
            "--follow-imports=silent",
            "--cache-dir",
            f"runs/{suffix}_mypy_cache",
        ],
        [py, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [py, "scripts/play_random_games.py", "--games", "10", "--seed", "0"],
        [py, "scripts/validate_cross_process_replay.py", "--games", "2", "--seed", "0"],
    ]


def run_validation(root: Path, stage: str) -> dict[str, Any]:
    saved = root / f"validation_{stage.lower()}.json"
    commands, source = validation_commands(stage), source_identity()
    if saved.exists():
        record = read_json(saved)
        if (
            record.get("status") != "PASS"
            or record.get("source") != source
            or [x["command"] for x in record["results"]] != commands
            or any(
                x["exit_code"] != 0 or file_sha256(Path(x["log_path"])) != x["log_sha256"]
                for x in record["results"]
            )
        ):
            raise ProtocolViolation("F26 cached validation evidence differs")
        return record
    progress_path = root / f"validation_{stage.lower()}_progress.json"
    prior = read_json(progress_path) if progress_path.exists() else None
    results = list(prior["results"]) if prior else []
    if prior and (
        prior["source"] != source
        or prior["commands"] != commands
        or any(
            x["command"] != commands[i]
            or x["exit_code"] != 0
            or file_sha256(Path(x["log_path"])) != x["log_sha256"]
            for i, x in enumerate(results)
        )
    ):
        raise ProtocolViolation("F26 partial validation identity differs")
    for index, command in enumerate(commands[len(results) :], start=len(results)):
        if pause_requested(root):
            raise NeedsHandoff("F26 validation paused at command boundary")
        clock = validate_manifest(root)
        finish = clock["validation_finish_at"] if stage == "G5" else clock["deadline_at"]
        check_deadline(finish)
        log_path = root / f"{stage.lower()}_{index:02d}.log"
        started = time.time()
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            created = process_start(process.pid)
            if created is None:
                process.kill()
                process.wait(timeout=5)
                raise NeedsHandoff("validation process identity unavailable")
            register_process(root, process.pid, created, f"{stage}/{index}")
            try:
                process.wait(timeout=max(0.01, finish - time.time()))
            except subprocess.TimeoutExpired as error:
                for child in process_children(process.pid):
                    child_created = process_start(child)
                    if child_created is not None:
                        terminate_registered(child, child_created, finish)
                terminate_registered(process.pid, created, finish)
                raise TimeoutError("F26 validation total deadline") from error
        row = dict(
            command=command,
            exit_code=process.returncode,
            started_at=started,
            ended_at=time.time(),
            seconds=time.time() - started,
            log_path=str(log_path),
            log_sha256=file_sha256(log_path),
            output_tail=log_path.read_text(encoding="utf-8", errors="replace")[-4000:],
        )
        results.append(row)
        atomic_json(progress_path, dict(source=source, commands=commands, results=results))
        if process.returncode != 0:
            raise ProtocolViolation(f"F26 {stage} command failed: {command}; {row['output_tail']}")
    if source != source_identity():
        raise ProtocolViolation("F26 source changed during validation")
    if pause_requested(root):
        raise NeedsHandoff("F26 validation paused at command boundary")
    record = dict(
        status="PASS",
        protocol=PROTOCOL,
        stage=stage,
        source=source,
        results=results,
        completed_at=time.time(),
    )
    write_once(saved, record)
    return record


def preflight(root: Path = RUN_ROOT) -> dict[str, Any]:
    validate_manifest(root)
    inputs = verify_inputs()
    verify_origin_inventory(root)
    validation = run_validation(root, "G1")
    write_once(root / "input_manifest.json", inputs)
    write_once(root / "source_manifest.json", source_identity())
    allocate_seeds(root)
    for split in EXPECTED_SHARDS:
        freeze_tasks(root, split)
    ready = dict(
        status="PASS",
        protocol=PROTOCOL,
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        manifest_hash=file_sha256(root / "manifest.json"),
        protected_inventory_hash=file_sha256(root / "protected_inventory.json"),
        validation_sha256=file_sha256(root / "validation_g1.json"),
        validation_commands=len(validation["results"]),
    )
    write_once(root / "PREPARATION_READY.json", ready)
    return ready


def verify_preflight(root: Path) -> dict[str, Any]:
    ready = read_json(root / "PREPARATION_READY.json")
    expected = dict(
        protocol=PROTOCOL,
        status="PASS",
        source_hash=verify_source(root),
        input_hash=file_sha256(root / "input_manifest.json"),
        seed_hash=file_sha256(root / "seed_manifest.json"),
        manifest_hash=file_sha256(root / "manifest.json"),
        protected_inventory_hash=file_sha256(root / "protected_inventory.json"),
        validation_sha256=file_sha256(root / "validation_g1.json"),
    )
    if any(ready.get(key) != value for key, value in expected.items()):
        raise ProtocolViolation("F26 preparation identity differs")
    if f23.canonical_json_bytes(verify_inputs()) != f23.canonical_json_bytes(
        read_json(root / "input_manifest.json")
    ):
        raise ProtocolViolation("F26 protected inputs differ")
    run_validation(root, "G1")
    return ready


def verify_local_commit(root: Path) -> dict[str, Any]:
    files = tuple(read_json(root / "source_manifest.json")["files"])
    if git("branch", "--show-current") in {"", "main", "master"}:
        raise ProtocolViolation("F26 requires development branch")
    path = root / "local_backup.json"
    existing = read_json(path) if path.exists() else None
    commit = existing["local_commit"] if existing else git("rev-parse", "HEAD")
    git("cat-file", "-e", f"{commit}^{{commit}}")
    git("ls-files", "--error-unmatch", "--", *files)
    git("diff", "--exit-code", commit, "--", *files)
    record = dict(
        status="VERIFIED",
        local_commit=commit,
        source_manifest_sha256=verify_source(root),
        execution_file_count=len(files),
    )
    write_once(path, record)
    return record


def _replay_child(root_text: str, output_text: str) -> None:
    root = Path(root_text)
    policies = load_policies(root, "INSTRUMENT")
    rows = {
        spec["task_id"]: execute_shard(
            spec, policies[spec["model_id"]], validate_manifest(root)["deadline_at"]
        )
        for spec in verify_tasks(root, "INSTRUMENT")
    }
    write_once(Path(output_text), dict(rows=rows))


def run_replay(root: Path) -> dict[str, Any]:
    saved = root / "replay_status.json"
    if saved.exists():
        record = read_json(saved)
        if record["status"] != "PASS" or record["source_hash"] != verify_source(root):
            raise ProtocolViolation("F26 saved replay identity differs")
        for name, digest in record["evidence"].items():
            if file_sha256(root / name) != digest:
                raise ProtocolViolation("F26 replay evidence missing or corrupt")
        instrument = root / "instrument"
        specs = verify_tasks(instrument, "INSTRUMENT")
        actual = read_json(instrument / "same_process.json")["rows"]
        other = read_json(instrument / "cross_process.json")["rows"]
        if set(actual) != {x["task_id"] for x in specs} or actual != other:
            raise ProtocolViolation("F26 saved replay cases differ")
        for spec in specs:
            validate_shard(actual[spec["task_id"]], spec)
        return record
    started = time.time()
    instrument = root / "instrument"
    instrument.mkdir(exist_ok=True)
    end = min(started + 1800, validate_manifest(root)["evaluation_finish_at"])
    clock = dict(
        started_at=started,
        deadline_at=end,
        evaluation_finish_at=end,
        validation_finish_at=end,
        watchdog_reap_at=end - 60,
        safe_off_at=end,
    )
    write_once(
        instrument / "manifest.json",
        dict(
            protocol=PROTOCOL,
            run_kind="INSTRUMENT",
            workers=4,
            torch_threads=1,
            training_started=False,
            **clock,
        ),
    )
    for name in ("source_manifest.json", "input_manifest.json", "seed_manifest.json"):
        write_once(instrument / name, read_json(root / name))
    freeze_tasks(instrument, "INSTRUMENT")
    policies = load_policies(instrument, "INSTRUMENT")
    specs = verify_tasks(instrument, "INSTRUMENT")
    same = {x["task_id"]: execute_shard(x, policies[x["model_id"]], end) for x in specs}
    write_once(instrument / "same_process.json", dict(rows=same))
    output = instrument / "cross_process.json"
    child = mp.get_context("spawn").Process(
        target=_replay_child, args=(str(instrument), str(output))
    )
    child.start()
    created = process_start(child.pid or 0)
    if created is None:
        child.terminate()
        child.join(timeout=5)
        raise NeedsHandoff("F26 replay child identity unavailable")
    register_process(root, child.pid or 0, created, "REPLAY")
    child.join(timeout=max(0.01, end - time.time()))
    if child.is_alive():
        child.terminate()
        child.join(timeout=5)
        if child.is_alive():
            child.kill()
            child.join(timeout=5)
        raise TimeoutError("F26 replay child deadline")
    if child.exitcode != 0:
        raise ProtocolViolation("F26 replay child failed")
    other = read_json(output)["rows"]
    if same != other:
        difference = f23.first_json_difference(same, other)
        write_once(root / "replay_difference.json", dict(first_difference=difference))
        raise ProtocolViolation(f"F26 cross-process replay differs: {difference}")
    old_lookup = {
        (x["table_id"], x["model_id"], x["seed_index"]): x
        for x in read_json(ORIGIN / "evaluation_task_manifest.json")["tasks"]
    }
    for spec in specs:
        old = old_lookup[(spec["table_id"], spec["model_id"], 0)]
        origin_eval.validated_shard(ORIGIN, old)
        previous = read_json(origin_eval.shard_dir(ORIGIN, old) / "shard.json")["rows"]
        for row in same[spec["task_id"]]:
            prior = next(x for x in previous if x["focal"] == row["focal"])
            keys = (
                "focal",
                "permutation_index",
                "labels",
                "terminal",
                "terminal_rank",
                "first_place",
                "terminal_score",
                "score_margin",
                "terminal_digest",
                "action_digest",
                "rng_state_digest",
                "behavior",
                "public_opportunities",
                "role_counts",
                "rounds",
                "decisions",
            )
            if any(row[k] != prior[k] for k in keys):
                difference = f23.first_json_difference(
                    {k: prior[k] for k in keys}, {k: row[k] for k in keys}
                )
                write_once(
                    root / "replay_difference.json",
                    dict(first_difference=difference, task=spec["task_id"]),
                )
                raise ProtocolViolation(f"F26 replay differs from F25: {difference}")
    evidence = {p.relative_to(root).as_posix(): file_sha256(p) for p in instrument.glob("*.json")}
    record = dict(
        status="PASS",
        protocol=PROTOCOL,
        started_at=started,
        ended_at=time.time(),
        shards_executed=16,
        games=64,
        source_hash=verify_source(root),
        evidence=evidence,
    )
    write_once(saved, record)
    return record


def summarize_complete(root: Path) -> dict[str, Any]:
    verify_finished_evaluation(root, "CONFIRM")
    run_validation(root, "G5")
    arrays = [np.full(EXPECTED_SHAPE, np.nan) for _ in range(6)]
    ranks, first, scores, margins, exclusive, shared = arrays
    coverage = np.zeros(EXPECTED_SHAPE, dtype=np.int8)
    for spec in verify_tasks(root, "CONFIRM"):
        if validated_shard(root, spec) is None:
            raise ProtocolViolation("F26 complete tensor shard missing")
        for row in read_json(shard_dir(root, spec) / "shard.json")["rows"]:
            index = (
                MODEL_ORDER.index(spec["model_id"]),
                TABLE_ORDER.index(spec["table_id"]),
                spec["seed_index"],
                row["focal"],
            )
            if coverage[index]:
                raise ProtocolViolation("F26 duplicate tensor row")
            coverage[index] = 1
            ranks[index], first[index] = row["terminal_rank"], row["first_place"]
            scores[index], margins[index] = row["terminal_score"], row["score_margin"]
            winners = sum(x["rank"] == 1 for x in row["players"])
            exclusive[index] = bool(row["first_place"] and winners == 1)
            shared[index] = bool(row["first_place"] and winners > 1)
    if not np.all(coverage == 1) or any(not np.isfinite(x).all() for x in arrays):
        raise ProtocolViolation("F26 complete tensor coverage differs")
    rank_gain, first_gain = paired_gains(ranks, first)
    reps, seeds = bootstrap_schedule()
    tables = {
        name: dict(
            rank=crossed_ci(rank_gain, [i], reps, seeds),
            first_place=crossed_ci(first_gain, [i], reps, seeds),
            replicate_rank=rank_gain[:, i].mean(1).tolist(),
            replicate_first_place=first_gain[:, i].mean(1).tolist(),
        )
        for i, name in enumerate(TABLE_ORDER)
    }
    absolute = {
        model: {
            table: dict(
                mean_rank=float(ranks[m, t].mean()),
                first_place_rate=float(first[m, t].mean()),
                exclusive_first_rate=float(exclusive[m, t].mean()),
                shared_first_rate=float(shared[m, t].mean()),
                mean_terminal_score=float(scores[m, t].mean()),
                mean_terminal_margin=float(margins[m, t].mean()),
                seed_count=64,
                games=256,
            )
            for t, table in enumerate(TABLE_ORDER)
        }
        for m, model in enumerate(MODEL_ORDER)
    }
    return dict(
        protocol=PROTOCOL,
        shape=list(EXPECTED_SHAPE),
        shards=1536,
        games=6144,
        tables=tables,
        absolute=absolute,
        macro_rank=crossed_ci(rank_gain, list(range(6)), reps, seeds),
        macro_first_place=crossed_ci(first_gain, list(range(6)), reps, seeds),
        replicate_macro_rank=rank_gain.mean((1, 2)).tolist(),
        learning_evidence_status=evidence_label("COMPLETE", tables),
        promotion_status="NOT_AUTHORIZED",
        inference_scope=(
            "three fixed F25 L endpoints on six selected tables; no R/pool or 28-table claim"
        ),
    )


def register_process(root: Path, pid: int, created: float, purpose: str) -> None:
    path = root / "process_registry.json"
    record = read_json(path) if path.exists() else {"entries": []}
    record["entries"].append(
        dict(
            pid=pid,
            created_at=created,
            purpose=purpose,
            controller_pid=os.getpid(),
            controller_created=process_start(os.getpid()),
        )
    )
    atomic_json(path, record)


def watchdog(root: Path, controller_pid: int, controller_created: float) -> None:
    clock = validate_manifest(root)
    path = root / f"watchdog_registry_{controller_pid}_{int(controller_created * 1000000)}.json"
    seen: dict[int, float] = {}
    while True:
        alive = process_running(controller_pid, controller_created)
        if alive:
            for pid in process_children(controller_pid):
                created = process_start(pid)
                if pid != os.getpid() and created is not None and process_running(pid, created):
                    seen[pid] = created
        registry_path = root / "process_registry.json"
        if registry_path.exists():
            for entry in read_json(registry_path)["entries"]:
                if (
                    entry["controller_pid"] == controller_pid
                    and entry["controller_created"] == controller_created
                    and entry["pid"] != os.getpid()
                ):
                    seen[entry["pid"]] = entry["created_at"]
        atomic_json(
            path,
            dict(
                controller_pid=controller_pid,
                controller_created=controller_created,
                descendants=seen,
                observed_at=time.time(),
            ),
        )
        if not alive or time.time() >= clock["watchdog_reap_at"]:
            for pid, created in seen.items():
                if process_running(pid, created):
                    terminate_registered(pid, created, clock["deadline_at"])
            if alive:
                terminate_registered(controller_pid, controller_created, clock["deadline_at"])
            survivors = {
                pid: created for pid, created in seen.items() if process_running(pid, created)
            }
            if process_running(controller_pid, controller_created):
                survivors[controller_pid] = controller_created
            atomic_json(
                root / ("HARD_STOP.json" if alive else "watchdog_cleanup.json"),
                dict(
                    status="HARD_STOP" if alive else "CONTROLLER_EXIT_CLEANUP",
                    at=time.time(),
                    controller_pid=controller_pid,
                    registered_descendants=seen,
                    survivors=survivors,
                ),
            )
            return
        time.sleep(1)


@contextmanager
def exclusive_controller_lock(root: Path) -> Iterator[None]:
    # The reused lock primitive only inspects the supplied path and PID; it has
    # no F25 phase, model or clock assumptions.
    with origin.exclusive_controller_lock(root):
        yield


def status(root: Path = RUN_ROOT) -> dict[str, Any]:
    if not (root / "manifest.json").exists():
        return dict(status="NOT_STARTED", protocol=PROTOCOL)
    clock = validate_manifest(root)
    if (root / "final.json").exists():
        return read_json(root / "final.json")
    result = dict(
        status="RUNNING",
        protocol=PROTOCOL,
        started_at=clock["started_at"],
        deadline_at=clock["deadline_at"],
        remaining_seconds=max(0, clock["deadline_at"] - time.time()),
    )
    if (root / "execution_status.json").exists():
        result["status"] = read_json(root / "execution_status.json")["status"]
    for name in (
        "calibration_progress",
        "confirm_progress",
        "validation_g1_progress",
        "validation_g5_progress",
    ):
        path = root / f"{name}.json"
        if path.exists():
            value = read_json(path)
            result[name] = (
                dict(complete=value["complete"], total=value["total"])
                if "complete" in value
                else dict(commands_complete=len(value["results"]))
            )
    return result


def request_pause(root: Path) -> dict[str, Any]:
    validate_manifest(root)
    if (root / "final.json").exists():
        return dict(status="TERMINAL", message="实验已终止，无需暂停。")
    path = root / "pause_request.json"
    if pause_requested(root):
        return dict(status="PENDING", request=read_json(path))
    record = dict(request_id=uuid.uuid4().hex, requested_at=time.time())
    atomic_json(path, record)
    return dict(status="PENDING", request=record, message="暂停请求已保存，尚不能宣称安全合盖。")


def save_missing(root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for split in EXPECTED_SHARDS:
        path = root / f"{split.lower()}_task_manifest.json"
        if path.exists():
            tasks = read_json(path)["tasks"]
            result[split] = [x["task_id"] for x in tasks if validated_shard(root, x) is None]
        else:
            result[split] = None
    result["replay"] = not (root / "replay_status.json").exists()
    result["g5"] = not (root / "validation_g5.json").exists()
    atomic_json(root / "missing.json", result)
    return result


def finalize(root: Path, state: str, detail: Mapping[str, Any]) -> dict[str, Any]:
    clock = validate_manifest(root)
    value = dict(
        protocol=PROTOCOL,
        status=state,
        started_at=clock["started_at"],
        ended_at=time.time(),
        training_started=False,
        promotion_status="NOT_AUTHORIZED",
        learning_evidence_status=detail.get("learning_evidence_status", "NOT_ASSESSED")
        if state == "COMPLETE"
        else "NOT_ASSESSED",
        detail=dict(detail),
    )
    write_once(root / "final.json", value)
    save_missing(root)
    return value


def pause_after_drain(root: Path) -> dict[str, Any]:
    if not pause_requested(root):
        raise ProtocolViolation("F26 pause acknowledgement lacks persistent request")
    request = read_json(root / "pause_request.json")
    save_missing(root)
    atomic_json(
        root / "pause_ack.json", dict(request_id=request["request_id"], consumed_at=time.time())
    )
    result = dict(
        status="PAUSED", protocol=PROTOCOL, request_id=request["request_id"], at=time.time()
    )
    atomic_json(root / "execution_status.json", result)
    return result


def guard_execution_mode(root: Path, mode: str, resume_paused: bool = False) -> None:
    clock = validate_manifest(root)
    if (root / "final.json").exists():
        if read_json(root / "final.json")["status"] != "COMPLETE" or mode != "all":
            raise NeedsHandoff("F26 terminal state forbids continuation")
        return
    paused = (root / "execution_status.json").exists() and read_json(
        root / "execution_status.json"
    )["status"] == "PAUSED"
    if paused:
        if mode != "all" or not resume_paused or time.time() >= clock["deadline_at"]:
            raise NeedsHandoff("F26 pause requires explicit valid-clock resume")
    elif resume_paused:
        raise ProtocolViolation("F26 has no pause to resume")
    check_deadline(clock["deadline_at"])
    if mode != "preflight":
        verify_preflight(root)
        verify_local_commit(root)
    if mode in {"calibrate", "evaluate", "summarize"}:
        run_replay(root) if (root / "replay_status.json").exists() else None
        if not (root / "replay_status.json").exists():
            raise ProtocolViolation("F26 replay prerequisite missing")
    if mode in {"evaluate", "summarize"}:
        validate_ready(root)
    if mode == "summarize":
        verify_finished_evaluation(root, "CONFIRM")


def run_all(root: Path = RUN_ROOT, workers: int = 4) -> dict[str, Any]:
    verify_preflight(root)
    verify_local_commit(root)
    if (root / "final.json").exists():
        verify_finished_evaluation(root, "CONFIRM")
        run_validation(root, "G5")
        return read_json(root / "final.json")
    run_replay(root)
    if pause_requested(root):
        return pause_after_drain(root)
    finish = validate_manifest(root)["evaluation_finish_at"]
    calibration = run_evaluation(root, "CALIBRATION", workers, finish)
    if pause_requested(root):
        return pause_after_drain(root)
    if calibration["status"] != "PASS":
        return finalize(root, "INCOMPLETE", dict(calibration=calibration))
    budget = freeze_plan(root)
    if budget["status"] != "PASS":
        return finalize(root, "BUDGET_INSUFFICIENT", dict(budget=budget))
    result = run_evaluation(root, "CONFIRM", workers, finish)
    if pause_requested(root):
        return pause_after_drain(root)
    if result["status"] != "PASS":
        return finalize(root, "INCOMPLETE", dict(confirmation=result))
    run_validation(root, "G5")
    verify_inputs()
    verify_origin_inventory(root)
    summary = summarize_complete(root)
    write_once(root / "summary.json", summary)
    return finalize(
        root,
        "COMPLETE",
        dict(
            learning_evidence_status=summary["learning_evidence_status"],
            summary_sha256=file_sha256(root / "summary.json"),
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        required=True,
        choices=(
            "preflight",
            "replay",
            "calibrate",
            "evaluate",
            "pause",
            "status",
            "summarize",
            "all",
            "watchdog",
        ),
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--resume-paused", action="store_true")
    parser.add_argument("--controller-pid", type=int)
    parser.add_argument("--controller-created", type=float)
    args = parser.parse_args()
    if args.mode == "status":
        print(json.dumps(status(), ensure_ascii=False))
        return 0
    if args.mode == "pause":
        print(json.dumps(request_pause(RUN_ROOT), ensure_ascii=False))
        return 0
    if args.mode == "watchdog":
        if args.controller_pid is None or args.controller_created is None:
            parser.error("watchdog requires controller identity")
        watchdog(RUN_ROOT, args.controller_pid, args.controller_created)
        return 0
    if args.workers != 4:
        parser.error("F26 requires four workers")
    with exclusive_controller_lock(RUN_ROOT):
        guard_execution_mode(RUN_ROOT, args.mode, args.resume_paused)
        if args.resume_paused:
            atomic_json(
                RUN_ROOT / "execution_status.json", dict(status="RUNNING", resumed_at=time.time())
            )
        created = process_start(os.getpid())
        if created is None:
            raise NeedsHandoff("F26 controller identity unavailable")
        launch = dict(
            pid=os.getpid(),
            created_at=created,
            mode=args.mode,
            command=sys.argv,
            started_at=time.time(),
        )
        atomic_json(RUN_ROOT / "controller_launch.json", launch)
        sentinel = subprocess.Popen(
            [
                sys.executable,
                __file__,
                "--mode",
                "watchdog",
                "--controller-pid",
                str(os.getpid()),
                "--controller-created",
                str(created),
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        launch.update(watchdog_pid=sentinel.pid, watchdog_created=process_start(sentinel.pid))
        atomic_json(RUN_ROOT / "controller_launch.json", launch)
        try:
            if args.mode == "preflight":
                result = preflight()
            elif args.mode == "all":
                result = run_all()
            elif args.mode == "replay":
                result = run_replay(RUN_ROOT)
            elif args.mode == "calibrate":
                result = run_evaluation(
                    RUN_ROOT, "CALIBRATION", 4, validate_manifest()["evaluation_finish_at"]
                )
            elif args.mode == "evaluate":
                result = run_evaluation(
                    RUN_ROOT, "CONFIRM", 4, validate_manifest()["evaluation_finish_at"]
                )
            else:
                result = summarize_complete(RUN_ROOT)
                write_once(RUN_ROOT / "summary.json", result)
                result = finalize(RUN_ROOT, "COMPLETE", result)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        except BaseException as error:
            if pause_requested(RUN_ROOT):
                print(json.dumps(pause_after_drain(RUN_ROOT), ensure_ascii=False))
                return 0
            state = (
                "INVALID"
                if isinstance(error, (ProtocolViolation, FloatingPointError))
                else "INCOMPLETE"
                if isinstance(error, TimeoutError)
                else "NEEDS_HANDOFF"
            )
            detail = dict(
                error_type=type(error).__name__,
                error=str(error),
                traceback=traceback.format_exc()[-8000:],
            )
            if args.mode == "preflight":
                atomic_json(
                    RUN_ROOT / "engineering_failure.json",
                    dict(status=state, at=time.time(), **detail),
                )
            else:
                finalize(RUN_ROOT, state, detail)
            raise


if __name__ == "__main__":
    raise SystemExit(main())
