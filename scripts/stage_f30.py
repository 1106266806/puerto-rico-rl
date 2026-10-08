"""F30 fixed-parent policy anchoring and resumable execution identities."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

from puerto_rico.rl import stage_f4 as f4
from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, require_torch
from scripts import stage_f24 as component
from scripts.stage_f20 import F20PPOUpdater
from scripts.stage_f21 import ProtocolViolation, read_json, sha256_json
from scripts.stage_f25 import validate_core_config as validate_core_config

PROTOCOL = "stage_f30_role_weighted_parent_anchor_v1"
RUN_IDS = tuple(f"s{i}{arm}" for i in range(3) for arm in ("U", "W"))
ANCHOR_BETA = {"U": 0.10, "W": 0.10}
ROLE_WEIGHT = {"U": 1.0, "W": 4.0}
RUN_SPEC = {
    f"s{i}{arm}": {
        "replicate": i,
        "arm": arm,
        "anchor_beta": ANCHOR_BETA[arm],
        "role_weight": ROLE_WEIGHT[arm],
        "other_weight": 1.0,
    }
    for i in range(3)
    for arm in ("U", "W")
}
WAVES = (RUN_IDS[:4], RUN_IDS[4:])
POOL_SHARE = {"U": 0.20, "W": 0.20}
LEARNING_RATE = 7.5e-5
TARGET_SAMPLES = 524_288
PILOT_SAMPLES = 32_768
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
PARENT_GLOBAL_STEPS = component.PARENT_GLOBAL_STEPS
PARENT_SHA256 = component.PARENT_SHA256
OPTIMIZER_TRANSITION = "inherit_all_change_lr_only"
FIRST_STOP_AT = datetime(2026, 10, 9, 13, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
OLD_ORDER = f4.F4_BUCKETS
OLD_TARGETS = f4.F4_TARGET_MIX
OLD_FLOORS = f4.F4_BUCKET_FLOORS
B_EXPECTED_SAMPLES = component.B_EXPECTED_SAMPLES
INSTRUMENT_BASE = 960_000_041
INSTRUMENT_COUNT = 8196
SEED_STRIDE = 1_000_003


def curriculum(arm: str) -> tuple[dict[str, float], dict[str, float]]:
    """Both arms use the accepted 20-percent frozen-pool curriculum."""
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
    """Freeze a single KL direction, coefficient and learner-state distribution."""
    return {
        "anchor_beta": ANCHOR_BETA[arm],
        "anchor_direction": "PARENT_TO_LEARNER",
        "anchor_temperature": 1.0,
        "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
        "reference_checkpoint_sha256": PARENT_SHA256,
        "reference_config": "configs/ppo_stage_c.json",
        "role_weight": ROLE_WEIGHT[arm],
        "other_weight": 1.0,
        "normalization": "FULL_ROLLOUT_MEAN_ONE",
        "role_definition": "CHOOSE_ROLE_ONLY",
    }


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != 3e-4:
        raise ProtocolViolation("unexpected parent learning rate")
    if model_id == "PARENT":
        return parent
    if model_id not in RUN_SPEC:
        raise ProtocolViolation("unknown F30 model")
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
        "objectives": {arm: objective(arm) for arm in ANCHOR_BETA},
        "calibration_shards": 504,
        "evaluation_shards": 4704,
        "evaluation_seeds": 24,
        "bootstrap_seed": 30030,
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
        "estimated_train_seconds": max(cycle * 16, 4445.598022 * 4),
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
    anchor_beta: float
    anchor_direction: str
    anchor_temperature: float
    anchor_scope: str
    reference_checkpoint_sha256: str
    reference_config_hash: str
    objective_config_hash: str
    role_weight: float
    other_weight: float
    normalization: str
    role_definition: str

    def validate(self) -> None:
        spec = RUN_SPEC.get(self.run_id)
        if (
            self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
            or spec
            != {
                "arm": self.arm,
                "replicate": self.replicate,
                "anchor_beta": self.anchor_beta,
                "role_weight": self.role_weight,
                "other_weight": self.other_weight,
            }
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
            or type(self.anchor_beta) is not float
            or self.anchor_beta != ANCHOR_BETA.get(self.arm)
            or type(self.role_weight) is not float
            or self.role_weight != ROLE_WEIGHT.get(self.arm)
            or type(self.other_weight) is not float
            or self.other_weight != 1.0
            or self.normalization != "FULL_ROLLOUT_MEAN_ONE"
            or self.role_definition != "CHOOSE_ROLE_ONLY"
            or self.anchor_direction != "PARENT_TO_LEARNER"
            or type(self.anchor_temperature) is not float
            or self.anchor_temperature != 1.0
            or self.anchor_scope != "ALL_LEARNER_ROLLOUT_SAMPLES"
            or self.reference_checkpoint_sha256 != PARENT_SHA256
            or self.objective_config_hash != sha256_json(objective(self.arm))
            or self.reference_config_hash
            != sha256_json(
                read_json(Path(__file__).resolve().parents[1] / "configs/ppo_stage_c.json")
            )
            or self.effective_config_hash
            != sha256_json(
                read_json(Path(__file__).resolve().parents[1] / "configs/ppo_stage_f30.json")
            )
        ):
            raise ProtocolViolation("invalid F30 recovery identity")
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
            self.reference_config_hash,
            self.objective_config_hash,
        ):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ProtocolViolation("invalid F30 identity hash")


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
        if restored["stage_f24_state"].get("objective") != objective(self.identity.arm):
            raise ProtocolViolation("checkpoint anchor objective differs")
        stage = restored["stage_f24_state"]
        validate_update_metrics(stage["last_update"])
        metrics = stage["last_update"]
        normalizer = (
            1 + (self.identity.role_weight - 1) * metrics["role_samples"] / SAMPLES_PER_UPDATE
        )
        for key, expected in (
            ("weight_normalizer", normalizer),
            ("role_weight_effective", self.identity.role_weight / normalizer),
            ("other_weight_effective", 1 / normalizer),
        ):
            if not math.isclose(metrics[key], expected, rel_tol=1e-6, abs_tol=1e-6):
                raise ProtocolViolation("telemetry weighting objective differs")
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
        from scripts.train_stage_f30 import verify_receipt_window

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
                raise ProtocolViolation("immutable F30 milestone differs")
            return
        descriptor, name = tempfile.mkstemp(prefix=target.name + ".", dir=target.parent)
        os.close(descriptor)
        temporary = Path(name)
        try:
            shutil.copyfile(self._inside(current["relative_path"]), temporary)
            with temporary.open("r+b") as stream:
                os.fsync(stream.fileno())
            if file_sha256(temporary) != current["sha256"]:
                raise ProtocolViolation("F30 milestone copy hash differs")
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


def legal_log_probs(logits: Any, mask: Any) -> Any:
    """Normalize legal actions, clearing illegal terms before KL arithmetic."""
    from puerto_rico.rl.ppo import require_torch

    torch = require_torch()
    if logits.ndim != 2 or logits.shape != mask.shape:
        raise ValueError("logits/mask shape mismatch")
    if mask.dtype != torch.bool or mask.device != logits.device:
        raise ValueError("mask must be Boolean on the same device")
    if not torch.isfinite(logits).all():
        raise FloatingPointError("nonfinite logits")
    if not mask.any(dim=-1).all():
        raise ValueError("empty legal action set")
    values = logits.masked_fill(~mask, -torch.inf)
    logp = torch.log_softmax(values, dim=-1)
    legal = torch.where(mask, logp, torch.zeros_like(logp))
    if not torch.isfinite(legal).all():
        raise FloatingPointError("nonfinite legal log probabilities")
    return legal


def parent_policy_kl(student_logits: Any, parent_logp: Any, mask: Any) -> Any:
    """Forward KL(parent || learner), averaged over actual learner decisions."""
    from puerto_rico.rl.ppo import require_torch

    torch = require_torch()
    student_logp = legal_log_probs(student_logits, mask)
    parent_logp = parent_logp.detach()
    if parent_logp.shape != student_logp.shape or parent_logp.device != student_logp.device:
        raise ValueError("reference shape/device mismatch")
    if not torch.isfinite(parent_logp).all():
        raise FloatingPointError("nonfinite reference")
    if (parent_logp[~mask] != 0).any():
        raise ValueError("reference has nonzero illegal terms")
    parent_p = torch.where(mask, parent_logp.exp(), torch.zeros_like(parent_logp))
    if not torch.allclose(parent_p.sum(-1), torch.ones_like(parent_p[:, 0]), atol=1e-5, rtol=1e-5):
        raise ValueError("reference legal probabilities are not normalized")
    per_row = (parent_p * (parent_logp - student_logp)).sum(-1)
    if not torch.isfinite(per_row).all() or (per_row < -1e-5).any():
        raise FloatingPointError("invalid anchor KL")
    return per_row.mean()


def rollout_anchor_weights(is_role: Any, role_weight: float) -> Any:
    """Normalize once on a full rollout; minibatches only index these weights."""
    torch = require_torch()
    if is_role.ndim != 1 or not is_role.numel() or is_role.dtype != torch.bool:
        raise ValueError("invalid role flags")
    if type(role_weight) is not float or role_weight not in (1.0, 4.0):
        raise ValueError("unexpected role weight")
    raw = torch.ones(is_role.shape, dtype=torch.float32, device=is_role.device)
    raw = torch.where(is_role, raw * role_weight, raw)
    weights = (raw / raw.mean()).detach()
    if not torch.isfinite(weights).all() or (weights <= 0).any():
        raise FloatingPointError("invalid anchor weights")
    if not torch.allclose(
        weights.mean(), torch.ones((), device=weights.device), atol=1e-6, rtol=1e-6
    ):
        raise ValueError("anchor weights not normalized")
    return weights


def parent_kl_rows(student_logits: Any, parent_logp: Any, mask: Any) -> Any:
    """Validated forward KL per learner sample, with illegal terms exactly zero."""
    torch = require_torch()
    student_logp = legal_log_probs(student_logits, mask)
    reference = parent_logp.detach()
    if reference.shape != student_logp.shape or reference.device != student_logp.device:
        raise ValueError("reference shape/device mismatch")
    if not torch.isfinite(reference).all():
        raise FloatingPointError("nonfinite reference")
    if (reference[~mask] != 0).any():
        raise ValueError("nonzero illegal reference terms")
    parent_p = torch.where(mask, reference.exp(), torch.zeros_like(reference))
    if not torch.allclose(parent_p.sum(-1), torch.ones_like(parent_p[:, 0]), atol=1e-5, rtol=1e-5):
        raise ValueError("reference not normalized")
    rows = (parent_p * (reference - student_logp)).sum(-1)
    if not torch.isfinite(rows).all() or (rows < -1e-5).any():
        raise FloatingPointError("invalid KL")
    return rows


def validate_update_metrics(metrics: Mapping[str, Any]) -> None:
    """Only absent decision-class means may be null; all other metrics are finite."""
    optional = {
        f"parent_kl_{phase}_{group}" for phase in ("before", "after") for group in ("role", "other")
    }
    required = {
        "role_samples",
        "other_samples",
        "weight_normalizer",
        "role_weight_effective",
        "other_weight_effective",
        "weight_sum",
        "weighted_parent_kl_before",
        "weighted_parent_kl_after",
        "parent_kl_before",
        "parent_kl_after",
        "anchor_kl_minibatch",
        "anchor_loss",
        "total_loss",
        "policy_loss",
        "value_loss",
        "entropy",
        "approx_kl",
        "clip_fraction",
        "grad_norm",
    } | optional
    if set(metrics) != required:
        raise ProtocolViolation("update telemetry schema differs")
    for key, value in metrics.items():
        if value is None and key in optional:
            group = "role" if key.endswith("_role") else "other"
            if metrics[f"{group}_samples"] != 0:
                raise ProtocolViolation("present decision-class telemetry is null")
        elif (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ProtocolViolation("update telemetry nonfinite or missing")
    for group in ("role", "other"):
        count = metrics[f"{group}_samples"]
        if type(count) is not int or not 0 <= count <= SAMPLES_PER_UPDATE:
            raise ProtocolViolation("invalid telemetry sample count")
        for phase in ("before", "after"):
            if (metrics[f"parent_kl_{phase}_{group}"] is None) != (count == 0):
                raise ProtocolViolation("empty decision class must be null")
    if metrics["role_samples"] + metrics["other_samples"] != SAMPLES_PER_UPDATE:
        raise ProtocolViolation("telemetry sample sum differs")
    if abs(metrics["weight_sum"] - SAMPLES_PER_UPDATE) > 0.01:
        raise ProtocolViolation("telemetry weight sum differs")
    if not 0 <= metrics["clip_fraction"] <= 1 or metrics["grad_norm"] < 0:
        raise ProtocolViolation("invalid update gradient/clip telemetry")
    if any(
        value is not None and value < -1e-5
        for key, value in metrics.items()
        if key.startswith(("parent_kl_", "weighted_parent_kl_"))
    ):
        raise ProtocolViolation("invalid negative parent KL telemetry")


class F30PPOUpdater(F20PPOUpdater):
    """Keep F20's operation order; add a frozen-reference loss before clipping."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        optimizer: Any,
        reference: Any,
        beta: float,
        role_weight: float = 1.0,
    ) -> None:
        super().__init__(model, config, optimizer)
        if type(beta) is not float or beta != 0.10:
            raise ValueError("unexpected F30 coefficient")
        if type(role_weight) is not float or role_weight not in (1.0, 4.0):
            raise ValueError("unexpected F30 role weight")
        if reference.training or any(p.requires_grad for p in reference.parameters()):
            raise ValueError("reference must be frozen in evaluation mode")
        if set(map(id, reference.parameters())) & {
            id(p) for g in optimizer.param_groups for p in g["params"]
        }:
            raise ValueError("reference belongs to learner optimizer")
        self.reference = reference
        self.beta = beta
        self.role_weight = role_weight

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
            raise ValueError("F30 additional role entropy must be zero")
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
            raise FloatingPointError("F30 rollout contains nonfinite advantages/returns")
        if not np.isfinite(extra) or not 0 <= extra <= 0.04:
            raise ValueError("invalid F30 extra entropy coefficient")
        if is_role.shape != (observations.shape[0],) or is_role.dtype != np.bool_:
            raise ValueError("F30 role sidecar shape/dtype mismatch")
        flags = torch.as_tensor(is_role, dtype=torch.bool, device=device)
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        if sample_count != SAMPLES_PER_UPDATE:
            raise ProtocolViolation("F30 requires complete 2048-sample updates")
        weights = rollout_anchor_weights(flags, self.role_weight)
        minibatch = min(self.config.minibatch_size, sample_count)
        reference_logp = None
        if self.beta != 0.0:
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
                anchor_kl = torch.zeros((), device=device)
                if self.beta != 0.0:
                    assert reference_logp is not None
                    if self.role_weight == 1.0:
                        anchor_kl = parent_policy_kl(
                            logits, reference_logp[indices], masks[indices]
                        )
                    else:
                        per_row = parent_kl_rows(logits, reference_logp[indices], masks[indices])
                        anchor_kl = (weights[indices] * per_row).mean()
                    loss = loss + self.beta * anchor_kl
                if extra != 0.0:
                    role_entropy = (
                        distribution.entropy() * flags[indices].to(torch.float32)
                    ).mean()
                    loss = loss - extra * role_entropy
                if not torch.isfinite(loss):
                    raise FloatingPointError("F30 PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F30 PPO gradient became NaN or Inf")
                self.optimizer.step()
                metrics.append(
                    {
                        "anchor_kl_minibatch": float(anchor_kl.detach().cpu()),
                        "anchor_loss": float((self.beta * anchor_kl).detach().cpu()),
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
            raise RuntimeError("F30 PPO produced no minibatch updates")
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
            weight_normalizer=float(1 + (self.role_weight - 1) * flags.float().mean()),
            role_weight_effective=float(
                self.role_weight / (1 + (self.role_weight - 1) * flags.float().mean())
            ),
            other_weight_effective=float(1 / (1 + (self.role_weight - 1) * flags.float().mean())),
            weight_sum=float(weights.sum()),
            parent_kl_before=float(before_rows.mean()),
            weighted_parent_kl_before=float((weights * before_rows).mean()),
            weighted_parent_kl_after=float((weights * after_rows).mean()),
        )
        for phase, values in (("before", before_rows), ("after", after_rows)):
            for group, selected in (("role", flags), ("other", ~flags)):
                result[f"parent_kl_{phase}_{group}"] = (
                    float(values[selected].mean()) if selected.any() else None
                )
        validate_update_metrics(result)
        if _digest(self.reference.state_dict()) != reference_before or any(
            p.grad is not None for p in self.reference.parameters()
        ):
            raise ProtocolViolation("F30 reference policy was changed")
        self.last_reference_seconds = reference_seconds
        return result
