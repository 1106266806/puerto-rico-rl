import pytest

from puerto_rico.core.actions import (
    BuildBuilding,
    ChoosePlantation,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    UseHacienda,
    UseHospice,
    UseUniversity,
)
from puerto_rico.core.decisions import DECISION_OPTIONALITY, DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import (
    BuildingKind,
    DecisionKind,
    Good,
    Phase,
    PlantationType,
    Role,
)
from puerto_rico.core.errors import IllegalActionError
from puerto_rico.core.events import ActionPassed, event_to_dict
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.action_codec import ActionCodec


def _phase_state(
    role: Role,
    kind: DecisionKind,
    *,
    actor: int = 0,
    context: dict[str, object] | None = None,
):
    state = new_game(seed=101, governor=0)
    state.current_role = role
    state.phase = Phase(role.value)
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        **(context or {}),
    }
    state.pending_decision = DecisionRequest(
        actor=actor,
        kind=kind,
        round_index=1,
        role=role,
    )
    return state


def _builder_state():
    state = _phase_state(Role.BUILDER, DecisionKind.CHOOSE_BUILDING_OR_PASS)
    state.players[0].doubloons = 10
    return state


def test_optionality_matrix_covers_every_decision_kind() -> None:
    assert set(DECISION_OPTIONALITY) == set(DecisionKind)
    assert DECISION_OPTIONALITY[DecisionKind.CHOOSE_ROLE].value == "required"
    assert DECISION_OPTIONALITY[DecisionKind.CHOOSE_SHIPMENT].value == "required_if_possible"
    assert DECISION_OPTIONALITY[DecisionKind.CHOOSE_BUILDING_OR_PASS].value == "optional"


def test_builder_pass_is_legal_even_when_buildings_are_affordable() -> None:
    state = _builder_state()
    actions = legal_actions(state, 0)
    assert PassOptionalAction() in actions
    assert BuildBuilding(BuildingKind.SMALL_MARKET) in actions

    money_before = state.players[0].doubloons
    buildings_before = list(state.players[0].buildings)
    transition = apply_action(state, PassOptionalAction())

    assert state.players[0].doubloons == money_before
    assert state.players[0].buildings == buildings_before
    assert isinstance(transition.events[-1], ActionPassed)
    assert transition.events[-1].decision_kind is DecisionKind.CHOOSE_BUILDING_OR_PASS


def test_settler_pass_is_legal_and_does_not_take_a_tile() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    market_before = tuple(state.face_up_plantations)
    island_before = len(state.players[0].plantations)

    actions = legal_actions(state, 0)
    assert PassOptionalAction() in actions
    assert any(isinstance(action, ChoosePlantation) for action in actions)
    apply_action(state, PassOptionalAction())

    assert tuple(state.face_up_plantations) == market_before
    assert len(state.players[0].plantations) == island_before
    assert isinstance(state.events[-1], ActionPassed)


def test_trader_pass_is_legal_even_when_a_good_can_be_sold() -> None:
    state = _phase_state(Role.TRADER, DecisionKind.CHOOSE_GOOD_OR_PASS)
    state.players[0].goods[Good.INDIGO] = 1
    doubloons_before = state.players[0].doubloons
    actions = legal_actions(state, 0)
    assert SellGood(Good.INDIGO) in actions
    assert PassOptionalAction() in actions

    apply_action(state, PassOptionalAction())
    assert state.players[0].goods[Good.INDIGO] == 1
    assert state.players[0].doubloons == doubloons_before
    assert not state.trading_house
    assert isinstance(state.events[-1], ActionPassed)


def test_role_selection_and_mayor_allocation_do_not_expose_pass() -> None:
    role_state = new_game(seed=102, governor=0)
    assert PassOptionalAction() not in legal_actions(role_state, 0)
    with pytest.raises(IllegalActionError):
        apply_action(role_state, PassOptionalAction())

    mayor_state = _phase_state(
        Role.MAYOR,
        DecisionKind.COLONIST_ALLOCATION,
        context={"mayor_received": {0: 0, 1: 0, 2: 0, 3: 0}},
    )
    assert PassOptionalAction() not in legal_actions(mayor_state, 0)


def test_captain_cannot_pass_when_a_shipment_exists() -> None:
    state = _phase_state(Role.CAPTAIN, DecisionKind.CHOOSE_SHIPMENT)
    state.players[0].goods[Good.INDIGO] = 1
    actions = legal_actions(state, 0)
    assert ShipGoods(Good.INDIGO, ship_id=2) in actions
    assert PassOptionalAction() not in actions
    with pytest.raises(IllegalActionError):
        apply_action(state, PassOptionalAction())


def test_hacienda_pass_keeps_hidden_deck_unchanged() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.HACIENDA_OPTION)
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HACIENDA, colonists=1))
    deck_before = tuple(state.plantation_deck)
    assert {UseHacienda(), PassOptionalAction()} <= set(legal_actions(state, 0))

    apply_action(state, PassOptionalAction())
    assert tuple(state.plantation_deck) == deck_before
    assert len(state.players[0].plantations) == 1
    assert isinstance(state.events[-1], ActionPassed)


