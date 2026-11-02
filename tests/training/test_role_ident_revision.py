"""Original float execution must coexist with mathematical tie diagnostics."""

from fractions import Fraction
from typing import Any

from scripts.role_ident_revision import adapt
from scripts.role_ident_stats import state_statistics


def test_original_float_tie_candidate_preserved() -> None:
    # Both two-repeat means are exactly -1/3, but the original float average
    # of (1/3, -1) is smaller than two independently calculated -1/3 values.
    root = dict(legal=[0, 1, 2], greedy=0, seat=0, table="T1", index=0, parity=0)
    groups = {0: [[1], [2], [3], [0]], 1: [[1], [0], [2], [3]], 2: [[1], [2], [0], [3]]}
    records: list[Any] = []
    for a in root["legal"]:
        for r in range(4):
            if a == 0:
                g = groups[0]
            elif a == 1:
                g = groups[1] if r == 0 else groups[0]
            else:
                g = groups[2]
            pos = next(i for i, x in enumerate(g) if 0 in x)
            records.append(
                dict(
                    role=a,
                    repeat=r,
                    game=dict(
                        ranking_groups=g, terminal_rank=1 - 2 * pos / (len(g) - 1), rank=1 + pos
                    ),
                )
            )
    exact = state_statistics(root, records)
    assert (Fraction(1, 3) - 1) / 2 == Fraction(-1, 3)
    assert exact["primary"]["candidate"] == 1
    adjusted = adapt(dict(statistics=exact), records)["statistics"]["primary"]
    assert adjusted["candidate"] == 2
    assert adjusted["selection_best"] == [1, 2]
    assert adjusted["float_vs_exact_candidate_differs"]
    assert not adjusted["float_selection_tied"]
    assert adjusted["exact_minimum_candidate"] == 1
