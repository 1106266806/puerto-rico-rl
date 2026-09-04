"""Read-only Stage F.12 optimization and credit diagnostics.

The F.12 protocol deliberately lives outside the PPO trainer.  It provides
small, deterministic statistical helpers used by the executable diagnostic
runner; none of the helpers constructs an optimizer or changes a checkpoint.
All conclusions produced by this module are observational signals, never a
causal claim about a training mechanism.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, Final, cast

import numpy as np

F12_PROTOCOL: Final[str] = "stage_f12_compact_ppo_optimization_credit_diagnostic_v1"
F12_MILESTONES: Final[tuple[int, ...]] = (1_325_000, 1_350_000, 1_375_000, 1_400_000)
F12_MODELS: Final[tuple[str, ...]] = ("V2", "C11", "C9")
F12_ECOLOGIES: Final[tuple[str, ...]] = (
    "M2_SSS",
    "M3_D0_3",
    "M7_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE",
    "M13_EXPERT_TRIPLE",
)
F12_MIXED_ECOLOGIES: Final[tuple[str, ...]] = (
    "M7_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE",
)
F12_BUCKETS: Final[tuple[str, ...]] = (
    "ANCHOR_HISTORICAL",
    "STRATEGIC_DUAL",
    "MIXED_STRATEGIC_EXPERT",
    "EXPERT_CONTROL",
    "CONVERSION_CHALLENGE",
)
F12_HYPOTHESES: Final[tuple[str, ...]] = tuple(f"H{index}" for index in range(1, 9))

# These are the exact gate outcomes persisted by Stage F.11.  F.12 compares
# the persisted raw/gate artifacts against this table rather than retraining
# or rerunning the expensive milestone evaluator.
F11_EXPECTED_MIXED: Final[Mapping[str, tuple[int, tuple[str, ...]]]] = {
    "B_C11@1.325M": (0, ("M1", "M2")),
    "B_C11@1.350M": (0, ("M2", "M13")),
    "B_C11@1.375M": (5, ("M2", "M13")),
    "B_C11@1.400M": (6, ("M2",)),
    "C_C9@1.325M": (3, ("M1", "M2")),
    "C_C9@1.350M": (0, ("M1", "M2", "M13")),
    "C_C9@1.375M": (5, ("M2", "M3", "M13")),
    "C_C9@1.400M": (6, ("M2", "M3")),
}


def json_digest(value: Any) -> str:
    """Return a stable SHA-256 digest for a JSON-compatible value."""

    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def finite_array(values: Sequence[float] | np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Convert a numeric sequence to finite float64 values."""

    result = np.asarray(values, dtype=np.float64)
    if result.size == 0 or not np.isfinite(result).all():
        raise ValueError("diagnostic values must be non-empty and finite")
    return result


def mean_or_none(values: Sequence[float] | np.ndarray[Any, Any]) -> float | None:
    """Return a finite mean or ``None`` for an empty sequence."""

    array = np.asarray(values, dtype=np.float64)
    if array.size == 0:
        return None
    if not np.isfinite(array).all():
        raise ValueError("diagnostic values contain NaN or Inf")
    return float(array.mean())


def quantile(values: Sequence[float] | np.ndarray[Any, Any], probability: float) -> float:
    """Calculate a deterministic linear-interpolated quantile."""

    if not 0.0 <= probability <= 1.0:
        raise ValueError("quantile probability must be in [0, 1]")
    array = finite_array(values)
    return float(np.quantile(array, probability, method="linear"))


