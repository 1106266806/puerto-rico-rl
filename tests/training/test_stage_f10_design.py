"""Design and preflight tests for the Stage F.10 compact ablation."""

from __future__ import annotations

from typing import cast

import numpy as np
import pytest

from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    CANDIDATE_IDS,
    CANDIDATE_SPECS,
    FROZEN_GROUP_BASES,
    FROZEN_GROUP_MEANS,
    GROUP_SLICES,
    build_compact_policy,
    candidate_manifest,
    encode_compact_observation,
    encode_compact_observations,
    encode_compact_relational,
    initialize_compact_from_v2,
    transfer_v2_optimizer_state,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import PPOConfig, build_policy, encode_policy_observation
from puerto_rico.rl.stage_f7_eval import F7_MILESTONE_PROTOCOLS
from puerto_rico.rl.stage_f10 import (
    F10_FORMAL_PROTOCOLS,
    F10_MILESTONE_PROTOCOLS,
    F10_TRAINING_ORDER,
    make_f10_contract,
    paired_evaluation_assignments,
    paired_seed_schedule,
    seed_for,
    validate_f10_contract,
)


def _observations(limit: int = 32) -> list[dict[str, np.ndarray]]:
    """Collect rules-visible observations from short legal prefixes."""

    result: list[dict[str, np.ndarray]] = []
    for seed in range(8):
        env = PuertoRicoEnv()
        env.reset(seed=810_000 + seed)
        for _ in range(24):
            if env.done or len(result) >= limit:
                break
            actor = env.agent_selection
            result.append(env.observe(actor))
            action = next(index for index, legal in enumerate(env.action_mask(actor)) if legal)
            env.step(action)
        if len(result) >= limit:
            break
    assert len(result) == limit
    return result


def test_f10_candidate_manifest_locks_widths_and_frozen_statistics() -> None:
    manifest = candidate_manifest()
    assert manifest["formal_v2_input_width"] == 447
    assert manifest["reference_rows"] == 6_763
    assert set(manifest["candidates"]) == set(CANDIDATE_IDS)
    assert manifest["candidates"][C11_CANDIDATE_ID]["input_width"] == 462
    assert manifest["candidates"][C9_CANDIDATE_ID]["input_width"] == 463
    for array in (*FROZEN_GROUP_MEANS.values(), *FROZEN_GROUP_BASES.values()):
        assert array.flags.writeable is False
        assert np.isfinite(array).all()


def test_frozen_transform_matches_the_declared_groupwise_formula_exactly() -> None:
    rng = np.random.default_rng(310)
    raw = rng.normal(size=(11, 17)).astype(np.float64)
    for candidate_id in CANDIDATE_IDS:
        spec = CANDIDATE_SPECS[candidate_id]
        expected_parts: list[np.ndarray] = []
        for group, (start, end) in GROUP_SLICES.items():
            values = raw[:, start:end]
            if spec.group_modes[group] == "RAW":
                expected_parts.append(values)
            else:
                width = spec.group_widths[group]
                expected_parts.append(
                    (values - FROZEN_GROUP_MEANS[group]) @ FROZEN_GROUP_BASES[group][:width].T
                )
        expected = np.concatenate(expected_parts, axis=1).astype(np.float32)
        actual = encode_compact_relational(raw, candidate_id)
        np.testing.assert_array_equal(actual, expected)


def test_compact_encoders_preserve_public_boundary_and_scalar_batch_identity() -> None:
    observations = _observations()
    for candidate_id in CANDIDATE_IDS:
        scalar = np.stack(
            [encode_compact_observation(observation, candidate_id) for observation in observations]
        )
        batch = encode_compact_observations(observations, candidate_id)
        np.testing.assert_array_equal(batch, scalar)
        assert batch.shape[1] == CANDIDATE_SPECS[candidate_id].input_width
        assert batch.dtype == np.float32
        assert np.isfinite(batch).all()

    private = {**observations[0], "secret_vp": np.asarray([1], dtype=np.int32)}
    with pytest.raises(ValueError, match="forbidden feature input"):
        encode_compact_observation(private, C11_CANDIDATE_ID)
    terminal = {key: value.copy() for key, value in observations[0].items()}
    terminal["final_scores"] = np.asarray([1, -1, -1, -1], dtype=np.int32)
    with pytest.raises(ValueError, match="terminal outcome"):
        encode_compact_observation(terminal, C9_CANDIDATE_ID)


