from __future__ import annotations

import numpy as np
import pytest

from puerto_rico.rl.stage_f12 import (
    F11_EXPECTED_MIXED,
    action_mask_from_ids,
    classify_gradient_cosine,
    critic_statistics,
    decision_taxonomy,
    gradient_cosine,
    masked_probabilities,
    policy_metrics,
    route_next_experiment,
    seed_clustered_bootstrap,
)


def test_f11_reproduction_table_is_locked() -> None:
    assert F11_EXPECTED_MIXED["B_C11@1.325M"] == (0, ("M1", "M2"))
    assert F11_EXPECTED_MIXED["C_C9@1.400M"] == (6, ("M2", "M3"))


def test_masked_probabilities_never_assign_illegal_mass() -> None:
    logits = np.asarray([[4.0, 2.0, 9.0]], dtype=np.float64)
    mask = np.asarray([[True, False, True]], dtype=bool)
    probabilities = masked_probabilities(logits, mask)
    assert probabilities.shape == (1, 3)
    assert probabilities[0, 1] == 0.0
    assert probabilities[0].sum() == pytest.approx(1.0)


def test_policy_metrics_is_zero_for_identical_frozen_outputs() -> None:
    logits = np.asarray([[1.0, 3.0, -2.0], [4.0, 0.0, 2.0]])
    mask = np.asarray([[True, True, False], [True, False, True]])
    result = policy_metrics(logits, logits, [0.1, -0.2], [0.1, -0.2], mask)
    assert result["action_mismatch_rate"] == 0.0
    assert result["mean_kl_candidate_to_baseline"] == pytest.approx(0.0)
    assert result["value_delta_candidate_minus_baseline"] == pytest.approx(0.0)


def test_gradient_thresholds_and_taxonomy_are_stable() -> None:
    assert classify_gradient_cosine(0.21) == "ALIGNED"
    assert classify_gradient_cosine(-0.21) == "CONFLICTING"
    assert classify_gradient_cosine(0.0) == "WEAK_ORTHOGONAL"
    assert decision_taxonomy("choose_role") == "role selection"
    assert decision_taxonomy("choose_shipment") == "Captain / shipping conversion"
    assert decision_taxonomy("choose_building_or_pass") == "Builder / building economy"


def test_critic_statistics_and_bootstrap_are_finite() -> None:
    critic = critic_statistics([0.0, 0.5, -0.5], [0.1, 0.4, -0.2])
    assert critic["count"] == 3
    assert critic["mae"] >= 0.0
    rows = [
        {"seed": 1, "value": 1.0},
        {"seed": 1, "value": 3.0},
        {"seed": 2, "value": 2.0},
    ]
    bootstrap = seed_clustered_bootstrap(rows, "value", replicates=20, seed=7)
    assert bootstrap["clusters"] == 2
    assert bootstrap["ci95"][0] <= bootstrap["value"] <= bootstrap["ci95"][1]


def test_router_selects_one_locked_destination() -> None:
    assert route_next_experiment(
        gradient_conflict=True,
        critic_leads=True,
        role_concentrated=True,
        robust_m2_regression=True,
        actionable_mechanism=True,
    ).startswith("D2_")
    assert route_next_experiment(
        gradient_conflict=False,
        critic_leads=False,
        role_concentrated=False,
        robust_m2_regression=True,
        actionable_mechanism=False,
    ).startswith("D5_")
    assert action_mask_from_ids([0, 3], 8).tolist() == [
        True,
        False,
        False,
        True,
        False,
        False,
        False,
        False,
    ]
    assert gradient_cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
