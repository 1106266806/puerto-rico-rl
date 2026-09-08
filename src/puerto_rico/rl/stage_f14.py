"""Stage F.14 execution contract and provenance-aware G1 PPO updater.

The F.14 trainer deliberately keeps the F.4 scheduler, observation encoders,
reward, network, and optimizer configuration unchanged.  The only training
difference between the C11 vanilla and C11+G1 arms is the one-sided
shared-trunk gradient projection locked by the F.13 contract.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np

from puerto_rico.rl.compact_observation_contract import C11_CANDIDATE_ID, candidate_input_width
from puerto_rico.rl.ppo import (
    PPOConfig,
    RolloutBuffer,
    masked_categorical,
    require_torch,
    save_checkpoint,
)
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f10 import (
    F10_ADDITIONAL_ENV_STEPS,
    F10_BUCKET_COMPOSITIONS,
    F10_BUCKET_FLOORS,
    F10_BUCKETS,
    F10_HIDDEN_DIMS,
    F10_MILESTONES,
    F10_PARENT_CHECKPOINT,
    F10_PARENT_GLOBAL_STEP,
    F10_PARENT_SHA256,
    F10_REWARD_TYPE,
    F10_SMOKE_STEPS,
    F10_TARGET_MIX,
    validate_f10_contract,
)
from puerto_rico.rl.stage_f13 import (
    CONTROL_RETENTION_SET,
    F13_SET_NAMES,
    MIXED_SET,
    OTHER_SET,
    PARAMETER_GROUPS,
    f13_set_for_bucket,
    f14_design_contract,
    partition_trainable_parameters,
    project_mixed_gradient,
)
from puerto_rico.rl.stage_f13 import F14_SEED_NAMESPACES as F13_SEED_NAMESPACE_LABELS

STAGE_F14_PROTOCOL: Final[str] = "stage_f14_c11_gradient_conflict_mitigation_execution_v1"
STAGE_F14_STATE_PROTOCOL: Final[str] = "stage_f14_checkpoint_state_v1"
F14_PHASE: Final[str] = "stage_f14_gradient_mitigation"
F14_AUTHORIZATION: Final[str] = "prompt_36"
F14_PARENT_GLOBAL_STEP: Final[int] = F10_PARENT_GLOBAL_STEP
F14_PARENT_SHA256: Final[str] = F10_PARENT_SHA256
F14_PARENT_CHECKPOINT: Final[str] = F10_PARENT_CHECKPOINT
F14_ADDITIONAL_ENV_STEPS: Final[int] = F10_ADDITIONAL_ENV_STEPS
F14_MILESTONES: Final[tuple[int, ...]] = F10_MILESTONES
F14_SMOKE_STEPS: Final[int] = F10_SMOKE_STEPS
F14_ABSOLUTE_CAP: Final[int] = 1_400_000
F14_HIDDEN_DIMS: Final[tuple[int, int]] = F10_HIDDEN_DIMS
F14_REWARD_TYPE: Final[str] = F10_REWARD_TYPE
F14_TRAINING_ORDER: Final[tuple[str, ...]] = ("A_V2", "B_C11_VANILLA", "C_C11_G1")
F14_ARMS: Final[tuple[str, ...]] = F14_TRAINING_ORDER
F14_FORMAL_GAMES_PER_MODEL: Final[int] = 4_000
F14_BOOTSTRAP_REPLICATES: Final[int] = 1_000
F14_G1_EPSILON: Final[float] = 1.0e-12
F14_G1_DISTORTION_STOP_FRACTION: Final[float] = 0.25
F14_G1_DISTORTION_STOP_THRESHOLD: Final[float] = 1.0
F14_G1_RETENTION_STOP_FRACTION: Final[float] = 0.25
F14_G1_RETENTION_STOP_THRESHOLD: Final[float] = 0.25
F14_SEED_STRIDE: Final[int] = 1_000_003

# F13 reserved the namespace names but intentionally did not allocate numeric
# intervals.  These disjoint intervals are the F14 runtime allocation and do
# not overlap F10/F11 or the F13 frozen-diagnostic ranges.
F14_SEED_NAMESPACES: Final[dict[str, dict[str, int]]] = {
    "F14_TRAIN": {"start": 800_000_000, "count": 1_000_000},
    "F14_PAIRED": {"start": 801_000_000, "count": 1_000_000},
    "F14_MILESTONE": {"start": 802_000_000, "count": 1_000_000},
    "F14_HOLDOUT": {"start": 803_000_000, "count": 1_000_000},
    "F14_RECOVERY": {"start": 804_000_000, "count": 100_000},
    "F14_DETERMINISM": {"start": 805_000_000, "count": 100_000},
    "F14_BOOTSTRAP": {"start": 806_000_000, "count": 100_000},
    "F14_FIXED_PREFIX": {"start": 807_000_000, "count": 100_000},
}

F14_CONTROL_BUCKETS: Final[tuple[str, ...]] = (
    "ANCHOR_HISTORICAL",
    "STRATEGIC_DUAL",
    "EXPERT_CONTROL",
)
F14_MIXED_BUCKETS: Final[tuple[str, ...]] = ("MIXED_STRATEGIC_EXPERT",)
F14_OTHER_BUCKETS: Final[tuple[str, ...]] = ("CONVERSION_CHALLENGE",)


def f14_arm_manifest() -> dict[str, dict[str, Any]]:
    """Return the three locked F14 arm definitions."""

    return {
        "A_V2": {
            "representation": "formal-v2",
            "candidate_id": None,
            "input_width": 447,
            "mitigation": "NONE",
        },
        "B_C11_VANILLA": {
            "representation": "compact-c11",
            "candidate_id": C11_CANDIDATE_ID,
            "input_width": candidate_input_width(C11_CANDIDATE_ID),
            "mitigation": "NONE",
        },
        "C_C11_G1": {
            "representation": "compact-c11",
            "candidate_id": C11_CANDIDATE_ID,
            "input_width": candidate_input_width(C11_CANDIDATE_ID),
            "mitigation": "G1_ASYMMETRIC_TRUNK_CONFLICT_PROJECTION",
        },
    }


def make_f14_contract() -> dict[str, Any]:
    """Build the JSON-safe execution contract authorized by Prompt 36."""

    f13_contract = f14_design_contract(v2_decision="RERUN_V2")
    return {
        "protocol": STAGE_F14_PROTOCOL,
        "authorization": F14_AUTHORIZATION,
        "phase": F14_PHASE,
        "f13_contract": f13_contract,
        "parent": {
            "id": "D0",
            "checkpoint": F14_PARENT_CHECKPOINT,
            "global_step": F14_PARENT_GLOBAL_STEP,
            "sha256": F14_PARENT_SHA256,
            "read_only": True,
        },
        "arms": f14_arm_manifest(),
        "training": {
            "order": list(F14_TRAINING_ORDER),
            "additional_env_steps_per_arm": F14_ADDITIONAL_ENV_STEPS,
            "milestones": list(F14_MILESTONES),
            "absolute_cap_global_step": F14_ABSOLUTE_CAP,
            "smoke_env_steps_per_arm": F14_SMOKE_STEPS,
            "discard_smoke_before_formal": True,
            "reward": F14_REWARD_TYPE,
            "hidden_dims": list(F14_HIDDEN_DIMS),
            "learner_seat": "episode_id_mod_4",
        },
        "provenance": {
            "protocol": "stage_f13_sampling_time_provenance_v1",
            "control_buckets": list(F14_CONTROL_BUCKETS),
            "mixed_buckets": list(F14_MIXED_BUCKETS),
            "other_buckets": list(F14_OTHER_BUCKETS),
            "set_mapping": {bucket: f13_set_for_bucket(bucket) for bucket in F10_BUCKETS},
            "source_of_truth": "scheduler_sampling_time",
            "one_set_per_sample": True,
        },
        "curriculum": {
            "scheduler": "deficit_based_sample_weighted",
            "buckets": list(F10_BUCKETS),
            "target_mix": dict(F10_TARGET_MIX),
            "floors": dict(F10_BUCKET_FLOORS),
            "compositions": {key: list(value) for key, value in F10_BUCKET_COMPOSITIONS.items()},
            "unchanged_from_f10": True,
        },
        "optimizer": {
            "algorithm": "torch.optim.Adam",
            "state_transfer": "D0_with_zero_padded_new_columns",
            "amp": False,
            "order": [
                "backward_and_group_decomposition",
                "G1_projection_on_shared_trunk_only",
                "existing_gradient_clipping",
                "optimizer.step",
            ],
            "vanilla_heads": True,
        },
        "seed_namespaces": {key: dict(value) for key, value in F14_SEED_NAMESPACES.items()},
        "seed_namespace_labels": dict(F13_SEED_NAMESPACE_LABELS),
        "evaluation": {
            "milestone_protocols": 13,
            "formal_games_per_model": F14_FORMAL_GAMES_PER_MODEL,
            "balanced_seats": True,
            "bootstrap_replicates": F14_BOOTSTRAP_REPLICATES,
        },
        "gates": {
            "first_place_non_regression_delta": -0.03,
            "average_rank_non_regression_delta": -0.10,
            "score_margin_non_regression_delta": -1.5,
            "first_place_improvement_delta": 0.03,
            "average_rank_improvement_delta": 0.10,
            "score_margin_improvement_delta": 1.5,
            "mixed_min_improvement_cells": 4,
            "new_mixed_min_improvement_cells": 2,
        },
        "no_reward_change": True,
        "no_network_change": True,
        "no_curriculum_change": True,
        "no_opponent_change": True,
    }


def validate_f14_contract(contract: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Validate the hard pre-training invariants without touching an optimizer."""

    value = make_f14_contract() if contract is None else dict(contract)
    errors: list[str] = []
    if value.get("protocol") != STAGE_F14_PROTOCOL:
        errors.append("unsupported F14 protocol")
    if value.get("authorization") != F14_AUTHORIZATION:
        errors.append("F14 authorization must be prompt_36")
    if value.get("parent", {}).get("id") != "D0":
        errors.append("F14 parent must be D0")
    parent = value.get("parent", {})
    if not isinstance(parent, Mapping):
        parent = {}
    if int(parent.get("global_step", -1)) != F14_PARENT_GLOBAL_STEP:
        errors.append("F14 parent step must be 1,300,000")
    if str(parent.get("sha256", "")).upper() != F14_PARENT_SHA256:
        errors.append("F14 parent SHA-256 mismatch")
    if parent.get("read_only") is not True:
        errors.append("F14 parent must be read-only")
    if tuple(value.get("training", {}).get("order", ())) != F14_TRAINING_ORDER:
        errors.append("F14 training order must be A -> B -> C")
    training = value.get("training", {})
    if not isinstance(training, Mapping):
        training = {}
    for key, expected in (
        ("additional_env_steps_per_arm", F14_ADDITIONAL_ENV_STEPS),
        ("absolute_cap_global_step", F14_ABSOLUTE_CAP),
        ("smoke_env_steps_per_arm", F14_SMOKE_STEPS),
    ):
        if int(training.get(key, -1)) != expected:
            errors.append(f"F14 {key} changed")
    if list(training.get("milestones", ())) != list(F14_MILESTONES):
        errors.append("F14 milestone schedule changed")
    if training.get("discard_smoke_before_formal") is not True:
        errors.append("F14 smoke weights must be discarded")
    if (
        training.get("reward") != F14_REWARD_TYPE
        or tuple(training.get("hidden_dims", ())) != F14_HIDDEN_DIMS
    ):
        errors.append("F14 reward/network contract changed")
    arms = value.get("arms", {})
    if not isinstance(arms, Mapping) or tuple(arms) != F14_ARMS:
        errors.append("F14 arms must be A_V2, B_C11_VANILLA, C_C11_G1")
    else:
        expected_arms = f14_arm_manifest()
        for arm in F14_ARMS:
            if dict(arms[arm]) != expected_arms[arm]:
                errors.append(f"F14 arm contract mismatch: {arm}")
    provenance = value.get("provenance", {})
    if not isinstance(provenance, Mapping):
        provenance = {}
    if provenance.get("source_of_truth") != "scheduler_sampling_time":
        errors.append("F14 provenance must come from scheduler sampling")
    if provenance.get("one_set_per_sample") is not True:
        errors.append("F14 provenance must assign one set per sample")
    if dict(provenance.get("set_mapping", {})) != {
        bucket: f13_set_for_bucket(bucket) for bucket in F10_BUCKETS
    }:
        errors.append("F14 provenance mapping changed")
    if value.get("optimizer", {}).get("amp") is not False:
        errors.append("F14 AMP must remain disabled")
    if value.get("no_reward_change") is not True:
        errors.append("F14 reward-change guard is disabled")
    if value.get("no_network_change") is not True:
        errors.append("F14 network-change guard is disabled")
    if validate_f10_contract()["status"] != "PASS":
        errors.append("F10 contract no longer validates")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "protocol": STAGE_F14_PROTOCOL,
        "arms": f14_arm_manifest(),
        "parent": {"global_step": F14_PARENT_GLOBAL_STEP, "sha256": F14_PARENT_SHA256},
        "optimizer_updates_authorized": True,
    }


