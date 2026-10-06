"""F27 frozen pool-ratio experiment and independent execution-window identities."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from puerto_rico.rl import stage_f4 as f4
from puerto_rico.rl.ppo import PPOConfig
from scripts import stage_f24 as component
from scripts.stage_f21 import ProtocolViolation, sha256_json
from scripts.stage_f25 import validate_core_config as validate_core_config

PROTOCOL = "stage_f27_pool_ratio_retention_v1"
RUN_IDS = tuple(f"s{i}{arm}" for i in range(3) for arm in ("P20", "P10"))
RUN_SPEC = {f"s{i}{arm}": {"replicate": i, "arm": arm} for i in range(3) for arm in ("P20", "P10")}
WAVES = (RUN_IDS[:4], RUN_IDS[4:])
POOL_SHARE = {"P20": 0.20, "P10": 0.10}
LEARNING_RATE = 7.5e-5
TARGET_SAMPLES = 131_072
PILOT_SAMPLES = 16_384
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
PARENT_GLOBAL_STEPS = component.PARENT_GLOBAL_STEPS
PARENT_SHA256 = component.PARENT_SHA256
OPTIMIZER_TRANSITION = "inherit_all_change_lr_only"
FIRST_STOP_AT = datetime(2026, 10, 6, 21, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
OLD_ORDER = f4.F4_BUCKETS
OLD_TARGETS = f4.F4_TARGET_MIX
OLD_FLOORS = f4.F4_BUCKET_FLOORS
B_EXPECTED_SAMPLES = component.B_EXPECTED_SAMPLES
INSTRUMENT_BASE = 960_000_041
INSTRUMENT_COUNT = 8196
SEED_STRIDE = 1_000_003


def curriculum(arm: str) -> tuple[dict[str, float], dict[str, float]]:
    """Only the pool share changes; historical conditional weights are retained."""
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


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != 3e-4:
        raise ProtocolViolation("unexpected parent learning rate")
    if model_id == "PARENT":
        return parent
    if model_id not in RUN_SPEC:
        raise ProtocolViolation("unknown F27 model")
    return dataclasses.replace(parent, learning_rate=LEARNING_RATE)


def experiment_spec() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "run_kind": "EXPERIMENT",
        "run_ids": list(RUN_IDS),
        "run_spec": RUN_SPEC,
        "pool_share": POOL_SHARE,
        "learning_rate": LEARNING_RATE,
        "parent_sha256": PARENT_SHA256,
        "parent_global_steps": PARENT_GLOBAL_STEPS,
        "parent_update_count": 1153,
        "target_samples": TARGET_SAMPLES,
        "pilot_samples": PILOT_SAMPLES,
        "samples_per_update": SAMPLES_PER_UPDATE,
        "segment_samples": SEGMENT_SAMPLES,
        "workers": 4,
        "torch_threads": 1,
        "curricula": {arm: curriculum_identity(arm) for arm in POOL_SHARE},
        "calibration_shards": 504,
        "evaluation_shards": 4704,
        "evaluation_seeds": 24,
        "bootstrap_seed": 27027,
        "promotion_status": "NOT_AUTHORIZED",
        "training_started": False,
    }


def execution_window(started_at: float, stop_at: float) -> dict[str, float]:
    if not all(math.isfinite(v) for v in (started_at, stop_at)):
        raise ValueError("nonfinite window")
    if stop_at <= started_at + 1800:
        raise ValueError("insufficient safe execution window")
    return {
        "started_at": started_at,
        "stop_at": stop_at,
        "dispatch_stop_at": stop_at - 1800,
        "compute_finish_at": stop_at - 900,
        "watchdog_reap_at": stop_at - 60,
    }


def phase_schedule(window: Mapping[str, Any], g1_seconds: Sequence[float]) -> dict[str, Any]:
    """Reserve a complete G5 without changing the permanent experiment identity."""
    if not g1_seconds or any(
        isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in g1_seconds
    ):
        raise ProtocolViolation("missing completed G1 timing")
    reserve = max(3600.0, 1.25 * sum(g1_seconds))
    finish = float(window["compute_finish_at"]) - reserve
    return {
        "window_id": window["window_id"],
        "g5_reserve_seconds": reserve,
        "evaluation_finish_at": finish,
        "evaluation_dispatch_stop_at": min(float(window["dispatch_stop_at"]), finish - 900),
        "validation_finish_at": window["compute_finish_at"],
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
        "estimated_train_seconds": max(cycle * 8, 4445.598022),
        "estimated_evaluation_seconds": max(estimates),
        "safety_factor": 1.25,
        "scope": "COMPLETE_EXPERIMENT_NO_WINDOW_FEASIBILITY_GATE",
    }


def crossed_ci(
    gain: Any, group: Sequence[int], rep_draws: Any, seed_draws: Any
) -> tuple[float, tuple[float, float]]:
    """Keep the accepted crossed bootstrap and reject Boolean/float group indices."""
    import numpy as np

    if any(isinstance(i, (bool, np.bool_)) or not isinstance(i, (int, np.integer)) for i in group):
        raise ValueError("group indices must be integers")
    return component.crossed_ci(gain, group, rep_draws, seed_draws)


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

    def validate(self) -> None:
        spec = RUN_SPEC.get(self.run_id)
        if (
            self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
            or spec != {"arm": self.arm, "replicate": self.replicate}
            or self.parent_checkpoint_sha256 != PARENT_SHA256
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count != 1153
            or self.learning_rate != LEARNING_RATE
            or self.optimizer_transition != OPTIMIZER_TRANSITION
            or self.training_seed < 0
            or self.target_samples <= 0
            or self.target_samples % 2048
            or not math.isfinite(self.started_at)
            or self.curriculum_hash != sha256_json(curriculum_identity(self.arm))
        ):
            raise ProtocolViolation("invalid F27 recovery identity")
        if self.run_kind == "FORMAL" and self.target_samples != TARGET_SAMPLES:
            raise ProtocolViolation("formal target differs")
        if self.run_kind == "PILOT" and self.target_samples != PILOT_SAMPLES:
            raise ProtocolViolation("pilot target differs")
        for value in (
            self.manifest_hash,
            self.source_hash,
            self.input_hash,
            self.seed_hash,
            self.plan_hash,
            self.effective_config_hash,
        ):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ProtocolViolation("invalid F27 identity hash")


class GenerationStore(component.GenerationStore):
    """Reuse the validated transaction layout without a window in recovery identity."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        # The base store only requires validate(), counters and dataclass fields;
        # its historical deadline field is never accessed by the transaction layer.
        super().__init__(run_dir, identity)  # type: ignore[arg-type]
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
        from scripts.train_stage_f27 import verify_receipt_window

        verify_receipt_window(
            self.run_dir.parent.parent, restored["stage_f24_state"]["commit_receipt"]
        )
