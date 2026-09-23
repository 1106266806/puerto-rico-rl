"""G1 evaluation identity and a complete frozen-opponent game."""

from __future__ import annotations

import time
from itertools import permutations

import pytest
from scripts import evaluate_stage_f20, train_stage_f20
from scripts.stage_f20 import (
    balanced_assignments,
    eval_key,
    expected_game_counts,
    focal_policy_map,
    validate_eval_shard,
)
from scripts.train_stage_f11 import _load_frozen_policies

from puerto_rico.rl.crossplay import play_assigned_game
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES


def test_f20_13_ecologies_pair_four_seats_and_all_orders() -> None:
    for template in F4_PROTOCOL_TEMPLATES.values():
        unique_orders = set(permutations(item for item in template if item != "E"))
        for count in (12, 96):
            encountered = set()
            for seed_index in range(count):
                assignments = balanced_assignments(template, seed_index)
                assert len(assignments) == 4
                for focal, labels in enumerate(assignments):
                    assert labels[focal] == "E"
                    encountered.add(tuple(labels[(focal + j) % 4] for j in (1, 2, 3)))
            assert encountered == unique_orders


def test_f20_historical_abc_keep_identity_at_focal_seat() -> None:
    old_a, old_b, old_c, focal = object(), object(), object(), object()
    policies = focal_policy_map({"A": old_a, "B": old_b, "C": old_c}, focal)
    assert policies["E"] is focal
    assert (policies["A"], policies["B"], policies["C"]) == (old_a, old_b, old_c)
    assert balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)[0] == ("E", "A", "B", "C")


def test_f20_g1_smoke_finishes_a_real_game(tmp_path) -> None:
    recovery = train_stage_f20.g1_smoke(tmp_path)
    result = evaluate_stage_f20.smoke(tmp_path / "g1_recovery.pt", seed=0)
    assert result["status"] == "PASS"
    assert result["checkpoint_sha256"] == recovery["checkpoint_sha256"]
    assert result["labels"] == ["E", "A", "B", "C"]
    assert result["focal_rank"] in (1, 2, 3, 4)
    assert result["rounds"] > 0 and result["decisions"] > 0


def test_f20_shard_rejects_missing_rows_and_changed_identity() -> None:
    labels = balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)
    rows = [
        {
            "split": "DEV",
            "candidate_id": "F20_r0_A",
            "protocol": "M4_ABC",
            "seed_index": 0,
            "seed": 500,
            "focal": focal,
            "labels": list(labels[focal]),
            "permutation_index": focal,
            "model_sha256": "model",
            "source_hashes": {"src": "hash"},
            "terminal_rank": 1,
        }
        for focal in range(4)
    ]
    identity = {
        "split": "DEV",
        "candidate_id": "F20_r0_A",
        "protocol": "M4_ABC",
        "seed_index": 0,
        "seed": 500,
        "model_sha256": "model",
        "source_hashes": {"src": "hash"},
    }
    validate_eval_shard(rows, **identity)
    with pytest.raises(ValueError, match="incomplete"):
        validate_eval_shard(rows[:3], **identity)
    with pytest.raises(ValueError, match="identity"):
        validate_eval_shard(rows, **{**identity, "source_hashes": {"src": "changed"}})


def test_f20_eval_milestones_have_distinct_keys_and_fixed_counts() -> None:
    left = eval_key("DEV", "r0A", 131_072, "M4_ABC", 0, 210_000_012, 0)
    right = eval_key("DEV", "r0A", 262_144, "M4_ABC", 0, 210_000_012, 0)
    assert left != right
    assert expected_game_counts() == {
        "pilot": 624,
        "dev": 11_856,
        "holdout": 34_944,
        "formal": 46_800,
    }


def test_f20_tracked_loop_matches_crossplay_exact_terminal() -> None:
    source = train_stage_f20._inputs()[1]
    frozen = _load_frozen_policies(evaluate_stage_f20.ROOT, source)[0]
    policies = focal_policy_map(frozen, frozen["D0"])
    labels = balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)[0]
    observed = evaluate_stage_f20._tracked_game(
        seed=0,
        focal=0,
        labels=labels,
        policies=policies,
        deadline_at=time.time() + 60,
    )
    reference = play_assigned_game(
        seed=0,
        permutation_index=0,
        labels=labels,
        model_policies=policies,
    )
    assert {key: observed[key] for key in reference} == reference
    assert observed["public_opportunities"]["focal_role_opportunities"] > 0
