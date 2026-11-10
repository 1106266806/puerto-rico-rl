"""Checks for the new scope, paired inference and resumed optimizer ledger."""

from unittest.mock import Mock

import numpy as np
import pytest
import torch
from scripts import e6_teaching_control as controller
from scripts import e6_teaching_ops as ops
from scripts import e6_teaching_score as scorer
from scripts import e6_teaching_work as work
from scripts.e6_student_learning_state import Learner

from puerto_rico.rl import generalist_spec as spec


def test_locked_pairing_and_dev_scope():
    plan = ops.plan()
    assert len(plan["collection"]) == 384
    assert len(plan["dev"]) == 180
    assert len({(r["stream"], r["episode"]) for r in plan["scenarios"]}) == 480
    assert all(
        len({r["seed"] for r in plan["collection"][i : i + 4]}) == 1 for i in range(0, 384, 4)
    )
    assert (
        ops.dev_scene("H_role", "D2", 0, 0)["seed"] == ops.dev_scene("argmax", "D2", 0, 3)["seed"]
    )
    with pytest.raises(ValueError):
        ops.dev_scene("H_role", "X1", 0, 0)
    with pytest.raises(ValueError):
        controller.validity("train", [0, 500])
    with pytest.raises(ValueError):
        controller.validity("dev", [True])


def test_inference_does_not_hide_a_parent_or_d2_guard():
    data = {
        (mode, table): np.tile([1, 3, 0], (3, spec.scenarios(table, mode), 4, 1))
        for mode in ops.MODES
        for table in ops.TABLES[mode]
    }
    result = scorer.summarize(data, 71)
    assert result["status"] == "TEACHING_SUPPORTED"
    assert result["combined"] == [1, 1, 0]
    assert result["rank_95_ci"] == [1, 1]
    data["H_role", "D2"][:, :, :, 1] = -6
    data["argmax", "D2"][:, :, :, 0] = -1
    result = scorer.summarize(data, 71)
    assert result["gates"]["effect"]
    assert not result["gates"]["d2_margin_guard"]
    assert not result["gates"]["argmax_D2"]
    assert result["status"] == "TEACHING_NOT_ADMITTED"
    data["sample", "D1"] = data["sample", "D1"][:, :-1]
    with pytest.raises(ValueError, match="complete paired"):
        scorer.summarize(data, 71)


def test_optimizer_attempt_is_reserved_after_replacing_optimizer_on_restore(monkeypatch):
    def make():
        return Learner(torch.nn.Linear(2, 2), ("test", 0), device="cpu")

    learner = make()
    learner.updates = 50
    resumed = make()
    resumed.restore(learner.snapshot())
    reserve = Mock()
    monkeypatch.setattr(ops, "reserve", reserve)
    work.register_optimizer(resumed, 2)
    resumed.optimizer.step()
    reserve.assert_called_once_with("train", [2, 51])
