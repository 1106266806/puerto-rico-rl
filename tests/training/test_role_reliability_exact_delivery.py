"""A zero reward difference must not become a positive block through roundoff."""

from fractions import Fraction

from scripts.role_reliability_exact_delivery import exact, exact_state


def fixture():
    groups = {1: [[1], [0], [2], [3]], -3: [[1], [2], [3], [0]], -1: [[1], [2], [0], [3]]}
    rows = []
    for r in range(4):
        for a in (0, 1, 6):
            level = (1 if r % 2 == 0 else -3) if a == 1 else -1
            ranking = groups[level]
            rank = next(i + 1 for i, group in enumerate(ranking) if 0 in group)
            rows.append(
                dict(
                    repeat=r,
                    role=a,
                    game=dict(
                        ranking_groups=ranking,
                        rank=rank,
                        terminal_rank=level / 3,
                        scores={"0": 20, "1": 30, "2": 10, "3": 0},
                    ),
                )
            )
    row = dict(legal=[0, 1, 6], greedy=0, seat=0, candidates=dict(R2=1, R4=6, M4=6))
    return row, rows


def test_zero_sum_reward_sign_is_exact():
    row, rows = fixture()
    result = exact_state(row, rows)
    assert result["R4_vs_R2"]["reward"] == Fraction(0)
    assert not result["R4_vs_R2"]["reward"] > 0
    assert result["R4_vs_R2"]["rank"] == 0


def test_real_reward_improvement_keeps_positive_sign():
    row, rows = fixture()
    for r in rows:
        if r["role"] == 6:
            r["game"].update(ranking_groups=[[0], [1], [2], [3]], rank=1, terminal_rank=1)
    result = exact_state(row, rows)
    assert result["R4_vs_R2"]["reward"] == Fraction(4, 3)
    assert result["R4_vs_R2"]["rank"] == 2
    assert (
        exact(
            dict(
                ranking_groups=[[0, 1, 2, 3]],
                rank=1,
                terminal_rank=1,
                scores={str(s): 20 for s in range(4)},
            ),
            0,
        )["reward"]
        == 1
    )
