"""F32 fixed-parent policy anchoring and resumable execution identities."""

from __future__ import annotations

import dataclasses
import math
import os
import shutil
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.rl import stage_f4 as f4
from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, require_torch
from scripts import stage_f24 as component
from scripts.f32_rehearsal import START_SHA, rehearsal_indices
from scripts.stage_f20 import F20PPOUpdater
from scripts.stage_f21 import ProtocolViolation, read_json, sha256_json
from scripts.stage_f25 import validate_core_config as validate_core_config
from scripts.stage_f30 import legal_log_probs, parent_kl_rows, parent_policy_kl

PROTOCOL = "stage_f32_frozen_state_rehearsal_v1"
RUN_IDS = tuple(f"s{i}{arm}" for i in range(5) for arm in ("U", "K", "T"))
ANCHOR_BETA = {"U": 0.10, "K": 0.20, "T": 0.10}
ROLE_COEFFICIENT = dict(ANCHOR_BETA)
RUN_SPEC = {
    f"s{i}{arm}": {
        "replicate": i,
        "arm": arm,
        "anchor_beta": ANCHOR_BETA[arm],
        "role_coefficient": ROLE_COEFFICIENT[arm],
        "other_coefficient": ANCHOR_BETA[arm],
    }
    for i in range(5)
    for arm in ("U", "K", "T")
}
WAVES = tuple(RUN_IDS[i : i + 4] for i in range(0, 15, 4))
POOL_SHARE = dict.fromkeys(("U", "K", "T"), 0.20)
LEARNING_RATE = 7.5e-5
TARGET_SAMPLES = 262_144
PILOT_SAMPLES = 32_768
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
PARENT_GLOBAL_STEPS = 2_872_864
TEACHER_GLOBAL_STEPS = 2_348_576
INITIAL_UPDATES = 1409
TEACHER_UPDATES = 1153
PARENT_SHA256 = component.PARENT_SHA256
OPTIMIZER_TRANSITION = "inherit_f31_u_model_adam_reset_rng_collector"
WINDOW_SECONDS = 72 * 3600
FIRST_STOP_AT = 0.0
OLD_ORDER = f4.F4_BUCKETS
OLD_TARGETS = f4.F4_TARGET_MIX
OLD_FLOORS = f4.F4_BUCKET_FLOORS
B_EXPECTED_SAMPLES = component.B_EXPECTED_SAMPLES
INSTRUMENT_BASE = 985_000_073
INSTRUMENT_COUNT = 8196
SEED_STRIDE = 1_000_003


def curriculum(arm: str) -> tuple[dict[str, float], dict[str, float]]:
    """All arms use the accepted 20-percent frozen-pool curriculum."""
    p = POOL_SHARE[arm]
    return (
        {**{k: v * (1 - p) for k, v in OLD_TARGETS.items()}, "FROZEN_POOL": p},
        {**{k: v * (1 - p) for k, v in OLD_FLOORS.items()}, "FROZEN_POOL": 0.75 * p},
    )


def curriculum_identity(arm: str) -> dict[str, Any]:
    targets, floors = curriculum(arm)
    return {
        "targets": targets,
        "floors": floors,
        "expected": B_EXPECTED_SAMPLES,
        "component_protocol": component.PROTOCOL,
    }


def objective(arm: str) -> dict[str, Any]:
    if arm not in ANCHOR_BETA:
        raise ValueError("unknown F32 arm")
    return {
        "anchor_beta": ANCHOR_BETA[arm],
        "anchor_direction": "PARENT_TO_LEARNER",
        "anchor_temperature": 1.0,
        "anchor_scope": "LEARNER_PLUS_FROZEN_PARENT_STATES"
        if arm == "T"
        else "ALL_LEARNER_ROLLOUT_SAMPLES",
        "reference_checkpoint_sha256": PARENT_SHA256,
        "reference_config": "configs/ppo_stage_c.json",
        "role_coefficient": ANCHOR_BETA[arm],
        "other_coefficient": ANCHOR_BETA[arm],
        "bank_coefficient": 0.10 if arm == "T" else 0.0,
        "normalization": "NONE",
        "role_definition": "ALL_DECISION_KINDS_EQUAL",
        "bank_sampling": "TABLE_GAME_ROW_EQUAL",
        "bank_samples_per_update": 2048 if arm == "T" else 0,
        "optimizer_transition": OPTIMIZER_TRANSITION,
    }


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != 3e-4:
        raise ProtocolViolation("unexpected parent learning rate")
    if model_id == "PARENT":
        return parent
    if model_id not in RUN_SPEC:
        raise ProtocolViolation("unknown F32 model")
    return dataclasses.replace(parent, learning_rate=LEARNING_RATE)


