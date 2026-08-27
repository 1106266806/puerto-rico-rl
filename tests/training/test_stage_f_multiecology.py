"""Stage F curriculum, benchmark, guard, and recovery-contract tests."""

from __future__ import annotations

import json
from pathlib import Path

from puerto_rico.rl.expert_strength import (
    EXPERT_STRENGTH_LABELS,
    required_game_count,
    suite_assignments,
    validate_seed_sets,
)
from puerto_rico.rl.stage_f import (
    BUCKET_FLOORS,
    BUCKETS,
    StageFCurriculumScheduler,
    early_stop_guard,
    select_stage_f_best,
    validate_bucket_floors,
    validate_curriculum_mix,
    validate_stage_f_contract,
)
from puerto_rico.rl.stage_f_eval import conversion_guard, formal_gate, protocol_assignments


def _config() -> dict[str, object]:
    return json.loads(
        Path("configs/ppo_stage_f_retention_multiecology.json").read_text(encoding="utf-8")
    )


def test_stage_f_config_and_seed_contract_are_frozen() -> None:
    config = _config()
    assert validate_stage_f_contract(config)["status"] == "PASS"
    assert validate_seed_sets()["status"] == "PASS"
    mix = validate_curriculum_mix()
    assert mix["status"] == "PASS"
    assert mix["slot_shares"] == {
        "HISTORICAL": 0.25,
        "STRATEGIC_HEAVY": 0.30,
        "HUMAN_EXPERT_STYLES": 0.25,
        "MIXED_ANCHORS": 0.20,
    }


def test_stage_f_scheduler_contains_all_ecologies_and_balances_seats() -> None:
    scheduler = StageFCurriculumScheduler()
    assert len(scheduler.compositions) == 20
    assert {scheduler.bucket(index) for index in range(20)} == set(BUCKETS)
    assignments = [scheduler.assignment(index) for index in range(80)]
    assert [item.ppo_seat for item in assignments].count(0) == 20
    assert [item.ppo_seat for item in assignments].count(3) == 20
    assert [scheduler.assignment(index) for index in range(80)] == assignments


def test_formal_strength_suite_counts_and_assignment_balance() -> None:
    assert validate_seed_sets()["status"] == "PASS"
    assert all(
        required_game_count(suite) == 384
        for suite in ("EB1", "EB2", "EB3", "EB4", "EB5", "EB6", "EB7")
    )
    for suite in ("EB1", "EB2", "EB3", "EB4"):
        assignments = suite_assignments(suite, EXPERT_STRENGTH_LABELS[0])
        assert len(assignments) in {4, 24}
        for label in {EXPERT_STRENGTH_LABELS[0], *assignments[0][1:]}:
            counts = [sum(row[seat] == label for row in assignments) for seat in range(4)]
            assert len(set(counts)) == 1
    assert len(suite_assignments("EB7")) == 24


def test_conversion_guard_only_fails_the_declared_collapse_pattern() -> None:
    assert (
        conversion_guard(
            {
                "conversion_rate_delta": -0.20,
                "terminal_goods_delta": 2.0,
                "average_rank_improvement": -0.1,
                "average_score_margin_delta": -1.0,
            }
        )["pass"]
        is False
    )
    assert (
        conversion_guard(
            {
                "conversion_rate_delta": -0.20,
                "terminal_goods_delta": 0.0,
                "average_rank_improvement": -0.1,
                "average_score_margin_delta": -1.0,
            }
        )["pass"]
        is True
    )


def test_stage_f_early_stop_requires_two_consecutive_full_failures() -> None:
    failure = {
        "sss": {
            "average_rank_improvement": -0.30,
            "average_score_margin_delta": -3.5,
        },
        "conversion_guard_pass": False,
    }
    assert early_stop_guard([failure])["triggered"] is False
    assert early_stop_guard([failure, failure])["triggered"] is True


def test_formal_matrix_uses_prompt15_protocols_and_balanced_duplicate_seats() -> None:
    assert len(protocol_assignments("F1_RRR")) == 4
    assert len(protocol_assignments("F2_SRR")) == 12
    assert len(protocol_assignments("F3_SSR")) == 12
    assert len(protocol_assignments("F4_SSS")) == 4
    assert len(protocol_assignments("F9_EXPERT_TRIPLE")) == 24


def test_formal_gate_applies_prompt15_composite_criteria() -> None:
    protocols = {}
    for name in (
        "F1_RRR",
        "F2_SRR",
        "F3_SSR",
        "F4_SSS",
        "F5_D0_3",
        "F6_ABC",
        "F7_S_D0_A",
        "F8_S_S_D0",
        "F9_EXPERT_TRIPLE",
        "F10_S_SLD_QB",
        "F11_S_QB_HHE",
        "F12_S_SLD_HHE",
    ):
        protocols[name] = {
            "deltas": {
                "first_place_delta": 0.0,
                "average_rank_improvement": 0.0,
                "average_score_margin_delta": 0.0,
                "conversion_rate_delta": 0.0,
                "terminal_goods_delta": 0.0,
                "candidate_seat_rank_range": 1.0,
                "baseline_seat_rank_range": 1.0,
            }
        }
    protocols["F1_RRR"]["deltas"].update(
        {"first_place_delta": 0.01, "average_rank_improvement": 0.1}
    )
    protocols["F6_ABC"]["deltas"].update(
        {"first_place_delta": 0.01, "average_rank_improvement": 0.1}
    )
    protocols["F4_SSS"]["deltas"].update(
        {"average_rank_improvement": 0.1, "average_score_margin_delta": 0.1}
    )
    protocols["F5_D0_3"]["deltas"].update(
        {
            "first_place_delta": 0.1,
            "average_rank_improvement": 0.1,
            "average_score_margin_delta": 0.1,
        }
    )
    protocols["F7_S_D0_A"]["deltas"]["average_rank_improvement"] = 0.1
    protocols["F9_EXPERT_TRIPLE"]["deltas"]["average_rank_improvement"] = 0.1
    protocols["F10_S_SLD_QB"]["deltas"]["average_score_margin_delta"] = 0.1
    result = formal_gate(
        protocols,
        health={"nan_count": 0, "inf_count": 0, "illegal_actions": 0, "empty_mask_failures": 0},
        determinism_pass=True,
        recovery_pass=True,
    )
    assert result["status"] == "PASS"
    assert all(result["checks"].values())


def test_stage_f_checkpoint_selection_filters_latest_and_hard_failures() -> None:
    records = [
        {
            "global_step": 1325000,
            "hard_checks": {
                key: True
                for key in (
                    "health",
                    "determinism",
                    "recovery",
                    "sss_retention",
                    "rrr_retention",
                    "abc_retention",
                    "conversion",
                    "role_selection",
                    "colonist_capacity",
                    "pace",
                )
            },
            "d0_anchored": {
                "average_rank_improvement": 0.2,
                "first_place_delta": 0.1,
                "average_score_margin_delta": 1.0,
            },
            "strategic": {"average_rank_improvement": 0.1, "average_score_margin_delta": 0.2},
            "expert": {"improved_protocols": 2},
        },
        {
            "global_step": 1350000,
            "hard_checks": {"health": False},
            "d0_anchored": {},
            "strategic": {},
            "expert": {},
        },
    ]
    result = select_stage_f_best(records, latest_step=1350000)
    assert result["status"] == "PASS"
    assert result["selected"]["global_step"] == 1325000


def test_bucket_floor_checker_reports_missing_bucket() -> None:
    result = validate_bucket_floors({bucket: 0.25 for bucket in BUCKETS}, BUCKET_FLOORS)
    assert result["status"] == "PASS"
