"""F24 four-seat evaluation and paired exploratory statistics."""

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
from scripts.stage_f24 import PARENT_SHA256, PROTOCOL, crossed_ci  # noqa: E402
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

RUN_ROOT = ROOT / "runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v2"
EVAL_MODELS = ("PARENT", "s0A", "s0B", "s1A", "s1B", "s2A", "s2B")
TABLE_ORDER = (*F4_PROTOCOL_TEMPLATES, *(name for name in f23.TABLE_ORDER if name != "D00"))
TABLE_TEMPLATES = {
    **F4_PROTOCOL_TEMPLATES,
    **{name: f23.TEMPLATES[name] for name in f23.TABLE_ORDER if name != "D00"},
}
PRIMARY_TABLES = ("D01", "D02", "D03", "H01", "H02", "H03")
CONTROL_TABLES = ("M1_RRR", "M2_SSS", "M3_D0_3", "M4_ABC", "M13_EXPERT_TRIPLE")
MIXED_TABLES = tuple(
    name for name in F4_PROTOCOL_TEMPLATES if name.startswith(tuple(f"M{i}_" for i in range(7, 13)))
)
EXPECTED_SHARDS = {"CALIBRATION": 336, "EVALUATION": 4704}
assert len(TABLE_ORDER) == len(TABLE_TEMPLATES) == 28
assert F4_PROTOCOL_TEMPLATES["M3_D0_3"] == f23.TEMPLATES["D00"]
assert len(MIXED_TABLES) == 6


def model_paths(root: Path, split: str) -> dict[str, tuple[Path, str]]:
    from scripts.train_stage_f24 import PARENT

    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F24 evaluation split")
    paths = {"PARENT": (PARENT, PARENT_SHA256)}
    if split == "CALIBRATION":
        run = root / "pilot/s0B"
        pointer = read_json(run / "latest.json")["current"]
        if int(pointer["added_samples"]) != 16_384:
            raise ProtocolViolation("F24 calibration pilot endpoint incomplete")
        paths["s0B"] = (run / pointer["relative_path"], pointer["sha256"])
    else:
        endpoints = read_json(root / "endpoint_models.json")
        for run_id in EVAL_MODELS[1:]:
            item = endpoints[run_id]
            paths[run_id] = (Path(item["path"]), item["sha256"])
    for name, (path, digest) in paths.items():
        if file_sha256(path) != digest:
            raise ProtocolViolation(f"F24 evaluation model hash differs: {name}")
    return paths


def task_specs(root: Path, split: str) -> list[dict[str, Any]]:
    from scripts.train_stage_f24 import validate_manifest, verify_source

    validate_manifest(root)
    source_hash = verify_source(root)
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    count = 6 if split == "CALIBRATION" else 24
    if (int(seeds["count"]), int(seeds["stride"])) != (count, 1):
        raise ProtocolViolation("F24 evaluation seed namespace differs")
    paths = model_paths(root, split)
    models = ("PARENT", "s0B") if split == "CALIBRATION" else EVAL_MODELS
    result = []
    for seed_index in range(count):
        seed = int(seeds["base"]) + seed_index
        for table_id in TABLE_ORDER:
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
                        "source_hash": source_hash,
                        "input_hash": file_sha256(root / "input_manifest.json"),
                        "seed_hash": file_sha256(root / "seed_manifest.json"),
                    }
                )
    if len(result) != EXPECTED_SHARDS[split] or len({x["task_id"] for x in result}) != len(result):
        raise ProtocolViolation("F24 evaluation task inventory differs")
    return result


def freeze_tasks(root: Path, split: str) -> dict[str, Any]:
    from scripts.train_stage_f24 import write_once

    value = {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}
    write_once(root / f"{split.lower()}_task_manifest.json", value)
    return value


def verify_tasks(root: Path, split: str) -> list[dict[str, Any]]:
    value = read_json(root / f"{split.lower()}_task_manifest.json")
    if value != {"protocol": PROTOCOL, "split": split, "tasks": task_specs(root, split)}:
        raise ProtocolViolation("F24 frozen evaluation tasks differ")
    return list(value["tasks"])


