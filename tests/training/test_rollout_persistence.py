import pytest

torch = pytest.importorskip("torch")

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    build_policy,
    configure_torch_threads,
    seed_everything,
)
from puerto_rico.rl.ppo_runner import SharedPPORollout  # noqa: E402


def test_rollout_keeps_active_games_between_updates() -> None:
    config = PPOConfig(
        hidden_dims=(8, 8),
        rollout_steps=256,
        num_envs=1,
        minibatch_size=64,
        total_env_steps=512,
        seed=17,
    )
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    collector = SharedPPORollout(build_policy(config), config)
    _, first = collector.collect()
    second_buffer, second = collector.collect()
    assert first["episodes_completed"] >= 0
    assert second["episodes_completed"] >= 0
    assert int(second_buffer.flattened()["episode_ids"].max()) > 0
    assert collector.next_episode_id >= 2


def test_rollout_accepts_short_final_batch_for_exact_milestones() -> None:
    config = PPOConfig(
        hidden_dims=(8, 8),
        rollout_steps=8,
        num_envs=2,
        minibatch_size=4,
        total_env_steps=16,
        seed=17,
    )
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    collector = SharedPPORollout(build_policy(config), config)
    buffer, stats = collector.collect(steps=3)
    assert buffer.flattened()["observations"].shape[0] == 6
    assert stats["env_steps_per_second"] > 0
