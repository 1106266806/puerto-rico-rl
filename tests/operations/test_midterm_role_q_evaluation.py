from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest
from finite_search import midterm_role_q_eval as evaluation
from finite_search.public import PublicMemory, SearchContext

from puerto_rico.rl.env import PuertoRicoEnv


def _root(plan: dict[str, Any], n_actions: int) -> dict[str, Any]:
    env = PuertoRicoEnv()
    for seed in range(30):
        obs, _ = env.reset(seed=seed)
        if env.agent_selection == plan["focus"]:
            break
    else:
        raise AssertionError("fixture could not locate the requested actor")
    observation = {key: value.tolist() for key, value in obs.items()}
    observation["action_mask"][n_actions:7] = [False] * (7 - n_actions)
    for action in range(n_actions, 7):
        observation["roles"][action][0] = 0
    memory = PublicMemory(env.observe_structured(0))
    context = SearchContext.capture(memory, tuple(observation["action_mask"]), "choose_role")
    return {
        **{key: value for key, value in plan.items() if key != "source_seed"},
        "context": asdict(context),
        "observation": observation,
        "legal_actions": list(range(n_actions)),
    }


def _labels(root: dict[str, Any], rank_rewards: list[float]) -> list[dict[str, Any]]:
    return [
        {
            "root_id": root["root_id"],
            "action_id": action,
            "replicate": repeat,
            "rank_reward": rank_rewards[index],
            "tie_share": 0.0,
            "vp_margin": rank_rewards[index] * 5,
        }
        for index, action in enumerate(root["legal_actions"])
        for repeat in range(4)
    ]


def test_source_split_requires_expected_distinct_roots() -> None:
    production = evaluation.make_split()
    qualification = evaluation.make_split(qualification=True)
    evaluation.audit_split(production)
    evaluation.audit_split(qualification, qualification=True)
    assert len(production) == 72
    assert len({plan["source_seed"] for plan in production + qualification}) == 76
    for table in evaluation.TABLES:
        train = [p for p in production if p["table_id"] == table and p["split"] == "TRAIN"]
        holdout = [p for p in production if p["table_id"] == table and p["split"] == "HOLDOUT"]
        assert len({(p["focus"], p["round_band"]) for p in train}) == 12
        assert [
            sum(p["round_band"] == band for p in holdout) for band in evaluation.ROUND_BANDS
        ] == [2, 2, 2]
    with pytest.raises(ValueError, match="assignments"):
        evaluation.audit_split(production[:-1] + production[:1])


def test_sealed_holdout_metrics_and_strict_observation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evaluation, "BOOTSTRAP_DRAWS", 200)
    train = []
    train_labels = []
    holdout = []
    holdout_labels = []
    baselines = []
    for plan in evaluation.make_split():
        if plan["split"] == "TRAIN":
            positive = plan["focus"] in (0, 1)
            count = 4 if positive else 7
            root = _root(plan, count)
            train.append(root)
            train_labels.extend(_labels(root, [1.0 if positive else -1.0] * count))
        else:
            root = _root(plan, 5)
            holdout.append(root)
            # Distinct candidates except one truly all-tied root per table.
            truth = [0.0] * 5 if plan["root_id"].endswith("00") else [1.0, 1.0, 0.0, -1.0, -1.0]
            holdout_labels.extend(_labels(root, truth))
            baselines.append(
                {
                    "root_id": root["root_id"],
                    "legal_actions": root["legal_actions"],
                    "original": [0.0] * 5,
                    "short": [-1.0, -1.0, 0.0, 1.0, 1.0],
                    "short_batches": 4,
                    "short_terminal_rollouts": 0,
                }
            )

    model = evaluation.fit_model(train, train_labels)
    assert model["intercept"] == pytest.approx(0.0)
    seal = evaluation.seal_predictions(model, holdout, baselines)
    result = evaluation.evaluate_holdout(seal, holdout_labels)
    summary = result["source_root_summary"]
    assert summary["source_roots"] == 24
    assert summary["all_tied_roots"] == 4
    assert summary["metrics"]["original.concordance"]["mean"] == 0.5
    assert summary["metrics"]["short.concordance"]["mean"] == 0.0
    assert summary["metrics"]["stability_2plus2.top_set_equal"]["mean"] == 1.0
    assert summary["metrics"]["short.rank_reward"]["mean"] == pytest.approx(-20 / 24)
    assert len(result["per_table"]) == 4
    with pytest.raises(ValueError, match="four distinct"):
        evaluation.evaluate_holdout(seal, holdout_labels[:-1])
    with pytest.raises(ValueError, match="digest"):
        evaluation.evaluate_holdout({**seal, "short_batches": 9}, holdout_labels)
    with pytest.raises(ValueError, match="projected"):
        evaluation.model_scores(
            model, {**holdout[0]["observation"], "opponent_identity": "private"}, list(range(5))
        )
    holdout[0]["observation"]["players"][1][2] = 5
    with pytest.raises(ValueError, match="private opponent VP"):
        evaluation.seal_predictions(model, holdout, baselines)