def experiment_spec() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "run_kind": "EXPERIMENT",
        "run_ids": list(RUN_IDS),
        "run_spec": RUN_SPEC,
        "pool_share": POOL_SHARE,
        "learning_rate": LEARNING_RATE,
        "reference_sha256": PARENT_SHA256,
        "initial_sha256": list(START_SHA),
        "parent_global_steps": PARENT_GLOBAL_STEPS,
        "parent_update_count": INITIAL_UPDATES,
        "target_samples": TARGET_SAMPLES,
        "pilot_samples": PILOT_SAMPLES,
        "samples_per_update": SAMPLES_PER_UPDATE,
        "segment_samples": SEGMENT_SAMPLES,
        "workers": 4,
        "torch_threads": 1,
        "curricula": {arm: curriculum_identity(arm) for arm in POOL_SHARE},
        "objectives": {arm: objective(arm) for arm in ANCHOR_BETA},
        "calibration_shards": 840,
        "evaluation_shards": 28224,
        "evaluation_seeds": 48,
        "bootstrap_seed": 30032,
        "promotion_status": "NOT_AUTHORIZED",
        "training_started": False,
    }


def execution_window(started_at: float, stop_at: float) -> dict[str, float]:
    if (
        not all(math.isfinite(v) for v in (started_at, stop_at))
        or stop_at <= started_at + 7200
        or stop_at > started_at + WINDOW_SECONDS + 1
    ):
        raise ValueError("insufficient finite safe execution window")
    return {
        "started_at": started_at,
        "stop_at": stop_at,
        "dispatch_stop_at": stop_at - 7200,
        "production_finish_at": stop_at - 5400,
        "compute_finish_at": stop_at - 3600,
        "network_finish_at": stop_at - 900,
        "delivery_finish_at": stop_at - 300,
        "watchdog_reap_at": stop_at - 60,
    }


def phase_schedule(window: Mapping[str, Any], g1_seconds: Sequence[float]) -> dict[str, Any]:
    if not g1_seconds or any(
        isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in g1_seconds
    ):
        raise ProtocolViolation("missing completed G1 timing")
    reserve = max(9000.0, 1.25 * sum(g1_seconds))
    finish = float(window["production_finish_at"]) - reserve - 3600.0
    return {
        "window_id": window["window_id"],
        "g5_reserve_seconds": reserve,
        "mechanism_statistics_reserve_seconds": 3600.0,
        "evaluation_finish_at": finish,
        "evaluation_dispatch_stop_at": min(float(window["dispatch_stop_at"]), finish - 900),
        "validation_finish_at": float(window["production_finish_at"]) - 3600,
        "statistics_finish_at": window["production_finish_at"],
        "independent_audit_finish_at": window["compute_finish_at"],
    }


def validate_distribution(
    samples: Mapping[str, Any], arm: str, target: int = TARGET_SAMPLES
) -> dict[str, Any]:
    if set(samples) != set(OLD_ORDER) | {"FROZEN_POOL"}:
        raise ProtocolViolation("wrong curriculum buckets")
    if (
        any(type(v) is not int or v < 0 for v in samples.values())
        or sum(samples.values()) != target
    ):
        raise ProtocolViolation("invalid curriculum sample counts")
    p = POOL_SHARE[arm]
    pool = samples["FROZEN_POOL"]
    if not 0.75 * p <= pool / target <= 1.25 * p:
        raise ProtocolViolation("pool share outside frozen range")
    non_pool = target - pool
    if non_pool <= 0 or any(samples[k] / non_pool < OLD_FLOORS[k] for k in OLD_ORDER):
        raise ProtocolViolation("conditional curriculum floor failed")
    return {
        "status": "PASS",
        "arm": arm,
        "pool_share": pool / target,
        "bucket_samples": dict(samples),
        "conditional_shares": {k: samples[k] / non_pool for k in OLD_ORDER},
    }


