"""Contract and equivalence tests for the Stage F.7 controlled ablation."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation_v3_candidate import (
    RELATIONAL_GROUPS,
    V2_INPUT_DIMENSION,
    V3_CANDIDATE_ID,
    V3_CANDIDATE_INPUT_DIMENSION,
    build_candidate_relational_features,
    encode_candidate_observation,
    encode_candidate_observations,
    validate_candidate_input,
)
from puerto_rico.rl.observation_v3_prototype import build_feature_vector
from puerto_rico.rl.ppo import PPOConfig, build_policy, encode_policy_observation
from puerto_rico.rl.stage_f7 import (
    F7_ARM_V2,
    F7_ARM_V3,
    F7_PARENT_SHA256,
    F7_REQUIRED_SEED_NAMESPACES,
    build_v3_policy,
    initialize_v3_from_v2,
    make_f7_contract,
    transfer_v2_optimizer_state,
    validate_f7_contract,
)


def _observations(limit: int = 48) -> list[dict[str, np.ndarray]]:
    """Collect public observations from short legal prefixes across seeds."""

    result: list[dict[str, np.ndarray]] = []
    for seed in range(8):
        env = PuertoRicoEnv()
        env.reset(seed=70_000 + seed)
        for _ in range(24):
            if env.done or len(result) >= limit:
                break
            actor = env.agent_selection
            result.append(env.observe(actor))
            mask = env.action_mask(actor)
            action = next(index for index, legal in enumerate(mask) if legal)
            env.step(action)
        if len(result) >= limit:
            break
    assert len(result) == limit
    return result


def test_candidate_dimensions_and_relational_semantics_match_f6_groups() -> None:
    observations = _observations()
    for observation in observations:
        expected = build_feature_vector(observation, groups=RELATIONAL_GROUPS)
        actual = build_candidate_relational_features(observation)
        np.testing.assert_array_equal(actual, expected)
        encoded = encode_candidate_observation(observation)
        assert encoded.shape == (V3_CANDIDATE_INPUT_DIMENSION,)
        assert encoded.dtype == np.float32
        np.testing.assert_array_equal(
            encoded[:V2_INPUT_DIMENSION], encode_policy_observation(observation)
        )


def test_candidate_batch_encoder_is_scalar_exact_and_handles_empty_batch() -> None:
    observations = _observations(32)
    scalar = np.stack([encode_candidate_observation(item) for item in observations])
    batch = encode_candidate_observations(observations)
    np.testing.assert_array_equal(batch, scalar)
    assert encode_candidate_observations([]).shape == (0, V3_CANDIDATE_INPUT_DIMENSION)


def test_candidate_rejects_private_and_terminal_fields() -> None:
    observation = _observations(1)[0]
    with pytest.raises(ValueError, match="forbidden feature input"):
        validate_candidate_input({**observation, "secret_vp": np.asarray([1])})
    terminal = {key: value.copy() for key, value in observation.items()}
    terminal["final_scores"] = np.asarray([1, -1, -1, -1], dtype=np.int32)
    with pytest.raises(ValueError, match="terminal outcome"):
        validate_candidate_input(terminal)


def test_f7_contract_freezes_parent_arms_curriculum_and_seed_namespaces() -> None:
    source = json.loads(
        Path("configs/ppo_stage_f4_targeted_mixed_table.json").read_text(encoding="utf-8")
    )
    contract = make_f7_contract(source)
    validation = validate_f7_contract(contract)
    assert validation["status"] == "PASS"
    assert contract["arms"][F7_ARM_V2]["input_dimensions"] == V2_INPUT_DIMENSION
    assert contract["arms"][F7_ARM_V3]["input_dimensions"] == V3_CANDIDATE_INPUT_DIMENSION
    assert contract["arms"][F7_ARM_V3]["candidate_id"] == V3_CANDIDATE_ID
    assert contract["starting_champion"]["sha256"] == F7_PARENT_SHA256
    assert tuple(contract["seed_namespaces"]) == F7_REQUIRED_SEED_NAMESPACES


def test_v3_initialization_and_adam_transfer_preserve_d0_and_zero_new_columns() -> None:
    torch = pytest.importorskip("torch")
    config = PPOConfig(hidden_dims=(128, 128), rollout_steps=8, minibatch_size=8)
    v2 = build_policy(config)
    v3 = build_v3_policy(config)
    v2_optimizer = torch.optim.Adam(v2.parameters(), lr=config.learning_rate)
    v3_optimizer = torch.optim.Adam(v3.parameters(), lr=config.learning_rate)

    input_batch = torch.zeros((4, V2_INPUT_DIMENSION), dtype=torch.float32)
    logits, values = v2(input_batch)
    (logits.square().mean() + values.square().mean()).backward()
    v2_optimizer.step()
    initialize_v3_from_v2(v2, v3)
    transfer_v2_optimizer_state(v2_optimizer, v3_optimizer)

    v2_state = v2.state_dict()
    v3_state = v3.state_dict()
    torch.testing.assert_close(
        v3_state["trunk.0.weight"][:, :V2_INPUT_DIMENSION],
        v2_state["trunk.0.weight"],
    )
    assert torch.count_nonzero(v3_state["trunk.0.weight"][:, V2_INPUT_DIMENSION:]) == 0
    torch.testing.assert_close(v3_state["trunk.0.bias"], v2_state["trunk.0.bias"])
    old_parameter = list(v2_optimizer.state)[0]
    new_parameter = list(v3_optimizer.state)[0]
    assert tuple(v3_optimizer.state[new_parameter]["exp_avg"].shape) == tuple(
        new_parameter.shape
    )
    assert (
        torch.count_nonzero(
            v3_optimizer.state[new_parameter]["exp_avg"][:, V2_INPUT_DIMENSION:]
        )
        == 0
    )
    assert (
        v3_optimizer.state[new_parameter]["step"].item()
        == v2_optimizer.state[old_parameter]["step"].item()
    )


def test_v3_initial_policy_is_forward_equivalent_to_v2() -> None:
    torch = pytest.importorskip("torch")
    config = PPOConfig(hidden_dims=(128, 128), rollout_steps=8, minibatch_size=8)
    v2 = build_policy(config)
    v3 = build_v3_policy(config)
    initialize_v3_from_v2(v2, v3)
    observations = _observations(32)
    v2_input = torch.as_tensor(np.stack([encode_policy_observation(item) for item in observations]))
    v3_input = torch.as_tensor(encode_candidate_observations(observations))
    with torch.inference_mode():
        v2_logits, v2_values = v2(v2_input)
        v3_logits, v3_values = v3(v3_input)
    torch.testing.assert_close(v3_logits, v2_logits, rtol=0.0, atol=0.0)
    torch.testing.assert_close(v3_values, v2_values, rtol=0.0, atol=0.0)
