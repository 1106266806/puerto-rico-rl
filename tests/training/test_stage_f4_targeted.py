"""Contract tests for the Prompt 19 Stage F.4 repair layer."""

from __future__ import annotations

import json
from pathlib import Path

from puerto_rico.rl.stage_f4 import (
    F4_BUCKETS,
    F4_REQUIRED_SEED_NAMESPACES,
    F4SampleWeightedScheduler,
    f4_compositions_from_config,
    simulate_f4_curriculum,
    validate_f4_config,
    validate_scheduler_resume_and_determinism,
)
from puerto_rico.rl.stage_f4_eval import (
    F4_MILESTONE_PROTOCOLS,
    protocol_assignments,
    select_stage_f4_best,
)


def _config() -> dict[str, object]:
    return json.loads(
        Path("configs/ppo_stage_f4_targeted_mixed_table.json").read_text(encoding="utf-8")
    )


def test_stage_f4_config_is_authorized_and_frozen() -> None:
    result = validate_f4_config(_config())
    assert result["status"] == "PASS"
    assert tuple(result["seed_namespaces"]["required"]) == F4_REQUIRED_SEED_NAMESPACES


def test_stage_f4_curriculum_has_five_buckets_and_sample_floors() -> None:
    config = _config()
    compositions = f4_compositions_from_config(config)
    assert len(F4_BUCKETS) == 5
    assert len(compositions) >= 20
    result = simulate_f4_curriculum(50_000)
    assert result["validation"]["status"] == "PASS"
    assert max(abs(value) for value in result["validation"]["target_deviation"].values()) <= 0.03


def test_stage_f4_scheduler_resume_and_determinism() -> None:
    result = validate_scheduler_resume_and_determinism(first_episodes=11, continuation_episodes=19)
    assert result["status"] == "PASS"


def test_stage_f4_partial_sample_state_round_trips() -> None:
    scheduler = F4SampleWeightedScheduler()
    assignment = scheduler.next_assignment()
    scheduler.record_samples(assignment.episode_id, 7)
    restored = F4SampleWeightedScheduler(state=scheduler.state_snapshot())
    assert restored.state_snapshot()["episode_sample_counters"][str(assignment.episode_id)] == 7
    restored.complete_episode(assignment.episode_id)
    assert sum(restored.bucket_sample_counts.values()) == 7


def test_stage_f4_required_protocols_rotate_all_seats() -> None:
    assert len(F4_MILESTONE_PROTOCOLS) == 13
    for protocol in F4_MILESTONE_PROTOCOLS:
        assignments = protocol_assignments(protocol)
        assert assignments
        assert {labels.index("E") for labels in assignments} == {0, 1, 2, 3}


def test_stage_f4_selection_does_not_privilege_latest_or_make_empty_candidate() -> None:
    result = select_stage_f4_best(
        [
            {"global_step": 1_325_000, "layer1_pass": False, "strength_pass": True},
            {"global_step": 1_400_000, "layer1_pass": True, "strength_pass": False},
        ]
    )
    assert result["status"] == "NO_PROMOTION_CANDIDATE"
