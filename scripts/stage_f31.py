"""F31 fixed-parent policy anchoring and resumable execution identities."""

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
from scripts.stage_f30 import legal_log_probs, parent_kl_rows, parent_policy_kl

PROTOCOL = "stage_f31_role_only_parent_anchor_v1"
RUN_IDS = tuple(f"s{i}{arm}" for i in range(5) for arm in ("U", "R"))
ANCHOR_BETA = {"U": 0.10, "R": 0.10}
ROLE_COEFFICIENT = {"U": 0.10, "R": 0.30}
RUN_SPEC = {
    f"s{i}{arm}": {
        "replicate": i,
        "arm": arm,
        "anchor_beta": ANCHOR_BETA[arm],
        "role_coefficient": ROLE_COEFFICIENT[arm],
        "other_coefficient": 0.10,
    }
    for i in range(5)
    for arm in ("U", "R")
}
WAVES = (RUN_IDS[:4], RUN_IDS[4:8], RUN_IDS[8:])
POOL_SHARE = {"U": 0.20, "R": 0.20}
LEARNING_RATE = 7.5e-5
TARGET_SAMPLES = 524_288
PILOT_SAMPLES = 32_768
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
PARENT_GLOBAL_STEPS = component.PARENT_GLOBAL_STEPS
PARENT_SHA256 = component.PARENT_SHA256
OPTIMIZER_TRANSITION = "inherit_all_change_lr_only"
FIRST_STOP_AT = datetime(2026, 10, 12, 13, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
OLD_ORDER = f4.F4_BUCKETS
OLD_TARGETS = f4.F4_TARGET_MIX
OLD_FLOORS = f4.F4_BUCKET_FLOORS
B_EXPECTED_SAMPLES = component.B_EXPECTED_SAMPLES
INSTRUMENT_BASE = 980_000_041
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
        "role_coefficient": ROLE_COEFFICIENT[arm],
        "other_coefficient": 0.10,
        "normalization": "NONE",
        "role_definition": "CHOOSE_ROLE_ONLY",
    }


def config_for_model(model_id: str, parent: PPOConfig) -> PPOConfig:
    if parent.learning_rate != 3e-4:
        raise ProtocolViolation("unexpected parent learning rate")
    if model_id == "PARENT":
        return parent
    if model_id not in RUN_SPEC:
        raise ProtocolViolation("unknown F31 model")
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
        "evaluation_shards": 14784,
        "evaluation_seeds": 48,
        "bootstrap_seed": 30030,
        "promotion_status": "NOT_AUTHORIZED",
        "training_started": False,
    }


def execution_window(started_at: float, stop_at: float) -> dict[str, float]:
    if not all(math.isfinite(v) for v in (started_at, stop_at)) or stop_at <= started_at + 7200:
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
    finish = float(window["production_finish_at"]) - reserve - 1800.0
    return {
        "window_id": window["window_id"],
        "g5_reserve_seconds": reserve,
        "mechanism_statistics_reserve_seconds": 1800.0,
        "evaluation_finish_at": finish,
        "evaluation_dispatch_stop_at": min(float(window["dispatch_stop_at"]), finish - 900),
        "validation_finish_at": float(window["production_finish_at"]) - 1800,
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
        "estimated_train_seconds": max(cycle * 16, 18358.534908294678 * 1.5),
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
                "role_coefficient": self.role_coefficient,
                "other_coefficient": self.other_coefficient,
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
            or type(self.role_coefficient) is not float
            or self.role_coefficient != ROLE_COEFFICIENT.get(self.arm)
            or type(self.other_coefficient) is not float
            or self.other_coefficient != 0.10
            or self.normalization != "NONE"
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
                read_json(Path(__file__).resolve().parents[1] / "configs/ppo_stage_f31.json")
            )
        ):
            raise ProtocolViolation("invalid F31 recovery identity")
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
                raise ProtocolViolation("invalid F31 identity hash")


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
        from scripts.train_stage_f31 import verify_receipt_window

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
                raise ProtocolViolation("immutable F31 milestone differs")
            return
        descriptor, name = tempfile.mkstemp(prefix=target.name + ".", dir=target.parent)
        os.close(descriptor)
        temporary = Path(name)
        try:
            shutil.copyfile(self._inside(current["relative_path"]), temporary)
            with temporary.open("r+b") as stream:
                os.fsync(stream.fileno())
            if file_sha256(temporary) != current["sha256"]:
                raise ProtocolViolation("F31 milestone copy hash differs")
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
    """Fixed per-row coefficients, never normalized by batch composition."""
    torch = require_torch()
    if (
        arm not in ("U", "R")
        or is_role.dtype != torch.bool
        or is_role.ndim != 1
        or not is_role.numel()
    ):
        raise ValueError("invalid F31 coefficient inputs")
    values = torch.full(is_role.shape, 0.10, dtype=torch.float32, device=is_role.device)
    return (values.masked_fill(is_role, 0.30) if arm == "R" else values).detach()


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
    """Only absent decision-class means may be null; all other metrics are finite."""
    optional = {
        f"parent_kl_{phase}_{group}" for phase in ("before", "after") for group in ("role", "other")
    }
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
    if metrics["role_coefficient"] not in (0.10, 0.30) or metrics["other_coefficient"] != 0.10:
        raise ProtocolViolation("telemetry coefficients differ")
    expected_sum = (
        metrics["role_samples"] * metrics["role_coefficient"]
        + metrics["other_samples"] * metrics["other_coefficient"]
    )
    if abs(metrics["coefficient_sum"] - expected_sum) > 0.01:
        raise ProtocolViolation("telemetry coefficient sum differs")
    if not 0 <= metrics["clip_fraction"] <= 1 or metrics["grad_norm"] < 0:
        raise ProtocolViolation("invalid update gradient/clip telemetry")
    if any(
        value is not None and value < -1e-5
        for key, value in metrics.items()
        if key.startswith(("parent_kl_", "coefficient_parent_kl_"))
    ):
        raise ProtocolViolation("invalid negative parent KL telemetry")