def test_hacienda_draw_is_separate_from_normal_settler_choice() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.HACIENDA_OPTION)
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HACIENDA, colonists=1))
    deck_before = len(state.plantation_deck)

    apply_action(state, UseHacienda())
    assert len(state.plantation_deck) == deck_before - 1
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY
    assert state.pending_decision.context["hacienda_used"] is True


def test_hospice_is_optional_after_normal_plantation_placement() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    plantation = state.face_up_plantations[0]
    supply_before = state.colonist_supply

    apply_action(state, ChoosePlantation(plantation=plantation, market_index=0))
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.HOSPICE_OPTION
    assert state.players[0].plantations[-1].colonists == 0
    assert state.colonist_supply == supply_before
    assert {UseHospice(), PassOptionalAction()} <= set(legal_actions(state, 0))

    apply_action(state, PassOptionalAction())
    assert state.players[0].plantations[-1].colonists == 0
    assert state.colonist_supply == supply_before
    assert isinstance(state.events[-1], ActionPassed)


def test_hospice_use_places_one_colonist_on_the_new_tile() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY)
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    plantation = state.face_up_plantations[0]
    supply_before = state.colonist_supply

    apply_action(state, ChoosePlantation(plantation=plantation, market_index=0))
    apply_action(state, UseHospice())
    assert state.players[0].plantations[-1].colonists == 1
    assert state.colonist_supply == supply_before - 1


def test_hacienda_extra_tile_does_not_consume_hospice_colonist() -> None:
    state = _phase_state(Role.SETTLER, DecisionKind.HACIENDA_OPTION)
    state.players[0].buildings.extend(
        [
            BuildingInstance(BuildingKind.HACIENDA, colonists=1),
            BuildingInstance(BuildingKind.HOSPICE, colonists=1),
        ]
    )
    supply_before = state.colonist_supply

    apply_action(state, UseHacienda())
    extra_tile = state.players[0].plantations[-1]
    assert extra_tile.colonists == 0
    apply_action(
        state,
        ChoosePlantation(plantation=state.face_up_plantations[0], market_index=0),
    )
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.HOSPICE_OPTION
    assert extra_tile.colonists == 0
    assert state.players[0].plantations[-1].colonists == 0
    assert state.colonist_supply == supply_before

    apply_action(state, UseHospice())
    assert extra_tile.colonists == 0
    assert state.players[0].plantations[-1].colonists == 1


def test_university_pass_does_not_place_a_colonist() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY, colonists=1))
    supply_before = state.colonist_supply

    apply_action(state, BuildBuilding(BuildingKind.SMALL_MARKET))
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.UNIVERSITY_OPTION
    assert {UseUniversity(), PassOptionalAction()} <= set(legal_actions(state, 0))
    apply_action(state, PassOptionalAction())

    assert state.players[0].buildings[-1].kind is BuildingKind.SMALL_MARKET
    assert state.players[0].buildings[-1].colonists == 0
    assert state.colonist_supply == supply_before
    assert isinstance(state.events[-1], ActionPassed)


def test_craftsman_production_is_a_real_optional_decision() -> None:
    state = _phase_state(Role.CRAFTSMAN, DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION)
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    goods_before = state.players[0].goods[Good.CORN]
    supply_before = state.goods_supply[Good.CORN]
    assert {ProduceGoods(), PassOptionalAction()} == set(legal_actions(state, 0))

    apply_action(state, PassOptionalAction())
    assert state.players[0].goods[Good.CORN] == goods_before
    assert state.goods_supply[Good.CORN] == supply_before
    assert isinstance(state.events[-1], ActionPassed)


def test_craftsman_production_action_produces_once_and_advances() -> None:
    state = _phase_state(Role.CRAFTSMAN, DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION)
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    apply_action(state, ProduceGoods())
    assert state.players[0].goods[Good.CORN] == 1
    assert state.goods_supply[Good.CORN] == 9
    assert state.pending_decision is not None
    assert state.pending_decision.actor == 0
    assert state.pending_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD


def test_action_mask_matches_semantic_actions_for_optional_and_mandatory_states() -> None:
    for state in (
        _builder_state(),
        _phase_state(Role.SETTLER, DecisionKind.CHOOSE_PLANTATION_OR_QUARRY),
        _phase_state(Role.TRADER, DecisionKind.CHOOSE_GOOD_OR_PASS),
        _phase_state(Role.CAPTAIN, DecisionKind.CHOOSE_SHIPMENT),
    ):
        if state.current_role is Role.TRADER:
            state.players[0].goods[Good.INDIGO] = 1
        if state.current_role is Role.CAPTAIN:
            state.players[0].goods[Good.INDIGO] = 1
        actions = legal_actions(state, 0)
        expected_ids = {ActionCodec.encode(action) for action in actions}
        actual_ids = {
            action_id
            for action_id, is_legal in enumerate(ActionCodec.legal_action_mask(state))
            if is_legal
        }
        assert actual_ids == expected_ids


def test_explicit_pass_replays_with_the_same_hash_and_event() -> None:
    first = _builder_state()
    second = _builder_state()
    apply_action(first, PassOptionalAction())
    apply_action(second, PassOptionalAction())
    assert state_hash(first) == state_hash(second)
    assert event_to_dict(first.events[-1]) == event_to_dict(second.events[-1])
