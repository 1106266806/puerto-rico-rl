"""Objective definitions, shared random domains, adapters and accounting."""

import inspect
import math

import numpy as np
import pytest

from puerto_rico.rl import objective_spec as s
from puerto_rico.rl.expert_pool_credit_gae import compute_gae
from puerto_rico.rl.rewards import terminal_rank


def test_rewards_and_ties():
    for groups in ([[0], [1], [2], [3]], [[0, 1], [2, 3]], [[0, 1, 2, 3]]):
        scores = {0: 20, 1: 30, 2: 40, 3: 50}
        for seat in range(4):
            rank = terminal_rank(groups, seat)
            assert s.reward("A", groups, scores, seat) == rank
            assert s.reward("B", groups, scores, seat) == rank
            other = sum(v for k, v in scores.items() if k != seat) / 3
            assert s.reward("C", groups, scores, seat) == rank + 0.1 * math.tanh(
                (scores[seat] - other) / 20
            )
            assert abs(s.reward("C", groups, scores, seat) - rank) <= 0.1


def test_clock_terminal_and_bootstrap():
    rewards = np.array([0.0, 0.0, -1.0], dtype=np.float32)
    values = np.array([0.2, 0.2, 0.2], dtype=np.float32)
    gamma = np.ones(3, dtype=np.float32)
    lam = np.array([1.0, 0.95, 0.95], dtype=np.float32)
    terminal = compute_gae(rewards, values, [False, False, True], 99.0, gamma, lam)
    reference = compute_gae(rewards, values, [False, False, True], -99.0, gamma, lam)
    np.testing.assert_array_equal(terminal[0], reference[0])
    a, _ = compute_gae([0.0], [0.2], [False], 0.7, [1.0], [1.0])
    assert a[0] == pytest.approx(0.5)


def test_schedule_is_fixed_paired_and_evolver_quarter():
    for seed in range(3):
        arms = []
        for arm in s.ARMS:
            rows = [s.episode(i, arm, seed, "train", s.pool(arm, 128, {}), {}) for i in range(32)]
            assert sum(any(x in s.E for x in r["opponents"]) for r in rows) == 8
            assert all(r["pool_version"] == 0 for r in rows)
            arms.append(rows)
        assert arms[0] == arms[1] == arms[2]
    assert sum(s.scenarios(f"D{i}") * 4 for i in range(1, 9)) * 14 == 4928
    assert 9 * 4 * 4 * 4 + 4928 + 12 * 4 * 4 * 4 * 2 == 7040


def test_midpoint_and_targets():
    assert s.midpoint("D2") == (0, 8, 16, 24)
    assert s.midpoint("D1") == (0, 2, 4, 6)
    assert s.objective("A")["gamma"] == 0.99
    assert s.objective("B")["gamma"] == s.objective("C")["gamma"] == 1
    with pytest.raises(ValueError):
        s.kind("TF")


def test_adapter_targets_resolve_without_mutating_original():
    from scripts import generalist_ops, objective_ops, objective_work

    from puerto_rico.rl import objective_runtime

    assert objective_ops.cutoff("08:30") - generalist_ops.cutoff("08:30") == 3 * 86400
    assert objective_ops.receipt("C", 2, 128).endswith("0128.json")
    assert objective_ops.authority_path.__defaults__ == (objective_ops.PRIMARY,)
    assert generalist_ops.authority_path.__defaults__ == (generalist_ops.PRIMARY,)
    assert objective_runtime._objective_unit.__globals__["compute_gae"] is compute_gae
    assert "128" in repr(objective_work.train.__code__.co_consts)
    assert "96" in inspect.getsource(
        __import__("scripts.generalist_work", fromlist=["train"]).train
    )
