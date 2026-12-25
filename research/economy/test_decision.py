import budget
import numpy as np
from decision import infer, row, safe, select


def test_ties() -> None:
    g = dict(spec=dict(seat=0), scores=dict.fromkeys("0123", 30), ranking_groups=[[0, 1, 2, 3]])
    assert row(g) == [3, 0, 1, 1, 0]
    g["ranking_groups"] = [[2, 1], [0, 3]]
    assert row(g) == [0, 0, 3, 1, 0]


def test_gates() -> None:
    x: np.ndarray = np.zeros((100, 9, 5), dtype=int)
    assert not select(x)[0]
    x[0, 2:4, 0] = 12
    assert select(x)[0] == ["P", "Z", "T"]
    x[1, 3, 0] = 12
    assert select(x)[0] == ["P", "Z", "T"]
    x[2, 3, 0] = 12
    assert select(x)[0] == ["P", "Z", "D", "T"]
    assert safe(np.array([0, 0, 5, 2, 0]), 100)
    x[1, 3, 3] = 3
    assert select(x)[0] == ["P", "Z", "T"]
    x[:82, 2, 0] = 12
    r = infer(x, list("PZTDQFMVW"), "DEV", 250)
    assert r["T-P"]["mean"][0] == 0.82
    y: np.ndarray = np.zeros((8192, 4, 5), dtype=int)
    y[:, 2, 0] = 6
    assert all(infer(y, list("PZDT"), "RANDOM", 30)["gates"].values())
    y[:512, 2, 0] = 0
    assert not infer(y, list("PZDT"), "RANDOM", 30)["gates"]["A512"]


def test_slots() -> None:
    assert len(budget.SLOTS) == 1396
    assert sum(budget.CAPS.values()) + 140 == 1536
    assert len({budget.marker(k, "reserved") for k in budget.SLOTS}) == 1396
