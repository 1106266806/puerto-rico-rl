"""Frozen F21 protocol, seed allocation, budgeting, identity and commit storage."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import multiprocessing as mp
import os
import shutil
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from typing import Any

from scripts.stage_f20 import atomic_json, file_sha256, progression_intersects

PROTOCOL = "stage_f21_role_exploration_v2"
PARENT_GLOBAL_STEPS = 1_300_000
TARGET_SAMPLES = 1_048_576
ROLLOUT_STEPS = 512
NUM_ENVS = 4
SAMPLES_PER_UPDATE = 2_048
UPDATES_PER_RUN = 512
SEGMENT_SAMPLES = 65_536
PILOT_SAMPLES = 16_384
RUN_IDS = ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
WAVES = (("r0A", "r0B", "r1A", "r1B"), ("r2A", "r2B"))
MILESTONES = (262_144, 524_288, 1_048_576)
TOTAL_SECONDS = 18 * 3600
FINALIZATION_SECONDS = 3600
MAX_UNIT_SECONDS = 900
SAFETY_FACTOR = 1.25
SEED_STRIDE = 1_000_003
SEED_SPECS = (
    tuple((f"TRAIN_r{i}", TARGET_SAMPLES + 4, SEED_STRIDE) for i in range(3))
    + tuple((f"PILOT_TRAIN_r{i}", PILOT_SAMPLES + 4, SEED_STRIDE) for i in range(3))
    + (("PILOT_EVAL", 6, 1), ("DEV", 12, 1), ("HOLDOUT", 96, 1), ("REPLAY", 16, 1))
)
EXPECTED_SHARDS = {"PILOT_EVAL": 156, "DEV": 1092, "HOLDOUT": 8736}

assert SAMPLES_PER_UPDATE == ROLLOUT_STEPS * NUM_ENVS
assert UPDATES_PER_RUN == TARGET_SAMPLES // SAMPLES_PER_UPDATE
assert TARGET_SAMPLES % SEGMENT_SAMPLES == 0
assert len(RUN_IDS) * TARGET_SAMPLES == 6_291_456


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def sha256_json(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(data).hexdigest().upper()


def allocate_seeds(
    historical_values: set[int],
    historical_progressions: Sequence[tuple[int, int, int]],
    *,
    start: int = 220_000_000,
) -> dict[str, dict[str, int]]:
    occupied = list(historical_progressions)
    occupied.extend((value, 1, 1) for value in historical_values)
    plan: dict[str, dict[str, int]] = {}
    for name, count, stride in SEED_SPECS:
        for candidate in range(start, start + 10_000):
            if candidate + stride * (count - 1) >= 2**63:
                raise ValueError("F21 seed exceeds signed 64-bit integer")
            proposed = (candidate, stride, count)
            if all(not progression_intersects(*proposed, *prior) for prior in occupied):
                occupied.append(proposed)
                plan[name] = {"base": candidate, "count": count, "stride": stride}
                break
        else:
            raise ValueError(f"F21 cannot isolate seed namespace {name}")
    return plan


@dataclass(frozen=True)
class FrozenBudget:
    train_finish: float
    dev_finish: float
    holdout_finish: float
    deadline: float
    estimated_train_seconds: float
    estimated_dev_seconds: float
    estimated_holdout_seconds: float


def freeze_budget(
    *,
    started_at: float,
    now: float,
    pilot_cycle_seconds: float,
    dev_seconds: float,
    holdout_seconds: float,
) -> FrozenBudget | None:
    values = (started_at, now, pilot_cycle_seconds, dev_seconds, holdout_seconds)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("nonfinite timing input")
    if now < started_at:
        raise ValueError("clock precedes manifest start")
    if min(pilot_cycle_seconds, dev_seconds, holdout_seconds) <= 0:
        raise ValueError("invalid pilot timing")
    deadline = started_at + TOTAL_SECONDS
    holdout_finish = deadline - FINALIZATION_SECONDS
    dev_finish = holdout_finish - SAFETY_FACTOR * holdout_seconds
    train_finish = dev_finish - SAFETY_FACTOR * dev_seconds
    train_seconds = pilot_cycle_seconds * TARGET_SAMPLES / PILOT_SAMPLES
    if now + SAFETY_FACTOR * train_seconds > train_finish:
        return None
    return FrozenBudget(
        train_finish,
        dev_finish,
        holdout_finish,
        deadline,
        train_seconds,
        dev_seconds,
        holdout_seconds,
    )


@dataclass(frozen=True)
class RecoveryIdentity:
    protocol: str
    run_kind: str
    run_id: str
    arm: str
    replicate: int
    target_samples: int
    schedule_target_samples: int
    training_seed: int
    started_at: float
    deadline_at: float
    source_manifest_hash: str
    input_manifest_hash: str
    seed_manifest_hash: str
    plan_hash: str

    def __post_init__(self) -> None:
        if self.protocol != PROTOCOL or self.run_kind not in {"PILOT", "FORMAL", "INSTRUMENT"}:
            raise ValueError("invalid F21 recovery kind/protocol")
        if self.run_id not in RUN_IDS or self.arm != self.run_id[-1]:
            raise ValueError("invalid F21 run/arm")
        if self.replicate != int(self.run_id[1]):
            raise ValueError("invalid F21 replicate")
        if self.schedule_target_samples != TARGET_SAMPLES:
            raise ValueError("invalid F21 annealing target")
        expected = TARGET_SAMPLES if self.run_kind == "FORMAL" else PILOT_SAMPLES
        if self.run_kind == "INSTRUMENT":
            expected = self.target_samples
        if (
            self.target_samples != expected
            or not 0 < expected <= TARGET_SAMPLES
            or expected % SAMPLES_PER_UPDATE
        ):
            raise ValueError("invalid F21 run target")
        if not all(
            (
                self.source_manifest_hash,
                self.input_manifest_hash,
                self.seed_manifest_hash,
                self.plan_hash,
            )
        ):
            raise ValueError("F21 recovery hash missing")


def validate_ready(ready: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    if ready.get("status") != "PASS" or ready.get("all_g1_pass") is not True:
        raise ValueError("READY is not PASS")
    if ready.get("missing") != []:
        raise ValueError("READY contains missing requirements")
    for key in (
        "protocol",
        "target_samples",
        "started_at",
        "deadline_at",
        "source_manifest_hash",
        "input_manifest_hash",
        "seed_manifest_hash",
        "frozen_plan_hash",
    ):
        if ready.get(key) != expected[key]:
            raise ValueError(f"READY identity mismatch: {key}")


@dataclass(frozen=True)
class UpdateLease:
    task_id: str
    run_id: str
    from_samples: int
    to_samples: int
    dispatched_at: float
    deadline_at: float


def make_update_lease(
    run_id: str, committed_samples: int, phase_finish: float, now: float
) -> UpdateLease:
    if run_id not in RUN_IDS or committed_samples < 0 or committed_samples % SAMPLES_PER_UPDATE:
        raise ValueError("invalid F21 update cursor")
    if now >= phase_finish:
        raise TimeoutError("training phase closed")
    to_samples = committed_samples + SAMPLES_PER_UPDATE
    return UpdateLease(
        f"train/{run_id}/{to_samples:09d}",
        run_id,
        committed_samples,
        to_samples,
        now,
        min(now + MAX_UNIT_SECONDS, phase_finish),
    )


def check_deadline(deadline_at: float) -> None:
    if time.time() >= deadline_at:
        raise TimeoutError("F21 unit deadline reached")


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class ProtocolViolation(ValueError):
    """A committed identity or worker message violates the frozen contract."""


class NeedsHandoff(RuntimeError):
    """An unexplained interruption or unit timeout must not be retried."""


class WorkerState(Enum):
    STARTING = auto()
    IDLE = auto()
    BUSY = auto()
    RETIRED = auto()


@dataclass(frozen=True)
class WorkerJob:
    task_id: str
    request: dict[str, Any]
    deadline_at: float


@dataclass
class WorkerSlot:
    index: int
    token: str
    process: Any
    connection: Any
    startup_deadline: float
    state: WorkerState = WorkerState.STARTING
    job: WorkerJob | None = None
    lease_token: str | None = None


class WorkerChannel:
    """Transport identity only; it never touches a policy or an RNG."""

    def __init__(self, connection: Any, token: str) -> None:
        self.connection = connection
        self.token = token
        self.lease_token: str | None = None

    def send(self, message: dict[str, Any]) -> None:
        self.connection.send(
            {**message, "worker_token": self.token, "lease_token": self.lease_token}
        )

    def recv(self) -> Any:
        message = self.connection.recv()
        if message == "STOP":
            return message
        if not isinstance(message, dict) or message.get("worker_token") != self.token:
            raise ProtocolViolation("worker command identity differs")
        self.lease_token = message["lease_token"]
        return message["request"]

    def close(self) -> None:
        self.connection.close()


def _worker_entry(connection: Any, target: Any, args: tuple[Any, ...], token: str) -> None:
    target(WorkerChannel(connection, token), *args)


def stop_owned_worker(slot: WorkerSlot) -> None:
    """Reap only the Process object created by this controller, with bounded waits."""
    process, connection = slot.process, slot.connection
    if process.is_alive():
        try:
            connection.send("STOP")
        except (BrokenPipeError, EOFError, OSError):
            pass
        process.join(timeout=0.2)
    if process.is_alive():
        process.terminate()
        process.join(timeout=2)
    if process.is_alive():
        process.kill()
        process.join(timeout=2)
    if process.is_alive():
        raise NeedsHandoff("owned worker could not be reaped")
    connection.close()
    slot.state = WorkerState.RETIRED


def consume_recovery(root: Path, key: str, worker_token: str) -> None:
    """Require externally recorded evidence, and persist the one-recovery allowance."""
    evidence_path = root / "external_interruptions.json"
    evidence = read_json(evidence_path).get(key, {}) if evidence_path.exists() else {}
    if (
        evidence.get("confirmed") is not True
        or evidence.get("worker_token") != worker_token
        or not evidence.get("reason")
    ):
        raise NeedsHandoff(f"unconfirmed worker interruption: {key}")
    path = root / "recovery_allowances.json"
    ledger = read_json(path) if path.exists() else {}
    if key in ledger:
        raise NeedsHandoff(f"recovery allowance exhausted: {key}")
    ledger[key] = {"worker_token": worker_token, "evidence": evidence, "consumed_at": time.time()}
    atomic_json(path, ledger)


def supervise_workers(
    *,
    root: Path,
    targets: list[tuple[Any, tuple[Any, ...]]],
    next_job: Callable[[int], WorkerJob | None],
    lookup_commit: Callable[[WorkerJob], dict[str, Any] | None],
    on_commit: Callable[[int, WorkerJob, dict[str, Any]], None],
    done: Callable[[], bool],
    phase_finish: float,
    recovery_keys: list[str],
    journal_path: Path,
    instrument: bool = False,
    startup_seconds: float = 300,
    instrument_tick: Callable[[list[WorkerSlot]], None] | None = None,
) -> dict[str, Any]:
    """Shared lifecycle; callers retain their own training/evaluation task semantics."""
    if not 1 <= len(targets) <= 4 or len(recovery_keys) != len(targets):
        raise ValueError("invalid worker inventory")
    if not instrument and (startup_seconds != 300 or instrument_tick is not None):
        raise ProtocolViolation("instrument fault hooks cannot enter a real experiment")
    journal = read_json(journal_path) if journal_path.exists() else {"events": []}
    events = journal["events"]
    context = mp.get_context("spawn")
    slots: list[WorkerSlot] = []
    settled: dict[str, tuple[WorkerJob, dict[str, Any]]] = {}
    requeued: dict[int, WorkerJob] = {}
    began = time.time()

    def event(kind: str, slot: WorkerSlot, **extra: Any) -> None:
        events.append(
            {"kind": kind, "at": time.time(), "worker": slot.token, "index": slot.index, **extra}
        )
        atomic_json(journal_path, journal)

    def spawn(index: int) -> WorkerSlot:
        check_deadline(phase_finish)
        parent, child = context.Pipe()
        target, args = targets[index]
        token = uuid.uuid4().hex
        process = context.Process(target=_worker_entry, args=(child, target, args, token))
        process.start()
        child.close()
        slot = WorkerSlot(
            index, token, process, parent, min(time.time() + startup_seconds, phase_finish)
        )
        event("SPAWN", slot, pid=process.pid)
        return slot

    def settle(slot: WorkerSlot, job: WorkerJob, receipt: dict[str, Any]) -> None:
        if receipt.get("task_id") != job.task_id or not receipt.get("sha256"):
            raise ProtocolViolation("committed task identity differs")
        assert slot.lease_token is not None
        previous = settled.get(slot.lease_token)
        if previous is not None:
            if previous[1] != receipt:
                raise ProtocolViolation("conflicting duplicate commit")
            return
        settled[slot.lease_token] = (job, receipt)
        on_commit(slot.index, job, receipt)
        event("COMMITTED", slot, task_id=job.task_id, lease_token=slot.lease_token)

    try:
        for index in range(len(targets)):
            slots.append(spawn(index))
        while not done():
            if instrument_tick is not None:
                instrument_tick(slots)
            for slot in list(slots):
                disconnected = False
                try:
                    message_available = slot.connection.poll()
                except (EOFError, OSError):
                    message_available = False
                    disconnected = True
                if message_available:
                    try:
                        message = slot.connection.recv()
                    except (EOFError, OSError):
                        disconnected = True
                    else:
                        if message.get("worker_token") != slot.token:
                            raise ProtocolViolation("worker response identity differs")
                        status = message.get("status")
                        if status == "READY":
                            if (
                                slot.state is not WorkerState.STARTING
                                or message.get("lease_token") is not None
                            ):
                                raise ProtocolViolation("unexpected READY")
                            slot.state = WorkerState.IDLE
                            event("READY", slot, load_seconds=message.get("load_seconds"))
                        elif status == "COMMITTED":
                            lease_token = message.get("lease_token")
                            old = settled.get(lease_token)
                            job = old[0] if old else slot.job
                            if job is None or (
                                old is None
                                and (
                                    slot.state is not WorkerState.BUSY
                                    or lease_token != slot.lease_token
                                )
                            ):
                                raise ProtocolViolation("ACK has no matching lease")
                            committed = old[1] if old else lookup_commit(job)
                            ack = message.get("ack", message)
                            if committed is None or any(
                                ack.get(k) != committed.get(k) for k in ("task_id", "sha256")
                            ):
                                raise ProtocolViolation("ACK differs from committed artifact")
                            if old is None:
                                settle(slot, job, committed)
                                slot.job = None
                                slot.state = WorkerState.IDLE
                        elif status == "ERROR":
                            if message.get("error_type") == "TimeoutError":
                                disconnected = True
                            else:
                                raise ProtocolViolation(
                                    f"worker failed: {message.get('error')}\n"
                                    f"{message.get('traceback')}"
                                )
                        else:
                            raise ProtocolViolation("unknown worker response")
                now = time.time()
                timed = (
                    now >= (slot.job.deadline_at if slot.job else slot.startup_deadline)
                    if slot.state in {WorkerState.STARTING, WorkerState.BUSY}
                    else False
                )
                if disconnected or timed or not slot.process.is_alive():
                    job = slot.job
                    stop_owned_worker(slot)
                    event("RETIRED", slot, task_id=job.task_id if job else None)
                    if job is not None:
                        committed = lookup_commit(job)
                        if committed is not None:
                            settle(slot, job, committed)
                        else:
                            requeued[slot.index] = job
                    if now >= phase_finish:
                        raise TimeoutError("phase deadline reached")
                    if timed:
                        raise NeedsHandoff("UNIT_TIMEOUT" if job else "WORKER_STARTUP_TIMEOUT")
                    if not done():
                        consume_recovery(root, recovery_keys[slot.index], slot.token)
                        slots[slot.index] = spawn(slot.index)
                    continue
                if slot.state is WorkerState.IDLE and not done():
                    job = requeued.pop(slot.index, None)
                    if job is not None:
                        request = dict(job.request)
                        deadline = min(time.time() + MAX_UNIT_SECONDS, phase_finish)
                        if request.get("op") == "UPDATE":
                            request["lease"] = {
                                **request["lease"],
                                "dispatched_at": time.time(),
                                "deadline_at": deadline,
                            }
                        elif request.get("op") == "EVAL":
                            request["deadline"] = deadline
                        job = WorkerJob(job.task_id, request, deadline)
                    else:
                        job = next_job(slot.index)
                    if job is not None:
                        check_deadline(min(job.deadline_at, phase_finish))
                        slot.job = job
                        slot.lease_token = uuid.uuid4().hex
                        slot.state = WorkerState.BUSY
                        event(
                            "DISPATCH",
                            slot,
                            task_id=job.task_id,
                            lease_token=slot.lease_token,
                            deadline_at=job.deadline_at,
                        )
                        slot.connection.send(
                            {
                                "request": job.request,
                                "worker_token": slot.token,
                                "lease_token": slot.lease_token,
                            }
                        )
            if not done():
                check_deadline(phase_finish)
                time.sleep(0.02)
    finally:
        for slot in slots:
            if slot.state is not WorkerState.RETIRED:
                stop_owned_worker(slot)
                event("RETIRED", slot)
        events.append({"kind": "CONTROLLER_INTERVAL", "started_at": began, "ended_at": time.time()})
        atomic_json(journal_path, journal)
    return {"completed_this_controller": len(settled), "wall_seconds": time.time() - began}


class GenerationStore:
    """A generation is committed only when latest.json names and hashes it."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        self.run_dir = run_dir
        self.identity = identity
        self.identity_hash = sha256_json(dataclasses.asdict(identity))

    @property
    def pointer_path(self) -> Path:
        return self.run_dir / "latest.json"

    def generation_path(self, update_count: int) -> Path:
        if update_count <= 0:
            raise ValueError("invalid generation count")
        return self.run_dir / "checkpoints" / f"update_{update_count:06d}.pt"

    def safe_path(self, relative: str) -> Path:
        path = (self.run_dir / relative).resolve()
        if not path.is_relative_to(self.run_dir.resolve()):
            raise ProtocolViolation("checkpoint path escapes run directory")
        return path

    def pointer(self) -> dict[str, Any] | None:
        if not self.pointer_path.exists():
            return None
        value = read_json(self.pointer_path)
        if value.get("identity_hash") != self.identity_hash:
            raise ValueError("F21 pointer identity mismatch")
        for key in ("current", "previous"):
            item = value.get(key)
            if item is None:
                continue
            path = self.safe_path(str(item["relative_path"]))
            if not path.is_file() or file_sha256(path) != item["sha256"]:
                raise ValueError(f"F21 committed {key} generation damaged")
        return value

    def committed_samples(self) -> int:
        pointer = self.pointer()
        return 0 if pointer is None else int(pointer["current"]["added_samples"])

    def committed_checkpoint(self) -> Path | None:
        pointer = self.pointer()
        return None if pointer is None else self.run_dir / pointer["current"]["relative_path"]

    def commit_pointer(self, generation: Path, receipt: Mapping[str, Any]) -> None:
        existing = self.pointer()
        relative = generation.relative_to(self.run_dir).as_posix()
        current = {
            "relative_path": relative,
            "sha256": file_sha256(generation),
            "added_samples": int(receipt["added_samples"]),
            "update_count": int(receipt["update_count"]),
            "task_id": str(receipt["task_id"]),
        }
        previous = None if existing is None else existing["current"]
        if existing is not None:
            old = existing["current"]
            if int(old["update_count"]) == current["update_count"]:
                if old != current:
                    raise ValueError("F21 same update has different checkpoint")
                return
            if int(old["update_count"]) + 1 != current["update_count"]:
                raise ValueError("F21 nonsequential update commit")
        atomic_json(
            self.pointer_path,
            {"identity_hash": self.identity_hash, "current": current, "previous": previous},
        )

    def receipt_path(self, count: int) -> Path:
        return self.run_dir / "receipts" / f"update_{count:06d}.json"

    def reconcile(self) -> dict[str, Any] | None:
        """Rebuild derived files before allowing a further update or pruning."""
        from puerto_rico.rl.ppo import require_torch

        pointer = self.pointer()
        if pointer is None:
            return None
        current = pointer["current"]
        payload = require_torch().load(
            self.safe_path(current["relative_path"]), map_location="cpu", weights_only=False
        )
        receipt = payload["stage_f21_state"]["commit_receipt"]
        validate_checkpoint_readback(payload, payload, self, receipt)
        for key in ("added_samples", "update_count", "task_id"):
            if receipt[key] != current[key]:
                raise ProtocolViolation("pointer and payload receipt differ")
        self.ensure_milestone()
        expected = {
            **receipt,
            "sha256": current["sha256"],
            "checkpoint_seconds": None,
            "reconstructed": True,
        }
        path = self.receipt_path(current["update_count"])
        if path.exists():
            actual = read_json(path)
            if any(
                actual.get(key) != value
                for key, value in expected.items()
                if key not in {"checkpoint_seconds", "reconstructed"}
            ):
                raise ProtocolViolation("stored receipt differs from checkpoint")
        else:
            atomic_json(path, expected)
        self.rebuild_progress()
        return read_json(path)

    def ensure_milestone(self) -> None:
        pointer = self.pointer()
        if pointer is None:
            return
        current = pointer["current"]
        count = int(current["added_samples"])
        required = (
            MILESTONES
            if self.identity.run_kind == "FORMAL"
            else ((self.identity.target_samples,) if self.identity.run_kind == "INSTRUMENT" else ())
        )
        if count not in required:
            return
        target = self.run_dir / f"milestone_{count:09d}.pt"
        if target.exists():
            if file_sha256(target) != current["sha256"]:
                raise ValueError("F21 immutable milestone differs")
            return
        source = self.run_dir / current["relative_path"]
        temporary = target.with_suffix(".pt.tmp")
        shutil.copyfile(source, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if file_sha256(temporary) != current["sha256"]:
            raise ValueError("F21 milestone copy differs")
        os.replace(temporary, target)

    def rebuild_progress(self) -> None:
        pointer = self.pointer()
        if pointer is None:
            return
        current = pointer["current"]
        old = (
            read_json(self.run_dir / "progress.json")
            if (self.run_dir / "progress.json").exists()
            else None
        )
        mismatch = old is not None and int(old.get("added_samples", -1)) > int(
            current["added_samples"]
        )
        atomic_json(
            self.run_dir / "progress.json",
            {
                **current,
                "identity_hash": self.identity_hash,
                "corrected_old_progress_ahead": mismatch,
            },
        )

    def prune_old(self) -> None:
        pointer = self.pointer()
        if pointer is None:
            return
        keep = {item["relative_path"] for item in (pointer["current"], pointer["previous"]) if item}
        for path in (self.run_dir / "checkpoints").glob("update_*.pt"):
            if path.relative_to(self.run_dir).as_posix() not in keep:
                self.safe_path(path.relative_to(self.run_dir).as_posix())
                count = int(path.stem.split("_")[-1])
                receipt_path = self.receipt_path(count)
                if not receipt_path.exists():
                    raise ProtocolViolation("cannot prune generation without receipt")
                if read_json(receipt_path).get("sha256") != file_sha256(path):
                    raise ProtocolViolation("cannot prune generation with conflicting receipt")
                samples = count * SAMPLES_PER_UPDATE
                required = (
                    MILESTONES
                    if self.identity.run_kind == "FORMAL"
                    else (
                        (self.identity.target_samples,)
                        if self.identity.run_kind == "INSTRUMENT"
                        else ()
                    )
                )
                if samples in required:
                    milestone = self.run_dir / f"milestone_{samples:09d}.pt"
                    if not milestone.exists() or file_sha256(milestone) != file_sha256(path):
                        raise ProtocolViolation("cannot prune required milestone")
                path.unlink()

    def quarantine_uncommitted(self, generation: Path) -> None:
        """Preserve an orphan generation without treating it as committed work."""
        if not generation.exists():
            return
        pointer = self.pointer()
        relative = generation.relative_to(self.run_dir).as_posix()
        if pointer is not None and any(
            item is not None and item["relative_path"] == relative
            for item in (pointer["current"], pointer["previous"])
        ):
            raise ValueError("F21 generation is already committed")
        quarantine = self.run_dir / "quarantine"
        quarantine.mkdir(parents=True, exist_ok=True)
        destination = quarantine / f"{generation.stem}_{file_sha256(generation)[:16]}.pt"
        if destination.exists():
            if file_sha256(destination) != file_sha256(generation):
                raise ValueError("F21 quarantine collision")
            generation.unlink()
        else:
            os.replace(generation, destination)
        atomic_json(
            quarantine / f"{generation.stem}.json",
            {
                "source": relative,
                "preserved_path": str(destination),
                "sha256": file_sha256(destination),
                "reason": "pointer_uncommitted",
            },
        )


def validate_checkpoint_readback(
    original: Mapping[str, Any],
    restored: Mapping[str, Any],
    store: GenerationStore,
    receipt: Mapping[str, Any],
) -> None:
    from puerto_rico.rl.ppo import require_torch
    from scripts.train_stage_f20 import _digest

    torch = require_torch()
    state = restored.get("stage_f21_state")
    if not isinstance(state, Mapping):
        raise ValueError("F21 checkpoint lacks stage state")
    if state.get("recovery_identity") != dataclasses.asdict(store.identity):
        raise ValueError("F21 checkpoint readback identity differs")
    count = int(receipt["update_count"])
    samples = int(receipt["added_samples"])
    if (
        int(state.get("added_samples", -1)) != samples
        or int(state.get("added_updates", -1)) != count
        or int(restored.get("global_env_steps", -1)) != PARENT_GLOBAL_STEPS + samples
        or int(restored.get("update_count", -1))
        != int(state.get("parent_update_count", -1)) + count
        or samples != count * SAMPLES_PER_UPDATE
        or not 0 < samples <= store.identity.target_samples
    ):
        raise ValueError("F21 checkpoint readback counters differ")
    collector = state.get("collector_state")
    if (
        not isinstance(collector, Mapping)
        or "rng_state" not in collector
        or len(collector.get("lanes", ())) != NUM_ENVS
        or len(state.get("opponents", ())) != NUM_ENVS
        or not isinstance(state.get("telemetry"), Mapping)
    ):
        raise ValueError("F21 checkpoint readback collector/RNG/opponents differ")
    if not isinstance(restored.get("model_state"), Mapping) or not isinstance(
        restored.get("optimizer_state"), Mapping
    ):
        raise ValueError("F21 checkpoint readback model/Adam missing")

    def finite(value: Any) -> None:
        if isinstance(value, torch.Tensor):
            if not torch.isfinite(value).all():
                raise FloatingPointError("F21 checkpoint tensor nonfinite")
        elif isinstance(value, float):
            if not math.isfinite(value):
                raise FloatingPointError("F21 checkpoint metric nonfinite")
        elif isinstance(value, Mapping):
            for child in value.values():
                finite(child)
        elif isinstance(value, (tuple, list)):
            for child in value:
                finite(child)

    for key in ("model_state", "optimizer_state"):
        finite(restored[key])
    finite(state["telemetry"])
    if "last_update" in state:
        finite(state["last_update"])
    if _digest(original) != _digest(restored):
        raise ValueError("F21 checkpoint readback content differs")


def commit_update(
    store: GenerationStore, payload: dict[str, Any], receipt: Mapping[str, Any], deadline: float
) -> Path:
    """Write, read back and hash before the pointer is atomically advanced."""
    from puerto_rico.rl.ppo import require_torch

    torch = require_torch()
    count = int(receipt["update_count"])
    payload["stage_f21_state"]["commit_receipt"] = dict(receipt)
    generation = store.generation_path(count)
    if generation.exists():
        store.quarantine_uncommitted(generation)
    temporary = generation.with_suffix(".pt.tmp")
    generation.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, temporary)
    with temporary.open("r+b") as stream:
        os.fsync(stream.fileno())
    restored = torch.load(temporary, map_location="cpu", weights_only=False)
    validate_checkpoint_readback(payload, restored, store, receipt)
    check_deadline(deadline)
    os.replace(temporary, generation)
    check_deadline(deadline)
    store.commit_pointer(generation, receipt)
    store.reconcile()
    store.prune_old()
    return generation
