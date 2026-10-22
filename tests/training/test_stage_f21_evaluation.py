"""F21 fixed endpoint task, paired statistics and public trace tests."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest
from scripts import evaluate_stage_f21 as evaluator
from scripts import train_stage_f21 as runner
from scripts.stage_f20 import atomic_json, balanced_assignments, file_sha256
from scripts.stage_f21 import EXPECTED_SHARDS, TARGET_SAMPLES
from scripts.train_stage_f11 import _load_frozen_policies

from puerto_rico.bots.cross_round_planning import public_goods_supply, theoretical_production
from puerto_rico.rl.crossplay import load_model_policies, play_assigned_game
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES


@pytest.fixture(autouse=True)
def _preserve_existing_experiment():
    path = runner.RUN_ROOT / "manifest.json"
    before = path.read_bytes() if path.exists() else None
    yield
    assert (path.read_bytes() if path.exists() else None) == before


def test_f21_task_counts_are_endpoint_only(tmp_path: Path) -> None:
    root = runner.create_instrument_context(tmp_path / "inventory")
    inventory = runner.task_manifest(root)
    assert inventory["games"] == {"PILOT_EVAL": 624, "DEV": 4368, "HOLDOUT": 34944}
    assert {name: len(rows) for name, rows in inventory["shards"].items()} == EXPECTED_SHARDS
    assert {row[1] for row in inventory["shards"]["DEV"]} == {0, TARGET_SAMPLES}
    assert {row[1] for row in inventory["shards"]["HOLDOUT"]} == {0, TARGET_SAMPLES}


def _synthetic_spec() -> dict:
    return {
        "split": "DEV",
        "candidate_id": "r0A",
        "checkpoint_samples": TARGET_SAMPLES,
        "protocol": "M4_ABC",
        "seed_index": 0,
        "seed": 220_000_013,
        "checkpoint_sha256": "model",
        "source_manifest_hash": "source",
        "opponent_registry_hash": "opponents",
        "task_id": "eval/DEV/r0A/M4_ABC/0000",
    }


def _synthetic_rows(spec: dict) -> list[dict]:
    assignments = balanced_assignments(F4_PROTOCOL_TEMPLATES[spec["protocol"]], spec["seed_index"])
    return [
        {
            **{
                key: spec[key]
                for key in (
                    "split",
                    "candidate_id",
                    "checkpoint_samples",
                    "protocol",
                    "seed_index",
                    "seed",
                    "checkpoint_sha256",
                    "source_manifest_hash",
                    "opponent_registry_hash",
                )
            },
            "focal": focal,
            "permutation_index": focal,
            "labels": list(labels),
            "terminal_rank": 2,
            "terminal": True,
            "first_place": False,
            "terminal_score": 40,
            "score_margin": -5,
            "terminal_digest": f"digest{focal}",
        }
        for focal, labels in enumerate(assignments)
    ]


def test_f21_shard_rejects_missing_duplicate_stale_and_nonterminal() -> None:
    spec = _synthetic_spec()
    rows = _synthetic_rows(spec)
    evaluator.validate_complete_shard(rows, spec)
    for malformed in (
        rows[:3],
        [*rows[:3], rows[0]],
        [{**rows[0], "checkpoint_sha256": "old"}, *rows[1:]],
        [{**rows[0], "labels": ["E", "B", "A", "C"]}, *rows[1:]],
        [{**rows[0], "terminal_rank": None}, *rows[1:]],
        [{**rows[0], "terminal_digest": ""}, *rows[1:]],
    ):
        with pytest.raises((ValueError, TypeError)):
            evaluator.validate_complete_shard(malformed, spec)


def test_f21_pairing_preserves_three_replicates_and_sign() -> None:
    ranks = np.full((7, 13, 96, 4), 2.0)
    first = np.zeros_like(ranks)
    ranks[2] = 1.0
    ranks[4] = 3.0
    ranks[6] = 1.5
    first[2] = 1.0
    gains, first_gains = evaluator.paired_gains(ranks, first)
    assert gains["B_minus_A"].shape == (3, 13, 96)
    assert gains["B_minus_A"][:, 0, 0].tolist() == [1.0, -1.0, 0.5]
    assert gains["A_minus_D0"].sum() == 0
    assert first_gains["B_minus_A"][0, 0, 0] == 1
    assert evaluator.supported_primary((0.1, (0.001, 0.2)))
    assert not evaluator.supported_primary((0.1, (0.0, 0.2)))
    assert evaluator.retained_control((0.0, (-0.1, 0.1)), (0.0, (-0.03, 0.1)))


def test_f21_public_features_ignore_hidden_deck_and_opponent_vp() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=19)
    actor = env.agent_selection
    observation = env.observe(actor)
    before = (theoretical_production(observation), public_goods_supply(observation))
    for player_id, player in enumerate(env.state.players):
        if player_id != actor:
            player.secret_vp += 7
    env.state.plantation_deck.reverse()
    observation = env.observe(actor)
    after = (theoretical_production(observation), public_goods_supply(observation))
    assert before == after


def test_f21_trace_is_action_and_rng_neutral_against_crossplay() -> None:
    contract, source, _config, _parent = runner.inputs()
    frozen, _registry, _hashes, _pool = _load_frozen_policies(runner.ROOT, source)
    models = load_model_policies(
        [
            {
                "id": "E",
                "checkpoint": str(runner.ROOT / contract["starting_champion"]["checkpoint"]),
                "config": str(runner.ROOT / contract["ppo_config"]),
            }
        ]
    )
    policies = evaluator.focal_policy_map(frozen, models["E"])
    labels = balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)[0]
    tracked = evaluator.play_f21_game(
        seed=41,
        focal=0,
        labels=labels,
        policies=policies,
        deadline_at=time.time() + 120,
        trace_enabled=True,
    )
    plain = evaluator.play_f21_game(
        seed=41,
        focal=0,
        labels=labels,
        policies=policies,
        deadline_at=time.time() + 120,
        trace_enabled=False,
    )
    for field in ("players", "terminal_digest", "action_digest", "rng_state_digest"):
        assert tracked[field] == plain[field]
    assert tracked["public_opportunities"]["focal_role_opportunities"] > 0
    original = play_assigned_game(
        seed=41, permutation_index=0, labels=labels, model_policies=policies
    )
    assert [player["rank"] for player in original["players"]] == [
        player["rank"] for player in tracked["players"]
    ]
    assert original["episode_length"] == tracked["semantic_actions"]


def instrument_specs(root: Path, checkpoint: Path, count: int = 8) -> list[dict]:
    specs = []
    for index in range(count):
        spec = {
            "split": "INSTRUMENT",
            "candidate_id": "D0",
            "checkpoint_samples": 0,
            "protocol": "M4_ABC",
            "seed_index": index,
            "seed": 930_100_041 + index,
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": file_sha256(checkpoint),
            "source_manifest_hash": file_sha256(root / "source_manifest.json"),
            "opponent_registry_hash": runner.read_json(root / "input_manifest.json")[
                "opponent_registry_hash"
            ],
            "task_id": f"eval/INSTRUMENT/D0/M4_ABC/{index:04d}",
        }
        specs.append(spec)
    atomic_json(root / "instrument_eval_specs.json", {"tasks": specs})
    return specs


def test_f21_spawned_four_seat_shard_is_atomic(tmp_path: Path, monkeypatch) -> None:
    from tests.training.lifecycle_barriers import hold_completion_until_all_ready

    original = evaluator.supervise_workers

    def synchronized_supervisor(**kwargs):
        hold_completion_until_all_ready(kwargs)
        return original(**kwargs)

    # The evaluator invokes this imported shared controller; only this fixture is gated.
    monkeypatch.setattr(evaluator, "supervise_workers", synchronized_supervisor)
    root = runner.create_instrument_context(tmp_path / "instrument_eval")
    specs = instrument_specs(root, runner.inputs()[3])
    result = evaluator.run_evaluation(root, "INSTRUMENT", 4, time.time() + 180)
    assert result["complete_shards"] == 8
    assert result["games"] == 32
    for spec in specs:
        record = runner.read_json(evaluator.shard_path(root, spec))
        evaluator.validate_complete_shard(record["rows"], spec)
    events = runner.read_json(root / "evaluation/INSTRUMENT/worker_events.json")["events"]
    ready = set()
    dispatched = []
    for event in events:
        if event["kind"] == "READY":
            ready.add(event["worker"])
        if event["kind"] == "DISPATCH":
            assert event["worker"] in ready
            dispatched.append(event["task_id"])
    assert len(dispatched) == len(set(dispatched)) == 8
    assert len(ready) == 4
    restored = evaluator.run_evaluation(root, "INSTRUMENT", 4, time.time() + 180)
    assert restored == result


def test_f21_instrument_end_to_end_controller_interruption(tmp_path, monkeypatch):
    root = runner.create_instrument_context(tmp_path / "end_to_end")
    original = runner.supervise_workers

    def interrupted_supervisor(**kwargs):
        original_commit = kwargs["on_commit"]

        def commit_then_interrupt(*args):
            original_commit(*args)
            raise runner.NeedsHandoff("instrument controller interruption")

        kwargs["on_commit"] = commit_then_interrupt
        return original(**kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(runner, "supervise_workers", interrupted_supervisor)
        with pytest.raises(runner.NeedsHandoff, match="instrument controller"):
            runner.run_training_wave(root, ("r0A",), 4096, "INSTRUMENT", time.time() + 180)
    pointer = runner.read_json(root / "instrument/r0A/latest.json")
    assert pointer["current"]["added_samples"] == 2048
    result = runner.run_training_wave(root, ("r0A",), 4096, "INSTRUMENT", time.time() + 180)
    assert len(result["acks"]["r0A"]) == 2
    runtime = runner.build_runtime(root, "r0A", "INSTRUMENT")
    specs = instrument_specs(root, runtime["store"].committed_checkpoint(), count=1)
    evaluated = evaluator.run_evaluation(root, "INSTRUMENT", 1, time.time() + 180)
    assert evaluated["games"] == 4
    assert specs[0]["split"] == "INSTRUMENT"
    atomic_json(
        root / "instrument_summary.json",
        {
            "engineering_status": "PASS",
            "run_kind": "INSTRUMENT",
            "learner_samples": 4096,
            "games": 4,
            "learning_evidence_status": "NOT_ASSESSED",
            "formal_training_started": False,
        },
    )
