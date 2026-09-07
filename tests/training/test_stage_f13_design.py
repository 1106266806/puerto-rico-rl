from __future__ import annotations

import numpy as np
import pytest

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.ppo import PPOConfig, build_policy, policy_input_size, require_torch
from puerto_rico.rl.stage_f4 import F4_BUCKETS
from puerto_rico.rl.stage_f13 import (
    CONTROL_RETENTION_SET,
    F13_SET_NAMES,
    MIXED_SET,
    OTHER_SET,
    aggregate_group_gradients,
    audit_ppo_weighting,
    f13_set_for_bucket,
    g1_or_vanilla_trunk_gradient,
    partition_trainable_parameters,
    ppo_gradient_vectors,
    project_mixed_gradient,
    projection_metrics,
    provenance_payload,
)


def test_f13_bucket_provenance_is_total_and_single_label() -> None:
    assert {f13_set_for_bucket(bucket) for bucket in F4_BUCKETS} == set(F13_SET_NAMES)
    record = provenance_payload(
        episode_id=7,
        learner_seat=2,
        source_bucket_id="CONVERSION_CHALLENGE",
        source_composition_id="S_NEW+D0+A",
        sample_index=3,
    )
    assert record["source_set_id"] == OTHER_SET
    assert set(record) >= {
        "source_bucket_id",
        "source_composition_id",
        "source_set_id",
    }


def test_g1_projection_conflict_aligned_orthogonal_and_zero_control() -> None:
    control = np.array([1.0, 0.0])
    conflict = np.array([-1.0, 1.0])
    projected = project_mixed_gradient(control, conflict)
    assert np.dot(projected, control) == pytest.approx(0.0, abs=1e-10)
    assert projected[1] == pytest.approx(1.0)

    aligned = np.array([2.0, 3.0])
    assert np.array_equal(project_mixed_gradient(control, aligned), aligned)
    orthogonal = np.array([0.0, 4.0])
    assert np.array_equal(project_mixed_gradient(control, orthogonal), orthogonal)
    near_zero = np.array([1.0e-8, 0.0])
    assert np.array_equal(project_mixed_gradient(near_zero, conflict), conflict)

    metrics = projection_metrics(control, conflict, projected)
    assert metrics["dot_before"] < 0.0
    assert metrics["dot_after"] == pytest.approx(0.0, abs=1e-10)
    assert np.isfinite(list(metrics.values())).all()


def test_g1_uses_sample_mass_and_leaves_head_gradients_vanilla() -> None:
    control = np.array([1.0, 0.0])
    mixed = np.array([-1.0, 1.0])
    other = np.array([0.0, 2.0])
    counts = {
        CONTROL_RETENTION_SET: 2,
        MIXED_SET: 1,
        OTHER_SET: 1,
    }
    vanilla = aggregate_group_gradients(
        {CONTROL_RETENTION_SET: control, MIXED_SET: mixed, OTHER_SET: other}, counts
    )
    expected = (2 * control + mixed + other) / 4
    assert np.allclose(vanilla, expected)
    assert not np.allclose(vanilla, (control + mixed + other) / 3)


def test_empty_control_or_mixed_group_falls_back_to_vanilla() -> None:
    gradients = {
        CONTROL_RETENTION_SET: np.array([1.0, 0.0]),
        MIXED_SET: np.array([0.0, 1.0]),
        OTHER_SET: np.array([2.0, 2.0]),
    }
    _, control_status = g1_or_vanilla_trunk_gradient(
        gradients,
        {CONTROL_RETENTION_SET: 0, MIXED_SET: 2, OTHER_SET: 2},
    )
    _, mixed_status = g1_or_vanilla_trunk_gradient(
        gradients,
        {CONTROL_RETENTION_SET: 2, MIXED_SET: 0, OTHER_SET: 2},
    )
    assert control_status == "VANILLA_EMPTY_GROUP_FALLBACK"
    assert mixed_status == "VANILLA_EMPTY_GROUP_FALLBACK"


def test_ppo_group_means_reconstruct_full_vanilla_gradient_without_update() -> None:
    torch = require_torch()
    torch.manual_seed(13)
    config = PPOConfig(
        hidden_dims=(8, 8),
        rollout_steps=12,
        num_envs=1,
        minibatch_size=12,
        update_epochs=1,
        total_env_steps=12,
    )
    model = build_policy(config)
    before = {name: value.detach().clone() for name, value in model.state_dict().items()}
    rows = 12
    rng = np.random.default_rng(13)
    masks = np.zeros((rows, ActionCodec.action_space_size), dtype=bool)
    masks[:, :4] = True
    actions = rng.integers(0, 4, size=rows, dtype=np.int64)
    batch = {
        "observations": rng.normal(size=(rows, policy_input_size())).astype(np.float32),
        "action_masks": masks,
        "actions": actions,
        "log_probs": rng.normal(size=rows).astype(np.float32),
        "advantages": rng.normal(size=rows).astype(np.float32),
        "returns": rng.normal(size=rows).astype(np.float32),
    }
    normalized = (batch["advantages"] - batch["advantages"].mean()) / max(
        float(batch["advantages"].std()), 1.0e-8
    )
    full, _ = ppo_gradient_vectors(model, batch)
    partition = partition_trainable_parameters(model)
    labels = np.array(
        [CONTROL_RETENTION_SET] * 6 + [MIXED_SET] * 4 + [OTHER_SET] * 2, dtype=object
    )
    counts = {name: int(np.sum(labels == name)) for name in F13_SET_NAMES}
    grouped: dict[str, dict[str, np.ndarray]] = {}
    for group in F13_SET_NAMES:
        indices = np.flatnonzero(labels == group)
        subset = {key: value[indices] for key, value in batch.items()}
        grouped[group], _ = ppo_gradient_vectors(
            model,
            subset,
            normalized_advantages=normalized[indices],
        )
    for name in partition.all_names():
        reconstructed = aggregate_group_gradients(
            {group: grouped[group][name] for group in F13_SET_NAMES}, counts
        )
        assert np.allclose(reconstructed, full[name], rtol=2e-5, atol=2e-6), name
    for name, value in model.state_dict().items():
        assert torch.equal(value, before[name]), name


def test_weight_audit_is_uniform_and_no_amp() -> None:
    audit = audit_ppo_weighting()
    assert audit["sample_weighting"] == "uniform_sample_mean"
    assert audit["explicit_sample_weights"] is False
    assert audit["amp"] is False