class F31PPOUpdater(F20PPOUpdater):
    """Keep F20's operation order; add a frozen-reference loss before clipping."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        optimizer: Any,
        reference: Any,
        role_coefficient: float,
        other_coefficient: float = 0.10,
    ) -> None:
        super().__init__(model, config, optimizer)
        if type(role_coefficient) is not float or role_coefficient not in (0.10, 0.30):
            raise ValueError("unexpected F31 role coefficient")
        if type(other_coefficient) is not float or other_coefficient != 0.10:
            raise ValueError("unexpected F31 other coefficient")
        if reference.training or any(p.requires_grad for p in reference.parameters()):
            raise ValueError("reference must be frozen in evaluation mode")
        if set(map(id, reference.parameters())) & {
            id(p) for g in optimizer.param_groups for p in g["params"]
        }:
            raise ValueError("reference belongs to learner optimizer")
        self.reference = reference
        self.role_coefficient = role_coefficient
        self.other_coefficient = other_coefficient
        self.arm = "U" if role_coefficient == 0.10 else "R"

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
            raise ValueError("F31 additional role entropy must be zero")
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
            raise FloatingPointError("F31 rollout contains nonfinite advantages/returns")
        if not np.isfinite(extra) or not 0 <= extra <= 0.04:
            raise ValueError("invalid F31 extra entropy coefficient")
        if is_role.shape != (observations.shape[0],) or is_role.dtype != np.bool_:
            raise ValueError("F31 role sidecar shape/dtype mismatch")
        flags = torch.as_tensor(is_role, dtype=torch.bool, device=device)
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1e-8
        )
        sample_count = observations.shape[0]
        if sample_count != SAMPLES_PER_UPDATE:
            raise ProtocolViolation("F31 requires complete 2048-sample updates")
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
                anchor_loss = (
                    self.other_coefficient * anchor_kl
                    if self.arm == "U"
                    else role_only_anchor_loss(
                        logits, cached_reference[indices], masks[indices], coefficients[indices]
                    )
                )
                loss = loss + anchor_loss
                if extra != 0.0:
                    role_entropy = (
                        distribution.entropy() * flags[indices].to(torch.float32)
                    ).mean()
                    loss = loss - extra * role_entropy
                if not torch.isfinite(loss):
                    raise FloatingPointError("F31 PPO loss became NaN or Inf")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F31 PPO gradient became NaN or Inf")
                self.optimizer.step()
                metrics.append(
                    {
                        "anchor_kl_minibatch": float(anchor_kl.detach().cpu()),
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
            raise RuntimeError("F31 PPO produced no minibatch updates")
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
        validate_update_metrics(result)
        if _digest(self.reference.state_dict()) != reference_before or any(
            p.grad is not None for p in self.reference.parameters()
        ):
            raise ProtocolViolation("F31 reference policy was changed")
        self.last_reference_seconds = reference_seconds
        return result