def rankdata(values: Sequence[float] | np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Return average ranks with deterministic stable tie handling."""

    array = finite_array(values).reshape(-1)
    order = np.argsort(array, kind="stable")
    ranks = np.empty(array.size, dtype=np.float64)
    index = 0
    while index < array.size:
        end = index + 1
        while end < array.size and array[order[end]] == array[order[index]]:
            end += 1
        ranks[order[index:end]] = (index + end + 1) / 2.0
        index = end
    return ranks


def pearson(left: Sequence[float], right: Sequence[float]) -> float | None:
    """Return Pearson correlation, or ``None`` for a constant input."""

    x = finite_array(left).reshape(-1)
    y = finite_array(right).reshape(-1)
    if x.shape != y.shape:
        raise ValueError("correlation inputs must have equal length")
    if x.size < 2 or np.std(x) == 0.0 or np.std(y) == 0.0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def spearman(left: Sequence[float], right: Sequence[float]) -> float | None:
    """Return Spearman correlation, or ``None`` for a constant rank input."""

    x = rankdata(left)
    y = rankdata(right)
    return pearson(x.tolist(), y.tolist())


def critic_statistics(
    predictions: Sequence[float],
    targets: Sequence[float],
    *,
    bins: Sequence[float] = (-0.5, 0.0, 0.5),
) -> dict[str, Any]:
    """Summarize frozen critic predictions against off-policy returns."""

    prediction = finite_array(predictions).reshape(-1)
    target = finite_array(targets).reshape(-1)
    if prediction.shape != target.shape:
        raise ValueError("critic predictions and targets must have equal length")
    error = prediction - target
    edges = tuple(float(value) for value in bins)
    calibration: list[dict[str, Any]] = []
    lower: float | None = None
    for upper in (*edges, None):
        if upper is None:
            selected = prediction >= (lower if lower is not None else -math.inf)
        elif lower is None:
            selected = prediction < upper
        else:
            selected = (prediction >= lower) & (prediction < upper)
        indices = np.flatnonzero(selected)
        item: dict[str, Any] = {
            "lower_inclusive": lower,
            "upper_exclusive": upper,
            "count": int(indices.size),
        }
        if indices.size:
            item.update(
                {
                    "mean_prediction": float(prediction[indices].mean()),
                    "mean_target": float(target[indices].mean()),
                    "bias_prediction_minus_target": float(error[indices].mean()),
                    "mae": float(np.abs(error[indices]).mean()),
                    "rmse": float(np.sqrt(np.square(error[indices]).mean())),
                    "pearson": pearson(prediction[indices].tolist(), target[indices].tolist()),
                    "spearman": spearman(prediction[indices].tolist(), target[indices].tolist()),
                }
            )
        calibration.append(item)
        lower = upper
    return {
        "count": int(prediction.size),
        "mean_prediction": float(prediction.mean()),
        "mean_target": float(target.mean()),
        "bias_prediction_minus_target": float(error.mean()),
        "mae": float(np.abs(error).mean()),
        "rmse": float(np.sqrt(np.square(error).mean())),
        "pearson": pearson(prediction.tolist(), target.tolist()),
        "spearman": spearman(prediction.tolist(), target.tolist()),
        "prediction_min": float(prediction.min()),
        "prediction_max": float(prediction.max()),
        "target_min": float(target.min()),
        "target_max": float(target.max()),
        "calibration_bins": calibration,
    }


def masked_probabilities(
    logits: np.ndarray[Any, Any], mask: np.ndarray[Any, Any]
) -> np.ndarray[Any, Any]:
    """Compute finite softmax probabilities on a fixed legal-action mask."""

    values = np.asarray(logits, dtype=np.float64)
    legal = np.asarray(mask, dtype=bool)
    if values.ndim == 1:
        values = values.reshape(1, -1)
        legal = legal.reshape(1, -1)
    if values.shape != legal.shape or values.ndim != 2:
        raise ValueError("logits and masks must have equal two-dimensional shape")
    if not legal.any(axis=1).all() or not np.isfinite(values).all():
        raise ValueError("invalid logits or empty action mask")
    shifted = np.where(legal, values, -1.0e9)
    shifted -= shifted.max(axis=1, keepdims=True)
    probabilities = np.exp(shifted) * legal
    probabilities /= probabilities.sum(axis=1, keepdims=True)
    return cast(np.ndarray[Any, Any], probabilities)


def policy_metrics(
    baseline_logits: np.ndarray[Any, Any],
    candidate_logits: np.ndarray[Any, Any],
    baseline_values: Sequence[float] | np.ndarray[Any, Any],
    candidate_values: Sequence[float] | np.ndarray[Any, Any],
    action_masks: np.ndarray[Any, Any],
) -> dict[str, Any]:
    """Compare two frozen policies on identical public fixed states."""

    p = masked_probabilities(baseline_logits, action_masks)
    q = masked_probabilities(candidate_logits, action_masks)
    if p.shape != q.shape:
        raise ValueError("policy probability shapes differ")
    baseline = finite_array(baseline_values).reshape(-1)
    candidate = finite_array(candidate_values).reshape(-1)
    if baseline.shape != (p.shape[0],) or candidate.shape != baseline.shape:
        raise ValueError("value predictions do not match policy rows")
    p_safe = np.clip(p, 1.0e-12, 1.0)
    q_safe = np.clip(q, 1.0e-12, 1.0)
    kl = np.sum(q * (np.log(q_safe) - np.log(p_safe)), axis=1)
    entropy_p = -np.sum(p * np.log(p_safe), axis=1)
    entropy_q = -np.sum(q * np.log(q_safe), axis=1)
    legal_p = np.where(action_masks, p, -1.0)
    legal_q = np.where(action_masks, q, -1.0)
    order_p = np.sort(legal_p, axis=1)[:, ::-1]
    order_q = np.sort(legal_q, axis=1)[:, ::-1]
    top1_p = order_p[:, 0]
    top1_q = order_q[:, 0]
    top2_p = order_p[:, 1] if order_p.shape[1] > 1 else np.zeros(p.shape[0])
    top2_q = order_q[:, 1] if order_q.shape[1] > 1 else np.zeros(q.shape[0])
    actions_p = np.argmax(legal_p, axis=1)
    actions_q = np.argmax(legal_q, axis=1)
    return {
        "count": int(p.shape[0]),
        "action_mismatch_rate": float(np.mean(actions_p != actions_q)),
        "mean_kl_candidate_to_baseline": float(kl.mean()),
        "p95_kl_candidate_to_baseline": float(np.quantile(kl, 0.95)),
        "baseline_entropy": float(entropy_p.mean()),
        "candidate_entropy": float(entropy_q.mean()),
        "entropy_delta_candidate_minus_baseline": float((entropy_q - entropy_p).mean()),
        "baseline_top1_probability": float(top1_p.mean()),
        "candidate_top1_probability": float(top1_q.mean()),
        "baseline_top2_gap": float((top1_p - top2_p).mean()),
        "candidate_top2_gap": float((top1_q - top2_q).mean()),
        "baseline_value_mean": float(baseline.mean()),
        "candidate_value_mean": float(candidate.mean()),
        "value_delta_candidate_minus_baseline": float((candidate - baseline).mean()),
        "baseline_actions": actions_p.astype(int).tolist(),
        "candidate_actions": actions_q.astype(int).tolist(),
    }


def classify_timing(series: Mapping[str, float], *, threshold: float = 0.05) -> str:
    """Classify the first milestone with a meaningful drift signal."""

    active = {str(key).upper() for key, value in series.items() if abs(float(value)) >= threshold}
    if not active:
        return "NO_CLEAR_TIMING"
    if active == {"EARLY"}:
        return "EARLY"
    if active == {"MID"}:
        return "MID"
    if active == {"LATE"}:
        return "LATE"
    return "MIXED"


def gradient_cosine(left: Sequence[float], right: Sequence[float]) -> float:
    """Return cosine similarity for two flattened gradient vectors."""

    x = finite_array(left).reshape(-1)
    y = finite_array(right).reshape(-1)
    if x.shape != y.shape:
        raise ValueError("gradient vectors must have equal length")
    denominator = float(np.linalg.norm(x) * np.linalg.norm(y))
    if denominator == 0.0:
        return 0.0
    return float(np.dot(x, y) / denominator)


def classify_gradient_cosine(value: float) -> str:
    """Apply the F.12 aligned/orthogonal/conflicting thresholds."""

    if value > 0.2:
        return "ALIGNED"
    if value < -0.2:
        return "CONFLICTING"
    return "WEAK_ORTHOGONAL"


def seed_clustered_bootstrap(
    rows: Sequence[Mapping[str, Any]],
    value_key: str,
    *,
    replicates: int = 500,
    seed: int = 0,
) -> dict[str, Any]:
    """Bootstrap a row metric by resampling whole seed clusters."""

    if replicates <= 0:
        raise ValueError("bootstrap replicates must be positive")
    clusters: dict[str, list[float]] = {}
    for row in rows:
        cluster = str(row.get("seed"))
        value = float(row[value_key])
        if not math.isfinite(value):
            raise ValueError("bootstrap row metric is not finite")
        clusters.setdefault(cluster, []).append(value)
    if not clusters:
        raise ValueError("bootstrap requires at least one row")
    cluster_ids = tuple(sorted(clusters))
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(replicates):
        values = [value for _ in cluster_ids for value in clusters[rng.choice(cluster_ids)]]
        samples.append(sum(values) / len(values))
    observed = [float(row[value_key]) for row in rows]
    return {
        "value": float(sum(observed) / len(observed)),
        "ci95": [quantile(samples, 0.025), quantile(samples, 0.975)],
        "clusters": len(cluster_ids),
        "rows": len(rows),
        "replicates": replicates,
        "seed": seed,
    }


def decision_taxonomy(decision_kind: str, action_id: int | None = None) -> str:
    """Map a semantic decision to the F.12 broad diagnostic taxonomy."""

    kind = str(decision_kind).lower()
    if kind == "choose_role":
        return "role selection"
    if kind in {"choose_plantation_or_quarry", "hacienda_option", "hospice_option"}:
        return "Settler"
    if kind == "colonist_allocation":
        return "colonist allocation"
    if kind in {"choose_building_or_pass", "university_option"}:
        return "Builder / building economy"
    if kind in {"choose_craftsman_production", "choose_craftsman_bonus_good"}:
        return "Craftsman / production expansion"
    if kind in {"choose_good_or_pass"}:
        return "Trader / trade income"
    if kind in {"choose_shipment", "wharf_option", "wharf_shipment", "storage_plan"}:
        return "Captain / shipping conversion"
    if action_id is not None and 96 <= int(action_id) < 112:
        return "Captain / shipping conversion"
    return "other decision"


def top_categories(categories: Sequence[str], *, limit: int = 10) -> list[dict[str, Any]]:
    """Return deterministic descending category frequencies."""

    counts = Counter(str(item) for item in categories)
    total = sum(counts.values())
    return [
        {"category": category, "count": count, "share": count / max(1, total)}
        for category, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def route_next_experiment(
    *,
    gradient_conflict: bool,
    critic_leads: bool,
    role_concentrated: bool,
    robust_m2_regression: bool,
    actionable_mechanism: bool,
) -> str:
    """Select exactly one F.12 router destination from the locked rules."""

    if gradient_conflict:
        return "D2_gradient_conflict_mitigation_design"
    if critic_leads:
        return "D3_critic_stabilization_diagnostic"
    if role_concentrated:
        return "D4_role_selection_targeted_diagnostic"
    if robust_m2_regression and not actionable_mechanism:
        return "D5_compact_line_stop"
    return "D6_more_evidence"


def confidence_from_signal(*, effect: float, sample_count: int, stable: bool) -> str:
    """Assign the protocol's qualitative confidence without causal language."""

    magnitude = abs(float(effect))
    if stable and sample_count >= 500 and magnitude >= 0.2:
        return "HIGH"
    if sample_count >= 100 and magnitude >= 0.05:
        return "MEDIUM"
    return "LOW"


def action_mask_from_ids(action_ids: Sequence[int], action_space_size: int) -> np.ndarray[Any, Any]:
    """Build a fixed boolean action mask from persisted legal ids."""

    if action_space_size <= 0:
        raise ValueError("action space size must be positive")
    mask = np.zeros(action_space_size, dtype=bool)
    for action_id in action_ids:
        if not 0 <= int(action_id) < action_space_size:
            raise ValueError(f"action id {action_id} is outside the action space")
        mask[int(action_id)] = True
    if not mask.any():
        raise ValueError("action mask cannot be empty")
    return mask


__all__ = [
    "F11_EXPECTED_MIXED",
    "F12_BUCKETS",
    "F12_ECOLOGIES",
    "F12_HYPOTHESES",
    "F12_MILESTONES",
    "F12_MIXED_ECOLOGIES",
    "F12_MODELS",
    "F12_PROTOCOL",
    "action_mask_from_ids",
    "classify_gradient_cosine",
    "classify_timing",
    "confidence_from_signal",
    "critic_statistics",
    "decision_taxonomy",
    "finite_array",
    "gradient_cosine",
    "json_digest",
    "masked_probabilities",
    "mean_or_none",
    "pearson",
    "policy_metrics",
    "quantile",
    "rankdata",
    "route_next_experiment",
    "seed_clustered_bootstrap",
    "spearman",
    "top_categories",
]
