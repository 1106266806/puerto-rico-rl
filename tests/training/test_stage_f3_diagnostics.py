"""Fast contract tests for the Stage F.3 diagnostic layer."""

from __future__ import annotations

from pathlib import Path

import pytest

from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.stage_f3 import (
    AGREEMENT_LABELS,
    f3_assignments,
    f3_ecologies,
    p03_state_classification,
    paired_effect,
    public_observation_digest,
    public_observation_payload,
    validate_challenge_records,
)


def test_stage_f3_matrix_has_six_base_ecologies_and_twelve_version_cells() -> None:
    ecologies = f3_ecologies()
    assert len(ecologies) == 6
    assert len(ecologies) * 2 == 12
    assert all(
        len(f3_assignments(ecology, expert_version=version)) == 24
        for ecology in ecologies
        for version in ("v2", "v3")
    )


def test_public_observation_digest_rejects_hidden_fields() -> None:
    state = new_game(seed=314159)
    observation = policy_observation(
        state,
        state.governor,
        ActionCodec().legal_action_mask(state, state.pending_decision),
    )
    assert public_observation_digest(observation) == public_observation_digest(observation)
    assert "plantation_deck" not in public_observation_payload(observation)
    hidden = dict(observation)
    hidden["plantation_deck"] = [1, 2, 3]
    with pytest.raises(ValueError, match="forbidden"):
        public_observation_payload(hidden)


def test_p03_proxy_separates_non_role_decisions() -> None:
    state = new_game(seed=2718)
    mask = ActionCodec().legal_action_mask(state, state.pending_decision)
    observation = policy_observation(state, state.governor, mask)
    result = p03_state_classification(
        observation,
        decision_kind=DecisionKind.CHOOSE_BUILDING_OR_PASS.value,
        legal_action_ids=[index for index, legal in enumerate(mask) if legal],
        signals={"GOVERNOR_RESERVE": 4.0, "NEXT_ROUND_POSITION": 1.0},
    )
    assert result["old_detector_detected"] is True
    assert result["category"] == "FALSE"


def test_challenge_prefix_is_replayable_and_mask_stable() -> None:
    state = new_game(seed=12345)
    assert state.pending_decision is not None
    env = PuertoRicoEnv()
    env.state = state
    mask = env.action_mask(state.pending_decision.actor)
    observation = env.observe(state.pending_decision.actor)
    record = {
        "record_id": "unit-prefix",
        "seed": 12345,
        "actor": state.pending_decision.actor,
        "prefix_actions": [],
        "observation_digest": public_observation_digest(observation),
        "legal_action_ids": [index for index, legal in enumerate(mask) if legal],
        "action_id": next(index for index, legal in enumerate(mask) if legal),
    }
    result = validate_challenge_records([record])
    assert result["status"] == "PASS"
    assert result["checked"] == 1


def test_paired_effect_is_repeatable_and_uses_seed_clusters() -> None:
    def row(seed: int, permutation_index: int, rank: int) -> dict[str, object]:
        return {
            "seed": seed,
            "permutation_index": permutation_index,
            "players": [
                {
                    "group": "E",
                    "rank": rank,
                    "first_place": rank == 1,
                    "joint_first": rank == 1,
                    "score": 30 + rank,
                    "score_margin": -rank,
                }
            ],
        }

    left = [row(seed, permutation, 2) for seed in (1, 2) for permutation in (0, 1)]
    right = [row(seed, permutation, 1) for seed in (1, 2) for permutation in (0, 1)]
    first = paired_effect(left, right, metric="rank", bootstrap_replicates=50, bootstrap_seed=7)
    second = paired_effect(left, right, metric="rank", bootstrap_replicates=50, bootstrap_seed=7)
    assert first == second
    assert first["value"] == -1.0
    assert first["seed_clusters"] == 2


def test_action_agreement_label_contract_is_stable() -> None:
    assert AGREEMENT_LABELS[:3] == ("D0", "StageF_best", "StageF2_best")
    assert Path("src/puerto_rico/rl/stage_f3.py").is_file()
