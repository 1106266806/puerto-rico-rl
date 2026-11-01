"""Independent oracles for clock boundaries, coverage and optimizer diagnostics."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import torch

from puerto_rico.rl.expert_pool_credit import (
    Lane,
    RandomPolicy,
    choices,
    evaluation_episode,
    seed,
    training_episode,
)
from puerto_rico.rl.expert_pool_credit_gae import compute_gae
from puerto_rico.rl.expert_pool_credit_gradients import record
from puerto_rico.rl.expert_pool_p2 import ActorCritic
from puerto_rico.rl.ppo import compute_gae as old_gae


@pytest.mark.parametrize("distribution", ["S", "M"])
def test_schedule_joint_coverage_and_prefix(distribution):
    rows = [training_episode(i, 7, distribution) for i in range(32 * 650)]
    wanted = (
        {"T1": 8, "T2": 8, "T3": 8, "T4": 8}
        if distribution == "S"
        else {
            "T1": 4,
            "T2": 4,
            "T3": 4,
            "T4": 4,
            "R": 8,
            "Bridge": 8,
        }
    )
    for begin in (0, 32, 320):
        assert Counter(r["table"] for r in rows[begin : begin + 32]) == wanted
    for table in wanted:
        subset = [r for r in rows if r["table"] == table]
        size = len(choices(table))
        seen = Counter((r["combination"], r["permutation"], r["seat"]) for r in subset[: 24 * size])
        assert len(seen) == 24 * size and set(seen.values()) == {1}
    for index in range(0, 64, 4):
        assert len({tuple(r["opponents"]) for r in rows[index : index + 4]}) == 1
        assert [r["seat"] for r in rows[index : index + 4]] == list(range(4))


def test_legacy_gae_exact_and_terminal():
    rng = np.random.default_rng(91)
    r, v = rng.normal(size=(12, 4)).astype("f"), rng.normal(size=(12, 4)).astype("f")
    d = rng.random((12, 4)) > 0.7
    for x, y in zip(compute_gae(r, v, d, np.ones(4)), old_gae(r, v, d, np.ones(4)), strict=True):
        np.testing.assert_array_equal(x, y)
    a, _ = compute_gae(
        [0, -1],
        [0.2, 0.3],
        [False, True],
        100,
        gamma=np.array([1.0, 0.99]),
        gae_lambda=np.array([1.0, 0.95]),
    )
    np.testing.assert_allclose(a, [-1.2, -1.3], atol=1e-6)


@pytest.mark.parametrize("reward", [-1.0, 1.0])
@pytest.mark.parametrize("inserted", [0, 1, 7, 40])
def test_internal_forced_insertion_telescopes(reward, inserted):
    # Same initial/final states; arbitrary intermediate V cancels when g=l=1.
    values = [0.2] + [0.73] * inserted + [0.4]
    rewards = [0.0] * (len(values) - 1) + [reward]
    dones = [False] * (len(values) - 1) + [True]
    g = np.array([1.0] * (len(values) - 1) + [0.99])
    l = np.array([1.0] * (len(values) - 1) + [0.95])
    a, _ = compute_gae(rewards, values, dones, 999, g, l)
    assert a[0] == pytest.approx(reward - 0.2, abs=1e-6)


def test_rollout_bootstrap_not_terminal():
    a, _ = compute_gae([0], [0.3], [False], 0.8, np.ones(1), np.ones(1))
    b, _ = compute_gae([0], [0.3], [True], 0.8, np.ones(1), np.ones(1))
    assert a[0] == pytest.approx(0.5) and b[0] == pytest.approx(-0.3)


def test_random_lane_recovery_and_semantic_boundary():
    spec = evaluation_episode("R", 0, 1)
    lane = Lane(Path("unused"), spec)
    rng = np.random.default_rng(12)
    for _ in range(35):
        frame = lane.frame()
        before = lane.decision_sequence
        action = int(rng.choice(np.flatnonzero(frame["mask"])))
        _, done = lane.transition(action)
        assert lane.decision_sequence == before + int(lane.last_semantic_commit)
        if done:
            break
    restored = Lane.restore(Path("unused"), lane.snapshot())
    for _ in range(40):
        if lane.env.done:
            assert restored.env.done
            break
        left, right = lane.frame(), restored.frame()
        np.testing.assert_array_equal(left["entities"], right["entities"])
        assert left["decision_uid"] == right["decision_uid"]
        action = int(rng.choice(np.flatnonzero(left["mask"])))
        assert lane.transition(action) == restored.transition(action)
    assert lane.actions == restored.actions


def test_random_instances_do_not_share_rng():
    a, b = RandomPolicy(12), RandomPolicy(12)
    state = b.rng.getstate()
    a.act(None, None, [True, True])
    assert b.rng.getstate() == state


def test_forced_actor_zero_value_nonzero_and_known_update_direction():
    torch.manual_seed(12)
    model = torch.nn.Linear(1, 2)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    x = torch.ones(32, 1)
    initial = float(torch.softmax(model(x), -1)[0, 1].detach())
    old = torch.log_softmax(model(x), -1)[:, 1].detach()
    optimizer.zero_grad()
    loss = -(torch.log_softmax(model(x), -1)[:, 1] - old).exp().mean()
    loss.backward()
    optimizer.step()
    assert float(torch.softmax(model(x), -1)[0, 1].detach()) > initial
    logits = model(x)
    distribution = torch.distributions.Categorical(
        logits=logits.masked_fill(torch.tensor([[False, True]]).expand(32, -1), -torch.inf)
    )
    gradient = torch.autograd.grad(
        distribution.log_prob(torch.zeros(32, dtype=torch.long)).sum(), model.parameters()
    )
    assert all(torch.count_nonzero(g) == 0 for g in gradient)
    value_loss = (model(x)[:, 0] - 1).square().mean()
    value_gradient = torch.autograd.grad(value_loss, model.parameters())
    assert any(torch.count_nonzero(g) > 0 for g in value_gradient)


def test_shadow_gradient_does_not_modify_optimizer_result():
    torch.set_num_threads(1)
    torch.manual_seed(52)
    a, b = ActorCritic("A"), ActorCritic("A")
    b.load_state_dict(a.state_dict())
    entities = torch.randn(8, 192, 32)
    padding = torch.zeros(8, 192, dtype=torch.bool)
    states = []
    for model, logging in ((a, False), (b, True)):
        optimizer = torch.optim.Adam(model.parameters(), eps=1e-5)
        logits, value = model(entities, padding)
        dist = torch.distributions.Categorical(logits=logits)
        ratio = (
            dist.log_prob(torch.ones(8, dtype=torch.long))
            - dist.log_prob(torch.ones(8, dtype=torch.long)).detach()
        ).exp()
        advantage, target = torch.linspace(-1, 1, 8), torch.ones(8)
        if logging:
            record(
                model, ratio, advantage, value, target, dist.entropy(), ["role"] * 8, [False] * 8
            )
        loss = (
            torch.maximum(-advantage * ratio, -advantage * ratio.clamp(0.8, 1.2)).mean()
            + 0.25 * (value - target).square().mean()
            - 0.01 * dist.entropy().mean()
        )
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 0.5)
        optimizer.step()
        states.append((model.state_dict(), optimizer.state_dict(), torch.get_rng_state()))
    for name in states[0][0]:
        torch.testing.assert_close(states[0][0][name], states[1][0][name], atol=1e-5, rtol=1e-5)
    assert all(seed("training", i) != seed("evaluation", i) for i in range(40))
