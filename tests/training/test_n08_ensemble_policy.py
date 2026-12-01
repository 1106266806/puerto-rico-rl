"""Numeric voting and action-domain edge cases without playing complete games."""

from __future__ import annotations

import math

import numpy as np
import pytest
from numpy.typing import NDArray
from scripts.n08_ensemble_policy import (
    MEMBER_ORDER,
    select_ensemble_action,
    soft_vote,
    uses_ensemble,
)

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import DecisionKind, Role
from puerto_rico.core.events import GameEndTriggered
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe


def _mask(*legal: int) -> tuple[bool, ...]:
    return tuple(action_id in legal for action_id in range(ActionCodec.action_space_size))


def _logits(legal_logits: dict[int, float], fill: float = 0.0) -> NDArray[np.float32]:
    values = np.full(ActionCodec.action_space_size, fill, dtype=np.float32)
    for action_id, score in legal_logits.items():
        values[action_id] = score
    return values


def _same(values: NDArray[np.float32]) -> dict[str, NDArray[np.float32]]:
    return dict.fromkeys(MEMBER_ORDER, values)


def test_fp64_softmax_averages_probabilities_not_logits() -> None:
    legal = (2, 12)
    members = {
        "s2M": _logits({2: -10_000, 12: -9_998}),
        "s0M": _logits({2: 10_000, 12: 9_901}),
        "s1M": _logits({2: 0, 12: 2}),
    }
    result = soft_vote(members, _mask(*legal))
    # Averaging logits would select action 2. Two sharp per-policy probabilities favor action 12.
    assert result.action_id == 12 and result.legal_action_ids == legal
    reference = []
    for action_id in legal:
        by_member = []
        for name in MEMBER_ORDER:
            scores = [float(members[name][i]) for i in legal]
            best = max(scores)
            denom = math.fsum(math.exp(score - best) for score in scores)
            by_member.append(math.exp(float(members[name][action_id]) - best) / denom)
        reference.append(math.fsum(by_member) / 3)
    np.testing.assert_allclose(result.averaged_probabilities, reference, atol=2e-16, rtol=0)
    assert soft_vote(dict(reversed(tuple(members.items()))), _mask(*legal)) == result


def test_illegal_logits_have_no_weight_and_are_never_rewritten() -> None:
    legal = (2, 12, 76)
    before = soft_vote(_same(_logits({2: -2, 12: -3, 76: -4})), _mask(*legal))
    invalid = [np.nan, np.inf, -np.inf]
    members = {
        name: _logits({2: -2, 12: -3, 76: -4}, fill)
        for name, fill in zip(MEMBER_ORDER, invalid, strict=True)
    }
    snapshots = {name: raw.copy() for name, raw in members.items()}
    assert soft_vote(members, _mask(*legal)) == before
    for name, raw in members.items():
        np.testing.assert_array_equal(raw, snapshots[name])


def test_exact_ties_and_confirm_only_choose_smallest_legal_action() -> None:
    tied = soft_vote(_same(_logits({2: 3, 7: 3})), _mask(7, 2))
    assert tied.legal_action_ids == (2, 7) and tied.averaged_probabilities == (0.5, 0.5)
    assert tied.action_id == 2
    confirm_id = ActionCodec.mayor_confirm_id
    mayor = DecisionRequest(
        actor=2, kind=DecisionKind.COLONIST_ALLOCATION, round_index=2, role=Role.MAYOR
    )
    confirmation = select_ensemble_action(
        "Y",
        mayor,
        _mask(confirm_id),
        focal_seat=2,
        original_action_id=confirm_id,
        member_logits=_same(_logits({confirm_id: -50}, fill=np.inf)),
    )
    assert confirmation.used_ensemble and not confirmation.changed
    assert confirmation.actual_action_id == confirm_id
    assert confirmation.averaged_probabilities == (1.0,)


def test_a_and_y_use_exact_scalar_outside_mayor_while_v_includes_storage() -> None:
    mayor = DecisionRequest(
        actor=2, kind=DecisionKind.COLONIST_ALLOCATION, round_index=2, role=Role.MAYOR
    )
    storage = DecisionRequest(
        actor=2, kind=DecisionKind.STORAGE_PLAN, round_index=2, role=Role.CAPTAIN
    )
    assert not uses_ensemble("A", mayor, focal_seat=2)
    assert uses_ensemble("Y", mayor, focal_seat=2)
    assert not uses_ensemble("Y", storage, focal_seat=2)
    assert uses_ensemble("V", storage, focal_seat=2)
    ids = (ActionCodec.storage_set_base, ActionCodec.storage_confirm_id)
    members = _same(_logits({ids[0]: 10.0, ids[1]: 0.0}))
    for arm in ("A", "Y"):
        result = select_ensemble_action(
            arm, storage, _mask(*ids), focal_seat=2, original_action_id=ids[1]
        )
        assert result.actual_action_id == ids[1] and result.averaged_probabilities is None
    full = select_ensemble_action(
        "V",
        storage,
        _mask(*ids),
        focal_seat=2,
        original_action_id=ids[1],
        member_logits=members,
    )
    assert full.used_ensemble and full.changed and full.actual_action_id == ids[0]


def test_v_remains_active_after_a_public_ending_trigger() -> None:
    state = new_game(seed=3, governor=2)
    state.events.append(GameEndTriggered(99, state.round_index, None, "vp_supply_exhausted"))
    view = observe(state, 2)
    assert not view["game_over"] and view["events"][-1]["event_type"] == "game_end_triggered"
    decision = state.pending_decision
    assert decision is not None
    mask = ActionCodec.legal_action_mask(state)
    legal = [action_id for action_id, allowed in enumerate(mask) if allowed]
    result = select_ensemble_action(
        "V",
        decision,
        mask,
        focal_seat=2,
        original_action_id=legal[0],
        member_logits=_same(_logits({legal[-1]: 10.0})),
    )
    assert result.used_ensemble and result.actual_action_id == legal[-1]


def test_invalid_state_mask_or_member_scores_refuse_without_fallback() -> None:
    live = DecisionRequest(actor=2, kind=DecisionKind.CHOOSE_ROLE, round_index=1)
    mask = _mask(2, 12)
    members = _same(_logits({2: 3, 12: 2}))
    with pytest.raises(ValueError, match="actor|focal"):
        uses_ensemble("V", live, focal_seat=3)
    with pytest.raises(ValueError, match="live focal"):
        uses_ensemble("V", DecisionRequest(2, DecisionKind.CHOOSE_ROLE, 0), focal_seat=2)
    with pytest.raises(ValueError, match="unregistered"):
        uses_ensemble("Z", live, focal_seat=2)
    with pytest.raises(ValueError, match="empty"):
        soft_vote(members, _mask())
    with pytest.raises(ValueError, match="Boolean"):
        soft_vote(members, np.asarray(mask, dtype=np.int32))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="width"):
        soft_vote(members, (True, False))
    with pytest.raises(ValueError, match="exact legal"):
        select_ensemble_action("A", live, mask, focal_seat=2, original_action_id=99)
    with pytest.raises(ValueError, match="registered member"):
        soft_vote({"s0M": members["s0M"]}, mask)
    with pytest.raises(ValueError, match="CPU FP32"):
        soft_vote({**members, "s1M": members["s1M"].astype(np.float64)}, mask)
    with pytest.raises(ValueError, match="nonfinite legal"):
        soft_vote({**members, "s1M": _logits({2: np.inf})}, mask)