def next_barrier(target: int, cursors: Mapping[str, int], levels: Sequence[int]) -> int | None:
    if set(cursors) != set(RUN_IDS) or target != TARGET_SAMPLES:
        raise ProtocolViolation("run set or target differs")
    if any(type(v) is not int or v < 0 or v > target or v % 2048 for v in cursors.values()):
        raise ProtocolViolation("invalid committed cursor")
    ordered = sorted(levels)
    if ordered != list(
        range(SEGMENT_SAMPLES, (len(ordered) + 1) * SEGMENT_SAMPLES, SEGMENT_SAMPLES)
    ) or any(v > target for v in ordered):
        raise ProtocolViolation("noncontiguous barrier history")
    floor = ordered[-1] if ordered else 0
    if any(
        not floor <= value <= min(target, floor + SEGMENT_SAMPLES) for value in cursors.values()
    ):
        raise ProtocolViolation("cursor crossed incomplete fairness barrier")
    return None if floor == target else min(target, floor + SEGMENT_SAMPLES)


def budget_estimate(cycle: float, estimates: Sequence[float]) -> dict[str, Any]:
    if len(estimates) != 3 or not all(math.isfinite(x) and x > 0 for x in (cycle, *estimates)):
        raise ProtocolViolation("missing trustworthy timing evidence")
    return {
        "target_samples": TARGET_SAMPLES,
        "estimated_train_seconds": max(cycle * 8, 28101.530239105225 * 0.75),
        "estimated_evaluation_seconds": max(estimates),
        "safety_factor": 1.25,
        "scope": "FIXED_COMPLETE_EXPERIMENT_WITH_WINDOW_FEASIBILITY_GATE",
    }


