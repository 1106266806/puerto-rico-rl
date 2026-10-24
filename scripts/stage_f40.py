"""F34 identities and the established transaction save/reconcile implementation."""

from __future__ import annotations

import dataclasses
import math
import os
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f40_update import F40PPOUpdater as F40PPOUpdater
from scripts.f40_update import validate_update_metrics as validate_update_metrics
from scripts.stage_f21 import ProtocolViolation, sha256_json
from scripts.stage_f25 import validate_core_config as validate_core_config
from scripts.stage_f39_f41 import (
    INITIAL_UPDATES,
    INSTRUMENT_BASE,
    INSTRUMENT_COUNT,
    LEARNING_RATE,
    OPTIMIZER_TRANSITION,
    PARENT_GLOBAL_STEPS,
    PARENT_SHA256,
    PILOT_SAMPLES,
    PROTOCOL,
    RUN_IDS,
    RUN_SPEC,
    SAMPLES_PER_UPDATE,
    SEED_STRIDE,
    SEGMENT_SAMPLES,
    START_SHA,
    TARGET_SAMPLES,
    TEACHER_GLOBAL_STEPS,
    TEACHER_UPDATES,
    WAVES,
    WINDOW_SECONDS,
    config_for_model,
    curriculum,
    curriculum_identity,
    execution_window,
    experiment_spec,
    objective,
    phase_schedule,
    validate_distribution,
)


@dataclass(frozen=True)
class RecoveryIdentity:
    protocol: str
    run_kind: str
    run_id: str
    arm: str
    replicate: int
    parent_checkpoint_sha256: str
    parent_global_steps: int
    parent_update_count: int
    target_samples: int
    training_seed: int
    curriculum_hash: str
    started_at: float
    manifest_hash: str
    source_hash: str
    input_hash: str
    seed_hash: str
    plan_hash: str
    learning_rate: float
    effective_config_hash: str
    optimizer_transition: str
    objective_config_hash: str
    reference_checkpoint_sha256: str
    reference_config_hash: str
    uniform_anchor_beta: float
    numpy_version: str

    def validate(self) -> None:
        spec = RUN_SPEC.get(self.run_id)
        if (
            not spec
            or self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
        ):
            raise ProtocolViolation("invalid F34 recovery identity")
        if (self.arm, self.replicate) != (spec["arm"], spec["replicate"]):
            raise ProtocolViolation("F34 arm/replicate differs")
        if (
            self.parent_checkpoint_sha256 != PARENT_SHA256
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count != INITIAL_UPDATES
            or self.reference_checkpoint_sha256 != PARENT_SHA256
        ):
            raise ProtocolViolation("F34 F21 model/Adam/teacher identity differs")
        if (
            self.uniform_anchor_beta != (0.10 if self.arm == "C" else 0.20)
            or self.learning_rate != LEARNING_RATE
            or self.optimizer_transition != OPTIMIZER_TRANSITION
            or self.numpy_version != np.__version__
            or type(self.training_seed) is not int
            or self.training_seed < 0
            or not math.isfinite(self.started_at)
        ):
            raise ProtocolViolation("F34 optimizer/runtime/seed differs")
        target = {"PILOT": PILOT_SAMPLES, "FORMAL": TARGET_SAMPLES}.get(self.run_kind)
        if (
            self.target_samples <= 0
            or self.target_samples % 2048
            or (target is not None and target != self.target_samples)
        ):
            raise ProtocolViolation("F34 target differs")
        if self.curriculum_hash != sha256_json(
            curriculum_identity(self.arm)
        ) or self.objective_config_hash != sha256_json(objective(self.arm)):
            raise ProtocolViolation("F34 objective/curriculum differs")
        for value in (
            self.manifest_hash,
            self.source_hash,
            self.input_hash,
            self.seed_hash,
            self.plan_hash,
            self.effective_config_hash,
            self.reference_config_hash,
        ):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ProtocolViolation("invalid F34 hash")


def next_barrier(target: int, cursors: Mapping[str, int], levels: list[int]) -> int | None:
    if (
        target != TARGET_SAMPLES
        or set(cursors) != set(RUN_IDS)
        or levels
        != list(range(SEGMENT_SAMPLES, (len(levels) + 1) * SEGMENT_SAMPLES, SEGMENT_SAMPLES))
    ):
        raise ProtocolViolation("F34 barrier identity/prefix differs")
    floor = levels[-1] if levels else 0
    ceiling = min(target, floor + SEGMENT_SAMPLES)
    if floor > target or any(
        type(v) is not int or v % 2048 or not floor <= v <= ceiling for v in cursors.values()
    ):
        raise ProtocolViolation("F34 route crossed incomplete six-route barrier")
    return None if floor == target else ceiling


