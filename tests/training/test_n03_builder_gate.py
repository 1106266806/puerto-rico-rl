"""Use real Builder legality on short synthetic roots, without playing full games."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from scripts.n03_builder_gate import public_root_sha256, root_features, select_builder_action

from puerto_rico.core.actions import BuildBuilding, ChooseRole, PassOptionalAction
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, building_cost, new_game
from puerto_rico.core.enums import BuildingKind, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

PASS = ActionCodec.encode(PassOptionalAction())


def _build(kind: BuildingKind) -> int:
    return ActionCodec.encode(BuildBuilding(kind))


def _root(actor: int = 0) -> tuple[GameState, DecisionRequest, tuple[bool, ...], dict[str, Any]]:
    state = new_game(seed=42, governor=0)
    for player in state.players:
        player.doubloons = 14
    state.face_up_plantations = [
        PlantationType.SUGAR,
        PlantationType.COFFEE,
        PlantationType.SUGAR,
        PlantationType.INDIGO,
        PlantationType.CORN,
    ]
    apply_action(state, ChooseRole(Role.BUILDER))
    for _ in range(actor):
        apply_action(state, PassOptionalAction())
    decision = state.pending_decision
    assert decision is not None and decision.actor == actor
    return state, decision, ActionCodec.legal_action_mask(state), observe(state, actor)


def _logits(scores: dict[int, float]) -> list[float]:
    result = [-99.0] * ActionCodec.action_space_size
    for action_id, score in scores.items():
        result[action_id] = score
    return result


def test_first_qualifying_builder_root_masks_only_costly_own_crop_gaps() -> None:
    state, decision, mask, observation = _root()
    own = state.players[decision.actor]
    own.plantations.append(IslandTile(PlantationType.COFFEE, colonists=0))
    observation = observe(state, decision.actor)
    original = _build(BuildingKind.LARGE_SUGAR_MILL)
    tobacco = _build(BuildingKind.TOBACCO_STORAGE)
    coffee = _build(BuildingKind.COFFEE_ROASTER)
    cheap_sugar = _build(BuildingKind.SMALL_SUGAR_MILL)
    non_builder = ActionCodec.encode(ChooseRole(Role.CAPTAIN))
    logits = _logits(
        {original: 12, tobacco: 10, coffee: 8, cheap_sugar: 2, PASS: 1, non_builder: 20}
    )
    before, original_logits = deepcopy(observation), list(logits)

    earlier = select_builder_action(
        observation, decision, mask, _logits({PASS: 12}), original_action_id=PASS
    )
    assert not earlier.triggered and earlier.chosen_action_id == PASS
    result = select_builder_action(
        observation,
        decision,
        mask,
        logits,
        original_action_id=original,
        intervention_applied=earlier.triggered,
    )
    assert result.triggered and result.chosen_action_id == coffee
    assert set(result.masked_action_ids) == {original, tobacco}
    assert mask[result.chosen_action_id] and not mask[non_builder]
    assert observation == before and logits == original_logits

    later = select_builder_action(
        observation,
        decision,
        mask,
        logits,
        original_action_id=original,
        intervention_applied=result.triggered,
    )
    assert not later.triggered and later.chosen_action_id == original
    features = root_features(observation, decision, mask, original, coffee)
    assert features["original"]["face_up_matching_plantations"] == 2
    assert features["chosen"]["own_matching_plantations"] == 1
    assert features["chosen"]["face_up_matching_plantations"] == 1


@pytest.mark.parametrize("actor", [0, 1])
@pytest.mark.parametrize("occupied_quarries", [0, 1, 3, 4])
def test_public_prices_match_engine_and_pass_has_stable_fields(
    actor: int, occupied_quarries: int
) -> None:
    state, decision, _, _ = _root(actor)
    own = state.players[actor]
    own.quarries = [IslandTile(PlantationType.QUARRY, 1) for _ in range(occupied_quarries)]
    own.quarries.append(IslandTile(PlantationType.QUARRY, 0))
    own.buildings.append(BuildingInstance(BuildingKind.GUILD_HALL))
    mask = ActionCodec.legal_action_mask(state)
    observation = observe(state, actor)

    for action_id, legal in enumerate(mask):
        if not legal:
            continue
        row = root_features(observation, decision, mask, action_id, PASS)
        assert row["builder_privilege"] is (actor == 0)
        assert row["occupied_quarries"] == occupied_quarries
        assert row["used_city_spaces"] == 2
        assert row["own_doubloons"] == own.doubloons
        assert (
            row["vp_supply"] == state.vp_supply and row["colonist_supply"] == state.colonist_supply
        )
        assert row["legal_option_count"] == sum(mask)
        assert row["original"].keys() == row["chosen"].keys()
        assert row["chosen"]["category"] == "pass"
        assert row["chosen"]["printed_vp"] == row["chosen"]["effective_price"] == 0
        action = ActionCodec.decode(action_id)
        if isinstance(action, BuildBuilding):
            assert row["original"]["effective_price"] == building_cost(
                state, actor, action.building
            )


def test_pass_can_win_replacement_and_equal_raw_logits_choose_lowest_legal_id() -> None:
    _, decision, mask, observation = _root()
    original = _build(BuildingKind.LARGE_SUGAR_MILL)
    replacement = _build(BuildingKind.SMALL_MARKET)
    for expected, score in ((PASS, 4.0), (min(PASS, replacement), 3.0)):
        logits = _logits({original: 10.0, replacement: 3.0, PASS: score})
        result = select_builder_action(
            observation, decision, mask, logits, original_action_id=original
        )
        assert result.chosen_action_id == expected and result.triggered


def test_cheap_production_and_any_matching_tile_remain_eligible() -> None:
    state, decision, mask, observation = _root()
    cheap = _build(BuildingKind.SMALL_SUGAR_MILL)
    expensive_with_crop = _build(BuildingKind.LARGE_INDIGO_PLANT)
    assert all(tile.colonists == 0 for tile in state.players[decision.actor].plantations)
    for original in (cheap, expensive_with_crop):
        result = select_builder_action(
            observation, decision, mask, _logits({original: 1.0}), original_action_id=original
        )
        assert result.chosen_action_id == original and not result.triggered

    _, other_decision, other_mask, other_view = _root(actor=1)
    boundary = select_builder_action(
        other_view,
        other_decision,
        other_mask,
        _logits({cheap: 2.0, PASS: 1.0}),
        original_action_id=cheap,
    )
    at_two = root_features(other_view, other_decision, other_mask, cheap, PASS)
    assert at_two["original"]["effective_price"] == 2
    assert boundary.triggered and boundary.chosen_action_id == PASS


def test_public_root_hash_excludes_private_fields_and_changes_with_board() -> None:
    _, _, mask, observation = _root()
    fingerprint = public_root_sha256(observation, mask)
    other = deepcopy(observation)
    for player in other["players"]:
        player["name"] = "different label"
        player["secret_vp"] = 42
    other["events"] = [{"public_history": "deliberately excluded"}]
    other["seed"] = 987654
    other["plantation_deck"] = ["coffee"]
    assert public_root_sha256(other, mask) == fingerprint
    other["players"][0]["doubloons"] += 1
    assert public_root_sha256(other, mask) != fingerprint
