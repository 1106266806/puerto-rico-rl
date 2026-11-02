"""Role-value contracts: domain separation, held-out selection and isolated gradients."""

from __future__ import annotations

import copy

import numpy as np
import pytest
import torch
from scripts.role_value_analysis import paired, role_candidates
from scripts.role_value_ops import seed
from scripts.role_value_work import correction, episode


def test_scenes_are_disjoint_and_eight_point_mapping() -> None:
    for table in ("T1", "T2", "T3", "T4", "T5", "T6"):
        a = [episode("A", table, i, 0) for i in range(8)]
        c = [episode("C", table, i, 0) for i in range(8)]
        assert {r["seed"] for r in a}.isdisjoint({r["seed"] for r in c})
        for i in range(8):
            assert episode("A", table, i, 3)["seed"] == a[i]["seed"]
            assert a[i]["permutation"] == i % 6
            assert a[i]["stream"] != c[i]["stream"]
        assert max(r["combination"] for r in a) >= a[0]["combination"]
        for i in (-1, 8):
            with pytest.raises(ValueError):
                episode("A", table, i, 0)
    assert seed("optimizer", 0) != seed("optimizer", 1)


def records() -> list[dict]:
    return [
        dict(
            repeat=r,
            role=a,
            game=dict(terminal_rank=(1 if a == 2 else -1), rank=(4 if a == 2 else 1)),
        )
        for r in range(4)
        for a in (1, 2, 5)
    ]


def test_selection_uses_only_first_two_repeats_and_confirmation_only_last_two() -> None:
    root = dict(legal=[1, 2, 5], greedy=5)
    rows = records()
    chosen, effect = role_candidates(root, rows)
    assert chosen == 2
    assert effect == -3  # selection rewards do not get reused as confirmation ranks.
    for r in rows:
        if r["repeat"] >= 2:
            r["game"]["terminal_rank"] = 100 if r["role"] == 1 else -100
    assert role_candidates(root, rows)[0] == 2
    for r in rows:
        if r["repeat"] < 2 and r["role"] == 1:
            r["game"]["terminal_rank"] = 1
    assert role_candidates(root, rows)[0] == 1  # deterministic low-ID tie break.


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown"])
def test_invalid_continuation_domains_rejected(change: str) -> None:
    rows = records()
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows.append(copy.deepcopy(rows[0]))
    else:
        rows[0]["role"] = 99
    with pytest.raises(ValueError):
        role_candidates(dict(legal=[1, 2, 5], greedy=5), rows)


def test_context_has_state_dependence_bias_does_not() -> None:
    bias = dict(kind="Bias", b=torch.arange(7, dtype=torch.float32))
    ctx = dict(
        kind="Context",
        b=bias["b"],
        w=torch.ones(7, 128),
        mean=torch.zeros(128),
        std=torch.ones(128),
    )
    h0, h1 = torch.zeros(128), torch.ones(128)
    assert torch.equal(correction(bias, h0), correction(bias, h1))
    assert torch.equal(correction(ctx, h1) - correction(ctx, h0), torch.full((7,), 128.0))
    with pytest.raises(ValueError):
        correction(dict(kind="unknown"), h0)


def test_only_role_delta_gets_gradient_and_illegal_mass_zero() -> None:
    base = torch.randn(3393)
    before = base.clone()
    delta = torch.nn.Parameter(torch.zeros(7))
    mask = torch.tensor([True, False, True, False, False, True, False])
    logp = torch.log_softmax((base[:7] + delta).masked_fill(~mask, -torch.inf), -1)
    target = torch.tensor([0.2, 0, 0.6, 0, 0, 0.2, 0])
    loss = -(target * logp.masked_fill(~mask, 0)).sum()
    loss.backward()
    assert torch.equal(base, before)
    assert torch.equal(delta.grad[~mask], torch.zeros(4))
    assert torch.isfinite(delta.grad).all()


def test_bootstrap_is_scene_clustered_and_deterministic() -> None:
    result = paired(np.arange(8) / 8, "test")
    assert result == paired(np.arange(8) / 8, "test")
    assert result["positive_blocks"] == 7
    with pytest.raises(ValueError):
        paired(np.zeros(192), "wrong-independence")
