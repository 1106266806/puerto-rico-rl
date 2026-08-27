import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("torch")

from puerto_rico.rl.ppo import PPOConfig, PPOUpdater, build_policy
from puerto_rico.rl.stage_e import (
    HistoricalPolicyPool,
    HistoricalSnapshot,
    OpponentComposition,
    SelfPlayScheduler,
    evaluate_promotion_gate,
    load_stage_e_state,
    save_stage_e_checkpoint,
    sha256_file,
    unique_permutations,
)


def _summary(group: str, first: float, rank: float, margin: float) -> dict[str, object]:
    return {
        "agents": {
            group: {
                "first_place_rate": first,
                "average_rank": rank,
                "average_score_margin": margin,
            }
        },
        "per_seat": {
            group: {
                str(seat): {"average_rank": rank + (seat - 1.5) * 0.02}
                for seat in range(4)
            }
        },
    }


def _result(
    learner: tuple[float, float, float], baseline: tuple[float, float, float]
) -> dict[str, object]:
    return {
        "learner": {"summary": _summary("E", *learner)},
        "baseline": {"summary": _summary("BASELINE", *baseline)},
    }


def _passing_results() -> dict[str, dict[str, object]]:
    protocols = ("E+RRR", "E+SSS", "E+D0+D0+D0", "E+ABC")
    return {
        protocol: _result((0.30, 2.20, -4.0), (0.25, 2.40, -5.0))
        for protocol in protocols
    }


def test_stage_e_compositions_are_unique_and_scheduler_is_balanced() -> None:
    assert len(unique_permutations(("D0", "S", "R"))) == 6
    compositions = tuple(
        OpponentComposition(tuple(item))
        for item in (
            ("D0", "S", "R"),
            ("D0", "A", "S"),
            ("D0", "B", "S"),
            ("D0", "C", "S"),
            ("D0", "A", "B"),
            ("D0", "A", "C"),
            ("D0", "B", "C"),
            ("A", "B", "C"),
        )
    )
    scheduler = SelfPlayScheduler(compositions)
    assignments = [scheduler.assignment(index) for index in range(32)]
    assert [item.ppo_seat for item in assignments].count(0) == 8
    assert [item.ppo_seat for item in assignments].count(3) == 8
    assert [item.composition.name for item in assignments[:8]] == [
        item.name for item in compositions
    ]
    assert assignments == [scheduler.assignment(index) for index in range(32)]


def test_stage_e_seed_sets_are_disjoint_from_prior_stages() -> None:
    payload = json.loads(Path("configs/ppo_stage_e.json").read_text(encoding="utf-8"))
    excluded: set[int] = set()
    for item in payload["seed_sets"]["excluded_prior"]:
        excluded.update(range(item["start"], item["start"] + item["count"]))
    fresh_sets: list[set[int]] = []
    for name in (
        "e1_validation",
        "e2_validation",
        "e3_validation",
        "final_holdout",
        "determinism",
        "report_samples",
    ):
        item = payload["seed_sets"][name]
        values = set(range(item["start"], item["start"] + item["count"]))
        assert values.isdisjoint(excluded)
        assert all(values.isdisjoint(previous) for previous in fresh_sets)
        fresh_sets.append(values)


def test_pool_promotion_is_explicit_and_bounded(tmp_path: Path) -> None:
    checkpoint = tmp_path / "checkpoint.pt"
    checkpoint.write_bytes(b"frozen checkpoint bytes")
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest().upper()
    initial = tuple(
        HistoricalSnapshot(
            snapshot_id=snapshot_id,
            checkpoint=str(checkpoint),
            config="configs/ppo_stage_c.json",
            sha256=digest,
            global_step=1,
            source_commit=None,
            initial=True,
        )
        for snapshot_id in ("D0", "A", "B", "C")
    )
    pool = HistoricalPolicyPool(initial, max_new_snapshots=1)
    promoted = HistoricalSnapshot(
        snapshot_id="E1",
        checkpoint=str(checkpoint),
        config="configs/ppo_stage_c.json",
        sha256=digest,
        global_step=2,
        source_commit="abc123",
        promotion_metrics={"status": "PASS"},
    )
    pool.promote(promoted)
    assert pool.snapshot_ids == ("D0", "A", "B", "C", "E1")
    with pytest.raises(ValueError, match="promotion limit"):
        pool.promote(
            HistoricalSnapshot(
                snapshot_id="E2",
                checkpoint=str(checkpoint),
                config="configs/ppo_stage_c.json",
                sha256=digest,
                global_step=3,
                source_commit="abc123",
            )
        )


def test_pool_from_config_binds_all_initial_checkpoint_hashes() -> None:
    config = json.loads(Path("configs/ppo_stage_e.json").read_text(encoding="utf-8"))
    pool = HistoricalPolicyPool.from_stage_config(config)
    assert pool.snapshot_ids == ("D0", "A", "B", "C")
    pool.assert_integrity()
    assert sha256_file(pool.get("D0").checkpoint) == pool.get("D0").sha256


def test_pool_rejects_non_object_snapshot_entries() -> None:
    with pytest.raises(ValueError, match="snapshots must contain objects"):
        HistoricalPolicyPool.from_dict(
            {
                "protocol": HistoricalPolicyPool.protocol,
                "initial_ids": ["D0", "A", "B", "C"],
                "snapshots": ["not-a-snapshot"],
            }
        )


def test_stage_e_promotion_gate_rejects_random_forgetting() -> None:
    results = _passing_results()
    results["E+RRR"] = _result((0.05, 3.10, -12.0), (0.25, 2.40, -5.0))
    gate = evaluate_promotion_gate(
        "e1",
        results,
        health={"nan_count": 0, "inf_count": 0, "illegal_actions": 0, "empty_mask_failures": 0},
        deterministic_pass=True,
        recovery_pass=True,
    )
    assert gate["status"] == "DO NOT PROMOTE"
    assert gate["checks"]["random_retention"] is False


def test_stage_e_checkpoint_persists_pool_and_curriculum_state(tmp_path: Path) -> None:
    config = PPOConfig(hidden_dims=(8, 8), rollout_steps=4, num_envs=1, minibatch_size=4)
    model = build_policy(config)
    updater = PPOUpdater(model, config)
    state = {
        "phase": "e1",
        "historical_pool": {"snapshot_ids": ["D0", "A", "B", "C"]},
        "curriculum": {"next_episode_id": 19},
    }
    checkpoint = tmp_path / "stage_e.pt"
    save_stage_e_checkpoint(
        checkpoint,
        model,
        updater.optimizer,
        config,
        global_env_steps=123,
        update_count=7,
        seed=config.seed,
        episode_cursor=19,
        stage_e_state=state,
    )
    assert load_stage_e_state(checkpoint, config) == state
