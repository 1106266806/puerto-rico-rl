"""Arithmetic and disclosure boundaries for the descriptive closeout."""

import pytest
from scripts.generalist_closeout import macro, reward, rolling


def test_reward_handles_competition_ties_and_all_tied() -> None:
    assert reward([[0], [1, 2], [3]], 1) == 0
    assert reward([[0, 1], [2], [3]], 0) == 1
    assert reward([[0, 1, 2, 3]], 2) == 1
    assert reward([[0], [1], [2], [3]], 2) == pytest.approx(-1 / 3)
    with pytest.raises(ValueError, match="invalid four-seat"):
        reward([[0, 1], [1, 3]], 1)


def test_macro_gives_families_equal_weight_despite_table_counts() -> None:
    tables = {f"D{i}": {"rank": 0} for i in range(1, 9)}
    tables["D2"]["rank"] = 12
    tables["D8"]["rank"] = 24
    assert macro(tables, "rank") == 4


def test_rolling_uses_game_weights_and_retains_missing_games() -> None:
    rows = [
        dict(completed_games=0, reward_sum=0),
        dict(completed_games=1, reward_sum=1),
        dict(completed_games=3, reward_sum=-3),
    ]
    assert rolling(rows) == [None, 1, -0.5]
    assert rolling(rows, 1) == [None, 1, -1]
