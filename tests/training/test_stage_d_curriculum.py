import json
from collections import Counter
from pathlib import Path

import pytest

from puerto_rico.rl.stage_d import (
    CurriculumScheduler,
    OpponentComposition,
    evaluate_promotion_gate,
    unique_permutations,
)


def _summary(first: float, rank: float, margin: float) -> dict[str, object]:
    return {
        "agents": {
            "D": {
                "first_place_rate": first,
                "average_rank": rank,
                "average_score_margin": margin,
            }
        },
        "per_seat": {
            "D": {
                str(seat): {"average_rank": rank + (seat - 1.5) * 0.02}
                for seat in range(4)
            }
        },
    }


def _result(
    learner: tuple[float, float, float], baseline: tuple[float, float, float]
) -> dict[str, object]:
    return {
        "learner": {"summary": _summary(*learner)},
        "baseline": {"summary": _summary(*baseline)},
    }


def test_unique_permutations_preserves_duplicate_composition() -> None:
    assert len(unique_permutations(("R", "R", "S"))) == 3
    assert len(unique_permutations(("A", "B", "C"))) == 6


def test_scheduler_rotates_learner_and_relative_opponents_reproducibly() -> None:
    scheduler = CurriculumScheduler((OpponentComposition(("R", "R", "S")),))
    first = [scheduler.assignment(index) for index in range(12)]
    second = [scheduler.assignment(index) for index in range(12)]
    assert first == second
    assert Counter(item.ppo_seat for item in first) == Counter({0: 3, 1: 3, 2: 3, 3: 3})
    assert {item.composition.name for item in first} == {"R+R+S"}
    for item in first:
        assert item.opponents_by_seat[item.ppo_seat] is None
        assert sorted(token for token in item.opponents_by_seat if token is not None) == [
            "R",
            "R",
            "S",
        ]


def test_stage_d_seed_sets_are_disjoint() -> None:
    payload = json.loads(Path("configs/ppo_stage_d.json").read_text(encoding="utf-8"))
    excluded: set[int] = set()
    for item in payload["seed_sets"]["excluded_stage_c_and_c5"]:
        excluded.update(range(item["start"], item["start"] + item["count"]))
    fresh_sets: list[set[int]] = []
    seed_names = (
        "phase1_eval",
        "phase1_milestone_eval",
        "phase2_eval",
        "phase2_milestone_eval",
        "phase3_eval",
        "phase3_milestone_eval",
        "final_holdout",
        "determinism",
        "recovery",
    )
    for name in seed_names:
        item = payload["seed_sets"][name]
        values = set(range(item["start"], item["start"] + item["count"]))
        assert values.isdisjoint(excluded)
        assert all(values.isdisjoint(other) for other in fresh_sets)
        fresh_sets.append(values)


def test_phase1_gate_requires_strategic_improvement_and_random_retention() -> None:
    result = evaluate_promotion_gate(
        "phase1",
        {
            "D+RRR": _result((0.24, 2.30, -6.2), (0.25, 2.25, -6.0)),
            "D+SRR": _result((0.01, 2.70, -19.0), (0.003, 2.90, -20.0)),
        },
        health={"nan_count": 0, "inf_count": 0, "illegal_actions": 0, "empty_mask_failures": 0},
        deterministic_pass=True,
        recovery_pass=True,
    )
    assert result["status"] == "PASS"
    assert result["checks"]["strategic_improvement"] is True
    assert result["checks"]["random_retention"] is True


def test_phase1_gate_rejects_catastrophic_random_forgetting() -> None:
    result = evaluate_promotion_gate(
        "phase1",
        {
            "D+RRR": _result((0.05, 3.1, -12.0), (0.25, 2.25, -6.0)),
            "D+SRR": _result((0.01, 2.70, -19.0), (0.003, 2.90, -20.0)),
        },
        health={"nan_count": 0, "inf_count": 0, "illegal_actions": 0, "empty_mask_failures": 0},
        deterministic_pass=True,
        recovery_pass=True,
    )
    assert result["status"] == "DO NOT PROMOTE"
    assert result["checks"]["random_retention"] is False


@pytest.mark.parametrize("bad", ["R+R", "R+R+Z", "R+R+S+S"])
def test_invalid_composition_is_rejected(bad: str) -> None:
    with pytest.raises(ValueError):
        OpponentComposition(tuple(bad.split("+")))  # type: ignore[arg-type]
