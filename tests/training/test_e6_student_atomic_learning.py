"""Malformed optimizer state must not partially replace an existing actor."""

import copy

import pytest
import torch
from scripts.e6_student_learning_state import Learner


class Tiny(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = torch.nn.Linear(2, 2)
        self.policy = torch.nn.Linear(2, 2)
        self.value = torch.nn.Linear(2, 1)

    def forward(self, x, padding):
        x = self.encoder(x)
        return self.policy(x), self.value(x).squeeze(-1)


def test_failed_restore_keeps_actor_and_global_rng_unchanged():
    learner = Learner(Tiny(), "private", "cpu")
    before = learner.snapshot()
    bad = copy.deepcopy(before)
    for value in bad["model"].values():
        value.add_(3.0)
    bad["optimizer"] = {"state": {}}
    rng = torch.get_rng_state().clone()
    with pytest.raises((ValueError, KeyError)):
        learner.restore(bad)
    assert torch.equal(torch.get_rng_state(), rng)
    for key, value in learner.model.state_dict().items():
        assert torch.equal(value, before["model"][key])
    bad = copy.deepcopy(before)
    bad["parameter_order"].reverse()
    with pytest.raises(ValueError, match="parameter order"):
        learner.restore(bad)
