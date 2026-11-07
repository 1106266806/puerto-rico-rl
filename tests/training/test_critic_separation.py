"""Meaningful isolation, formula, masking and accounting checks for the study."""

import copy

import pytest
import torch

from puerto_rico.rl import critic_spec as spec
from puerto_rico.rl.critic_model import CriticModel, checked_model


def test_clone_is_rng_neutral_and_initial_logits_values_identical():
    torch.manual_seed(123)
    s = CriticModel("shared")
    state = torch.get_rng_state()
    # Test the actual duplication operation, independently of constructor initialization.
    duplicate = copy.deepcopy(s.encoder)
    assert torch.equal(state, torch.get_rng_state())
    d = CriticModel("independent")
    d.load_parent(s.state_dict())
    e = torch.zeros(3, 192, 32)
    pad = torch.zeros(3, 192, dtype=torch.bool)
    a, b = s(e, pad)
    x, y = d(e, pad)
    torch.testing.assert_close(a, x, rtol=0, atol=0)
    torch.testing.assert_close(b, y, rtol=0, atol=0)
    for p, q in zip(d.encoder.parameters(), d.critic_encoder.parameters(), strict=True):
        assert p.data_ptr() != q.data_ptr()
    assert list(duplicate.state_dict()) == list(s.encoder.state_dict())


def test_gradient_routes_and_forced_mask():
    d = CriticModel("independent")
    e = torch.ones(2, 192, 32)
    pad = torch.zeros(2, 192, dtype=torch.bool)
    logits, value = d(e, pad)
    value.square().mean().backward(retain_graph=True)
    assert all(p.grad is None for p in d.actor_parameters())
    d.zero_grad(set_to_none=True)
    mask = torch.zeros_like(logits, dtype=torch.bool)
    mask[:, 3] = True
    distribution = torch.distributions.Categorical(logits=logits.masked_fill(~mask, -torch.inf))
    (-distribution.log_prob(torch.full((2,), 3)).mean()).backward()
    assert all(p.grad is None or torch.count_nonzero(p.grad) == 0 for p in d.actor_parameters())
    assert all(p.grad is None for p in d.critic_encoder.parameters())


def test_layout_mismatch_refused():
    with pytest.raises(ValueError):
        checked_model(dict(critic_layout="shared"), dict(critic_layout="independent"))
    with pytest.raises(ValueError):
        CriticModel("legacy_guess")


def test_budget_schedule_and_endpoints():
    from scripts.critic_control import evaluation_tasks

    assert len(evaluation_tasks()) * 4 + 384 == 5408
    assert 6 * 128 * 2048 == 1572864
    for s in range(3):
        values = []
        for arm in spec.ARMS:
            rows = [spec.episode(i, arm, s, "train", spec.pool(arm, 0, {}), {}) for i in range(32)]
            assert sum(any(x in spec.E for x in row["opponents"]) for row in rows) == 8
            values.append(rows)
        assert values[0] == values[1]
    assert spec.critic("D")["critic_layout"] == "independent"
    assert spec.critic("S")["gamma"] == spec.critic("D")["gamma"] == 1
    for u in range(129):
        for arm in spec.ARMS:
            assert spec.pool(
                arm, u, {"32": {"unrelated": "must not be an opponent"}}, 0, "train"
            ) == dict(current=None, history=[], version=0)


def test_calibration_zero_variance_explicit():
    from scripts.critic_closeout import calibration

    assert calibration([(0.0, -1.0), (0.0, -1.0)])["explained_variance"] is None
    assert calibration([(-1.0, -1.0), (1.0, 1.0)])["explained_variance"] == 1


def test_actual_entry_modules_import_without_dispatch():
    from scripts import critic_launch, critic_qualify, critic_strategy, critic_work

    from puerto_rico.rl import critic_runtime

    assert critic_launch.AUTOMATION == "critic-11-9-08-30"
    assert callable(critic_qualify.path) and callable(critic_strategy.summarize)
    assert critic_work._evaluate.__globals__["Neural"] is critic_runtime.Neural
    assert critic_work._evaluate.__globals__["endpoint"] is critic_work.endpoint


def test_evaluation_callers_bind_missing_runtime_environment(monkeypatch):
    import os

    from scripts.critic_work import evaluation_environment

    monkeypatch.delenv("GENERALIST_RUN", raising=False)
    evaluation_environment("D_s1")
    assert os.environ["GENERALIST_RUN"] == "D/s1"
    evaluation_environment("P0")
    assert os.environ["GENERALIST_RUN"] == "S/s0"
    with pytest.raises(ValueError):
        evaluation_environment("A_s9")
