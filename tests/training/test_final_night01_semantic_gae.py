"""The new credit clock must follow the learner's committed engine action."""

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from puerto_rico.rl import expert_pool_credit_gae  # noqa: E402
from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    seed_everything,
)
from puerto_rico.rl.ppo_runner import SharedPPORollout  # noqa: E402


def test_semantic_gae_uses_only_learner_engine_submissions(monkeypatch: pytest.MonkeyPatch) -> None:
    config = PPOConfig(
        seed=17,
        gamma=1.0,
        gae_lambda=0.95,
        hidden_dims=(8, 8),
        rollout_steps=96,
        num_envs=1,
        minibatch_size=16,
    )
    configure_torch_threads(1)
    learner_submits: list[bool] = []
    clocks: dict[str, Any] = {}
    real_gae = expert_pool_credit_gae.compute_gae

    def measure(*args: Any, **kwargs: Any) -> Any:
        clocks.update(kwargs)
        return real_gae(*args, **kwargs)

    monkeypatch.setattr(expert_pool_credit_gae, "compute_gae", measure)
    seed_everything(config.seed)
    collector = SharedPPORollout(build_policy(config), config, semantic_gae=True)
    lane = collector.lanes[0]
    original_step = lane.env.step

    def step(action: int) -> Any:
        learner = lane.env.agent_selection == lane.ppo_seat
        result = original_step(action)
        if learner:
            learner_submits.append(not result[4]["micro_step"])
        return result

    monkeypatch.setattr(lane.env, "step", step)
    buffer, details = collector.collect()
    assert 0 < sum(learner_submits) < len(learner_submits) == config.rollout_steps
    np.testing.assert_array_equal(clocks["gamma"], np.ones((config.rollout_steps, 1)))
    np.testing.assert_array_equal(
        clocks["gae_lambda"].ravel(), np.where(learner_submits, config.gae_lambda, 1.0)
    )
    assert details["learner_semantic_commits"] == sum(learner_submits)

    seed_everything(config.seed)
    other = replace(config, gae_lambda=1.0)
    paired = SharedPPORollout(build_policy(other), other, semantic_gae=True)
    paired_buffer, _ = paired.collect()
    for name in ("observations", "actions", "action_masks", "log_probs", "rewards", "dones"):
        np.testing.assert_array_equal(getattr(buffer, name), getattr(paired_buffer, name))
    assert not np.array_equal(buffer.advantages, paired_buffer.advantages)