def crossed_ci(
    gain: Any, group: Sequence[int], rep_draws: Any, seed_draws: Any
) -> tuple[float, tuple[float, float]]:
    values = np.asarray(gain, dtype=float)
    if values.shape != (5, 28, 48) or not np.isfinite(values).all():
        raise ValueError("invalid five-replicate gain array")
    if (
        not group
        or len(set(group)) != len(group)
        or any(
            isinstance(i, (bool, np.bool_))
            or not isinstance(i, (int, np.integer))
            or not 0 <= i < 28
            for i in group
        )
    ):
        raise ValueError("invalid table group")
    reps, seeds = np.asarray(rep_draws), np.asarray(seed_draws)
    if (
        reps.shape != (10000, 5)
        or seeds.shape != (10000, 48)
        or not np.issubdtype(reps.dtype, np.integer)
        or not np.issubdtype(seeds.dtype, np.integer)
    ):
        raise ValueError("invalid bootstrap schedule")
    if np.any((reps < 0) | (reps >= 5)) or np.any((seeds < 0) | (seeds >= 48)):
        raise ValueError("bootstrap index outside range")
    paired = values[:, list(group), :].mean(axis=1)
    draws = np.empty(10000)
    for start in range(0, 10000, 256):
        end = min(start + 256, 10000)
        draws[start:end] = paired[reps[start:end, :, None], seeds[start:end, None, :]].mean(
            axis=(1, 2)
        )
    low, high = np.quantile(draws, (0.025, 0.975))
    return float(paired.mean()), (float(low), float(high))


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
    anchor_beta: float
    anchor_direction: str
    anchor_temperature: float
    anchor_scope: str
    reference_checkpoint_sha256: str
    reference_config_hash: str
    objective_config_hash: str
    role_coefficient: float
    other_coefficient: float
    normalization: str
    role_definition: str
    bank_sha256: str
    bank_split: str
    sampler_seed: int
    numpy_version: str

    def validate(self) -> None:
        spec = RUN_SPEC.get(self.run_id)
        if (
            not spec
            or self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
        ):
            raise ProtocolViolation("invalid F32 recovery identity")
        if (self.arm, self.replicate) != (spec["arm"], spec["replicate"]):
            raise ProtocolViolation("F32 arm/replicate differs")
        if (
            self.parent_checkpoint_sha256 != START_SHA[self.replicate]
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count != INITIAL_UPDATES
        ):
            raise ProtocolViolation("F32 initial checkpoint differs")
        if (
            self.learning_rate != LEARNING_RATE
            or self.optimizer_transition != OPTIMIZER_TRANSITION
            or self.training_seed < 0
            or self.sampler_seed < 0
        ):
            raise ProtocolViolation("F32 optimizer/seed differs")
        if (
            self.target_samples <= 0
            or self.target_samples % 2048
            or not math.isfinite(self.started_at)
        ):
            raise ProtocolViolation("invalid target/start")
        if (
            self.run_kind == "FORMAL"
            and self.target_samples != TARGET_SAMPLES
            or self.run_kind == "PILOT"
            and self.target_samples != PILOT_SAMPLES
        ):
            raise ProtocolViolation("F32 fixed budget differs")
        if self.curriculum_hash != sha256_json(
            curriculum_identity(self.arm)
        ) or self.objective_config_hash != sha256_json(objective(self.arm)):
            raise ProtocolViolation("F32 objective/curriculum differs")
        expected = objective(self.arm)
        for field in (
            "anchor_beta",
            "role_coefficient",
            "other_coefficient",
            "anchor_direction",
            "anchor_temperature",
            "anchor_scope",
            "normalization",
            "role_definition",
        ):
            if getattr(self, field) != expected[field]:
                raise ProtocolViolation("F32 loss identity differs")
        if (
            self.reference_checkpoint_sha256 != PARENT_SHA256
            or self.numpy_version != np.__version__
            or self.bank_split != self.run_kind
        ):
            raise ProtocolViolation("F32 teacher/bank/runtime differs")
        for value in (
            self.manifest_hash,
            self.source_hash,
            self.input_hash,
            self.seed_hash,
            self.plan_hash,
            self.effective_config_hash,
            self.reference_config_hash,
            self.objective_config_hash,
            self.bank_sha256,
        ):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ProtocolViolation("invalid F32 identity hash")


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
        self, payload: dict[str, Any], receipt: dict[str, Any], deadline: float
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
        atomic_json(
            self.run_dir / "latest.json",
            {
                "identity_hash": self.identity_hash,
                "current": current,
                "previous": previous,
            },
        )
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
    """Reuse the validated transaction layout without a window in recovery identity."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        # The base store only requires validate(), counters and dataclass fields;
        # its historical deadline field is never accessed by the transaction layer.
        super().__init__(run_dir, identity)
        self.identity: Any = identity

    def _validate_payload(self, original: dict[str, Any], restored: dict[str, Any]) -> None:
        super()._validate_payload(original, restored)
        if restored["stage_f24_state"].get("protocol") != PROTOCOL:
            raise ProtocolViolation("checkpoint protocol differs")
        from puerto_rico.rl.ppo import _config_from_payload

        config = _config_from_payload(restored["config"])
        if (
            config.learning_rate != LEARNING_RATE
            or sha256_json(config.to_dict()) != self.identity.effective_config_hash
        ):
            raise ProtocolViolation("checkpoint effective config differs")
        validate_core_config(restored, config)
        if restored["stage_f24_state"].get("objective") != objective(self.identity.arm):
            raise ProtocolViolation("checkpoint anchor objective differs")
        stage = restored["stage_f24_state"]
        validate_update_metrics(stage["last_update"])
        metrics = stage["last_update"]
        for key, expected in (
            ("role_coefficient", self.identity.role_coefficient),
            ("other_coefficient", self.identity.other_coefficient),
        ):
            if not math.isclose(metrics[key], expected, rel_tol=1e-6, abs_tol=1e-6):
                raise ProtocolViolation("telemetry objective differs")
        receipt = stage["commit_receipt"]
        if receipt.get("update_metrics") != stage["last_update"] or receipt.get(
            "update_metrics_sha256"
        ) != sha256_json(stage["last_update"]):
            raise ProtocolViolation("checkpoint/update telemetry transaction differs")
        count = int(receipt["update_count"])
        if count == 1:
            if receipt.get("previous_receipt_sha256") is not None:
                raise ProtocolViolation("first telemetry receipt has predecessor")
        else:
            from scripts.stage_f20 import file_sha256

            previous = self.receipt_path(count - 1)
            if receipt.get("previous_receipt_sha256") != file_sha256(previous):
                raise ProtocolViolation("telemetry receipt chain differs")
        from scripts.train_stage_f32 import verify_receipt_window

        verify_receipt_window(
            self.run_dir.parent.parent, restored["stage_f24_state"]["commit_receipt"]
        )

    def _ensure_milestone(self, pointer: dict[str, Any]) -> None:
        """Preserve every 65,536-sample boundary before pruning the generation."""
        import os
        import shutil
        import tempfile

        from scripts.stage_f20 import file_sha256

        current = pointer["current"]
        samples = int(current["added_samples"])
        if self.identity.run_kind != "FORMAL" or samples % SEGMENT_SAMPLES:
            return
        target = self._inside(f"milestone_{samples:09d}.pt")
        if target.exists():
            if file_sha256(target) != current["sha256"]:
                raise ProtocolViolation("immutable F32 milestone differs")
            return
        descriptor, name = tempfile.mkstemp(prefix=target.name + ".", dir=target.parent)
        os.close(descriptor)
        temporary = Path(name)
        try:
            shutil.copyfile(self._inside(current["relative_path"]), temporary)
            with temporary.open("r+b") as stream:
                os.fsync(stream.fileno())
            if file_sha256(temporary) != current["sha256"]:
                raise ProtocolViolation("F32 milestone copy hash differs")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def reconcile(self) -> dict[str, Any] | None:
        result = super().reconcile()
        if result is None:
            return None
        from scripts.stage_f20 import file_sha256

        expected: str | None = None
        for update in range(int(result["update_count"]), 0, -1):
            path = self.receipt_path(update)
            if expected is not None and file_sha256(path) != expected:
                raise ProtocolViolation("historical telemetry receipt chain damaged")
            row = read_json(path)
            metrics = row.get("update_metrics", {})
            validate_update_metrics(metrics)
            if (
                row.get("update_metrics_sha256") != sha256_json(metrics)
                or row.get("added_samples") != update * SAMPLES_PER_UPDATE
                or row.get("update_count") != update
            ):
                raise ProtocolViolation("historical telemetry identity differs")
            expected = row.get("previous_receipt_sha256")
        if expected is not None:
            raise ProtocolViolation("first receipt chain not terminated")
        return result


def anchor_coefficients(is_role: Any, arm: str) -> Any:
    torch = require_torch()
    if (
        arm not in ANCHOR_BETA
        or is_role.dtype != torch.bool
        or is_role.ndim != 1
        or not is_role.numel()
    ):
        raise ValueError("invalid F32 inputs")
    return torch.full(
        is_role.shape, ANCHOR_BETA[arm], dtype=torch.float32, device=is_role.device
    ).detach()


def role_only_anchor_loss(
    learner_logits: Any, parent_log_probs: Any, legal_mask: Any, coefficients: Any
) -> Any:
    """Mean per-row fixed-coefficient KL(parent || learner)."""
    torch = require_torch()
    if (
        coefficients.shape != (learner_logits.shape[0],)
        or coefficients.device != learner_logits.device
        or coefficients.requires_grad
    ):
        raise ValueError("invalid coefficient shape/device/gradient")
    if (
        not torch.isfinite(coefficients).all()
        or not ((coefficients == 0.10) | (coefficients == 0.30)).all()
    ):
        raise ValueError("unexpected coefficient")
    return (coefficients * parent_kl_rows(learner_logits, parent_log_probs, legal_mask)).mean()


def validate_update_metrics(metrics: Mapping[str, Any]) -> None:
    required = {
        "role_samples",
        "other_samples",
        "role_coefficient",
        "other_coefficient",
        "coefficient_sum",
        "coefficient_parent_kl_before",
        "coefficient_parent_kl_after",
        "parent_kl_before",
        "parent_kl_after",
        "anchor_kl_minibatch",
        "bank_kl_minibatch",
        "anchor_loss",
        "total_loss",
        "policy_loss",
        "value_loss",
        "entropy",
        "approx_kl",
        "clip_fraction",
        "grad_norm",
        "rehearsal_samples",
        "rehearsal_presentations",
    }
    optional_names = {
        f"parent_kl_{phase}_{group}" for phase in ("before", "after") for group in ("role", "other")
    }
    if set(metrics) != required | optional_names:
        raise ProtocolViolation("F32 update metric schema differs")
    optional = {
        f"parent_kl_{phase}_{group}" for phase in ("before", "after") for group in ("role", "other")
    }
    for key, value in metrics.items():
        if value is None and key in optional:
            group = "role" if key.endswith("_role") else "other"
            if metrics[f"{group}_samples"] != 0:
                raise ProtocolViolation("present class has null metrics")
        elif (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ProtocolViolation("nonfinite F32 update metrics")
    if metrics.get("role_samples", -1) + metrics.get("other_samples", -1) != 2048:
        raise ProtocolViolation("F32 update is incomplete")
    if (
        metrics.get("role_coefficient") not in (0.10, 0.20)
        or metrics.get("other_coefficient") != metrics["role_coefficient"]
    ):
        raise ProtocolViolation("F32 coefficients differ")
    if not 0 <= metrics.get("clip_fraction", -1) <= 1 or metrics.get("grad_norm", -1) < 0:
        raise ProtocolViolation("invalid F32 gradient/clip metrics")
    if (
        metrics.get("rehearsal_samples") not in (0, 2048)
        or metrics.get("rehearsal_presentations") != metrics["rehearsal_samples"] * 4
    ):
        raise ProtocolViolation("rehearsal accounting differs")
    for key, value in metrics.items():
        if key.startswith("parent_kl_") and value is not None and value < -1e-5:
            raise ProtocolViolation("invalid negative KL")


class F32PPOUpdater(F20PPOUpdater):
    """Keep F20's operation order; add a frozen-reference loss before clipping."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        optimizer: Any,
        reference: Any,
        arm: str,
        bank: dict[str, Any],
        sampler_seed: int,
        update_index: int = 0,
    ) -> None:
        super().__init__(model, config, optimizer)
        if arm not in ANCHOR_BETA:
            raise ValueError("unexpected F32 arm")
        if reference.training or any(p.requires_grad for p in reference.parameters()):
            raise ValueError("reference must be frozen in evaluation mode")
        if set(map(id, reference.parameters())) & {
            id(p) for g in optimizer.param_groups for p in g["params"]
        }:
            raise ValueError("reference belongs to learner optimizer")
        self.reference = reference
        self.role_coefficient = ANCHOR_BETA[arm]
        self.other_coefficient = ANCHOR_BETA[arm]
        self.arm = arm
        self.bank = bank
        self.sampler_seed = sampler_seed
        self.update_index = update_index

    def reference_log_probs(self, observations: Any, masks: Any, deadline_at: float | None) -> Any:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import check_deadline

        torch = require_torch()
        rows = []
        with torch.no_grad():
            for start in range(0, len(observations), 512):
                check_deadline(deadline_at)
                logits, _ = self.reference(observations[start : start + 512])
                rows.append(legal_log_probs(logits, masks[start : start + 512]))
        return torch.cat(rows, dim=0)

    def update(
        self,
        buffer: RolloutBuffer,
        is_role: np.ndarray[Any, Any],
        extra: float,
        deadline_at: float | None = None,
    ) -> dict[str, Any]:
        torch = require_torch()
        import time

        from puerto_rico.rl.ppo import masked_categorical
        from scripts.stage_f20 import check_deadline
        from scripts.train_stage_f20 import _digest

        if extra != 0.0:
            raise ValueError("F32 additional role entropy must be zero")
        reference_before = _digest(self.reference.state_dict())
        reference_seconds = 0.0
        self.model.train()
        batch = buffer.flattened()
        device = torch.device(self.config.device)
        observations = torch.as_tensor(batch["observations"], dtype=torch.float32, device=device)
        masks = torch.as_tensor(batch["action_masks"], dtype=torch.bool, device=device)
        actions = torch.as_tensor(batch["actions"], dtype=torch.int64, device=device)
        old_log_probs = torch.as_tensor(batch["log_probs"], dtype=torch.float32, device=device)
        advantages = torch.as_tensor(batch["advantages"], dtype=torch.float32, device=device)
        returns = torch.as_tensor(batch["returns"], dtype=torch.float32, device=device)
        if not torch.isfinite(advantages).all() or not torch.isfinite(returns).all():
            raise FloatingPointError("F32 rollout contains nonfinite advantages/returns")
        if not np.isfinite(extra) or not 0 <= extra <= 0.04:
            raise ValueError("invalid F32 extra entropy coefficient")
        if is_role.shape != (observations.shape[0],) or is_role.dtype != np.bool_:
            raise ValueError("F32 role sidecar shape/dtype mismatch")
        flags = torch.as_tensor(is_role, dtype=torch.bool, device=device)
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        if sample_count != SAMPLES_PER_UPDATE:
            raise ProtocolViolation("F32 requires complete 2048-sample updates")
        coefficients = anchor_coefficients(flags, self.arm)
        minibatch = min(self.config.minibatch_size, sample_count)
        reference_logp = None
        if True:
            began = time.perf_counter()
            reference_logp = self.reference_log_probs(observations, masks, deadline_at)
            reference_seconds += time.perf_counter() - began
        assert reference_logp is not None
        cached_reference: Any = reference_logp

        def diagnose() -> Any:
            rows = []
            with torch.no_grad():
                for start in range(0, sample_count, 512):
                    check_deadline(deadline_at)
                    current, _ = self.model(observations[start : start + 512])
                    rows.append(
                        parent_kl_rows(
                            current,
                            cached_reference[start : start + 512],
                            masks[start : start + 512],
                        )
                    )
            return torch.cat(rows)

        bank_batch = None
        if self.arm == "T":
            bank_indices = rehearsal_indices(
                self.bank["hierarchy"], self.sampler_seed, self.update_index
            )
            bank_batch = {
                "observations": torch.as_tensor(
                    self.bank["observations"][bank_indices], dtype=torch.float32, device=device
                ),
                "masks": torch.as_tensor(
                    self.bank["masks"][bank_indices], dtype=torch.bool, device=device
                ),
                "parent_logp": torch.as_tensor(
                    self.bank["parent_logp"][bank_indices], dtype=torch.float32, device=device
                ),
            }
        before_rows = diagnose()
        metrics: list[dict[str, float]] = []
        for _ in range(self.config.update_epochs):
            permutation = torch.randperm(sample_count, device=device)
            for start in range(0, sample_count, minibatch):
                check_deadline(deadline_at)
                indices = permutation[start : start + minibatch]
                logits, values = self.model(observations[indices])
                distribution = masked_categorical(logits, masks[indices])
                new_log_probs = distribution.log_prob(actions[indices])
                entropy = distribution.entropy().mean()
                ratio = (new_log_probs - old_log_probs[indices]).exp()
                unclipped = ratio * advantages[indices]
                clipped = ratio.clamp(1.0 - self.config.clip_coef, 1.0 + self.config.clip_coef)
                policy_loss = -torch.minimum(unclipped, clipped * advantages[indices]).mean()
                value_loss = 0.5 * (returns[indices] - values).pow(2).mean()
                loss = (
                    policy_loss
                    + self.config.value_coef * value_loss
                    - self.config.entropy_coef * entropy
                )
                anchor_kl = parent_policy_kl(logits, cached_reference[indices], masks[indices])
                bank_kl = torch.zeros((), device=device)
                if bank_batch is not None:
                    bank_logits, _ = self.model(bank_batch["observations"][indices])
                    bank_kl = parent_policy_kl(
                        bank_logits,
                        bank_batch["parent_logp"][indices],
                        bank_batch["masks"][indices],
                    )
                anchor_loss = self.other_coefficient * anchor_kl
                if self.arm == "T":
                    anchor_loss = anchor_loss + 0.10 * bank_kl
                loss = loss + anchor_loss
                if extra != 0.0:
                    role_entropy = (
                        distribution.entropy() * flags[indices].to(torch.float32)
                    ).mean()
                    loss = loss - extra * role_entropy
                if not torch.isfinite(loss):
                    raise FloatingPointError("F32 PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F32 PPO gradient became NaN or Inf")
                self.optimizer.step()
                metrics.append(
                    {
                        "anchor_kl_minibatch": float(anchor_kl.detach().cpu()),
                        "bank_kl_minibatch": float(bank_kl.detach().cpu()),
                        "anchor_loss": float(anchor_loss.detach().cpu()),
                        "total_loss": float(loss.detach().cpu()),
                        "policy_loss": float(policy_loss.detach().cpu()),
                        "value_loss": float(value_loss.detach().cpu()),
                        "entropy": float(entropy.detach().cpu()),
                        "approx_kl": float(
                            (old_log_probs[indices] - new_log_probs).mean().detach().cpu()
                        ),
                        "clip_fraction": float(
                            (torch.abs(ratio - 1.0) > self.config.clip_coef)
                            .float()
                            .mean()
                            .detach()
                            .cpu()
                        ),
                        "grad_norm": float(grad_norm.detach().cpu()),
                    }
                )
        if not metrics:
            raise RuntimeError("F32 PPO produced no minibatch updates")
        result: dict[str, Any] = {
            key: float(np.mean([metric[key] for metric in metrics])) for key in metrics[0]
        }
        # The C branch performs reference diagnostics only after the standard update.
        if reference_logp is None:
            began = time.perf_counter()
            reference_logp = self.reference_log_probs(observations, masks, deadline_at)
            reference_seconds += time.perf_counter() - began
        post = []
        with torch.no_grad():
            for start in range(0, sample_count, 512):
                check_deadline(deadline_at)
                logits, _ = self.model(observations[start : start + 512])
                post.append(
                    float(
                        parent_policy_kl(
                            logits, reference_logp[start : start + 512], masks[start : start + 512]
                        ).cpu()
                    )
                )
        result["parent_kl_after"] = float(np.mean(post))
        after_rows = diagnose()
        result.update(
            role_samples=int(flags.sum()),
            other_samples=int((~flags).sum()),
            role_coefficient=self.role_coefficient,
            other_coefficient=self.other_coefficient,
            coefficient_sum=float(coefficients.sum()),
            parent_kl_before=float(before_rows.mean()),
            coefficient_parent_kl_before=float((coefficients * before_rows).mean()),
            coefficient_parent_kl_after=float((coefficients * after_rows).mean()),
        )
        for phase, values in (("before", before_rows), ("after", after_rows)):
            for group, selected in (("role", flags), ("other", ~flags)):
                result[f"parent_kl_{phase}_{group}"] = (
                    float(values[selected].mean()) if selected.any() else None
                )
        result["rehearsal_samples"] = 2048 if self.arm == "T" else 0
        result["rehearsal_presentations"] = result["rehearsal_samples"] * self.config.update_epochs
        validate_update_metrics(result)
        if _digest(self.reference.state_dict()) != reference_before or any(
            p.grad is not None for p in self.reference.parameters()
        ):
            raise ProtocolViolation("F32 reference policy was changed")
        self.update_index += 1
        self.last_reference_seconds = reference_seconds
        return result
