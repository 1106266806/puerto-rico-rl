"""Frozen-data probes for the Stage F.6 relational-observation prototype.

The functions in this module are evaluation helpers only.  They do not alter
the PPO encoder, reward path, environment state machine, or formal
observation schema.  All classifiers are deliberately small deterministic
NumPy probes so that a result can be reproduced without adding a training
dependency to the project.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any, Final

import numpy as np

from puerto_rico.rl.observation_v3_prototype import (
    FEATURE_GROUPS,
    GROUP_ORDER,
)

STAGE_F6_PROTOCOL: Final[str] = "stage_f6_observation_v3_relational_probe_v1"
PROBE_MODELS: Final[tuple[str, ...]] = ("linear_logistic", "mlp")
MLP_HIDDEN_DIM: Final[int] = 32
TRAIN_EPOCHS: Final[int] = 60
REGULARIZATION: Final[float] = 1.0e-3


def split_cluster_ids(
    cluster_ids: Sequence[str],
    *,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, str]:
    """Assign whole replay/game clusters to deterministic train/val/test sets."""

    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must be between zero and one")
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError("validation_fraction must be between zero and one")
    if train_fraction + validation_fraction >= 1.0:
        raise ValueError("train and validation fractions must leave a test split")
    unique = sorted(set(str(value) for value in cluster_ids))
    ordered = sorted(
        unique,
        key=lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest(),
    )
    train_count = int(len(ordered) * train_fraction)
    validation_count = int(len(ordered) * validation_fraction)
    return {
        value: (
            "train"
            if index < train_count
            else "validation"
            if index < train_count + validation_count
            else "test"
        )
        for index, value in enumerate(ordered)
    }


def group_feature_indices() -> dict[str, tuple[int, ...]]:
    """Return stable column indices within the concatenated relational vector."""

    output: dict[str, tuple[int, ...]] = {}
    offset = 0
    for group in GROUP_ORDER:
        width = len(FEATURE_GROUPS[group])
        output[group] = tuple(range(offset, offset + width))
        offset += width
    return output


def append_relational_features(
    base: np.ndarray[Any, Any],
    relational: np.ndarray[Any, Any],
    groups: Sequence[str] = (),
) -> np.ndarray[Any, Any]:
    """Append selected R-groups to a frozen Observation v2 matrix."""

    base_values = np.asarray(base, dtype=np.float32)
    relational_values = np.asarray(relational, dtype=np.float32)
    if base_values.ndim != 2 or relational_values.ndim != 2:
        raise ValueError("base and relational matrices must be two-dimensional")
    if base_values.shape[0] != relational_values.shape[0]:
        raise ValueError("base and relational matrices must have equal row counts")
    selected = tuple(groups)
    unknown = set(selected).difference(GROUP_ORDER)
    if unknown:
        raise ValueError(f"unknown feature groups: {sorted(unknown)}")
    if not selected:
        return base_values.copy()
    indices = [index for group in selected for index in group_feature_indices()[group]]
    return np.concatenate((base_values, relational_values[:, indices]), axis=1).astype(
        np.float32,
        copy=False,
    )


def _standardize(
    train: np.ndarray[Any, Any],
    other: Sequence[np.ndarray[Any, Any]],
) -> tuple[np.ndarray[Any, Any], ...]:
    mean = np.asarray(train, dtype=np.float64).mean(axis=0)
    scale = np.asarray(train, dtype=np.float64).std(axis=0)
    scale[scale < 1.0e-6] = 1.0
    return tuple(
        ((np.asarray(values, dtype=np.float64) - mean) / scale).astype(np.float32)
        for values in (train, *other)
    )


def _softmax(logits: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exponent = np.exp(np.clip(shifted, -40.0, 40.0))
    return np.asarray(
        exponent / np.maximum(exponent.sum(axis=1, keepdims=True), 1.0e-8),
        dtype=np.float32,
    )


def _class_weight(y_index: np.ndarray[Any, Any], class_count: int) -> np.ndarray[Any, Any]:
    counts = np.bincount(y_index, minlength=class_count).astype(np.float32)
    return np.asarray(
        [len(y_index) / max(1.0, class_count * counts[index]) for index in range(class_count)],
        dtype=np.float32,
    )


def _fit_linear(
    train: np.ndarray[Any, Any],
    y_index: np.ndarray[Any, Any],
    class_count: int,
    seed: int,
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    rng = np.random.default_rng(seed)
    weights = rng.normal(0.0, 0.01, size=(train.shape[1], class_count)).astype(np.float32)
    bias = np.zeros(class_count, dtype=np.float32)
    targets = np.eye(class_count, dtype=np.float32)[y_index]
    weights_by_class = _class_weight(y_index, class_count)
    learning_rate = 0.08
    for _ in range(TRAIN_EPOCHS):
        probabilities = _softmax(train @ weights + bias)
        gradient = (probabilities - targets) * weights_by_class[y_index, None]
        gradient /= max(1, train.shape[0])
        weights -= learning_rate * (train.T @ gradient + REGULARIZATION * weights)
        bias -= learning_rate * gradient.sum(axis=0)
    return weights, bias


def _fit_mlp(
    train: np.ndarray[Any, Any],
    y_index: np.ndarray[Any, Any],
    class_count: int,
    seed: int,
) -> tuple[np.ndarray[Any, Any], ...]:
    rng = np.random.default_rng(seed)
    hidden = MLP_HIDDEN_DIM
    weights_1 = rng.normal(
        0.0, np.sqrt(2.0 / max(1, train.shape[1])), size=(train.shape[1], hidden)
    ).astype(np.float32)
    bias_1 = np.zeros(hidden, dtype=np.float32)
    weights_2 = rng.normal(0.0, np.sqrt(2.0 / hidden), size=(hidden, class_count)).astype(
        np.float32
    )
    bias_2 = np.zeros(class_count, dtype=np.float32)
    targets = np.eye(class_count, dtype=np.float32)[y_index]
    weights_by_class = _class_weight(y_index, class_count)
    learning_rate = 0.025
    for _ in range(TRAIN_EPOCHS):
        pre_activation = train @ weights_1 + bias_1
        hidden_values = np.maximum(pre_activation, 0.0)
        probabilities = _softmax(hidden_values @ weights_2 + bias_2)
        gradient_logits = (probabilities - targets) * weights_by_class[y_index, None]
        gradient_logits /= max(1, train.shape[0])
        gradient_2 = hidden_values.T @ gradient_logits + REGULARIZATION * weights_2
        gradient_hidden = gradient_logits @ weights_2.T
        gradient_hidden[pre_activation <= 0.0] = 0.0
        gradient_1 = train.T @ gradient_hidden + REGULARIZATION * weights_1
        weights_2 -= learning_rate * gradient_2
        bias_2 -= learning_rate * gradient_logits.sum(axis=0)
        weights_1 -= learning_rate * gradient_1
        bias_1 -= learning_rate * gradient_hidden.sum(axis=0)
    return weights_1, bias_1, weights_2, bias_2


def _predict_probabilities(
    model: str,
    values: np.ndarray[Any, Any],
    parameters: tuple[np.ndarray[Any, Any], ...],
) -> np.ndarray[Any, Any]:
    if model == "linear_logistic":
        weights, bias = parameters
        return _softmax(values @ weights + bias)
    if model == "mlp":
        weights_1, bias_1, weights_2, bias_2 = parameters
        hidden = np.maximum(values @ weights_1 + bias_1, 0.0)
        return _softmax(hidden @ weights_2 + bias_2)
    raise ValueError(f"unknown probe model {model!r}")


def _rank_auroc(labels: np.ndarray[Any, Any], scores: np.ndarray[Any, Any]) -> float | None:
    positive = labels == 1
    negative = labels == 0
    positive_count = int(positive.sum())
    negative_count = int(negative.sum())
    if positive_count == 0 or negative_count == 0:
        return None
    order = np.argsort(np.asarray(scores, dtype=np.float64), kind="mergesort")
    ranks = np.empty(len(order), dtype=np.float64)
    ranks[order] = np.arange(1, len(order) + 1, dtype=np.float64)
    return float(
        (ranks[positive].sum() - positive_count * (positive_count + 1) / 2.0)
        / (positive_count * negative_count)
    )


def classification_metrics(
    labels: Sequence[str],
    predictions: Sequence[str],
    *,
    positive_scores: Sequence[float] | None = None,
) -> dict[str, float | None]:
    """Calculate the pre-registered classification metrics."""

    actual = np.asarray(labels, dtype=str)
    predicted = np.asarray(predictions, dtype=str)
    if actual.shape != predicted.shape:
        raise ValueError("labels and predictions must have equal shapes")
    classes = sorted(set(actual.tolist()) | set(predicted.tolist()))
    accuracy = float(np.mean(actual == predicted)) if len(actual) else None
    recalls: list[float] = []
    f1_values: list[float] = []
    for value in classes:
        true_positive = int(np.sum((actual == value) & (predicted == value)))
        false_positive = int(np.sum((actual != value) & (predicted == value)))
        false_negative = int(np.sum((actual == value) & (predicted != value)))
        support = true_positive + false_negative
        recalls.append(true_positive / support if support else 0.0)
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = recalls[-1]
        f1_values.append(
            2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
    result: dict[str, float | None] = {
        "accuracy": accuracy,
        "balanced_accuracy": float(np.mean(recalls)) if recalls else None,
        "macro_f1": float(np.mean(f1_values)) if f1_values else None,
        "auroc": None,
    }
    if positive_scores is not None and len(classes) == 2:
        positive_class = classes[1]
        binary_labels = (actual == positive_class).astype(np.int32)
        result["auroc"] = _rank_auroc(binary_labels, np.asarray(positive_scores))
    return result


def run_classification_probe(
    name: str,
    features: np.ndarray[Any, Any],
    labels: Sequence[str],
    split_names: Sequence[str],
    *,
    seed: int = 20260901,
    models: Sequence[str] = PROBE_MODELS,
) -> dict[str, Any]:
    """Fit equal-capacity linear and MLP probes and report val/test metrics."""

    values = np.asarray(features, dtype=np.float32)
    target = np.asarray(labels, dtype=str)
    splits = np.asarray(split_names, dtype=str)
    if values.ndim != 2 or len(values) != len(target) or len(target) != len(splits):
        raise ValueError("features, labels and split_names have incompatible shapes")
    train_mask = splits == "train"
    validation_mask = splits == "validation"
    test_mask = splits == "test"
    if not train_mask.any() or not validation_mask.any() or not test_mask.any():
        raise ValueError("each probe split must contain at least one row")
    train_values, validation_values, test_values = _standardize(
        values[train_mask], (values[validation_mask], values[test_mask])
    )
    classes = np.asarray(sorted(set(target[train_mask].tolist())), dtype=str)
    if not len(classes):
        raise ValueError("training split has no labels")
    class_index = {value: index for index, value in enumerate(classes.tolist())}
    train_indices = np.asarray([class_index[value] for value in target[train_mask]], dtype=np.int64)
    result: dict[str, Any] = {
        "name": name,
        "feature_dim": int(values.shape[1]),
        "label_classes_train": classes.tolist(),
        "rows": {
            "train": int(train_mask.sum()),
            "validation": int(validation_mask.sum()),
            "test": int(test_mask.sum()),
        },
        "label_counts": {
            split: {
                value: int(np.sum(target[mask] == value))
                for value in sorted(set(target[mask].tolist()))
            }
            for split, mask in (
                ("train", train_mask),
                ("validation", validation_mask),
                ("test", test_mask),
            )
        },
        "models": {},
    }
    for model_index, model in enumerate(models):
        if model not in PROBE_MODELS:
            raise ValueError(f"unknown probe model {model!r}")
        parameters: tuple[np.ndarray[Any, Any], ...]
        if model == "linear_logistic":
            parameters = _fit_linear(
                train_values,
                train_indices,
                len(classes),
                seed + model_index,
            )
        else:
            parameters = _fit_mlp(
                train_values,
                train_indices,
                len(classes),
                seed + model_index,
            )
        split_results: dict[str, Any] = {}
        for split, split_values, mask in (
            ("validation", validation_values, validation_mask),
            ("test", test_values, test_mask),
        ):
            probabilities = _predict_probabilities(model, split_values, parameters)
            predicted = classes[np.argmax(probabilities, axis=1)]
            positive_scores = probabilities[:, 1].tolist() if len(classes) == 2 else None
            split_results[split] = classification_metrics(
                target[mask], predicted, positive_scores=positive_scores
            )
        result["models"][model] = split_results
    return result


def metric_value(result: Mapping[str, Any], model: str, split: str, metric: str) -> float | None:
    """Read one metric from a probe result without silently coercing missing data."""

    value = result.get("models", {}).get(model, {}).get(split, {}).get(metric)
    return None if value is None else float(value)


def metric_delta(
    baseline: Mapping[str, Any], candidate: Mapping[str, Any], *, model: str, metric: str
) -> float | None:
    """Return candidate minus baseline on the held-out test split."""

    left = metric_value(baseline, model, "test", metric)
    right = metric_value(candidate, model, "test", metric)
    return None if left is None or right is None else right - left


__all__ = [
    "GROUP_ORDER",
    "MLP_HIDDEN_DIM",
    "PROBE_MODELS",
    "STAGE_F6_PROTOCOL",
    "append_relational_features",
    "classification_metrics",
    "group_feature_indices",
    "metric_delta",
    "metric_value",
    "run_classification_probe",
    "split_cluster_ids",
]
