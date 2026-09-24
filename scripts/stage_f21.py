"""Frozen F21 protocol, seed allocation, budgeting, identity and commit storage."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import shutil
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.stage_f20 import atomic_json, file_sha256, progression_intersects

PROTOCOL = "stage_f21_role_exploration_v1"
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
        if self.target_samples != (TARGET_SAMPLES if self.run_kind == "FORMAL" else PILOT_SAMPLES):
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
            path = self.run_dir / str(item["relative_path"])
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

    def ensure_milestone(self) -> None:
        pointer = self.pointer()
        if pointer is None:
            return
        current = pointer["current"]
        count = int(current["added_samples"])
        if self.identity.run_kind != "FORMAL" or count not in MILESTONES:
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
    store.ensure_milestone()
    store.rebuild_progress()
    store.prune_old()
    return generation
