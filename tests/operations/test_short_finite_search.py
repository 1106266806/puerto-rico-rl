"""Public invariance, critic return and complete-batch checks for short search."""

from __future__ import annotations

import random
from typing import Any

import pytest
import torch
from finite_search import short
from finite_search.public import PublicMemory, SearchContext
from finite_search.search import BudgetExpired

from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import PPOConfig, build_policy


@pytest.fixture
def root() -> tuple[PuertoRicoEnv, PublicMemory, SearchContext, PPOModelPolicy]:
    env = PuertoRicoEnv()
    env.reset(seed=19)
    memory = PublicMemory(env.observe_structured(0))
    context = SearchContext.capture(memory, env.action_mask(), "choose_role")
    model = build_policy(PPOConfig(hidden_dims=(8,)))
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        model.value_head.bias.fill_(0.5)
    return env, memory, context, PPOModelPolicy(model, "cpu")


def test_exact_short_replay_and_hidden_real_deck_invariance(root: Any) -> None:
    env, memory, context, policy = root
    actor = env.agent_selection
    before = short.choose(context, env.observe(actor), policy, 451, 1, replay_batches=2)
    env.state.seed = 555
    env.state.rng = random.Random(555)
    env.state.plantation_deck.reverse()
    altered = SearchContext.capture(memory, env.action_mask(), context.kind)
    after = short.choose(altered, env.observe(actor), policy, 451, 3, replay_batches=2)
    assert before.replay_key() == after.replay_key()
    assert set(before.candidates) == {i for i, allowed in enumerate(context.legal) if allowed}
    assert before.action == before.original
    assert before.terminal_rollouts == 0
    assert before.value_sums == pytest.approx([short.GAMMA**2] * len(before.candidates))


def test_zero_budget_does_not_expand_candidates(root: Any, monkeypatch: Any) -> None:
    env, _, context, policy = root

    def fail(*args: Any) -> None:
        pytest.fail("the zero-budget control expanded candidates")

    monkeypatch.setattr(short, "candidates", fail)
    actor = env.agent_selection
    actual = short.choose(context, env.observe(actor), policy, 172, 0)
    expected = policy.act(env.observe(actor), env.state.pending_decision, env.action_mask())
    assert actual.action == expected
    assert actual.complete_batches == 0
    assert actual.fallback is None


def test_partial_batch_is_discarded_and_one_batch_returns_original(
    root: Any, monkeypatch: Any
) -> None:
    env, _, context, policy = root
    candidates = tuple(i for i, allowed in enumerate(context.legal) if allowed)[:3]
    monkeypatch.setattr(short, "candidates", lambda *_: candidates)
    calls: list[tuple[int, int]] = []

    def rollout(_context: Any, action: int, _policy: Any, seed: int, _cutoff: float) -> Any:
        calls.append((action, seed))
        if len(calls) == 5:
            raise BudgetExpired
        return float(action), False

    monkeypatch.setattr(short, "_rollout", rollout)
    actual = short.choose(context, env.observe(env.agent_selection), policy, 113, 3)
    assert actual.value_sums == tuple(float(i) for i in candidates)
    assert len({seed for _, seed in calls[:3]}) == 1
    assert calls[2][1] != calls[3][1]
    assert actual.complete_batches == 1
    assert actual.discarded_rollouts == 1
    assert actual.interrupted_rollout
    assert actual.action == actual.original
    assert actual.fallback == "INSUFFICIENT_COMPLETE_BATCHES"


def test_numeric_error_is_not_a_fallback(root: Any) -> None:
    env, _, context, policy = root
    with torch.no_grad():
        policy.model.value_head.bias.fill_(float("nan"))
    with pytest.raises(ValueError, match="nonfinite frozen critic"):
        short.choose(context, env.observe(env.agent_selection), policy, 192, 1, replay_batches=1)