def budget_estimate(cycle: float, estimates: list[float]) -> dict[str, Any]:
    if cycle <= 0 or not estimates or not np.isfinite([cycle, *estimates]).all():
        raise ProtocolViolation("invalid calibration timing")
    return {
        "estimated_train_seconds": cycle * 16,
        "estimated_evaluation_seconds": max(estimates),
        "safety_factor": 1.25,
        "formal_multiplier": 16,
    }


class BaseGenerationStore:
    """Commit and reconcile F24 checkpoints using a single latest.json pointer."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        from scripts.stage_f21 import sha256_json

        identity.validate()
        self.run_dir = run_dir
        self.identity = identity
        self.identity_hash = sha256_json(dataclasses.asdict(identity))

    def _inside(self, relative: str) -> Path:
        path = (self.run_dir / relative).resolve()
        if not path.is_relative_to(self.run_dir.resolve()):
            raise ValueError("F24 checkpoint path escapes run directory")
        return path

    def generation_path(self, update: int) -> Path:
        if not 0 < update <= self.identity.target_samples // SAMPLES_PER_UPDATE:
            raise ValueError("F24 generation update outside target")
        return self._inside(f"checkpoints/update_{update:06d}.pt")

    def receipt_path(self, update: int) -> Path:
        return self._inside(f"receipts/update_{update:06d}.json")

    def pointer(self) -> dict[str, Any] | None:
        from scripts.stage_f20 import file_sha256
        from scripts.stage_f21 import read_json

        path = self.run_dir / "latest.json"
        if not path.exists():
            return None
        value = read_json(path)
        if value.get("identity_hash") != self.identity_hash:
            raise ValueError("F24 pointer identity differs")
        for name in ("current", "previous"):
            item = value.get(name)
            if item is None:
                continue
            file = self._inside(str(item["relative_path"]))
            if not file.is_file() or file_sha256(file) != item["sha256"]:
                raise ValueError(f"F24 committed {name} generation damaged")
        current = value.get("current")
        if not isinstance(current, dict):
            raise ValueError("F24 pointer has no current generation")
        previous = value.get("previous")
        if previous is not None and int(previous["update_count"]) + 1 != int(
            current["update_count"]
        ):
            raise ValueError("F24 pointer generations are not consecutive")
        return value

    def committed_samples(self) -> int:
        pointer = self.pointer()
        return 0 if pointer is None else int(pointer["current"]["added_samples"])

    def committed_checkpoint(self) -> Path | None:
        pointer = self.pointer()
        return None if pointer is None else self._inside(pointer["current"]["relative_path"])

    def _validate_payload(self, original: dict[str, Any], restored: dict[str, Any]) -> None:
        from puerto_rico.rl.ppo import require_torch
        from scripts.train_stage_f20 import _digest

        stage = restored.get("stage_f24_state")
        if not isinstance(stage, dict) or stage.get("recovery_identity") != dataclasses.asdict(
            self.identity
        ):
            raise ValueError("F24 checkpoint stage/identity differs")
        receipt = stage.get("commit_receipt")
        if not isinstance(receipt, dict):
            raise ValueError("F24 checkpoint commit receipt missing")
        update = int(receipt["update_count"])
        samples = int(receipt["added_samples"])
        if (
            samples != update * SAMPLES_PER_UPDATE
            or not 0 < samples <= self.identity.target_samples
            or int(stage.get("added_samples", -1)) != samples
            or int(stage.get("added_updates", -1)) != update
            or int(restored.get("global_env_steps", -1)) != PARENT_GLOBAL_STEPS + samples
            or int(restored.get("update_count", -1)) != self.identity.parent_update_count + update
        ):
            raise ValueError("F24 checkpoint counters differ")
        collector = stage.get("collector_state")
        if (
            not isinstance(collector, dict)
            or "rng_state" not in collector
            or len(collector.get("lanes", ())) != 4
            or len(stage.get("opponents", ())) != 4
            or collector.get("distribution", {}).get("total_samples") != samples
            or not isinstance(stage.get("telemetry"), dict)
        ):
            raise ValueError("F24 checkpoint collector/opponents/RNG differs")
        torch = require_torch()

        def finite(value: Any) -> None:
            if isinstance(value, torch.Tensor):
                if not torch.isfinite(value).all():
                    raise FloatingPointError("F24 checkpoint tensor nonfinite")
            elif isinstance(value, float):
                if not math.isfinite(value):
                    raise FloatingPointError("F24 checkpoint metric nonfinite")
            elif isinstance(value, Mapping):
                for child in value.values():
                    finite(child)
            elif isinstance(value, (tuple, list)):
                for child in value:
                    finite(child)

        for key in ("model_state", "optimizer_state"):
            if not isinstance(restored.get(key), Mapping):
                raise ValueError(f"F24 checkpoint missing {key}")
            finite(restored[key])
        finite(stage["telemetry"])
        finite(stage.get("last_update", {}))
        if _digest(original) != _digest(restored):
            raise ValueError("F24 checkpoint readback content differs")

    def _quarantine(self, generation: Path) -> None:
        from scripts.stage_f20 import atomic_json, file_sha256

        if not generation.exists():
            return
        pointer = self.pointer()
        relative = generation.relative_to(self.run_dir).as_posix()
        if pointer is not None and any(
            item is not None and item["relative_path"] == relative
            for item in (pointer["current"], pointer["previous"])
        ):
            raise ValueError("F24 generation already committed")
        quarantine = self.run_dir / "quarantine"
        quarantine.mkdir(parents=True, exist_ok=True)
        digest = file_sha256(generation)
        destination = quarantine / f"{generation.stem}_{digest[:16]}.pt"
        if destination.exists():
            if file_sha256(destination) != digest:
                raise ValueError("F24 quarantine collision")
            generation.unlink()
        else:
            os.replace(generation, destination)
        atomic_json(
            quarantine / f"{generation.stem}.json",
            {"source": relative, "path": str(destination), "sha256": digest},
        )

    def _ensure_milestone(self, pointer: dict[str, Any]) -> None:
        from scripts.stage_f20 import file_sha256

        current = pointer["current"]
        samples = int(current["added_samples"])
        if self.identity.run_kind != "FORMAL" or samples not in (
            self.identity.target_samples // 2,
            self.identity.target_samples,
        ):
            return
        target = self._inside(f"milestone_{samples:09d}.pt")
        if target.exists():
            if file_sha256(target) != current["sha256"]:
                raise ValueError("F24 immutable milestone differs")
            return
        source = self._inside(current["relative_path"])
        temporary = target.with_suffix(".pt.tmp")
        shutil.copyfile(source, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if file_sha256(temporary) != current["sha256"]:
            raise ValueError("F24 milestone copy hash differs")
        os.replace(temporary, target)

    def reconcile(self) -> dict[str, Any] | None:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import atomic_json
        from scripts.stage_f21 import read_json

        pointer = self.pointer()
        if pointer is None:
            return None
        current = pointer["current"]
        payload = require_torch().load(
            self._inside(current["relative_path"]), map_location="cpu", weights_only=False
        )
        self._validate_payload(payload, payload)
        receipt = payload["stage_f24_state"]["commit_receipt"]
        if any(
            receipt.get(key) != current.get(key)
            for key in ("task_id", "added_samples", "update_count")
        ):
            raise ValueError("F24 pointer and payload receipt differ")
        self._ensure_milestone(pointer)
        expected = {
            **receipt,
            "sha256": current["sha256"],
            "checkpoint_seconds": None,
            "reconstructed": True,
        }
        path = self.receipt_path(int(current["update_count"]))
        if path.exists():
            actual = read_json(path)
            if any(
                actual.get(key) != value
                for key, value in expected.items()
                if key not in {"checkpoint_seconds", "reconstructed"}
            ):
                raise ValueError("F24 receipt and committed checkpoint differ")
        else:
            atomic_json(path, expected)
        progress_path = self.run_dir / "progress.json"
        old = read_json(progress_path) if progress_path.exists() else None
        atomic_json(
            progress_path,
            {
                **current,
                "identity_hash": self.identity_hash,
                "corrected_old_progress_ahead": (
                    old is not None
                    and int(old.get("added_samples", -1)) > int(current["added_samples"])
                ),
            },
        )
        return read_json(path)

    def _prune(self) -> None:
        from scripts.stage_f20 import file_sha256
        from scripts.stage_f21 import read_json

        pointer = self.pointer()
        if pointer is None:
            return
        keep = {item["relative_path"] for item in (pointer["current"], pointer["previous"]) if item}
        for path in (self.run_dir / "checkpoints").glob("update_*.pt"):
            relative = path.relative_to(self.run_dir).as_posix()
            self._inside(relative)
            if relative in keep:
                continue
            update = int(path.stem.removeprefix("update_"))
            receipt_path = self.receipt_path(update)
            if not receipt_path.exists() or read_json(receipt_path).get("sha256") != file_sha256(
                path
            ):
                raise ValueError("F24 cannot prune generation without matching receipt")
            samples = update * SAMPLES_PER_UPDATE
            if self.identity.run_kind == "FORMAL" and samples in (
                self.identity.target_samples // 2,
                self.identity.target_samples,
            ):
                milestone = self._inside(f"milestone_{samples:09d}.pt")
                if not milestone.exists() or file_sha256(milestone) != file_sha256(path):
                    raise ValueError("F24 required milestone missing before prune")
            path.unlink()

    def commit(
        self,
        payload: dict[str, Any],
        receipt: dict[str, Any],
        deadline: float,
        *,
        commit_guard: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import atomic_json, file_sha256
        from scripts.stage_f21 import check_deadline

        torch = require_torch()
        update = int(receipt["update_count"])
        payload["stage_f24_state"]["commit_receipt"] = dict(receipt)
        generation = self.generation_path(update)
        self._quarantine(generation)
        generation.parent.mkdir(parents=True, exist_ok=True)
        temporary = generation.with_suffix(".pt.tmp")
        self._quarantine(temporary)
        started = time.perf_counter()
        torch.save(payload, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        restored = torch.load(temporary, map_location="cpu", weights_only=False)
        self._validate_payload(payload, restored)
        digest = file_sha256(temporary)
        check_deadline(deadline)
        if commit_guard is not None:
            commit_guard()
        os.replace(temporary, generation)
        check_deadline(deadline)

        prior = self.pointer()
        current = {
            "relative_path": generation.relative_to(self.run_dir).as_posix(),
            "sha256": digest,
            "task_id": receipt["task_id"],
            "added_samples": receipt["added_samples"],
            "update_count": update,
        }
        if prior is not None:
            previous = prior["current"]
            if int(previous["update_count"]) + 1 != update:
                raise ValueError("F24 nonsequential checkpoint commit")
        else:
            if update != 1:
                raise ValueError("F24 first checkpoint is not update one")
            previous = None
        # This atomic pointer replacement is the sole commit point.
        pointer_path = self.run_dir / "latest.json"
        pointer_value = {
            "identity_hash": self.identity_hash,
            "current": current,
            "previous": previous,
        }
        if commit_guard is None:
            atomic_json(pointer_path, pointer_value)
        else:
            # Fully flush the proposed pointer before the final clock/identity check.
            # A rejected pending pointer never changes the committed generation.
            pending = self.run_dir / "latest.json.lease_pending"
            atomic_json(pending, pointer_value)
            check_deadline(deadline)
            commit_guard()
            os.replace(pending, pointer_path)
        self.reconcile()
        completed = {
            **receipt,
            "sha256": digest,
            "checkpoint_seconds": time.perf_counter() - started,
            "reconstructed": False,
        }
        atomic_json(self.receipt_path(update), completed)
        self._prune()
        return completed


class GenerationStore(BaseGenerationStore):
    """Preserve all eight formal milestones using the verified transaction layout."""

    def _ensure_milestone(self, pointer: dict[str, Any]) -> None:
        from scripts.stage_f20 import file_sha256

        current = pointer["current"]
        samples = int(current["added_samples"])
        if self.identity.run_kind != "FORMAL" or samples % SEGMENT_SAMPLES:
            return
        target = self._inside(f"milestone_{samples:09d}.pt")
        if target.exists():
            if file_sha256(target) != current["sha256"]:
                raise ProtocolViolation("immutable F34 milestone differs")
            return
        source = self._inside(current["relative_path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".pt.tmp")
        shutil.copyfile(source, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if file_sha256(temporary) != current["sha256"]:
            raise ProtocolViolation("milestone copy differs")
        os.replace(temporary, target)


__all__ = [
    "F40PPOUpdater",
    "validate_update_metrics",
    "INITIAL_UPDATES",
    "INSTRUMENT_BASE",
    "INSTRUMENT_COUNT",
    "LEARNING_RATE",
    "OPTIMIZER_TRANSITION",
    "PARENT_GLOBAL_STEPS",
    "PARENT_SHA256",
    "PILOT_SAMPLES",
    "PROTOCOL",
    "RUN_IDS",
    "RUN_SPEC",
    "SAMPLES_PER_UPDATE",
    "SEED_STRIDE",
    "SEGMENT_SAMPLES",
    "START_SHA",
    "TARGET_SAMPLES",
    "TEACHER_GLOBAL_STEPS",
    "TEACHER_UPDATES",
    "WAVES",
    "WINDOW_SECONDS",
    "config_for_model",
    "curriculum",
    "curriculum_identity",
    "execution_window",
    "experiment_spec",
    "objective",
    "phase_schedule",
    "validate_distribution",
]
