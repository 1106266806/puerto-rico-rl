"""Root-equal paired relative-value regression with auditable supervision budgets."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Any

import numpy as np
from experiment_ops.core import Refused

from finite_search.midterm_role_q_eval import _FEATURE_NAMES, _design
from finite_search.multi_expert_role_value_advice import EXPERTS, PROTOCOL
from finite_search.search import stream

Row = dict[str, Any]
ARMS = ("e6_only", "multi_teacher", "all_roles_matched", "all_roles_full")
PRIMARY_CONTRASTS = (
    ("multi_teacher", "e6_only"),
    ("all_roles_matched", "multi_teacher"),
    ("all_roles_full", "all_roles_matched"),
)
ALPHA = 4.0
MATCHED_REPEATS = 4


def _matching(order: list[int], repeats: list[int]) -> list[list[int]]:
    # Four pairs cover up to eight roles. For small sets keep a connected path.
    jump = 2 if len(order) > len(repeats) + 1 else 1
    choices = []
    for index, repeat in enumerate(repeats):
        pair = sorted((order[(jump * index) % len(order)], order[(jump * index + 1) % len(order)]))
        choices.append([repeat, *pair])
    if {action for _, left, right in choices for action in (left, right)} != set(order):
        raise Refused("four matched pairs did not cover the declared candidate set")
    return choices


def _label_count(pairs: Sequence[Sequence[int]]) -> int:
    return len({(rep, action) for rep, left, right in pairs for action in (left, right)})


def freeze_training(rows: Sequence[Row], expert: str) -> Row:
    """Derive supervision indices from focal observations and proposals alone."""
    if expert not in EXPERTS[1:]:
        raise Refused("unregistered complement")
    plans = []
    skipped = []
    seen = set()
    for row in sorted(rows, key=lambda item: item["blind"]["root_id"]):
        blind, picks = row["blind"], row["proposals"]
        root_id, actions = blind["root_id"], blind["legal_actions"]
        if root_id in seen or blind["split"] != "TRAIN":
            raise Refused("only unique frozen training roots may enter the fit")
        seen.add(root_id)
        narrow, multi = {picks["ppo"], picks["E6"]}, {picks["ppo"], picks["E6"], picks[expert]}
        if not multi <= set(actions):
            raise Refused("illegal role nominated")
        if len(narrow) == 1:
            skipped.append(root_id)
            continue
        count = row["repeats"]
        if count not in (4, 8):
            raise Refused("unexpected training rollout budget")
        rng = random.Random(stream(PROTOCOL, "training-label-mask", root_id))
        repeats = rng.sample(range(count), MATCHED_REPEATS)
        order = rng.sample(actions, len(actions))
        masks = {
            "e6_only": _matching([a for a in order if a in narrow], repeats),
            "multi_teacher": _matching([a for a in order if a in multi], repeats),
            "all_roles_matched": _matching(order, repeats),
            "all_roles_full": [
                [rep, left, right]
                for rep in range(count)
                for left, right in combinations(actions, 2)
            ],
        }
        for arm in ARMS[:-1]:
            if _label_count(masks[arm]) != 2 * MATCHED_REPEATS:
                raise Refused("matched arms consumed different actual terminal label counts")
        plans.append(
            {
                "root_id": root_id,
                "origin": row["origin"],
                "table_id": blind["table_id"],
                "legal_actions": actions,
                "repeat_count": count,
                "novel_complement": multi != narrow,
                "masks": masks,
            }
        )
    if not plans or not any(row["novel_complement"] for row in plans):
        raise Refused("training has no common support with a useful complementary nomination")
    coverage = {}
    for arm in ARMS:
        arm_masks: list[list[list[int]]] = [plan["masks"][arm] for plan in plans]
        coverage[arm] = {
            "roots": len(plans),
            "distinct_role_labels": sum(
                len({a for _, x, y in pairs for a in (x, y)}) for pairs in arm_masks
            ),
            "distinct_action_repeat_labels": sum(_label_count(pairs) for pairs in arm_masks),
            "paired_targets": sum(map(len, arm_masks)),
        }
    return {
        "protocol": PROTOCOL,
        "alpha": ALPHA,
        "matched_labels_per_root": 2 * MATCHED_REPEATS,
        "complement": expert,
        "rows": plans,
        "excluded_ppo_e6_agree": skipped,
        "coverage": coverage,
    }


def fit_models(
    plan: Row,
    roots: Mapping[str, Row],
    rewards: Mapping[str, Sequence[Mapping[int, float]]],
    *,
    arms: Sequence[str] = ARMS,
    root_weight_total: float | None = None,
) -> dict[str, Row]:
    """Regress within-world reward differences and weight source roots equally."""
    rows = plan["rows"]
    root_mass = 1.0 if root_weight_total is None else root_weight_total / len(rows)
    predictions = {}
    all_features: list[np.ndarray] = []
    weights = []
    for item in rows:
        root_id, actions = item["root_id"], item["legal_actions"]
        blind = roots[root_id]
        if blind["split"] != "TRAIN" or actions != blind["legal_actions"]:
            raise Refused("fit observation differs from the frozen training source")
        values = rewards[root_id]
        if len(values) != item["repeat_count"] or any(set(row) != set(actions) for row in values):
            raise Refused("fit labels differ from the frozen candidate and repeat inventory")
        features = np.asarray(_design(blind["observation"], actions), dtype=float)
        predictions[root_id] = dict(zip(actions, features, strict=True))
        all_features.extend(features)
        weights.extend([1 / len(actions)] * len(actions))
    feature_matrix = np.asarray(all_features)
    center = np.average(feature_matrix, axis=0, weights=weights)
    scale = np.sqrt(np.average((feature_matrix - center) ** 2, axis=0, weights=weights))
    scale[scale <= 1e-12] = 1.0
    result = {}
    for arm in arms:
        input_rows, output_rows, pair_weights = [], [], []
        for item in rows:
            root_id = item["root_id"]
            pair_data = item["masks"][arm]
            for rep, left, right in pair_data:
                inputs, outputs = predictions[root_id], rewards[root_id][rep]
                input_rows.append((inputs[left] - inputs[right]) / scale)
                output_rows.append(outputs[left] - outputs[right])
                pair_weights.append(root_mass / len(pair_data))
        x = np.asarray(input_rows)
        y = np.asarray(output_rows)
        weights_t = x.T * np.asarray(pair_weights)
        if not np.isfinite(y).all():
            raise Refused("nonfinite rank targets")
        coef = np.linalg.solve(weights_t @ x + ALPHA * np.eye(len(_FEATURE_NAMES)), weights_t @ y)
        if not np.isfinite(coef).all():
            raise Refused("nonfinite learned weights")
        result[arm] = {
            "schema": "multi-expert-relative-role-ridge-v1",
            "arm": arm,
            "features": list(_FEATURE_NAMES),
            "center": center.tolist(),
            "scale": scale.tolist(),
            "coefficients": coef.tolist(),
            "alpha": ALPHA,
            "training_coverage": plan["coverage"][arm],
        }
    return result


def score(model: Row, observation: Mapping[str, Any], legal_actions: Sequence[int]) -> list[float]:
    """Apply the same teacher-free inference contract for every trained arm."""
    if (
        model["schema"] != "multi-expert-relative-role-ridge-v1"
        or model["arm"] not in ARMS
        or model["features"] != list(_FEATURE_NAMES)
        or model["alpha"] != ALPHA
    ):
        raise Refused("unexpected model identity")
    x = np.asarray(_design(observation, legal_actions))
    values = ((x - model["center"]) / model["scale"]) @ np.asarray(model["coefficients"])
    result = [float(value) for value in values]
    if not all(math.isfinite(value) for value in result):
        raise Refused("nonfinite teacher-free predictions")
    return result
