"""Regression checks for relative-target root weighting and portable model export."""

from __future__ import annotations

import time

import pytest
from experiment_ops.core import Deadline
from finite_search import role_value_capacity_fit as fit

from puerto_rico.rl.env import PuertoRicoEnv


def _source(count: int, root_id: str) -> fit.Row:
    obs, _ = PuertoRicoEnv().reset(seed=20)
    observation = {key: values.tolist() for key, values in obs.items()}
    for action in range(count, 7):
        observation["action_mask"][action] = False
        observation["roles"][action][0] = 0
    return {
        "descriptor": {"root_id": root_id, "split": "TRAIN"},
        "observation": observation,
        "legal_actions": list(range(count)),
        "returns": [[action / 6 for action in range(count)] for _ in range(8)],
    }


def test_pair_loss_is_root_equal_and_exports_deterministic_legal_scores() -> None:
    rows = [_source(4, "a"), _source(7, "b")]
    pp = fit._preprocess(rows)
    batch = fit._pack(rows, pp)
    assert len(batch.weight) == (6 + 21) * 8
    assert float(batch.weight[:48].sum()) == pytest.approx(0.5)
    assert float(batch.weight[48:].sum()) == pytest.approx(0.5)
    emit = []
    for _ in range(2):
        [(epoch, state, loss)] = fit._checkpoints(
            batch, Deadline(time.time() + 20.0, 20), 0.001, (2,)
        )
        assert loss >= 0
        emit.append(fit._export(state, pp, epoch, 0.001))
    assert emit[0] == emit[1]
    for root in rows:
        estimates = fit.score(emit[0], root["observation"], root["legal_actions"])
        assert len(estimates) == len(root["legal_actions"])
