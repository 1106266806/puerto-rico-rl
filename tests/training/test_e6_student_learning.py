"""Check semantic weighting, chunk equivalence and partial-gradient recovery."""

import copy

import numpy as np
import pytest
import torch
from scripts.e6_student_learning import Learner, paired_sample, rows


class Tiny(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = torch.nn.Linear(2, 3)
        self.policy = torch.nn.Linear(3, 2)
        self.value = torch.nn.Linear(3, 1)

    def forward(self, entities, padding):
        x = self.encoder(entities)
        return self.policy(x), self.value(x).squeeze(-1)


def decision(uid, n=1, kind="choose_role"):
    return dict(
        uid=uid,
        kind=kind,
        steps=[
            dict(
                entities=np.array([0.2, 0.3], dtype=np.float32),
                padding=np.array([False]),
                mask=np.array([True, True]),
                action=1,
                forced=False,
            )
            for _ in range(n)
        ],
    )


def assert_model(a, b):
    for key, value in a.model.state_dict().items():
        torch.testing.assert_close(value, b.model.state_dict()[key], atol=1e-5, rtol=1e-5)


def test_long_decision_does_not_gain_more_loss_mass():
    weighted = rows([decision("short"), decision("long", 7)])
    assert weighted[0][1] == 0.5
    assert sum(w for _, w in weighted[1:]) == pytest.approx(0.5)
    forced = decision("forced")
    forced["steps"][0]["forced"] = True
    with pytest.raises(ValueError, match="forced"):
        rows([forced])


def test_chunks_share_one_optimizer_update_and_value_head_is_frozen():
    model = Tiny()
    a, b = (
        Learner(copy.deepcopy(model), "private", "cpu"),
        Learner(copy.deepcopy(model), "private", "cpu"),
    )
    batch = [decision("first", 3), decision("second", 7)]
    value_before = copy.deepcopy(model.value.state_dict())
    a.update(batch, chunk=256)
    b.update(batch, chunk=1)
    assert_model(a, b)
    assert a.updates == b.updates == 1
    for key, value in value_before.items():
        assert torch.equal(value, a.model.value.state_dict()[key])


def test_partial_gradient_restore_matches_uninterrupted_update():
    model = Tiny()
    a = Learner(copy.deepcopy(model), "private", "cpu")
    b = Learner(copy.deepcopy(model), "private", "cpu")
    batch = [decision("first", 4), decision("second", 8)]
    a.update(batch, chunk=2)

    def interrupt(learner):
        if learner.pending["cursor"] == 4:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        b.update(batch, chunk=2, interrupt=interrupt)
    saved = b.snapshot()
    c = Learner(copy.deepcopy(model), "private", "cpu")
    c.restore(saved)
    c.update(batch, chunk=2)
    assert_model(a, c)
    assert a.updates == c.updates == 1 and c.pending is None
    with pytest.raises(ValueError, match="identity"):
        Learner(copy.deepcopy(model), "other", "cpu").restore(saved)


def test_pairing_uses_same_semantic_id_indices_for_equal_datasets():
    kinds = [
        "choose_role",
        "choose_plantation_or_quarry",
        "colonist_allocation",
        "choose_building_or_pass",
        "choose_good_or_pass",
        "choose_shipment",
        "storage_plan",
        "hacienda_option",
    ]
    dataset = [decision(str(i), kind=k) for i, k in enumerate(kinds)]
    first, state = paired_sample([dataset], 0, 1)
    second, state2 = paired_sample([copy.deepcopy(dataset)], 0, 1)
    assert [r["uid"] for r in first] == [r["uid"] for r in second]
    assert len(first) == 64 and state == state2