def load_policies(root: Path, split: str) -> dict[str, dict[str, Any]]:
    from scripts.train_stage_f24 import verify_inputs

    verify_inputs()
    configure_torch_threads(1)
    source = f21_train.inputs()[1]
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    endpoints = read_json(f21_train.RUN_ROOT / "endpoint_models.json")
    all_paths = model_paths(root, split)
    payloads = [
        {
            "id": name,
            "checkpoint": str(path),
            "config": str(ROOT / "configs/ppo_stage_c.json"),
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
        raise ProtocolViolation("F24 reserved policy label in frozen registry")
    aliases = {f"P{i}": models[f"P{i}"] for i in range(3)}
    return {name: {**frozen, **aliases, "E": models[name]} for name in all_paths}


def execute_shard(
    spec: Mapping[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from scripts.evaluate_stage_f21 import play_f21_game

    table_id = str(spec["table_id"])
    if table_id not in TABLE_TEMPLATES:
        raise ProtocolViolation("F24 unknown evaluation table")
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
    if len(rows) != 4 or {row.get("focal") for row in rows} != {0, 1, 2, 3}:
        raise ProtocolViolation("F24 shard lacks exactly four distinct seats")
    if spec["table_id"] not in TABLE_TEMPLATES:
        raise ProtocolViolation("F24 shard unknown table")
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
            raise ProtocolViolation("F24 shard identity/order differs")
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
            raise ProtocolViolation("F24 shard terminal outcome invalid")
        for key in ("action_digest", "terminal_digest", "rng_state_digest"):
            digest = row.get(key)
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest.lower())
            ):
                raise ProtocolViolation(f"F24 shard {key} invalid")
        if (
            not isinstance(row.get("behavior"), dict)
            or not isinstance(row.get("public_opportunities"), dict)
            or not isinstance(row.get("role_counts"), dict)
        ):
            raise ProtocolViolation("F24 shard diagnostics missing")


def shard_dir(root: Path, spec: Mapping[str, Any]) -> Path:
    table_id = str(spec["table_id"])
    model_id = str(spec["model_id"])
    if table_id not in TABLE_TEMPLATES or model_id not in EVAL_MODELS:
        raise ProtocolViolation("F24 shard path identity differs")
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
        raise ProtocolViolation("F24 committed shard missing")
    pointer = read_json(commit)
    if (
        pointer.get("task_id") != spec["task_id"]
        or pointer.get("sha256") != file_sha256(shard)
        or pointer.get("task_manifest_sha256")
        != file_sha256(root / f"{spec['split'].lower()}_task_manifest.json")
    ):
        raise ProtocolViolation("F24 committed shard hash/identity differs")
    record = read_json(shard)
    if record.get("spec") != dict(spec) or record.get("protocol") != PROTOCOL:
        raise ProtocolViolation("F24 shard provenance differs")
    validate_shard(record["rows"], spec)
    timing = directory / "timing.json"
    seconds = None
    if timing.exists():
        receipt = read_json(timing)
        if receipt.get("task_id") != spec["task_id"] or receipt.get("sha256") != pointer["sha256"]:
            raise ProtocolViolation("F24 shard timing receipt differs")
        seconds = float(receipt["seconds"])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("F24 shard timing nonfinite")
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
        raise ProtocolViolation("F24 shard already committed")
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
        raise ProtocolViolation("F24 shard readback identity differs")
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
        from scripts.train_stage_f24 import validate_manifest, validate_ready, verify_source

        root = Path(root_text)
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
                raise ProtocolViolation("F24 worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if lookup.get(spec["task_id"]) != spec or spec["source_hash"] != source_hash:
                raise ProtocolViolation("F24 worker task/source identity differs")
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


def run_evaluation(root: Path, split: str, workers: int, phase_finish: float) -> dict[str, Any]:
    from scripts.train_stage_f24 import (
        pause_requested,
        validate_manifest,
        validate_ready,
        verify_source,
    )

    if split not in EXPECTED_SHARDS or not 1 <= workers <= 4:
        raise ValueError("invalid F24 evaluation split/workers")
    validate_manifest(root)
    verify_source(root)
    if split == "EVALUATION":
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
                raise ProtocolViolation("F24 saved evaluation PASS lacks complete shards")
            return verify_finished_evaluation(root, split)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = False
    interval_path = root / f"{split.lower()}_activity.json"
    intervals = read_json(interval_path)["intervals"] if interval_path.exists() else []
    if intervals and intervals[-1].get("ended_at") is None:
        raise ProtocolViolation("F24 evaluation prior activity interval lacks end time")
    began = time.time()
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
        if job.task_id not in inflight:
            raise ProtocolViolation("F24 duplicate evaluation task completion")
        completed[job.task_id] = receipt
        inflight.remove(job.task_id)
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
                    (_eval_worker, (str(root), split)) for _ in range(min(workers, len(pending)))
                ],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=done,
                phase_finish=phase_finish,
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=root / f"{split.lower()}_worker_events.json",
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
        "unknown_timing": any(row["seconds"] is None for row in completed.values()),
    }
    atomic_json(root / f"{split.lower()}_status.json", result)
    return result


def verify_finished_evaluation(root: Path, split: str) -> dict[str, Any]:
    """Validate a finished split without dispatching work or changing its timing."""
    if split not in EXPECTED_SHARDS:
        raise ValueError("invalid F24 evaluation split")
    specs = verify_tasks(root, split)
    status = read_json(root / f"{split.lower()}_status.json")
    if (
        len(specs) != EXPECTED_SHARDS[split]
        or status.get("status") != "PASS"
        or status.get("complete") != len(specs)
    ):
        raise ProtocolViolation("F24 saved evaluation status differs")
    receipts = [validated_shard(root, spec) for spec in specs]
    if any(receipt is None for receipt in receipts):
        raise ProtocolViolation("F24 saved evaluation shard missing")
    unknown = any(receipt["seconds"] is None for receipt in receipts if receipt is not None)
    if status.get("unknown_timing") is not unknown:
        raise ProtocolViolation("F24 saved evaluation timing status differs")
    intervals = read_json(root / f"{split.lower()}_activity.json")["intervals"]
    if not intervals or any(
        row.get("ended_at") is None or float(row["ended_at"]) <= float(row["started_at"])
        for row in intervals
    ):
        raise ProtocolViolation("F24 saved evaluation activity interval differs")
    wall = sum(float(row["ended_at"]) - float(row["started_at"]) for row in intervals)
    if abs(float(status["wall_seconds"]) - wall) > 0.001:
        raise ProtocolViolation("F24 saved evaluation wall time differs")
    return status


def calibration_estimates(root: Path) -> list[float]:
    status = read_json(root / "calibration_status.json")
    specs = verify_tasks(root, "CALIBRATION")
    if status.get("status") != "PASS" or status.get("complete") != 336:
        raise ProtocolViolation("F24 calibration inventory incomplete")
    if status.get("unknown_timing"):
        raise ProtocolViolation("F24 calibration timing is unknown")
    durations: dict[tuple[str, str], list[float]] = {}
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None or receipt["seconds"] is None:
            raise ProtocolViolation("F24 calibration receipt absent")
        durations.setdefault((spec["model_id"], spec["table_id"]), []).append(
            float(receipt["seconds"])
        )
    if len(durations) != 56 or any(len(rows) != 6 for rows in durations.values()):
        raise ProtocolViolation("F24 calibration cell coverage differs")
    first = float(status["wall_seconds"]) * 4704 / 336
    startup = 0.0
    events_path = root / "calibration_worker_events.json"
    if events_path.exists():
        events = read_json(events_path)["events"]
        startup = sum(
            float(row.get("load_seconds") or 0) for row in events if row["kind"] == "READY"
        )
    second = (
        sum(
            max(max(durations[("PARENT", table)]), max(durations[("s0B", table)]))
            for table in TABLE_ORDER
        )
        * 7
        * 24
        / 4
        + startup
    )
    third = 13_461.218173 * 4704 / 6144
    values = [first, second, third]
    if not all(math.isfinite(x) and x > 0 for x in values):
        raise ProtocolViolation("F24 calibration projections invalid")
    return values


def paired_gains(
    ranks: np.ndarray, first: np.ndarray
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    if ranks.shape != (7, 28, 24, 4) or first.shape != ranks.shape:
        raise ValueError("wrong F24 evaluation tensor shape")
    if (
        not np.isfinite(ranks).all()
        or not np.isin(ranks, (1, 2, 3, 4)).all()
        or not np.isin(first, (0, 1)).all()
    ):
        raise ValueError("invalid F24 rank or first-place tensor")
    comparisons = {
        "B_minus_A": ((1, 3, 5), (2, 4, 6)),
        "B_minus_PARENT": ((0, 0, 0), (2, 4, 6)),
        "A_minus_PARENT": ((0, 0, 0), (1, 3, 5)),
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
        raise ValueError("F24 control table identity differs")
    return all(
        row["rank"][1][0] >= -0.10 and row["first_place"][1][0] >= -0.03 for row in rows.values()
    )


def broad_retention(comparison: Mapping[str, Any]) -> bool:
    if set(comparison["tables"]) != set(TABLE_ORDER):
        raise ValueError("F24 retention table identity differs")
    return (
        controls_pass(comparison["controls"])
        and all(row["rank"][0] >= -0.10 for row in comparison["tables"].values())
        and comparison["macro_rank"][1][0] >= 0.0
    )


def evidence_label(
    status: str, ba: Mapping[str, Any], bp: Mapping[str, Any], ap: Mapping[str, Any]
) -> str:
    if status != "COMPLETE":
        return "NOT_ASSESSED"
    values = ba["replicate_primary"]
    if len(values) != 3:
        raise ValueError("F24 missing training replicate results")
    ba_primary = primary_pass(ba["primary_rank"])
    consistency = sum(value > 0 for value in values) >= 2 and all(
        value >= -0.10 for value in values
    )
    if (
        ba_primary
        and primary_pass(bp["primary_rank"])
        and consistency
        and controls_pass(ba["controls"])
        and broad_retention(bp)
    ):
        return "POOL_CURRICULUM_FOLLOWUP_CANDIDATE"
    if ba_primary:
        return "POOL_SIGNAL_WITH_RETENTION_GAPS"
    if primary_pass(ap["primary_rank"]) and broad_retention(ap):
        return "STANDARD_CONTINUATION_SIGNAL_ONLY"
    return "NO_SUPPORTED_IMPROVEMENT"


def summarize_complete(root: Path) -> dict[str, Any]:
    specs = verify_tasks(root, "EVALUATION")
    if len(specs) != 4704:
        raise ProtocolViolation("F24 complete evaluation task count differs")
    ranks = np.full((7, 28, 24, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    coverage = np.zeros_like(ranks, dtype=np.int8)
    for spec in specs:
        receipt = validated_shard(root, spec)
        if receipt is None:
            raise ProtocolViolation("F24 evaluation shard missing")
        record = read_json(shard_dir(root, spec) / "shard.json")
        m = EVAL_MODELS.index(spec["model_id"])
        t = TABLE_ORDER.index(spec["table_id"])
        seed = int(spec["seed_index"])
        for row in record["rows"]:
            seat = int(row["focal"])
            if coverage[m, t, seed, seat]:
                raise ProtocolViolation("F24 evaluation row duplicated")
            coverage[m, t, seed, seat] = 1
            ranks[m, t, seed, seat] = int(row["terminal_rank"])
            first[m, t, seed, seat] = int(row["first_place"])
    if not np.all(coverage == 1):
        raise ProtocolViolation("F24 evaluation tensor incomplete")
    rank_gains, first_gains = paired_gains(ranks, first)
    rng = np.random.default_rng(24024)
    rep_draws = rng.integers(0, 3, size=(10_000, 3))
    seed_draws = rng.integers(0, 24, size=(10_000, 24))
    group = [TABLE_ORDER.index(name) for name in PRIMARY_TABLES]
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
            "primary_rank": crossed_ci(rank, group, rep_draws, seed_draws),
            "primary_first_place": crossed_ci(first_gain, group, rep_draws, seed_draws),
            "replicate_primary": rank[:, group, :].mean(axis=(1, 2)).tolist(),
            "macro_rank": crossed_ci(rank, list(range(28)), rep_draws, seed_draws),
            "tables": tables,
            "controls": {key: tables[key] for key in CONTROL_TABLES},
            "original_mixed": {key: tables[key] for key in MIXED_TABLES},
        }
    absolute = {
        model: {
            table: {
                "mean_rank": float(ranks[m, t].mean()),
                "first_place_rate": float(first[m, t].mean()),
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
        "learning_evidence_status": evidence_label(
            "COMPLETE",
            comparisons["B_minus_A"],
            comparisons["B_minus_PARENT"],
            comparisons["A_minus_PARENT"],
        ),
        "promotion_status": "NOT_AUTHORIZED",
    }