def f14_seed_for(namespace: str, index: int) -> int:
    """Return one deterministic seed in a disjoint F14 namespace."""

    try:
        bounds = F14_SEED_NAMESPACES[namespace]
    except KeyError as error:
        raise ValueError(f"unknown F14 seed namespace: {namespace}") from error
    if not 0 <= index < int(bounds["count"]):
        raise ValueError(f"seed index {index} is outside namespace {namespace}")
    return int(bounds["start"]) + index * F14_SEED_STRIDE


def _copy_gradients(model: Any) -> dict[str, Any]:
    torch = require_torch()
    result: dict[str, Any] = {}
    for name, parameter in model.named_parameters():
        if parameter.grad is None:
            result[name] = torch.zeros_like(parameter)
        else:
            result[name] = parameter.grad.detach().clone()
    return result


def _vector_from_group(gradients: Mapping[str, Any], names: Sequence[str]) -> Any:
    torch = require_torch()
    return torch.cat([gradients[name].reshape(-1) for name in names])


def _set_gradients(model: Any, gradients: Mapping[str, Any]) -> None:
    for name, parameter in model.named_parameters():
        parameter.grad = gradients[name].detach().clone()


def _split_vector(
    vector: Any, gradients: Mapping[str, Any], names: Sequence[str]
) -> dict[str, Any]:
    result = dict(gradients)
    offset = 0
    for name in names:
        shape = gradients[name].shape
        size = int(gradients[name].numel())
        result[name] = vector[offset : offset + size].reshape(shape)
        offset += size
    if offset != int(vector.numel()):
        raise RuntimeError("F14 projected gradient vector did not cover shared trunk")
    return result


