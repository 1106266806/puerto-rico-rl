"""Stage F13 frozen blocker-resolution contracts and diagnostics.

This module contains only provenance, gradient-decomposition, and future-arm
contracts.  It intentionally has no optimizer, training loop, or checkpoint
writer.  The F13 diagnostic runner may use these helpers to inspect a frozen
C11 policy without changing its parameters.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np

from puerto_rico.rl.stage_f4 import F4_BUCKETS

F13_PROTOCOL: Final[str] = "stage_f13_full_blocker_resolution_design_v1"
F13_PROVENANCE_PROTOCOL: Final[str] = "stage_f13_sampling_time_provenance_v1"
F13_GRADIENT_PROTOCOL: Final[str] = "stage_f13_gradient_decomposition_v1"

CONTROL_RETENTION_SET: Final[str] = "CONTROL_RETENTION_SET"
MIXED_SET: Final[str] = "MIXED_SET"
OTHER_SET: Final[str] = "OTHER_SET"
F13_SET_NAMES: Final[tuple[str, ...]] = (
    CONTROL_RETENTION_SET,
    MIXED_SET,
    OTHER_SET,
)

# This is deliberately a total mapping from the unchanged F4 native bucket
# contract.  A row receives exactly one F13 set at scheduler sampling time.
F13_SET_BY_BUCKET: Final[dict[str, str]] = {
    "ANCHOR_HISTORICAL": CONTROL_RETENTION_SET,
    "STRATEGIC_DUAL": CONTROL_RETENTION_SET,
    "EXPERT_CONTROL": CONTROL_RETENTION_SET,
    "MIXED_STRATEGIC_EXPERT": MIXED_SET,
    "CONVERSION_CHALLENGE": OTHER_SET,
}

PARAMETER_GROUPS: Final[tuple[str, ...]] = (
    "shared_trunk",
    "policy_head",
    "value_head",
)

# F13 uses a disjoint namespace for diagnostic environment seeds.  These are
# not F4/F10 training cursors and are never passed to an optimizer or saver.
F13_PROVENANCE_SEED_START: Final[int] = 700_000_000
F13_PROVENANCE_SEED_STRIDE: Final[int] = 1_000_003
F13_DETERMINISM_SEED_START: Final[int] = 701_000_000
F13_PERFORMANCE_SEED_START: Final[int] = 702_000_000

F14_SEED_NAMESPACES: Final[dict[str, str]] = {
    "F14_TRAIN": "stage_f14_train",
    "F14_MILESTONE": "stage_f14_milestone",
    "F14_HOLDOUT": "stage_f14_holdout",
    "F14_RECOVERY": "stage_f14_recovery",
    "F14_DETERMINISM": "stage_f14_determinism",
    "F14_BOOTSTRAP": "stage_f14_bootstrap",
    "F14_FIXED_PREFIX": "stage_f14_fixed_prefix",
    "F14_PAIRED": "stage_f14_paired",
}


def validate_provenance_contract() -> None:
    """Fail loudly if the locked F4-to-F13 bucket mapping drifts."""

    if set(F13_SET_BY_BUCKET) != set(F4_BUCKETS):
        raise AssertionError("F13 provenance mapping is not total over F4 buckets")
    if set(F13_SET_BY_BUCKET.values()) != set(F13_SET_NAMES):
        raise AssertionError("F13 provenance mapping does not cover exactly three sets")


validate_provenance_contract()


def f13_set_for_bucket(bucket: str) -> str:
    """Map one native scheduler bucket to exactly one F13 diagnostic set."""

    try:
        return F13_SET_BY_BUCKET[bucket]
    except KeyError as error:
        raise ValueError(f"unknown F4 scheduler bucket: {bucket}") from error


def provenance_payload(
    *,
    episode_id: int,
    learner_seat: int,
    source_bucket_id: str,
    source_composition_id: str,
    sample_index: int,
) -> dict[str, Any]:
    """Build the immutable row-level provenance record."""

    source_set = f13_set_for_bucket(source_bucket_id)
    return {
        "protocol": F13_PROVENANCE_PROTOCOL,
        "episode_id": int(episode_id),
        "learner_seat": int(learner_seat),
        "source_bucket_id": source_bucket_id,
        "source_composition_id": source_composition_id,
        "source_set_id": source_set,
        "sample_index": int(sample_index),
    }


def canonical_json_digest(payload: Any) -> str:
    """Return a stable SHA256 digest for JSON-safe diagnostic metadata."""

    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def provenance_sequence_digest(rows: Sequence[Mapping[str, Any]]) -> str:
    """Digest scheduler-time provenance in collection order."""

    fields = (
        "episode_id",
        "learner_seat",
        "source_bucket_id",
        "source_composition_id",
        "source_set_id",
        "sample_index",
    )
    return canonical_json_digest([{field: row[field] for field in fields} for row in rows])


def audit_ppo_weighting() -> dict[str, Any]:
    """Document the actual PPO reduction contract audited for F13.

    The values mirror ``PPOUpdater.update``: samples have unit weight, the
    advantage is normalized once across the flattened rollout, and each
    minibatch uses a uniform mean.  This is an audit result, not a training
    configuration switch.
    """

    return {
        "protocol": "stage_f13_ppo_weight_audit_v1",
        "sample_weighting": "uniform_sample_mean",
        "explicit_sample_weights": False,
        "advantage_normalization": "full_flattened_rollout_before_minibatch_loop",
        "minibatch_reduction": "uniform_mean",
        "loss": "policy_plus_value_coef_times_value_minus_entropy_coef_times_entropy",
        "gradient_clipping": "after_backward_before_optimizer_step",
        "amp": False,
        "optimizer": "torch.optim.Adam_from_training_runtime_only",
    }


@dataclass(frozen=True, slots=True)
class ParameterPartition:
    """Mutually exclusive and complete trainable parameter partition."""

    groups: dict[str, tuple[str, ...]]
    numel: dict[str, int]

    def all_names(self) -> tuple[str, ...]:
        return tuple(name for group in PARAMETER_GROUPS for name in self.groups[group])


def partition_trainable_parameters(model: Any) -> ParameterPartition:
    """Partition a shared actor-critic into trunk, policy, and value heads."""

    groups: dict[str, list[str]] = {group: [] for group in PARAMETER_GROUPS}
    numel = {group: 0 for group in PARAMETER_GROUPS}
    for name, parameter in model.named_parameters():
        if not getattr(parameter, "requires_grad", False):
            continue
        if name.startswith("trunk."):
            group = "shared_trunk"
        elif name.startswith("policy_head."):
            group = "policy_head"
        elif name.startswith("value_head."):
            group = "value_head"
        else:
            raise ValueError(f"unclassified trainable parameter: {name}")
        groups[group].append(name)
        numel[group] += int(parameter.numel())
    frozen = {group: tuple(names) for group, names in groups.items()}
    names = [name for group in PARAMETER_GROUPS for name in frozen[group]]
    if len(names) != len(set(names)):
        raise AssertionError("parameter partition contains duplicate names")
    if not all(frozen.values()):
        raise AssertionError("parameter partition contains an empty trainable group")
    return ParameterPartition(groups=frozen, numel=numel)


def _as_vector(value: Any) -> np.ndarray:
    array = np.asarray(value, dtype=np.float64).reshape(-1)
    if not np.isfinite(array).all():
        raise ValueError("gradient vector contains NaN or Inf")
    return array


def project_mixed_gradient(
    control_gradient: Any,
    mixed_gradient: Any,
    *,
    epsilon: float = 1e-12,
) -> np.ndarray:
    """Apply the locked one-sided G1 projection to the mixed gradient only."""

    control = _as_vector(control_gradient)
    mixed = _as_vector(mixed_gradient)
    if control.shape != mixed.shape:
        raise ValueError("control and mixed gradients must have equal shape")
    if epsilon <= 0.0:
        raise ValueError("projection epsilon must be positive")
    dot = float(np.dot(mixed, control))
    denominator = float(np.dot(control, control)) + epsilon
    if dot < 0.0 and float(np.dot(control, control)) > epsilon:
        return mixed - (dot / denominator) * control
    return mixed.copy()


def projection_metrics(
    control_gradient: Any, mixed_gradient: Any, projected: Any
) -> dict[str, float]:
    """Return finite pre/post dot, norm, cosine, and retention diagnostics."""

    control = _as_vector(control_gradient)
    mixed = _as_vector(mixed_gradient)
    result = _as_vector(projected)
    if control.shape != mixed.shape or control.shape != result.shape:
        raise ValueError("projection metric vectors must have equal shape")
    control_norm = float(np.linalg.norm(control))
    mixed_norm = float(np.linalg.norm(mixed))
    projected_norm = float(np.linalg.norm(result))
    before_dot = float(np.dot(mixed, control))
    after_dot = float(np.dot(result, control))
    before_cosine = before_dot / (mixed_norm * control_norm + 1e-12)
    after_cosine = after_dot / (projected_norm * control_norm + 1e-12)
    return {
        "dot_before": before_dot,
        "dot_after": after_dot,
        "cosine_before": before_cosine,
        "cosine_after": after_cosine,
        "control_norm": control_norm,
        "mixed_norm": mixed_norm,
        "projected_norm": projected_norm,
        "projection_norm": float(np.linalg.norm(result - mixed)),
        "retention": projected_norm / (mixed_norm + 1e-12),
    }


def aggregate_group_gradients(
    gradients: Mapping[str, Any],
    counts: Mapping[str, int] | Mapping[str, float],
) -> np.ndarray:
    """Aggregate group-mean gradients using sample mass, never equal weights."""

    missing = [name for name in F13_SET_NAMES if name not in gradients or name not in counts]
    if missing:
        raise ValueError(f"missing gradient groups: {missing}")
    total = float(sum(float(counts[name]) for name in F13_SET_NAMES))
    if total <= 0.0:
        raise ValueError("gradient aggregation requires positive sample mass")
    vectors = [_as_vector(gradients[name]) for name in F13_SET_NAMES]
    if len({vector.shape for vector in vectors}) != 1:
        raise ValueError("gradient groups must have equal shape")
    result = np.zeros_like(vectors[0])
    for name, vector in zip(F13_SET_NAMES, vectors, strict=True):
        result += (float(counts[name]) / total) * vector
    return result


def g1_trunk_gradient(
    gradients: Mapping[str, Any],
    counts: Mapping[str, int] | Mapping[str, float],
) -> np.ndarray:
    """Return the G1 shared-trunk update direction for one update-like batch."""

    control = _as_vector(gradients[CONTROL_RETENTION_SET])
    mixed_projected = project_mixed_gradient(control, gradients[MIXED_SET])
    other = _as_vector(gradients[OTHER_SET])
    total = float(sum(float(counts[name]) for name in F13_SET_NAMES))
    if total <= 0.0:
        raise ValueError("G1 requires positive sample mass")
    return (
        float(counts[CONTROL_RETENTION_SET]) * control
        + float(counts[MIXED_SET]) * mixed_projected
        + float(counts[OTHER_SET]) * other
    ) / total


def g1_or_vanilla_trunk_gradient(
    gradients: Mapping[str, Any],
    counts: Mapping[str, int] | Mapping[str, float],
) -> tuple[np.ndarray, str]:
    """Apply G1 or use vanilla aggregation when a required group is empty."""

    if float(counts.get(CONTROL_RETENTION_SET, 0.0)) <= 0.0 or float(
        counts.get(MIXED_SET, 0.0)
    ) <= 0.0:
        return aggregate_group_gradients(gradients, counts), "VANILLA_EMPTY_GROUP_FALLBACK"
    return g1_trunk_gradient(gradients, counts), "G1"


def f14_design_contract(*, v2_decision: str = "RERUN_V2") -> dict[str, Any]:
    """Return the frozen F14 comparison contract prepared by F13."""

    if v2_decision not in {"REUSE_F11_V2", "RERUN_V2"}:
        raise ValueError("invalid V2 decision")
    return {
        "protocol": "stage_f14_execution_contract_v1",
        "v2_decision": v2_decision,
        "arms": ["C11_VANILLA", "C11_G1"],
        "parent": "official C11 checkpoint at 1.3M",
        "milestones": [1_325_000, 1_350_000, 1_375_000, 1_400_000],
        "new_seed_namespaces": dict(F14_SEED_NAMESPACES),
        "optimizer_order": [
            "backward_and_group_decomposition",
            "G1_projection_on_shared_trunk_only",
            "existing_gradient_clipping",
            "existing_Adam_step",
        ],
        "optimizer_state": "same Adam hyperparameters and D0 state-transfer policy for both arms",
        "holdout": {
            "games_per_model": 4000,
            "balanced_seats": True,
            "bootstrap_replicates": 1000,
            "order": ["G1_vs_V2", "G1_vs_C11_VANILLA", "G1_vs_D0"],
        },
        "promotion_gate": "MITIGATION_REPRESENTATION_PASS_then_formal_holdout_all_gates",
    }


def ppo_gradient_vectors(
    model: Any,
    batch: Mapping[str, Any],
    *,
    normalized_advantages: Any | None = None,
    clip_coef: float = 0.2,
    value_coef: float = 0.5,
    entropy_coef: float = 0.01,
) -> tuple[dict[str, np.ndarray], dict[str, float]]:
    """Compute one PPO loss gradient without constructing or stepping an optimizer.

    ``normalized_advantages`` is accepted so set-specific gradients can use
    the exact full-batch normalization performed by the trainer.  The caller
    must pass the corresponding subset when calculating a group mean.
    """

    from puerto_rico.rl.ppo import masked_categorical, require_torch

    t = require_torch()
    observations = t.as_tensor(batch["observations"], dtype=t.float32)
    masks = t.as_tensor(batch["action_masks"], dtype=t.bool)
    actions = t.as_tensor(batch["actions"], dtype=t.int64)
    old_log_probs = t.as_tensor(batch["log_probs"], dtype=t.float32)
    returns = t.as_tensor(batch["returns"], dtype=t.float32)
    raw_advantages = t.as_tensor(batch["advantages"], dtype=t.float32)
    if normalized_advantages is None:
        advantages = (raw_advantages - raw_advantages.mean()) / raw_advantages.std(
            unbiased=False
        ).clamp_min(1e-8)
    else:
        advantages = t.as_tensor(normalized_advantages, dtype=t.float32)
    if observations.ndim != 2 or observations.shape[0] == 0:
        raise ValueError("PPO diagnostic batch must contain non-empty two-dimensional observations")
    if not t.isfinite(advantages).all() or not t.isfinite(returns).all():
        raise ValueError("PPO diagnostic batch contains non-finite targets")
    if advantages.shape != actions.shape or returns.shape != actions.shape:
        raise ValueError("PPO diagnostic batch fields have incompatible shapes")

    was_training = bool(model.training)
    model.eval()
    model.zero_grad(set_to_none=True)
    logits, values = model(observations)
    distribution = masked_categorical(logits, masks)
    new_log_probs = distribution.log_prob(actions)
    entropy = distribution.entropy().mean()
    ratio = (new_log_probs - old_log_probs).exp()
    unclipped = ratio * advantages
    clipped = ratio.clamp(1.0 - clip_coef, 1.0 + clip_coef)
    policy_loss = -t.minimum(unclipped, clipped * advantages).mean()
    value_loss = 0.5 * (returns - values).pow(2).mean()
    loss = policy_loss + value_coef * value_loss - entropy_coef * entropy
    if not t.isfinite(loss):
        raise ValueError("PPO diagnostic loss is non-finite")
    loss.backward()
    gradients: dict[str, np.ndarray] = {}
    for name, parameter in model.named_parameters():
        if parameter.grad is None:
            gradients[name] = np.zeros(parameter.numel(), dtype=np.float64)
        else:
            values_array = parameter.grad.detach().cpu().numpy().astype(np.float64, copy=True)
            if not np.isfinite(values_array).all():
                raise ValueError(f"PPO diagnostic gradient is non-finite: {name}")
            gradients[name] = values_array.reshape(-1)
    metrics = {
        "loss": float(loss.detach().cpu()),
        "policy_loss": float(policy_loss.detach().cpu()),
        "value_loss": float(value_loss.detach().cpu()),
        "entropy": float(entropy.detach().cpu()),
    }
    model.zero_grad(set_to_none=True)
    model.train(was_training)
    return gradients, metrics


__all__ = [
    "CONTROL_RETENTION_SET",
    "F13_GRADIENT_PROTOCOL",
    "F13_PROVENANCE_PROTOCOL",
    "F13_PROTOCOL",
    "F13_SET_BY_BUCKET",
    "F13_SET_NAMES",
    "F14_SEED_NAMESPACES",
    "MIXED_SET",
    "OTHER_SET",
    "PARAMETER_GROUPS",
    "ParameterPartition",
    "aggregate_group_gradients",
    "audit_ppo_weighting",
    "canonical_json_digest",
    "f13_set_for_bucket",
    "f14_design_contract",
    "g1_trunk_gradient",
    "g1_or_vanilla_trunk_gradient",
    "partition_trainable_parameters",
    "ppo_gradient_vectors",
    "project_mixed_gradient",
    "projection_metrics",
    "provenance_payload",
    "provenance_sequence_digest",
    "validate_provenance_contract",
]
