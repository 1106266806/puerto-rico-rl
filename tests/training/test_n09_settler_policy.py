"""Synthetic Settler roots for the N09 public capacity intervention."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray
from scripts.n09_settler_policy import (
    CORN_OR_CAPACITY,
    FIRST_MATCH,
    select_settler_action,
    settler_root_sha256,
)

from puerto_rico.core.actions import ChoosePlantation, ChooseRole, PassOptionalAction
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, PlantationType, Role
from puerto_rico.core.events import GameEndTriggered
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

PASS = ActionCodec.encode(PassOptionalAction())
QUARRY = ActionCodec.encode(ChoosePlantation(take_quarry=True))


def _slot(index: int) -> int:
    return ActionCodec.encode(ChoosePlantation(market_index=index))


def _state(
    market: tuple[PlantationType, ...],
    plantations: tuple[PlantationType, ...],
    buildings: tuple[BuildingKind, ...],
) -> GameState:
    state = new_game(seed=9, governor=0)
    state.face_up_plantations = list(market)
    own = state.players[0]
    own.plantations = [IslandTile(kind) for kind in plantations]
    own.buildings = [BuildingInstance(kind) for kind in buildings]
    apply_action(state, ChooseRole(Role.SETTLER))
    return state


def _root(state: GameState) -> tuple[DecisionRequest, tuple[bool, ...], dict[str, Any]]:
    decision = state.pending_decision
    assert decision is not None and decision.actor == 0
    mask = ActionCodec.legal_action_mask(state)
    return decision, mask, observe(state, 0)


def _scores(values: dict[int, float]) -> NDArray[np.float32]:
    logits = np.full(ActionCodec.action_space_size, -100.0, dtype=np.float32)
    for action_id, score in values.items():
        logits[action_id] = score
    return logits


@pytest.mark.parametrize(
    ("original", "classification"),
    [
        (QUARRY, "quarry"),
        (_slot(0), "corn"),
        (_slot(1), "capacity"),
        (_slot(2), "first_match"),
    ],
)
def test_h_quarry_corn_or_capacity_pick_is_kept(original: int, classification: str) -> None:
    state = _state(
        (PlantationType.CORN, PlantationType.SUGAR, PlantationType.COFFEE),
        (PlantationType.SUGAR,),
        (BuildingKind.SMALL_SUGAR_MILL, BuildingKind.LARGE_SUGAR_MILL, BuildingKind.COFFEE_ROASTER),
    )
    decision, mask, view = _root(state)
    # H may not be the raw s0M argmax. Preservation favors H's registered tile.
    logits = _scores({PASS: 30.0})
    result = select_settler_action(view, decision, mask, logits, original_action_id=original)
    assert result.eligible and result.actual_action_id == original and not result.changed
    assert result.reason == "kept_original_tile"
    assert result.evidence["original"]["classification"] == classification
    assert result.evidence["replacement"] is None
    assert result.evidence["owned_printed_capacities"]["sugar"] == 4
    assert result.evidence["owned_plantation_counts"]["sugar"] == 1


def test_first_match_dominates_second_tier_and_keeps_every_duplicate_slot() -> None:
    state = _state(
        (
            PlantationType.SUGAR,
            PlantationType.TOBACCO,
            PlantationType.CORN,
            PlantationType.SUGAR,
            PlantationType.COFFEE,
        ),
        (PlantationType.COFFEE,),
        (BuildingKind.SMALL_SUGAR_MILL, BuildingKind.COFFEE_ROASTER),
    )
    decision, mask, view = _root(state)
    original, first, later = _slot(1), _slot(0), _slot(3)
    logits = _scores({original: 20.0, first: 1.0, later: 1.5, _slot(2): 15.0, _slot(4): 12.0})
    saved_scores, saved_view = logits.copy(), deepcopy(view)
    changed = select_settler_action(view, decision, mask, logits, original_action_id=original)
    assert changed.actual_action_id == later and changed.reason == FIRST_MATCH
    assert changed.evidence["original"]["classification"] == "no_capacity"
    assert changed.evidence["replacement"] == {
        "action_id": later,
        "classification": FIRST_MATCH,
        "plantation": "sugar",
        "market_index": 3,
        "owned_plantation_count": 0,
        "owned_printed_capacity": 1,
    }
    assert changed.evidence["first_match_action_ids"] == [first, later]
    assert {_slot(2), _slot(4)} <= set(changed.evidence["corn_or_capacity_action_ids"])
    assert view == saved_view
    np.testing.assert_array_equal(logits, saved_scores)
    action = ActionCodec.decode(changed.actual_action_id)
    assert isinstance(action, ChoosePlantation) and action.market_index == 3
    assert any(
        isinstance(candidate, ChoosePlantation)
        and candidate.market_index == action.market_index
        and candidate.plantation is PlantationType.SUGAR
        for candidate in legal_actions(state, 0)
    )
    logits[first] = logits[later]
    tied = select_settler_action(view, decision, mask, logits, original_action_id=PASS)
    assert tied.actual_action_id == min(first, later)
    assert tied.evidence["actual"]["market_index"] == 0


@pytest.mark.parametrize("winner", [_slot(0), _slot(1)])
def test_second_tier_compares_corn_and_spare_capacity_by_raw_score(winner: int) -> None:
    state = _state(
        (PlantationType.CORN, PlantationType.SUGAR, PlantationType.TOBACCO),
        (PlantationType.SUGAR,),
        (BuildingKind.LARGE_SUGAR_MILL,),
    )
    decision, mask, view = _root(state)
    logits = _scores({winner: 5.0, QUARRY: 50.0, _slot(2): 60.0})
    result = select_settler_action(view, decision, mask, logits, original_action_id=PASS)
    assert result.actual_action_id == winner and result.reason == CORN_OR_CAPACITY
    assert result.evidence["first_match_action_ids"] == []
    assert result.evidence["corn_or_capacity_action_ids"] == [_slot(0), _slot(1)]


@pytest.mark.parametrize("original", [PASS, _slot(0)])
def test_miss_when_every_available_crop_has_no_spare_capacity(original: int) -> None:
    state = _state(
        (PlantationType.SUGAR, PlantationType.TOBACCO),
        (PlantationType.SUGAR,),
        (BuildingKind.SMALL_SUGAR_MILL,),
    )
    decision, mask, view = _root(state)
    result = select_settler_action(
        view, decision, mask, _scores({QUARRY: 10}), original_action_id=original
    )
    assert result.eligible and result.actual_action_id == original and not result.changed
    assert result.reason == "no_qualifying_tile"
    assert (
        result.evidence["first_match_action_ids"]
        == result.evidence["corn_or_capacity_action_ids"]
        == []
    )


def test_public_ending_and_other_decisions_hold_h_with_private_hash_neutrality() -> None:
    state = _state((PlantationType.CORN,), (), ())
    decision, mask, view = _root(state)
    before = settler_root_sha256(view, decision, mask)
    view["plantation_deck"] = ["corn"]
    view["players"][1]["secret_vp"] = 90
    assert settler_root_sha256(view, decision, mask) == before
    assert select_settler_action(view, decision, mask, _scores({}), original_action_id=PASS).changed

    state.events.append(GameEndTriggered(991, state.round_index, None, "twelfth_city_space"))
    ended = observe(state, 0)
    assert settler_root_sha256(ended, decision, mask) != before
    result = select_settler_action(ended, decision, mask, _scores({}), original_action_id=PASS)
    assert not result.eligible and not result.changed and result.reason == "public_ending"
    assert result.evidence["ending_conditions"] == ["twelfth_city_space"]

    state = new_game(seed=9, governor=0)
    decision, mask, view = _root(state)
    base_role = ActionCodec.encode(ChooseRole(Role.MAYOR))
    result = select_settler_action(view, decision, mask, _scores({}), original_action_id=base_role)
    assert not result.eligible and result.actual_action_id == base_role
    assert result.reason == "outside_settler" and result.evidence["options"] == []
