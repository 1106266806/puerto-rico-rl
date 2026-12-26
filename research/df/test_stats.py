import json

import budget
import numpy as np
import pytest
from inference import infer, integer_row, main_gate, paired
from loop import validate

from land_ops import ARMS, read


def test_tie() -> None:
    for n in (2, 3, 4):
        g = {
            "ranking_groups": [list(range(n))] + [[j] for j in range(n, 4)],
            "spec": {"seat": 0},
            "scores": dict.fromkeys("0123", 25),
        }
        assert integer_row(g) == [12 // n, 0, 1, int(n == 4), 0]
    assert main_gate(0.02, 0.00001, [0.01, 0.03], 2)
    assert not main_gate(0.02, 0, [0.01, 0.03], 2)
    assert not main_gate(0.02, 0.001, [0, 0.04], 2)
    assert main_gate(0.01, 0.00001, [0.01, 0.01], 1)
    assert not main_gate(0.019999, 0.001, [0.01, 0.03], 2)


def test_pair() -> None:
    x: np.ndarray = np.zeros((8192, 9, 5), dtype=np.int32)
    x[:, ARMS.index("D1"), 0] = 12
    x[:, ARMS.index("T1"), 0] = 6
    x[:, ARMS.index("D2"), 0] = 3
    x[:, ARMS.index("T2"), 0] = 6
    v = paired(x, "REP", "D", "T")
    assert v.shape == (8192, 2, 5) and v.mean(1)[0, 0] == 1.5
    for mode in (True, False):
        r = infer("REP", "RANDOM", x, mode, 30)
        assert r["rows"]["DT"]["mean"][0] == 0.125 and not r["checks"]["D"]["DT"]
    with pytest.raises(ValueError):
        infer("REP", "RANDOM", np.concatenate([x, x]), False, 10)
    k = budget.ROOT + "/resource/0000"
    game, _ = budget.load(k, json.loads(read(budget.marker(k, "reserved")))["token"])
    p = game["spec"]
    for wrong in [dict(p, seat=1), dict(p, index=25), dict(p, lineup=p["lineup"][::-1])]:
        with pytest.raises(ValueError):
            validate(game, wrong, "P", game["weights"])
