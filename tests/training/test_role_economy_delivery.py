"""Independent rank reconstruction must retain tie resources and shared wins."""

from fractions import Fraction

import pytest
from scripts.role_economy_delivery import outcome


@pytest.mark.parametrize(
    "resources,groups,rank,win,reward",
    [
        ([5, 5, 0, 0], [[0, 1], [2], [3]], 1, 0.5, 1),
        ([4, 5, 0, 0], [[1], [0], [2], [3]], 2, 0, Fraction(1, 3)),
        ([6, 5, 0, 0], [[0], [1], [2], [3]], 1, 1, 1),
    ],
)
def test_independent_resource_ties(resources, groups, rank, win, reward):
    game = dict(
        spec=dict(seat=0),
        scores={"0": 40, "1": 40, "2": 30, "3": 20},
        ranking_groups=groups,
        rank=rank,
        win=win,
        terminal_rank=float(reward),
    )
    row = dict(game=game, trajectory=dict(terminal=dict(tie_resources=resources)))
    actual = outcome(row)
    assert actual["rank"] == rank and actual["win"] == win
    assert actual["reward"] == reward
    with pytest.raises(ValueError):
        outcome({**row, "game": {**game, "rank": 4}})