class F14PPOUpdater:
    """PPO updater with optional F13 G1 shared-trunk projection.

    The vanilla mode follows ``PPOUpdater``'s full-rollout advantage
    normalization, minibatch mean reduction, clipping, and Adam ordering.  In
    G1 mode, the full vanilla gradients are retained for both heads while the
    shared trunk is reconstructed from scheduler-time provenance groups using
    the true sample counts.
    """

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        *,
        mitigation: bool,
        runtime_state: Mapping[str, Any] | None = None,
    ) -> None:
        torch = require_torch()
        self.model = model
        self.config = config
        self.mitigation = bool(mitigation)
        self.optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
        self.partition = partition_trainable_parameters(model)
        self._counters = {
            "total_update_units": 0,
            "conflict_update_count": 0,
            "projection_update_count": 0,
            "fallback_update_count": 0,
            "head_gradient_mismatch_count": 0,
        }
        if runtime_state is not None:
            self._restore_runtime(runtime_state)
        self.last_diagnostics: list[dict[str, float]] = []

    def _restore_runtime(self, state: Mapping[str, Any]) -> None:
        counters = state.get("counters", {})
        if isinstance(counters, Mapping):
            for key in self._counters:
                if key in counters:
                    self._counters[key] = int(counters[key])

    def runtime_state(self) -> dict[str, Any]:
        return {
            "protocol": "stage_f14_g1_runtime_v1",
            "mitigation": self.mitigation,
            "counters": dict(self._counters),
            "parameter_groups": {
                group: list(self.partition.groups[group]) for group in PARAMETER_GROUPS
            },
        }

    @property
    def counters(self) -> dict[str, int]:
        return dict(self._counters)

    @staticmethod
    def _loss(
        model: Any,
        observations: Any,
        masks: Any,
        actions: Any,
        old_log_probs: Any,
        advantages: Any,
        returns: Any,
        config: PPOConfig,
    ) -> tuple[Any, dict[str, float]]:
        torch = require_torch()
        logits, values = model(observations)
        distribution = masked_categorical(logits, masks)
        new_log_probs = distribution.log_prob(actions)
        entropy = distribution.entropy().mean()
        ratio = (new_log_probs - old_log_probs).exp()
        unclipped = ratio * advantages
        clipped = ratio.clamp(1.0 - config.clip_coef, 1.0 + config.clip_coef)
        policy_loss = -torch.minimum(unclipped, clipped * advantages).mean()
        value_loss = 0.5 * (returns - values).pow(2).mean()
        loss = policy_loss + config.value_coef * value_loss - config.entropy_coef * entropy
        if not torch.isfinite(loss):
            raise FloatingPointError("F14 PPO loss became NaN or Inf")
        return loss, {
            "policy_loss": float(policy_loss.detach().cpu()),
            "value_loss": float(value_loss.detach().cpu()),
            "entropy": float(entropy.detach().cpu()),
            "approx_kl": float((old_log_probs - new_log_probs).mean().detach().cpu()),
            "clip_fraction": float(
                (torch.abs(ratio - 1.0) > config.clip_coef).float().mean().detach().cpu()
            ),
        }

    def _mean_diagnostic(self, rows: Sequence[Mapping[str, float]]) -> dict[str, float]:
        if not rows:
            return {
                "f14_conflict_fraction": 0.0,
                "f14_projection_fraction": 0.0,
                "f14_fallback_fraction": 0.0,
                "f14_mixed_retention": 1.0,
                "f14_final_gradient_distortion": 0.0,
                "f14_head_gradient_mismatch": 0.0,
            }
        fields = (
            "cosine_before",
            "dot_before",
            "cosine_after",
            "dot_after",
            "projection_norm",
            "mixed_retention",
            "final_gradient_distortion",
            "head_gradient_mismatch",
        )
        result = {
            f"f14_{field}": float(np.mean([float(row[field]) for row in rows])) for field in fields
        }
        result.update(
            {
                "f14_conflict_fraction": float(np.mean([bool(row["conflict"]) for row in rows])),
                "f14_projection_fraction": float(
                    np.mean([bool(row["projection_applied"]) for row in rows])
                ),
                "f14_fallback_fraction": float(np.mean([bool(row["fallback"]) for row in rows])),
                "f14_control_rows": float(np.mean([row["n_control"] for row in rows])),
                "f14_mixed_rows": float(np.mean([row["n_mixed"] for row in rows])),
                "f14_other_rows": float(np.mean([row["n_other"] for row in rows])),
            }
        )
        return result

    def _record_runtime(self, diagnostic: dict[str, float]) -> None:
        self._counters["total_update_units"] += 1
        if diagnostic.get("conflict", 0.0):
            self._counters["conflict_update_count"] += 1
        if diagnostic.get("projection_applied", 0.0):
            self._counters["projection_update_count"] += 1
        if diagnostic.get("fallback", 0.0):
            self._counters["fallback_update_count"] += 1
        if diagnostic.get("head_gradient_mismatch", 0.0) > 0.0:
            self._counters["head_gradient_mismatch_count"] += 1

    def update(
        self,
        buffer: RolloutBuffer,
        provenance_rows: Sequence[Mapping[str, Any]] | None = None,
    ) -> dict[str, float]:
        torch = require_torch()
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
            raise FloatingPointError("F14 rollout contains NaN or Inf advantages/returns")
        advantages = (advantages - advantages.mean()) / advantages.std(unbiased=False).clamp_min(
            1.0e-8
        )
        sample_count = int(observations.shape[0])
        if self.mitigation:
            if provenance_rows is None or len(provenance_rows) != sample_count:
                raise ValueError("F14 G1 update requires one provenance row per sample")
            group_labels = np.asarray(
                [str(row.get("source_set_id", "")) for row in provenance_rows], dtype=object
            )
            if any(label not in F13_SET_NAMES for label in group_labels.tolist()):
                raise ValueError("F14 provenance contains an unknown source set")
        else:
            group_labels = np.empty(sample_count, dtype=object)
        minibatch = min(self.config.minibatch_size, sample_count)
        metrics: list[dict[str, float]] = []
        all_diagnostics: list[dict[str, float]] = []
        shared_names = self.partition.groups["shared_trunk"]
        head_names = self.partition.groups["policy_head"] + self.partition.groups["value_head"]
        for _ in range(self.config.update_epochs):
            permutation = torch.randperm(sample_count, device=device)
            for start in range(0, sample_count, minibatch):
                indices = permutation[start : start + minibatch]
                self.optimizer.zero_grad(set_to_none=True)
                full_loss, full_metrics = self._loss(
                    self.model,
                    observations[indices],
                    masks[indices],
                    actions[indices],
                    old_log_probs[indices],
                    advantages[indices],
                    returns[indices],
                    self.config,
                )
                full_loss.backward()
                full_gradients = _copy_gradients(self.model)
                diagnostic: dict[str, float] = {
                    "n_control": 0.0,
                    "n_mixed": 0.0,
                    "n_other": 0.0,
                    "dot_before": 0.0,
                    "cosine_before": 0.0,
                    "dot_after": 0.0,
                    "cosine_after": 0.0,
                    "projection_norm": 0.0,
                    "mixed_retention": 1.0,
                    "final_gradient_distortion": 0.0,
                    "head_gradient_mismatch": 0.0,
                    "conflict": 0.0,
                    "projection_applied": 0.0,
                    "fallback": 0.0,
                }
                if self.mitigation:
                    selected = indices.detach().cpu().numpy()
                    group_gradients: dict[str, dict[str, Any] | None] = {}
                    group_counts: dict[str, int] = {}
                    for group in F13_SET_NAMES:
                        local_mask = group_labels[selected] == group
                        group_indices = indices[
                            torch.as_tensor(local_mask, dtype=torch.bool, device=device)
                        ]
                        count = int(group_indices.shape[0])
                        group_counts[group] = count
                        if count == 0:
                            group_gradients[group] = None
                            continue
                        self.optimizer.zero_grad(set_to_none=True)
                        group_loss, _ = self._loss(
                            self.model,
                            observations[group_indices],
                            masks[group_indices],
                            actions[group_indices],
                            old_log_probs[group_indices],
                            advantages[group_indices],
                            returns[group_indices],
                            self.config,
                        )
                        group_loss.backward()
                        group_gradients[group] = _copy_gradients(self.model)
                    self.optimizer.zero_grad(set_to_none=True)
                    diagnostic["n_control"] = float(group_counts[CONTROL_RETENTION_SET])
                    diagnostic["n_mixed"] = float(group_counts[MIXED_SET])
                    diagnostic["n_other"] = float(group_counts[OTHER_SET])
                    fallback = (
                        group_counts[CONTROL_RETENTION_SET] == 0 or group_counts[MIXED_SET] == 0
                    )
                    diagnostic["fallback"] = float(fallback)
                    if fallback:
                        final_gradients = full_gradients
                    else:
                        if (
                            group_gradients[CONTROL_RETENTION_SET] is None
                            or group_gradients[MIXED_SET] is None
                        ):
                            raise RuntimeError("F14 G1 group gradient unexpectedly missing")
                        control = _vector_from_group(
                            group_gradients[CONTROL_RETENTION_SET], shared_names
                        )
                        mixed = _vector_from_group(group_gradients[MIXED_SET], shared_names)
                        control_np = control.detach().cpu().numpy()
                        mixed_np = mixed.detach().cpu().numpy()
                        projected_np = project_mixed_gradient(
                            control_np, mixed_np, epsilon=F14_G1_EPSILON
                        )
                        projected = torch.as_tensor(
                            projected_np, dtype=control.dtype, device=device
                        )
                        other = (
                            _vector_from_group(group_gradients[OTHER_SET], shared_names)
                            if group_gradients[OTHER_SET] is not None
                            else torch.zeros_like(control)
                        )
                        denominator = float(sum(group_counts.values()))
                        final_shared = (
                            group_counts[CONTROL_RETENTION_SET] * control
                            + group_counts[MIXED_SET] * projected
                            + group_counts[OTHER_SET] * other
                        ) / denominator
                        final_gradients = dict(full_gradients)
                        final_gradients.update(
                            _split_vector(final_shared, full_gradients, shared_names)
                        )
                        before_dot = float(torch.dot(mixed, control).detach().cpu())
                        after_dot = float(torch.dot(projected, control).detach().cpu())
                        control_norm = float(torch.linalg.vector_norm(control).detach().cpu())
                        mixed_norm = float(torch.linalg.vector_norm(mixed).detach().cpu())
                        projected_norm = float(torch.linalg.vector_norm(projected).detach().cpu())
                        projection_applied = bool(
                            before_dot < 0.0 and control_norm * control_norm > F14_G1_EPSILON
                        )
                        diagnostic.update(
                            {
                                "dot_before": before_dot,
                                "cosine_before": before_dot
                                / (control_norm * mixed_norm + F14_G1_EPSILON),
                                "dot_after": after_dot,
                                "cosine_after": after_dot
                                / (control_norm * projected_norm + F14_G1_EPSILON),
                                "projection_norm": float(
                                    torch.linalg.vector_norm(projected - mixed).detach().cpu()
                                ),
                                "mixed_retention": projected_norm / (mixed_norm + F14_G1_EPSILON),
                                "final_gradient_distortion": float(
                                    torch.linalg.vector_norm(
                                        final_shared
                                        - _vector_from_group(full_gradients, shared_names)
                                    )
                                    .detach()
                                    .cpu()
                                )
                                / (
                                    float(
                                        torch.linalg.vector_norm(
                                            _vector_from_group(full_gradients, shared_names)
                                        )
                                        .detach()
                                        .cpu()
                                    )
                                    + F14_G1_EPSILON
                                ),
                                "conflict": float(before_dot < 0.0),
                                "projection_applied": float(projection_applied),
                                "head_gradient_mismatch": max(
                                    [
                                        float(
                                            torch.max(
                                                torch.abs(
                                                    final_gradients[name] - full_gradients[name]
                                                )
                                            )
                                            .detach()
                                            .cpu()
                                        )
                                        for name in head_names
                                    ]
                                    or [0.0]
                                ),
                            }
                        )
                    _set_gradients(self.model, final_gradients)
                else:
                    final_gradients = full_gradients
                grad_norm = torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.max_grad_norm
                )
                if not torch.isfinite(grad_norm):
                    raise FloatingPointError("F14 gradient norm became NaN or Inf")
                self.optimizer.step()
                if not all(
                    torch.isfinite(parameter).all() for parameter in self.model.parameters()
                ):
                    raise FloatingPointError("F14 parameter update became NaN or Inf")
                metrics.append({**full_metrics, "grad_norm": float(grad_norm.detach().cpu())})
                if self.mitigation:
                    self._record_runtime(diagnostic)
                    all_diagnostics.append(diagnostic)
        if not metrics:
            raise RuntimeError("F14 PPO produced no minibatch updates")
        self.last_diagnostics = all_diagnostics
        result = {key: float(np.mean([metric[key] for metric in metrics])) for key in metrics[0]}
        result.update(self._mean_diagnostic(all_diagnostics))
        result.update({f"f14_{key}": float(value) for key, value in self._counters.items()})
        return result


