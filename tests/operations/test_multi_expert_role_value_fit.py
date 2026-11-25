from __future__ import annotations

from math import isfinite
from typing import Any

import pytest
from experiment_ops.core import Deadline, Refused
from finite_search import multi_expert_role_value as control
from finite_search import multi_expert_role_value_fit as fit

from puerto_rico.rl.env import PuertoRicoEnv


def root(count: int, root_id: str) -> dict[str, Any]:
    obs, _ = PuertoRicoEnv().reset(seed=20)
    observation = {key: values.tolist() for key, values in obs.items()}
    for action in range(count, 7):
        observation["action_mask"][action] = False
        observation["roles"][action][0] = 0
    return {
        "root_id": root_id,
        "table_id": "S",
        "split": "TRAIN",
        "legal_actions": list(range(count)),
        "observation": observation,
    }


def test_matched_arms_share_worlds_and_exact_label_budget() -> None:
    rows = [
        {
            "blind": root(count, str(count)),
            "repeats": 4 if count < 6 else 8,
            "origin": "fixture",
            "proposals": {"ppo": 0, "E6": 1, "E1973": 2},
        }
        for count in range(4, 8)
    ]
    rows.append(
        {
            "blind": root(6, "agreement"),
            "repeats": 8,
            "origin": "fixture",
            "proposals": {"ppo": 0, "E6": 0, "E1973": 2},
        }
    )
    plan = fit.freeze_training(rows, "E1973")
    assert plan == fit.freeze_training(rows[::-1], "E1973")
    assert plan["excluded_ppo_e6_agree"] == ["agreement"]
    for item in plan["rows"]:
        masks = item["masks"]
        worlds = {tuple(pair[0] for pair in masks[arm]) for arm in fit.ARMS[:-1]}
        assert len(worlds) == 1
        assert [fit._label_count(masks[arm]) for arm in fit.ARMS[:-1]] == [8, 8, 8]
        assert {a for _, left, right in masks["all_roles_matched"] for a in (left, right)} == set(
            item["legal_actions"]
        )
    roots = {row["blind"]["root_id"]: row["blind"] for row in rows[:-1]}
    labels = {
        row["blind"]["root_id"]: [
            {a: (a - 3) / 3 for a in row["blind"]["legal_actions"]} for _ in range(row["repeats"])
        ]
        for row in rows[:-1]
    }
    models = fit.fit_models(plan, roots, labels)
    for model in models.values():
        scores = fit.score(model, roots["7"]["observation"], range(7))
        assert len(scores) == 7 and all(map(isfinite, scores))
    narrow = fit.score(models["e6_only"], roots["7"]["observation"], range(7))
    assert narrow[1] > narrow[0]


def test_unregistered_stage_cannot_open_holdout() -> None:
    import time

    with pytest.raises(Refused, match="unregistered"):
        control._compute({"design": {"plans": {}}}, "unknown", 0, Deadline(time.time() + 5, 5))


def test_average_loss_penalty_does_not_change_with_root_count() -> None:
    rows = [
        {
            "blind": root(6, str(index)),
            "repeats": 4,
            "origin": "fixture",
            "proposals": {"ppo": 0, "E6": 1, "E1973": 2},
        }
        for index in range(4)
    ]

    def fit_full(selected: list[dict[str, Any]]) -> dict[str, Any]:
        coverage = fit.freeze_training(selected, "E1973")
        roots = {item["blind"]["root_id"]: item["blind"] for item in selected}
        weights = {
            key: [{a: a / 6 for a in row["legal_actions"]}] * 4 for key, row in roots.items()
        }
        return fit.fit_models(
            coverage, roots, weights, arms=("all_roles_full",), root_weight_total=64.0
        )["all_roles_full"]

    small, large = fit_full(rows[:1]), fit_full(rows)
    assert small["coefficients"] == pytest.approx(large["coefficients"], abs=1e-12)
