import pytest

torch = pytest.importorskip("torch")

from puerto_rico.rl.ppo import (  # noqa: E402
    PPOConfig,
    PPOUpdater,
    build_policy,
    load_checkpoint,
    save_checkpoint,
)


def _config() -> PPOConfig:
    return PPOConfig(
        hidden_dims=(8, 8), rollout_steps=2, num_envs=1, minibatch_size=2, total_env_steps=2
    )


def test_checkpoint_roundtrip_and_schema_binding(tmp_path) -> None:
    config = _config()
    model = build_policy(config)
    updater = PPOUpdater(model, config)
    path = save_checkpoint(tmp_path / "model.pt", model, updater.optimizer, config, 12, 3, 9)
    restored = build_policy(config)
    restored_updater = PPOUpdater(restored, config)
    payload = load_checkpoint(path, restored, restored_updater.optimizer, config)
    assert payload["global_env_steps"] == 12
    assert payload["update_count"] == 3
    assert payload["action_schema_version"] == 3
    assert payload["observation_schema_version"] == 2
    assert "git_worktree_dirty" in payload


def test_checkpoint_rejects_schema_mismatch(tmp_path) -> None:
    config = _config()
    model = build_policy(config)
    updater = PPOUpdater(model, config)
    path = save_checkpoint(tmp_path / "model.pt", model, updater.optimizer, config, 1, 1, 0)
    payload = torch.load(path, weights_only=False)
    payload["observation_schema_version"] = 999
    torch.save(payload, path)
    with pytest.raises(ValueError, match="observation_schema_version"):
        load_checkpoint(
            path, build_policy(config), PPOUpdater(build_policy(config), config).optimizer, config
        )