def save_stage_f14_checkpoint(
    path: str | os.PathLike[str],
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f14_state: Mapping[str, Any],
) -> Any:
    """Save PPO state plus the complete F14 recovery envelope atomically."""

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    try:
        save_checkpoint(
            temporary,
            model,
            optimizer,
            config,
            global_env_steps,
            update_count,
            seed,
            episode_cursor,
        )
        torch = require_torch()
        payload = torch.load(temporary, map_location=config.device, weights_only=False)
        payload["stage_f14_state"] = dict(stage_f14_state)
        torch.save(payload, temporary)
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return output


def load_stage_f14_state(path: str | os.PathLike[str], config: PPOConfig) -> dict[str, Any] | None:
    """Load and validate the F14 recovery envelope from a checkpoint."""

    torch = require_torch()
    payload = torch.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f14_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("F14 checkpoint state is malformed")
    if value.get("protocol") != STAGE_F14_STATE_PROTOCOL:
        raise ValueError("unsupported Stage F14 checkpoint state protocol")
    return dict(value)


def checkpoint_identity_f14(path: str | os.PathLike[str], config: PPOConfig) -> dict[str, Any]:
    """Return stable identity and hash data for a F14 checkpoint."""

    torch = require_torch()
    payload = torch.load(Path(path), map_location=config.device, weights_only=False)
    state = payload.get("stage_f14_state")
    return {
        "path": str(path),
        "sha256": sha256_file(Path(path)),
        "global_env_steps": int(payload["global_env_steps"]),
        "update_count": int(payload["update_count"]),
        "episode_cursor": int(payload.get("episode_cursor", 0)),
        "optimizer_state_entries": len(payload.get("optimizer_state", {}).get("state", {})),
        "has_stage_f14_state": isinstance(state, Mapping),
        "arm": None if not isinstance(state, Mapping) else state.get("arm"),
        "mitigation": None if not isinstance(state, Mapping) else state.get("mitigation"),
    }


