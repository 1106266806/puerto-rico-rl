"""Exercise new entry boundaries with no real parent updates or games."""

import copy
import pickle
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from scripts import e6_entry_d0 as d0
from scripts import e6_entry_g1 as g1
from scripts import e6_entry_ops as ops
from scripts.e6_student_learning_state import Learner
from scripts.e6_student_qualification import equal


class SmallActor(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = torch.nn.Linear(2, 2)
        self.policy = torch.nn.Linear(2, 2)
        self.value = torch.nn.Linear(2, 1)

    def forward(self, inputs, _padding):
        x = self.encoder(inputs)
        return self.policy(x), self.value(x)


def test_multi_chunk_restore_reserves_only_at_step(monkeypatch):
    calls = []
    monkeypatch.setattr(ops, "reserve_step", lambda *args: calls.append(args))
    record = {
        "entities": np.array([1.0, 2.0], dtype=np.float32),
        "padding": np.zeros(1, dtype=np.bool_),
        "mask": np.ones(2, dtype=np.bool_),
        "action": 1,
        "forced": False,
    }
    batch = [dict(uid="chunk-fixture", steps=[record] * 257)]
    model = SmallActor()
    learner = Learner(copy.deepcopy(model), "fixture", "cpu")
    d0.configure_ledger(learner, "qualification")
    learner.update(batch)
    expected = learner.snapshot()

    learner = Learner(copy.deepcopy(model), "fixture", "cpu")
    d0.configure_ledger(learner, "qualification")

    def interrupt(current):
        assert current.pending["cursor"] == 256
        raise InterruptedError

    with pytest.raises(InterruptedError):
        learner.update(batch, interrupt=interrupt)
    assert calls == [("qualification", 1)]
    recovered = Learner(copy.deepcopy(model), "fixture", "cpu")
    recovered.restore(learner.snapshot())
    d0.configure_ledger(recovered, "qualification")
    recovered.update(batch)
    assert calls == [("qualification", 1)] * 2
    equal(expected, recovered.snapshot())


def test_limits_charge_prior_attempts(monkeypatch):
    rows = [dict(stage="qualification")] * 24 + [dict(stage="d0")] * 299
    monkeypatch.setattr(ops, "reservations", lambda: rows)
    calls = []
    monkeypatch.setattr(ops, "put", lambda _, value: calls.append(value))
    monkeypatch.setattr(ops, "cutoff", lambda _: float("inf"))
    with pytest.raises(ValueError, match="budget"):
        ops.reserve_step("qualification", 2)
    with pytest.raises(ValueError, match="PARTIAL_BUDGET"):
        ops.reserve_step("d0", 299)
    ops.reserve_step("d0", 300)
    assert calls[0]["number"] == 324


def test_seed_collision_checks_allow_only_identical_labels():
    label = ("G", "game", 0, 0, 0)
    assert len(g1.seed_table([label, label])) == 1
    with pytest.raises(ValueError, match="collision"):
        g1.seed_table([label], {ops.seed(*label)})


def test_new_scene_rejects_legacy_identity():
    spec = g1.scene("G", 2, 0, 127)
    g1.EntryGame.validate_scene(spec)
    assert spec["stream"] == f"{ops.TASK}/G/2/0"
    with pytest.raises(ValueError, match="domain mismatch"):
        g1.EntryGame.validate_scene(g1.data.scene("G", 2, 0, 127))


def test_lane_comparison_decodes_pickle_and_checks_micro_cursor():
    left = SimpleNamespace(state={"hidden": [4, 3]}, micro={"cursor": 1})
    right = copy.deepcopy(left)
    a = dict(env=pickle.dumps(left, protocol=4), bots={}, focal=None, actions=[])
    b = dict(env=pickle.dumps(right, protocol=5), bots={}, focal=None, actions=[])
    assert a["env"] != b["env"]
    g1.equal_lanes(a, b)
    right.micro["cursor"] = 0
    with pytest.raises(AssertionError, match="cursor"):
        g1.equal_lanes(a, b | {"env": pickle.dumps(right, protocol=5)})
