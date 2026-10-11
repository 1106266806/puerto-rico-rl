"""Four-seat visible-state collection using the shared authenticated lifecycle."""

from __future__ import annotations

import os
import time
import traceback
from pathlib import Path
from typing import Any

from scripts.f32_rehearsal import (
    BANK_COUNTS,
    assemble_bank,
    bank_directory,
    collect_bank_shard,
    validated_bank_shard,
)
from scripts.stage_f21 import ProtocolViolation, WorkerJob, supervise_workers


def bank_worker(channel: Any, root_text: str) -> None:
    from puerto_rico.rl.ppo import configure_torch_threads
    from scripts import train_stage_f32 as runner

    try:
        root = Path(root_text)
        configure_torch_threads(1)
        runner.register_process(root, os.getpid(), "bank_worker")
        channel.send({"status": "READY", "load_seconds": 0.001})
        while True:
            request = channel.recv()
            if request == "STOP":
                return
            if not isinstance(request, dict) or request.get("op") != "BANK":
                raise ProtocolViolation("unexpected bank worker request")
            ack = collect_bank_shard(
                root,
                request["split"],
                request["replicate"],
                request["table"],
                request["index"],
                request["deadline_at"],
                request,
            )
            channel.send({"status": "COMMITTED", "ack": ack})
    except BaseException as error:
        channel.send(
            {
                "status": "ERROR",
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
            }
        )
    finally:
        channel.close()


def run_collection(
    root: Path, splits: tuple[str, ...], workers: int, deadline: float
) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner
    from scripts.evaluate_stage_f32 import RETENTION_TABLES

    if workers != 4 or any(split not in BANK_COUNTS for split in splits):
        raise ValueError("invalid collection request")
    instrument = runner.validate_manifest(root)["run_kind"] == "INSTRUMENT"
    if instrument != (splits == ("INSTRUMENT",)):
        raise ProtocolViolation("instrument/production bank split differs")
    tasks = [
        (split, i, table, seed)
        for split in splits
        for i in range(5)
        for table in RETENTION_TABLES
        for seed in range(BANK_COUNTS[split])
    ]
    completed = set()
    pending = []
    for item in tasks:
        split, i, table, seed = item
        path = bank_directory(root, split, i) / "shards" / table / f"{seed:03d}" / "commit.json"
        if path.exists():
            validated_bank_shard(root, *item)
            completed.add(item)
        else:
            pending.append(item)
    queue = iter(pending)
    inflight: set[str] = set()
    closed = False
    runner.mark_phase(root, "BANK_COLLECTION")

    def next_job(_slot: int) -> WorkerJob | None:
        nonlocal closed
        now = time.time()
        if runner.pause_requested(root) or now >= min(
            deadline - 900, runner.active_window(root)["dispatch_stop_at"]
        ):
            closed = True
            return None
        item = next(queue, None)
        if item is None:
            return None
        split, i, table, seed = item
        task = f"bank/{split}/s{i}/{table}/{seed:03d}"
        stop = min(deadline, now + 900)
        request = {
            "op": "BANK",
            "task_id": task,
            "split": split,
            "replicate": i,
            "table": table,
            "index": seed,
            "deadline_at": stop,
            "dispatched_at": now,
            "window_id": runner.active_window(root)["window_id"],
            "window_hash": runner.window_hash(root),
        }
        inflight.add(task)
        return WorkerJob(task, request, stop)

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        r = job.request
        path = (
            bank_directory(root, r["split"], r["replicate"])
            / "shards"
            / r["table"]
            / f"{r['index']:03d}"
            / "commit.json"
        )
        return (
            validated_bank_shard(root, r["split"], r["replicate"], r["table"], r["index"])
            if path.exists()
            else None
        )

    def on_commit(_slot: int, job: WorkerJob, _receipt: dict[str, Any]) -> None:
        r = job.request
        completed.add((r["split"], r["replicate"], r["table"], r["index"]))
        inflight.remove(job.task_id)
        runner.atomic_json(
            root / "bank_progress.json",
            {"complete": len(completed), "total": len(tasks), "at": time.time()},
        )

    def done() -> bool:
        return len(completed) == len(tasks) or (closed and not inflight)

    if not done():
        supervise_workers(
            root=root,
            targets=[(bank_worker, (str(root),)) for _ in range(workers)],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=on_commit,
            done=done,
            phase_finish=deadline,
            recovery_keys=[f"bank/{i}" for i in range(workers)],
            journal_path=root / "bank_worker_events.json",
            instrument=instrument,
        )
    if len(completed) != len(tasks):
        raise runner.WindowPause("bank collection safely drained")
    banks = {
        f"{split}_s{i}": assemble_bank(root, split, i, deadline)
        for split in splits
        for i in range(5)
    }
    value = {"status": "PASS", "banks": banks, "games": sum(row["games"] for row in banks.values())}
    runner.write_once(
        root / ("instrument_banks.json" if instrument else "production_banks.json"), value
    )
    return value
