"""Fast contract tests for the Stage F.6 public relational prototype."""

from __future__ import annotations

import numpy as np
import pytest

from puerto_rico.core.engine import new_game
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation_v3_prototype import (
    FEATURE_GROUPS,
    FORBIDDEN_TERMINAL_FIELDS,
    GROUP_ORDER,
    PROTOTYPE_FEATURE_NAMES,
    PROTOTYPE_ID,
    build_feature_groups,
    build_feature_vector,
    feature_registry,
    public_info_audit,
    public_relation_targets,
)
from puerto_rico.rl.ppo import encode_policy_observation
from puerto_rico.rl.stage_f6 import (
    PROBE_MODELS,
    append_relational_features,
    run_classification_probe,
    split_cluster_ids,
)


def _observation() -> dict[str, np.ndarray]:
    state = new_game(seed=606)
    env = PuertoRicoEnv()
    env.state = state
    env._micro = None
    return env.observe(state.current_actor or 0)


def test_relational_prototype_is_public_bounded_and_separate_from_v2() -> None:
    observation = _observation()
    before = {key: value.copy() for key, value in observation.items()}
    vector = build_feature_vector(observation)
    groups = build_feature_groups(observation)

    assert PROTOTYPE_ID == "observation-v3-prototype-1"
    assert vector.shape == (46,)
    assert vector.shape[0] <= 64
    assert vector.dtype == np.float32
    assert np.isfinite(vector).all()
    assert np.all(vector >= -1.0)
    assert np.all(vector <= 1.0)
    assert tuple(groups) == GROUP_ORDER
    assert sum(len(FEATURE_GROUPS[group]) for group in GROUP_ORDER) == len(PROTOTYPE_FEATURE_NAMES)
    assert public_info_audit(observation)["status"] == "PASS"
    assert public_relation_targets(observation)["strongest_opponent_relative"] in {1, 2, 3}
    for key, value in observation.items():
        assert np.array_equal(value, before[key])


def test_terminal_and_private_inputs_are_rejected() -> None:
    observation = _observation()
    terminal = {key: value.copy() for key, value in observation.items()}
    terminal["final_scores"] = np.asarray([1, -1, -1, -1], dtype=np.int32)
    with pytest.raises(ValueError, match="terminal outcome"):
        build_feature_vector(terminal)
    with pytest.raises(ValueError, match="forbidden feature input"):
        build_feature_vector({**observation, "secret_vp": 1})
    assert FORBIDDEN_TERMINAL_FIELDS == {"final_scores", "rank_by_player"}


def test_registry_and_group_ablations_have_stable_dimensions() -> None:
    observation = _observation()
    base = encode_policy_observation(observation)[None, :]
    relational = build_feature_vector(observation)[None, :]
    registry = feature_registry()
    assert len(registry) == 46
    assert len({item.feature_id for item in registry}) == 46
    assert {item.status for item in registry} == {"PROPOSED"}
    for group in GROUP_ORDER:
        matrix = append_relational_features(base, relational, (group,))
        assert matrix.shape == (1, base.shape[1] + len(FEATURE_GROUPS[group]))
    all_features = append_relational_features(base, relational, GROUP_ORDER)
    assert all_features.shape == (1, base.shape[1] + 46)


def test_cluster_split_never_splits_one_cluster() -> None:
    clusters = ["game-a"] * 4 + ["game-b"] * 4 + ["game-c"] * 4 + ["game-d"] * 4 + ["game-e"] * 4
    assignment = split_cluster_ids(clusters)
    assert set(assignment) == {"game-a", "game-b", "game-c", "game-d", "game-e"}
    assert all(value in {"train", "validation", "test"} for value in assignment.values())
    assert len({assignment[cluster] for cluster in clusters[0:4]}) == 1


def test_frozen_probe_is_repeatable_and_reports_validation_and_test() -> None:
    rng = np.random.default_rng(6)
    features = rng.normal(size=(60, 5)).astype(np.float32)
    labels = ["A" if index % 2 else "B" for index in range(60)]
    splits = ["train"] * 36 + ["validation"] * 12 + ["test"] * 12
    first = run_classification_probe("smoke", features, labels, splits, seed=606)
    second = run_classification_probe("smoke", features, labels, splits, seed=606)
    assert first == second
    assert set(first["models"]) == set(PROBE_MODELS)
    for model in PROBE_MODELS:
        assert "validation" in first["models"][model]
        assert "test" in first["models"][model]
