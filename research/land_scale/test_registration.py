from collections import Counter

import actor
import inputs
import loop
import pytest

import land_ops as o
from land_memory import total_input
from land_review import synthetic


def test_schedule() -> None:
    assert inputs.schedule_check() == 22272
    seq = loop.train_order()
    assert len(seq) == len(set(seq)) == 2304
    assert set(seq) == {(j, a, t) for j in (1, 2, 3) for a in "ACB" for t in range(256)}


def test_memory() -> None:
    synthetic()
    assert total_input(Counter(), [], 46, 0).shape == (14, 4)


def test_labels() -> None:
    assert [actor.channel(a, False) for a in o.ARMS] == ["N0", "A", "C", "B", "A", "C", "B"]
    for a in "ACB":
        assert actor.channel(a, True) == a
    for a in ("B", "C", "A", "X6"):
        with pytest.raises(ValueError):
            actor.channel(a, False)
    with pytest.raises(ValueError):
        actor.channel("A10", True)


def test_identity() -> None:
    g: dict = dict(
        arm="B10",
        spec=dict(domain="DEV"),
        weights=(("p", "h"),),
        rules=o.RULES,
        replay_verified=True,
        diagnosis=[dict(contrast=dict(B10={}))],
    )
    loop.validate(g, g["spec"], "B10", [["p", "h"]])
    with pytest.raises(ValueError):
        loop.validate(g, g["spec"], "B6", [["p", "h"]])
    with pytest.raises(ValueError):
        loop.validate(g, g["spec"], "B10", [["p", "other"]])


def test_eval_result() -> None:
    assert loop.eval_result(({"arm": "B10"}, b"")) == {"arm": "B10"}
    with pytest.raises(ValueError):
        loop.eval_result(({"arm": "B10"}, b"bad"))
