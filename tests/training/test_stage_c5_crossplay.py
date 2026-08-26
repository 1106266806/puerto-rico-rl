import copy

import pytest

pytest.importorskip("torch")

from scripts.evaluate_stage_c5 import load_seed_manifest

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.crossplay import (
    four_way_permutations,
    nontransitivity_status,
    strategic_calibration_assignments,
    summarize_groups,
    validate_assignment_balance,
)
from puerto_rico.rl.env import PuertoRicoEnv


def test_stage_c5_seed_manifest_is_disjoint_and_complete() -> None:
    manifest = load_seed_manifest("configs/ppo_stage_c5_seed_sets.json")
    sets = manifest["expanded_sets"]
    assert {name: len(values) for name, values in sets.items()} == {
        "SET_A": 250,
        "SET_B": 100,
        "SET_C": 100,
        "SET_D": 4,
    }
    assert set(sets["SET_A"]).isdisjoint(sets["SET_B"])
    assert set(sets["SET_B"]).isdisjoint(sets["SET_C"])
    assert set(sets["SET_C"]).isdisjoint(sets["SET_D"])


def test_stage_c5_permutations_balance_every_agent_by_seat() -> None:
    assignments = four_way_permutations("RandomBot")
    assert len(assignments) == 24
    balance = validate_assignment_balance(assignments, ("A", "B", "C", "RandomBot"))
    assert all(set(seats.values()) == {6} for seats in balance.values())
    calibration = strategic_calibration_assignments()
    calibration_balance = validate_assignment_balance(
        calibration, ("StrategicHeuristicBot", "RandomBot")
    )
    assert set(calibration_balance["StrategicHeuristicBot"].values()) == {1}


def _row(seed: int, ranks: tuple[int, int, int, int]) -> dict[str, object]:
    labels = ("A", "B", "C", "RandomBot")
    players = [
        {
            "seat": seat,
            "label": label,
            "group": label,
            "score": 40 - rank,
            "rank": rank,
            "first_place": rank == 1,
            "joint_first": rank == 1,
            "score_margin": -rank,
        }
        for seat, (label, rank) in enumerate(zip(labels, ranks, strict=True))
    ]
    return {"seed": seed, "players": players}


def test_pairwise_summary_preserves_exact_ties_and_bootstrap_is_repeatable() -> None:
    rows = [_row(1, (1, 1, 3, 4)), _row(2, (2, 1, 3, 4))]
    first = summarize_groups(
        rows,
        ("A", "B", "C", "RandomBot"),
        bootstrap_replicates=50,
        bootstrap_seed=123,
    )
    second = summarize_groups(
        rows,
        ("A", "B", "C", "RandomBot"),
        bootstrap_replicates=50,
        bootstrap_seed=123,
    )
    assert first == second
    pair = first["pairwise"]["A_vs_B"]
    assert pair["counts"] == {"left_better": 0, "tie": 1, "right_better": 1}


def test_strategic_bot_does_not_depend_on_opponent_secret_vp() -> None:
    env = PuertoRicoEnv()
    observation, _ = env.reset(seed=0)
    decision = env.state.pending_decision  # type: ignore[union-attr]
    assert decision is not None
    mask = env.action_mask(env.agent_selection)
    bot = StrategicHeuristicBot()
    changed = copy.deepcopy(observation)
    changed["players"][1, 2] = 999
    changed["players"][2, 2] = 1234
    assert bot.act(observation, decision, mask) == bot.act(changed, decision, mask)


def test_nontransitivity_classifier_detects_a_strict_cycle() -> None:
    def pair(left: str, right: str, left_rate: float) -> tuple[str, dict[str, object]]:
        return (
            f"{left}_vs_{right}",
            {
                "left_better_rate": left_rate,
                "right_better_rate": 1.0 - left_rate,
                "left_better_rate_ci95": [left_rate - 0.1, left_rate + 0.1],
                "right_better_rate_ci95": [0.0, 0.0],
            },
        )

    result = nontransitivity_status(
        dict(pair(*values) for values in (("A", "B", 0.8), ("B", "C", 0.8), ("A", "C", 0.2)))
    )
    assert result["status"] == "FOUND"
