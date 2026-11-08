"""Delta images must expand to the unchanged full typed codec, without lost leaves."""

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts import e6_student_state as fast
from scripts.e6_student_digest import typed_digest

from puerto_rico.rl import expert_pool_p2_state as original
from puerto_rico.rl.expert_pool_p2_cells import Cells


class Ref:
    def __init__(self, kind="variant", value=0):
        self.kind, self.value = kind, value


class Array:
    def __init__(self):
        self.kind, self.bounds = "variant", [(0, 2)]
        self.data = {(i,): Ref(value=i) for i in range(3)}


class Single(float):
    pass


def bot(monkeypatch):
    runtime = SimpleNamespace(Ref=Ref, Array=Array, Single=Single)
    monkeypatch.setattr(original, "_runtime", lambda value: runtime)
    monkeypatch.setattr(fast, "_runtime", lambda value: runtime)
    monkeypatch.setattr(original, "sha", lambda path: "asset")
    large = Array()
    large.data = Cells(
        {(0,): ("variant", 0), (1,): ("variant", False), (2,): ("variant", Single(1.25))}, runtime
    )
    engine = SimpleNamespace(
        globals={"scalar": Ref("boolean", 0), "large": large, "small": Array()},
        cells=Cells(
            {("Sheet", 1, 1): ("variant", Single(1.25)), ("Sheet", 1, 2): ("variant", "x")}, runtime
        ),
        on_record=None,
        rng=SimpleNamespace(state=17),
        tape=None,
        draws=[],
        trace=[],
        traced=set(),
        iterations=2,
    )
    return SimpleNamespace(
        root=Path("frozen"),
        policy_id="E6",
        seat=0,
        boundary=(1, 0, 3),
        queue_decision=None,
        entry={"row": 6},
        policy=SimpleNamespace(engine=engine, queue=[], calls={"x": 1}),
    )


def test_all_types_cells_arrays_and_control_expand_to_original_codec(monkeypatch):
    first = bot(monkeypatch)
    e = first.policy.engine
    e.globals["scalar"].value = False
    e.globals["large"].data[(0,)].value = False
    e.globals["small"].data[(2,)].value = Single(2.5)
    e.cells[("Sheet", 1, 1)].value = -0.0
    e.cells[("Sheet", 2, 1)] = Ref("boolean", 0)
    del e.cells[("Sheet", 1, 2)]
    first.policy.queue = [7, 9]
    first.queue_decision = (1, 0, "colonist_allocation", 3)
    e.draws = [Single(0.5)]
    value = fast.capture(first)
    assert typed_digest(fast.expand(value)) == typed_digest(original.capture(first))
    second = bot(monkeypatch)
    fast.restore(second, value)
    assert typed_digest(original.capture(second)) == typed_digest(original.capture(first))
    assert type(second.policy.engine.globals["scalar"].value) is bool
    assert type(second.policy.engine.cells[("Sheet", 2, 1)].value) is int


@pytest.mark.parametrize("kind", ["base", "type", "missing", "bounds", "duplicate"])
def test_corrupt_image_rejected_before_any_live_write(monkeypatch, kind):
    target = bot(monkeypatch)
    value = fast.capture(target)
    before = typed_digest(original.capture(target))
    bad = copy.deepcopy(value)
    if kind == "base":
        bad["vm"]["cells"]["base_sha256"] = "wrong"
    elif kind == "type":
        bad["vm"]["globals"]["scalar"]["data"] = ("bool", 0)
    elif kind == "missing":
        del bad["vm"]["engine"]["iterations"]
    elif kind == "bounds":
        bad["vm"]["globals"]["large"]["bounds"] = [(0, 3)]
    else:
        bad["vm"]["cells"]["changed"] = [(("Sheet", 2, 1), "variant", ("int", 2))] * 2
    with pytest.raises(ValueError):
        fast.restore(target, bad)
    assert typed_digest(original.capture(target)) == before
