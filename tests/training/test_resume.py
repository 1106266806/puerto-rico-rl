import pytest

pytest.importorskip("torch")

from puerto_rico.rl.ppo import PPOConfig, PPOUpdater, build_policy, load_checkpoint, save_checkpoint


def test_resume_restores_counters_and_optimizer(tmp_path) -> None:
    config = PPOConfig(
        hidden_dims=(8, 8), rollout_steps=2, num_envs=1, minibatch_size=2, total_env_steps=2
    )
    model = build_policy(config)
    updater = PPOUpdater(model, config)
    path = save_checkpoint(
        tmp_path / "resume.pt", model, updater.optimizer, config, 24, 6, config.seed
    )
    resumed = build_policy(config)
    resumed_updater = PPOUpdater(resumed, config)
    payload = load_checkpoint(path, resumed, resumed_updater.optimizer, config)
    assert (payload["global_env_steps"], payload["update_count"]) == (24, 6)
    assert resumed_updater.optimizer.state_dict()["param_groups"][0]["lr"] == config.learning_rate
