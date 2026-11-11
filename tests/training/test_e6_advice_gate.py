"""Public-input privacy and frozen consequence-regression mathematics."""

import pickle
import random
from copy import deepcopy

import numpy as np
import pytest
import torch
from scripts import e6_advice_gate as gate

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.env import PuertoRicoEnv


def synthetic(value):
    blocks = tuple(np.zeros(size, dtype=np.float64) for size in gate.FEATURE_DIMS)
    blocks[0][0] = value
    return blocks


def test_preaction_features_ignore_hidden_state_and_do_not_advance(monkeypatch):
    env = PuertoRicoEnv()
    env.reset(seed=201)
    p = action_to_dict(ChooseRole(Role.BUILDER))
    e = action_to_dict(ChooseRole(Role.TRADER))
    before = gate.feature_blocks(env, p, e, 1)
    hidden = deepcopy(env)
    hidden.state.seed += 1900
    hidden.state.rng.seed(989)
    hidden.state.plantation_deck.reverse()
    for seat, player in enumerate(hidden.state.players):
        if seat != hidden.agent_selection:
            player.secret_vp += 37 + seat
    monkeypatch.setattr(hidden, "step", lambda _: pytest.fail("gate advanced an action"))
    actual = gate.feature_blocks(hidden, p, e, 1)
    assert tuple(map(len, before)) == gate.FEATURE_DIMS == (6147, 77, 77)
    for left, right in zip(before, actual, strict=True):
        np.testing.assert_array_equal(left, right)
    hidden.state.players[hidden.agent_selection].doubloons += 1
    changed = gate.feature_blocks(hidden, p, e, 1)
    assert not np.array_equal(before[0], changed[0])
    swapped = gate.feature_blocks(env, e, p, 1)
    np.testing.assert_array_equal(before[1], swapped[2])
    assert not np.array_equal(before[1], before[2])


def test_semantic_allocation_is_order_invariant_and_fails_unknown_targets():
    first = dict(
        action_type="submit_colonist_allocation", placements=[["building:11", 2], ["san_juan", 1]]
    )
    second = first | dict(placements=list(reversed(first["placements"])))
    np.testing.assert_array_equal(gate.action_vector(first), gate.action_vector(second))
    for placements in (
        [["building:12", 1]],
        [["san_juan", 1], ["san_juan", 2]],
        [["san_juan", True]],
        [["plantation:0", 79], ["quarry:0", 1]],
    ):
        with pytest.raises(ValueError, match="gate allocation|Gate allocation"):
            gate.action_vector(first | dict(placements=placements))


def test_centered_two_root_kernel_matches_closed_form():
    xs = [synthetic(0), synthetic(2)]
    model = gate.fit(xs, [-1, 3])
    assert model["bandwidth_squared"] == pytest.approx(4)
    off_diagonal = np.exp(-0.5)
    deviation = 2 * (1 - off_diagonal) / (2 - off_diagonal)
    assert gate.predict(model, xs[0]) == pytest.approx(1 - deviation)
    assert gate.predict(model, xs[1]) == pytest.approx(1 + deviation)
    reversed_targets = gate.fit(xs, [3, -1])
    assert reversed_targets["bandwidth_squared"] == model["bandwidth_squared"]
    np.testing.assert_array_equal(reversed_targets["train_x"], model["train_x"])


def test_constant_training_columns_are_ignored_at_prediction_and_not_refit():
    xs = [synthetic(-2), synthetic(0), synthetic(2)]
    model = gate.fit(xs, [-3, 0, 3])
    before = pickle.dumps(model)
    baseline = gate.predict(model, xs[1])
    shifted = deepcopy(xs[1])
    shifted[0][10] = 10**8
    shifted[1][0] = 90
    shifted[2][-1] = -(10**8)
    assert gate.predict(model, shifted) == baseline
    assert pickle.dumps(model) == before
    assert [int(a.sum()) for a in model["active_columns"]] == [1, 0, 0]
    assert model["means"][0][0] == 0
    assert model["scales"][0][0] == pytest.approx(np.std([-2, 0, 2]))


def test_identical_features_constant_target_threshold_and_round_trip_rng():
    xs = [synthetic(1), synthetic(1), synthetic(1)]
    model = gate.fit(xs, [0, 0.5, 1])
    assert model["identical_features"]
    assert model["bandwidth_squared"] == 1
    assert gate.predict(model, synthetic(999)) == pytest.approx(0.5)
    assert gate.accept(model, synthetic(999))
    lower = gate.fit(xs, [0.49] * 3)
    assert not gate.accept(lower, synthetic(999))
    restored = pickle.loads(pickle.dumps(model, protocol=5))
    python_before = random.getstate()
    numpy_before = np.random.get_state()
    torch_before = torch.random.get_rng_state().clone()
    assert gate.predict(restored, synthetic(9)) == gate.predict(model, synthetic(9))
    assert python_before == random.getstate()
    numpy_after = np.random.get_state()
    assert numpy_before[0] == numpy_after[0] and numpy_before[2:] == numpy_after[2:]
    np.testing.assert_array_equal(numpy_before[1], numpy_after[1])
    assert torch.equal(torch_before, torch.random.get_rng_state())


def test_invalid_shapes_nonfinite_inputs_targets_and_model_are_rejected():
    xs = [synthetic(0), synthetic(2)]
    bad = deepcopy(xs)
    bad[0][0][0] = np.nan
    with pytest.raises(ValueError, match="nonfinite"):
        gate.fit(bad, [0, 1])
    with pytest.raises(ValueError, match="targets"):
        gate.fit(xs, [0, np.inf])
    with pytest.raises(ValueError, match="two training"):
        gate.fit(xs[:1], [0])
    model = gate.fit(xs, [0, 1])
    with pytest.raises(ValueError, match="contract"):
        gate.predict(model | dict(threshold=0), xs[0])
    with pytest.raises(ValueError, match="nonfinite"):
        gate.predict(model, bad[0])
    with pytest.raises(ValueError, match="normalization"):
        broken = deepcopy(model)
        broken["scales"][0][0] = 0
        gate.predict(broken, xs[0])
