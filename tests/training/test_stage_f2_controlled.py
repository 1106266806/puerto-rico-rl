"""Controlled Stage F.2 training, recovery, and gate contracts."""

from __future__ import annotations

import json
from pathlib import Path

from puerto_rico.rl.stage_f1 import SampleWeightedCurriculumScheduler
from puerto_rico.rl.stage_f2 import validate_f2_config, validate_seed_namespaces
from puerto_rico.rl.stage_f2_eval import select_stage_f2_best


def _config() -> dict[str, object]:
    return json.loads(
        Path("configs/ppo_stage_f2_cross_round_sample_weighted.json").read_text(encoding="utf-8")
    )


def test_stage_f2_config_is_explicitly_authorized_and_frozen() -> None:
    result = validate_f2_config(_config())
    assert result["status"] == "PASS"
    assert result["training_enabled"] is True
    assert result["official_d0"]["step"] == 1_300_000
    assert result["expert_registry"]["pool"] == "expert_pool_v4"


def test_stage_f2_seed_namespaces_are_pairwise_disjoint() -> None:
    result = validate_seed_namespaces(
        {
            "A": {"start": 100, "count": 10},
            "B": {"start": 110, "count": 10},
        },
        required=("A", "B"),
    )
    assert result["status"] == "PASS"
    bad = validate_seed_namespaces(
        {
            "A": {"start": 100, "count": 10},
            "B": {"start": 109, "count": 10},
        },
        required=("A", "B"),
    )
    assert bad["status"] == "FAIL"


def test_sample_scheduler_persists_partial_episode_samples() -> None:
    scheduler = SampleWeightedCurriculumScheduler()
    first = scheduler.next_assignment()
    scheduler.record_samples(first.episode_id, 7)
    state = scheduler.state_snapshot()
    restored = SampleWeightedCurriculumScheduler(state=state)
    assert restored.state_snapshot()["episode_sample_counters"][str(first.episode_id)] == 7
    restored.complete_episode(first.episode_id)
    assert sum(restored.bucket_sample_counts.values()) == 7
    assert not restored.state_snapshot()["pending_episode_ids"]


def test_stage_f2_selection_does_not_privilege_latest_step() -> None:
    result = select_stage_f2_best(
        [
            {
                "global_step": 1_325_000,
                "path": "old.pt",
                "layer1_pass": True,
                "strength": {"d0_practical_improvement_count": 2},
            },
            {
                "global_step": 1_500_000,
                "path": "latest.pt",
                "layer1_pass": True,
                "strength": {"d0_practical_improvement_count": 0},
            },
        ]
    )
    assert result["status"] == "PASS"
    assert result["selected"]["path"] == "old.pt"


def test_stage_f2_selection_has_no_candidate_path() -> None:
    result = select_stage_f2_best([{"global_step": 1_500_000, "layer1_pass": False}])
    assert result["status"] == "NO_PROMOTION_CANDIDATE"
