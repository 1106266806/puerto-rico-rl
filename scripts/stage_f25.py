"""F25 identities and learning-rate intervention over frozen F24 components."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from puerto_rico.rl.ppo import PPOConfig
from scripts import stage_f24 as component
from scripts.stage_f21 import ProtocolViolation

B_EXPECTED_SAMPLES = component.B_EXPECTED_SAMPLES
B_FLOORS = component.B_FLOORS
B_TARGET_MIX = component.B_TARGET_MIX
PARENT_GLOBAL_STEPS = component.PARENT_GLOBAL_STEPS
PARENT_SHA256 = component.PARENT_SHA256
PILOT_SAMPLES = component.PILOT_SAMPLES
SAMPLES_PER_UPDATE = component.SAMPLES_PER_UPDATE
F24PPORollout = component.F24PPORollout
validate_b_curriculum = component.validate_b_curriculum
crossed_ci = component.crossed_ci

PROTOCOL = "stage_f25_pool_learning_rate_retention_v1"
SAFE_OFF_AT = datetime(2026, 10, 6, 12, 30, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
RUN_IDS = tuple(f"s{i}{arm}" for i in range(3) for arm in ("R", "L"))
ARM_LR = {"R": 3e-4, "L": 7.5e-5}
TARGET_SAMPLES = 131_072
OPTIMIZER_TRANSITION = "inherit_all_change_lr_only"


def initial_clock(started_at: float) -> dict[str, float]:
    if not math.isfinite(started_at):
        raise ValueError("nonfinite start")
    if started_at >= SAFE_OFF_AT - 3600:
        raise ValueError("insufficient execution window")
    return dict(
        started_at=started_at,
        deadline_at=SAFE_OFF_AT,
        evaluation_finish_at=SAFE_OFF_AT - 3600,
        validation_finish_at=SAFE_OFF_AT - 300,
        watchdog_reap_at=SAFE_OFF_AT - 60,
        safe_off_at=SAFE_OFF_AT,
    )


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != ARM_LR["R"]:
        raise ProtocolViolation("parent learning rate differs")
    if model_id == "PARENT":
        return parent
    if model_id not in RUN_IDS:
        raise ProtocolViolation("unknown F25 model")
    return dataclasses.replace(parent, learning_rate=ARM_LR[model_id[-1]])


def validate_core_config(payload: Mapping[str, Any], config: PPOConfig) -> None:
    """Reject a wrong effective config or Adam LR before loading weights."""
    if payload.get("config") != config.to_dict():
        raise ProtocolViolation("F25 checkpoint effective config differs")
    groups = payload.get("optimizer_state", {}).get("param_groups", [])
    if not groups or any(group.get("lr") != config.learning_rate for group in groups):
        raise ProtocolViolation("F25 checkpoint Adam learning rate differs")


def next_barrier(target: int, cursors: Mapping[str, int], levels: Sequence[int]) -> int | None:
    step = 65_536
    if set(cursors) != set(RUN_IDS) or target != TARGET_SAMPLES:
        raise ProtocolViolation("F25 run set or target differs")
    if any(v < 0 or v > target or v % 2048 for v in cursors.values()):
        raise ProtocolViolation("invalid committed cursor")
    ordered = sorted(levels)
    if ordered != list(range(step, (len(ordered) + 1) * step, step)) or any(
        v > target for v in ordered
    ):
        raise ProtocolViolation("noncontiguous barrier history")
    floor = ordered[-1] if ordered else 0
    if any(not floor <= value <= min(target, floor + step) for value in cursors.values()):
        raise ProtocolViolation("cursor crossed incomplete barrier")
    return None if floor == target else min(target, floor + step)


def choose_budget(
    manifest: Mapping[str, Any],
    now: float,
    pilot_cycle_seconds: float,
    eval_estimates: Sequence[float],
) -> dict[str, float | int] | None:
    if len(eval_estimates) != 3 or not all(
        math.isfinite(x) and x > 0 for x in (pilot_cycle_seconds, *eval_estimates)
    ):
        raise ValueError("missing timing evidence")
    if not math.isfinite(now) or now < manifest["started_at"]:
        raise ValueError("invalid budget clock")
    evaluation = max(eval_estimates)
    training = max(pilot_cycle_seconds * TARGET_SAMPLES / PILOT_SAMPLES, 4445.598022)
    finish = float(manifest["evaluation_finish_at"])
    train_finish = finish - 900 - 1.25 * evaluation
    if now + 1.25 * training + 900 > train_finish:
        return None
    return dict(
        target_samples=TARGET_SAMPLES,
        estimated_train_seconds=training,
        estimated_evaluation_seconds=evaluation,
        train_finish_at=train_finish,
        evaluation_finish_at=finish,
    )


@dataclass(frozen=True)
class RecoveryIdentity(component.RecoveryIdentity):
    learning_rate: float
    effective_config_hash: str
    optimizer_transition: str

    def validate(self) -> None:
        if (
            self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
            or self.run_id not in RUN_IDS
            or self.arm != self.run_id[-1]
            or self.replicate != int(self.run_id[1])
            or self.learning_rate != ARM_LR[self.arm]
            or self.optimizer_transition != OPTIMIZER_TRANSITION
            or self.parent_checkpoint_sha256 != PARENT_SHA256
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count != 1153
            or self.target_samples <= 0
            or self.target_samples % 2048
            or self.training_seed < 0
            or not self.deadline_at > self.started_at
            or not all(
                math.isfinite(v) for v in (self.started_at, self.deadline_at, self.learning_rate)
            )
            or any(
                not value
                for value in (
                    self.curriculum_hash,
                    self.source_hash,
                    self.input_hash,
                    self.seed_hash,
                    self.plan_hash,
                    self.effective_config_hash,
                )
            )
        ):
            raise ProtocolViolation("invalid F25 recovery identity")
        if self.run_kind == "FORMAL" and self.target_samples != TARGET_SAMPLES:
            raise ProtocolViolation("F25 formal target differs")


class GenerationStore(component.GenerationStore):
    """Use the frozen F24 transaction layout with a distinct F25 outer identity."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        super().__init__(run_dir, identity)
        self.identity: RecoveryIdentity = identity

    def _validate_payload(self, original: dict[str, Any], restored: dict[str, Any]) -> None:
        super()._validate_payload(original, restored)
        from scripts.stage_f21 import sha256_json

        state = restored["stage_f24_state"]
        if state.get("protocol") != PROTOCOL:
            raise ProtocolViolation("F25 checkpoint protocol differs")
        identity = self.identity
        from puerto_rico.rl.ppo import _config_from_payload

        config = _config_from_payload(restored["config"])
        if (
            config.learning_rate != identity.learning_rate
            or sha256_json(config.to_dict()) != identity.effective_config_hash
        ):
            raise ProtocolViolation("F25 stored effective config identity differs")
        validate_core_config(restored, config)