__all__ = [
    "F14_ABSOLUTE_CAP",
    "F14_ADDITIONAL_ENV_STEPS",
    "F14_ARMS",
    "F14_BOOTSTRAP_REPLICATES",
    "F14_FORMAL_GAMES_PER_MODEL",
    "F14_G1_DISTORTION_STOP_FRACTION",
    "F14_G1_DISTORTION_STOP_THRESHOLD",
    "F14_G1_EPSILON",
    "F14_G1_RETENTION_STOP_FRACTION",
    "F14_G1_RETENTION_STOP_THRESHOLD",
    "F14_HIDDEN_DIMS",
    "F14_MILESTONES",
    "F14_PARENT_CHECKPOINT",
    "F14_PARENT_GLOBAL_STEP",
    "F14_PARENT_SHA256",
    "F14_PHASE",
    "F14_REWARD_TYPE",
    "F14_SEED_NAMESPACES",
    "F14_SEED_STRIDE",
    "F14_SMOKE_STEPS",
    "F14_TRAINING_ORDER",
    "F14PPOUpdater",
    "STAGE_F14_PROTOCOL",
    "STAGE_F14_STATE_PROTOCOL",
    "checkpoint_identity_f14",
    "f14_arm_manifest",
    "f14_seed_for",
    "load_stage_f14_state",
    "make_f14_contract",
    "save_stage_f14_checkpoint",
    "validate_f14_contract",
]
