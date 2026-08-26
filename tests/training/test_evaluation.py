import pytest

pytest.importorskip("torch")

from puerto_rico.rl.ppo import PPOConfig, build_policy
from puerto_rico.rl.ppo_runner import evaluate_policy


def test_evaluation_rotates_all_four_seats_and_reports_ties() -> None:
    config = PPOConfig(hidden_dims=(8, 8), eval_seeds=(0,))
    model = build_policy(config)
    result = evaluate_policy(model, (0,), config)
    assert result["games"] == 4
    assert set(result["per_seat"]) == {"0", "1", "2", "3"}
    assert 0.0 <= result["joint_first_rate"] <= 1.0


def test_evaluation_supports_deterministic_heuristic_opponent() -> None:
    config = PPOConfig(hidden_dims=(8, 8), eval_seeds=(0,))
    model = build_policy(config)
    first = evaluate_policy(model, (0,), config, opponent="heuristic")
    second = evaluate_policy(model, (0,), config, opponent="heuristic")
    assert first["opponent"] == "heuristic"
    assert first["games"] == 4
    assert first["rows"] == second["rows"]


def test_evaluation_supports_deterministic_strategic_opponent() -> None:
    config = PPOConfig(hidden_dims=(8, 8), eval_seeds=(0,))
    model = build_policy(config)
    first = evaluate_policy(model, (0,), config, opponent="strategic")
    second = evaluate_policy(model, (0,), config, opponent="strategic")
    assert first["opponent"] == "strategic"
    assert first["games"] == 4
    assert first["rows"] == second["rows"]
