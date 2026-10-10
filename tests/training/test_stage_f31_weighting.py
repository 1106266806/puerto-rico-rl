"""Fixed coefficients, masked gradients and the uniform-update reference."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from scripts import stage_f31 as p
from scripts import train_stage_f31 as r
from scripts.stage_f30 import F30PPOUpdater
from scripts.train_stage_f20 import _digest
from tests.training.test_stage_f31_training import instrument_root


@pytest.mark.parametrize("role_count", (0, 1, 205, 1024, 2048))
def test_fixed_coefficients_independent_of_composition(role_count: int) -> None:
    torch = r.require_torch()
    flags = torch.arange(2048) < role_count
    for arm, role in (("U", 0.10), ("R", 0.30)):
        coefficients = p.anchor_coefficients(flags, arm)
        assert not coefficients.requires_grad
        assert (coefficients[flags] == role).all()
        assert (coefficients[~flags] == 0.10).all()


def test_hand_loss_and_illegal_gradient() -> None:
    torch = r.require_torch()
    teacher = torch.tensor([[2.0, 0.0, 1000.0], [0.0, 1.0, 1000.0]], requires_grad=True)
    learner = torch.zeros((2, 3), requires_grad=True)
    legal = torch.tensor([[True, True, False], [True, True, False]])
    coefficients = p.anchor_coefficients(torch.tensor([True, False]), "R")
    reference = p.legal_log_probs(teacher, legal)
    loss = p.role_only_anchor_loss(learner, reference, legal, coefficients)
    probs = torch.softmax(teacher.detach()[:, :2], dim=-1)
    kl = (probs * (probs.log() - np.log(0.5))).sum(-1)
    torch.testing.assert_close(loss, (0.30 * kl[0] + 0.10 * kl[1]) / 2)
    loss.backward()
    torch.testing.assert_close(learner.grad[:, :2], coefficients[:, None] * (0.5 - probs) / 2)
    assert not learner.grad[:, 2].any() and teacher.grad is None


def test_unequal_minibatch_partition() -> None:
    torch = r.require_torch()
    coefficients = p.anchor_coefficients(torch.tensor([True, False, False, False]), "R")
    kl = torch.tensor([2.0, 1.0, 3.0, 4.0])
    full = (coefficients * kl).mean()
    split = ((coefficients[:1] * kl[:1]).mean() + 3 * (coefficients[1:] * kl[1:]).mean()) / 4
    torch.testing.assert_close(full, split)
    assert coefficients[0].item() == pytest.approx(0.30)
    assert coefficients[1].item() == pytest.approx(0.10)


@pytest.mark.parametrize("bad", ("empty", "dtype", "shape", "arm"))
def test_bad_coefficient_inputs(bad: str) -> None:
    torch = r.require_torch()
    flags, arm = torch.tensor([True, False]), "R"
    if bad == "empty":
        flags = flags[:0]
    elif bad == "dtype":
        flags = flags.float()
    elif bad == "shape":
        flags = flags.reshape(1, 2)
    else:
        arm = "W"
    with pytest.raises(ValueError):
        p.anchor_coefficients(flags, arm)


def test_uniform_matches_existing_updater_on_identical_rollout(tmp_path) -> None:
    root = instrument_root(tmp_path / "uniform")
    runtime = r.build_runtime(root, "s0U", "INSTRUMENT")
    sidecar = r.RoleSidecar(512, 4)
    runtime["collector"].sample_hook = sidecar.hook
    buffer, _ = runtime["collector"].collect()
    flags = sidecar.verify(buffer)
    torch = r.require_torch()
    old_model = copy.deepcopy(runtime["model"])
    old_optimizer = torch.optim.Adam(old_model.parameters(), lr=p.LEARNING_RATE)
    old_optimizer.load_state_dict(copy.deepcopy(runtime["optimizer"].state_dict()))
    reference = copy.deepcopy(runtime["reference"])
    old_updater = F30PPOUpdater(old_model, runtime["config"], old_optimizer, reference, 0.10)
    rng = torch.get_rng_state().clone()
    old_updater.update(buffer, flags, 0.0)
    torch.set_rng_state(rng)
    runtime["updater"].update(buffer, flags, 0.0)
    assert _digest(old_model.state_dict()) == _digest(runtime["model"].state_dict())
    assert _digest(old_optimizer.state_dict()) == _digest(runtime["optimizer"].state_dict())
    assert _digest(reference.state_dict()) == _digest(runtime["reference"].state_dict())
    assert all(parameter.grad is None for parameter in runtime["reference"].parameters())
