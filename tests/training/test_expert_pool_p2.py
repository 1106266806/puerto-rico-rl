"""P2 scientific contracts, learner credit and genuinely cold lane recovery."""

import copy
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import torch
from scripts.expert_pool_admission import fixture

from puerto_rico.core.replay import state_hash
from puerto_rico.rl.expert_pool_p2 import (
    ActorCritic,
    E,
    Lane,
    M,
    evaluation_episode,
    opponents,
    seed,
    training_episode,
)
from puerto_rico.rl.ppo import compute_gae

ASSETS = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")


def test_training_schedule_balances_classes_seats_and_families():
    rows = [training_episode(i, 73) for i in range(288)]
    assert Counter(r["table"] for r in rows) == {f"T{i}": 72 for i in range(1, 5)}
    for table in range(1, 5):
        subset = [r for r in rows if r["table"] == f"T{table}"]
        assert Counter(r["seat"] for r in subset) == dict.fromkeys(range(4), 18)
        assert all(set(r["opponents"]) <= set(M + E) for r in subset)
    assert [r["seed"] for r in rows] == [training_episode(i, 73)["seed"] for i in range(288)]
    assert (
        len({seed(domain, i) for domain in ("train", "dev", "test", "fault") for i in range(40)})
        == 160
    )


def test_holdout_and_pressure_membership():
    assert set(opponents("T5", 0, "dev")) == {"E59", "E469"}
    assert set(opponents("T5", 0, "test")) == {"E1611", "E1239"}
    assert opponents("pressure", 0) == ("E6",) * 3
    assert (
        evaluation_episode("test", "T1", 1, 0)["seed"]
        != evaluation_episode("dev", "T1", 1, 0)["seed"]
    )


@pytest.mark.parametrize("kind", ("A", "B"))
def test_policy_value_padding_and_hidden_invariance(kind):
    torch.set_num_threads(1)
    lane = Lane(ASSETS, training_episode(0, seed("fault")))
    frame = lane.frame()
    model = ActorCritic(kind).eval()
    x = torch.tensor(frame["entities"][None])
    padding = torch.tensor(frame["padding"][None])
    with torch.no_grad():
        expected = model(x, padding)
        x[padding] = 700
        actual = model(x, padding)
    for a, b in zip(expected, actual, strict=True):
        torch.testing.assert_close(a, b, atol=1e-5, rtol=1e-5)
    before = lane.frame()
    lane.env.state.plantation_deck.reverse()
    lane.env.state.players[(lane.seat + 1) % 4].secret_vp += 19
    after = lane.frame()
    np.testing.assert_array_equal(before["entities"], after["entities"])
    np.testing.assert_array_equal(before["mask"], after["mask"])


def test_gae_terminal_vs_rollout_bootstrap_hand_calculation():
    rewards = np.array([0.0, 1.0], dtype=np.float32)
    values = np.array([0.2, 0.4], dtype=np.float32)
    terminal, _ = compute_gae(
        rewards, values, np.array([False, True]), 17.0, gamma=0.9, gae_lambda=0.8
    )
    truncated, _ = compute_gae(
        rewards, values, np.array([False, False]), 2.0, gamma=0.9, gae_lambda=0.8
    )
    np.testing.assert_allclose(terminal, [0.16 + 0.72 * 0.6, 0.6], atol=1e-6)
    np.testing.assert_allclose(truncated, [0.16 + 0.72 * 2.4, 2.4], atol=1e-6)


@pytest.mark.parametrize("scenario", ("mayor", "storage"))
@pytest.mark.parametrize("seat", range(4))
def test_mid_micro_new_lane_and_backup_instance_restore(scenario, seat):
    lane = Lane.__new__(Lane)
    lane.assets = ASSETS
    lane.spec = {**training_episode(seat * 4, 81), "seat": seat}
    lane.seat = seat
    lane.env = fixture(scenario, seat)
    lane.actions, lane.micro_actions, lane.expert_actions = [], 0, 0
    lane.bots = {}
    lane._make_bots()
    action = next(i for i, v in enumerate(lane.frame()["mask"]) if v)
    lane.transition(action)
    assert lane.env._micro is not None
    restored = Lane.restore(
        Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01"),
        copy.deepcopy(lane.snapshot()),
    )
    for _ in range(3):
        np.testing.assert_array_equal(lane.frame()["entities"], restored.frame()["entities"])
        action = next(i for i, v in enumerate(lane.frame()["mask"]) if v)
        assert lane.transition(action) == restored.transition(action)
        assert state_hash(lane.env.state) == state_hash(restored.env.state)


def test_terminal_on_opponent_action_credits_learner(monkeypatch):
    lane = Lane.__new__(Lane)
    lane.seat = 2

    class Environment:
        done = False
        ranking_groups = [[2], [0], [1], [3]]

    lane.env = Environment()
    monkeypatch.setattr(lane, "step", lambda _: None)
    monkeypatch.setattr(lane, "advance", lambda: setattr(lane.env, "done", True))
    assert lane.transition(0) == (1.0, True)