def test_candidate_initialization_is_forward_equivalent_without_optimizer_update() -> None:
    torch = pytest.importorskip("torch")
    config = PPOConfig(hidden_dims=(128, 128), rollout_steps=8, minibatch_size=8)
    observations = _observations()
    v2 = build_policy(config)
    v2_input = torch.as_tensor(
        np.stack([encode_policy_observation(observation) for observation in observations])
    )
    with torch.inference_mode():
        v2_logits, v2_values = v2(v2_input)

    for candidate_id in CANDIDATE_IDS:
        compact = build_compact_policy(config, candidate_id)
        initialize_compact_from_v2(v2, compact, candidate_id)
        compact_input = torch.as_tensor(encode_compact_observations(observations, candidate_id))
        with torch.inference_mode():
            compact_logits, compact_values = compact(compact_input)
        torch.testing.assert_close(compact_logits, v2_logits, rtol=0.0, atol=1e-6)
        torch.testing.assert_close(compact_values, v2_values, rtol=0.0, atol=1e-6)
        assert torch.equal(compact_logits.argmax(dim=1), v2_logits.argmax(dim=1))


def test_adam_transfer_zero_pads_new_columns_without_calling_step() -> None:
    torch = pytest.importorskip("torch")
    config = PPOConfig(hidden_dims=(128, 128), rollout_steps=8, minibatch_size=8)
    v2 = build_policy(config)
    old_optimizer = torch.optim.Adam(v2.parameters(), lr=config.learning_rate)
    old_first = next(v2.parameters())
    old_optimizer.state[old_first] = {
        "step": torch.tensor(17.0),
        "exp_avg": torch.ones_like(old_first),
        "exp_avg_sq": torch.full_like(old_first, 2.0),
    }

    for candidate_id in CANDIDATE_IDS:
        compact = build_compact_policy(config, candidate_id)
        new_optimizer = torch.optim.Adam(compact.parameters(), lr=config.learning_rate)
        transfer_v2_optimizer_state(old_optimizer, new_optimizer, candidate_id)
        new_first = next(compact.parameters())
        state = new_optimizer.state[new_first]
        torch.testing.assert_close(state["exp_avg"][:, :447], torch.ones_like(old_first))
        torch.testing.assert_close(state["exp_avg_sq"][:, :447], torch.full_like(old_first, 2.0))
        assert torch.count_nonzero(state["exp_avg"][:, 447:]) == 0
        assert torch.count_nonzero(state["exp_avg_sq"][:, 447:]) == 0
        assert state["step"].item() == 17.0


def test_f10_contract_and_paired_protocol_generation_are_deterministic() -> None:
    validation = validate_f10_contract()
    assert validation["status"] == "PASS"
    assert validation["optimizer_updates"] == 0
    assert validation["checkpoint_writer_enabled"] is False

    contract = make_f10_contract()
    training = cast(dict[str, object], contract["training"])
    milestone_protocols = cast(list[dict[str, str]], contract["milestone_protocols"])
    assert tuple(cast(list[str], training["order"])) == F10_TRAINING_ORDER
    assert tuple(item["name"] for item in milestone_protocols) == tuple(F7_MILESTONE_PROTOCOLS)
    assert len(F10_MILESTONE_PROTOCOLS) == 13
    assert len(F10_FORMAL_PROTOCOLS) == 13

    seeds = paired_seed_schedule("F10_MILESTONE_PAIRED", 16)
    assert seeds == paired_seed_schedule("F10_MILESTONE_PAIRED", 16)
    assert len(set(seeds)) == 16
    assert seed_for("F10_MILESTONE_PAIRED", 0) == 131_000_000
    assignments = paired_evaluation_assignments("M7_S_OLD_SLD_QB", 16)
    assert assignments == paired_evaluation_assignments("M7_S_OLD_SLD_QB", 16)
    assert [item["seed"] for item in assignments] == list(seeds)
    assert [item["seat"] for item in assignments] == [0, 1, 2, 3] * 4
    assert all(isinstance(item["opponents"], tuple) for item in assignments)
