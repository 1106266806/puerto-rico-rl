"""Stage F.9 official-rule micro-scenarios for high-risk rule clusters."""

from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    PassOptionalAction,
    ProduceGoods,
    ShipGoods,
    UseHacienda,
    UseHospice,
    UseUniversity,
)
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import (
    _clear_full_ships,
    apply_action,
    legal_actions,
    new_game,
)
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile


def _settler_state(kind: DecisionKind = DecisionKind.CHOOSE_PLANTATION_OR_QUARRY) -> GameState:
    state = new_game(seed=901, governor=0)
    state.current_role = Role.SETTLER
    state.phase = Phase.SETTLER
    state.phase_context = {"chooser": 0, "order": [0, 1, 2, 3], "cursor": 0}
    state.pending_decision = DecisionRequest(
        actor=0, kind=kind, round_index=1, role=Role.SETTLER
    )
    return state


def _builder_state() -> GameState:
    state = new_game(seed=902, governor=0)
    state.players[0].doubloons = 20
    state.current_role = Role.BUILDER
    state.phase = Phase.BUILDER
    state.phase_context = {"chooser": 0, "order": [0, 1, 2, 3], "cursor": 0}
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_BUILDING_OR_PASS,
        round_index=1,
        role=Role.BUILDER,
    )
    return state


def _captain_state() -> GameState:
    state = new_game(seed=903, governor=0)
    state.current_role = Role.CAPTAIN
    state.phase = Phase.CAPTAIN
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.CHOOSE_SHIPMENT, round_index=1, role=Role.CAPTAIN
    )
    return state


def _ship_ids(state: GameState) -> set[int]:
    return {
        action.ship_id
        for action in legal_actions(state, 0)
        if isinstance(action, ShipGoods)
    }


def _craftsman_state() -> GameState:
    state = new_game(seed=904, governor=0)
    state.current_role = Role.CRAFTSMAN
    state.phase = Phase.CRAFTSMAN
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "produced": {},
    }
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION,
        round_index=1,
        role=Role.CRAFTSMAN,
    )
    return state


# Hospice -----------------------------------------------------------------


def test_h1_staffed_hospice_applies_to_a_normal_plantation() -> None:
    state = _settler_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    plantation = state.face_up_plantations[0]

    apply_action(state, ChoosePlantation(plantation=plantation, market_index=0))

    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.HOSPICE_OPTION
    apply_action(state, UseHospice())
    assert state.players[0].plantations[-1].colonists == 1


def test_h2_unstaffed_hospice_does_not_apply_to_a_normal_plantation() -> None:
    state = _settler_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE))
    plantation = state.face_up_plantations[0]

    apply_action(state, ChoosePlantation(plantation=plantation, market_index=0))

    assert state.players[0].plantations[-1].colonists == 0
    assert state.pending_decision is not None
    assert state.pending_decision.kind is not DecisionKind.HOSPICE_OPTION


def test_h3_staffed_hospice_applies_to_a_quarry() -> None:
    state = _settler_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))

    apply_action(state, ChoosePlantation(take_quarry=True))

    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.HOSPICE_OPTION
    apply_action(state, UseHospice())
    assert state.players[0].quarries[-1].colonists == 1


def test_h4_hacienda_extra_tile_never_receives_hospice_colonist() -> None:
    state = _settler_state(DecisionKind.HACIENDA_OPTION)
    state.players[0].buildings.extend(
        [
            BuildingInstance(BuildingKind.HACIENDA, colonists=1),
            BuildingInstance(BuildingKind.HOSPICE, colonists=1),
        ]
    )

    apply_action(state, UseHacienda())
    extra_tile = state.players[0].plantations[-1]
    assert extra_tile.colonists == 0
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY

    plantation = state.face_up_plantations[0]
    apply_action(state, ChoosePlantation(plantation=plantation, market_index=0))
    pending = state.pending_decision
    assert pending is not None
    assert pending.kind is DecisionKind.HOSPICE_OPTION
    assert extra_tile.colonists == 0
    apply_action(state, UseHospice())
    assert extra_tile.colonists == 0
    assert state.players[0].plantations[-1].colonists == 1


def test_h5_hospice_uses_colonist_ship_when_supply_is_empty() -> None:
    state = _settler_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    state.colonist_supply = 0
    state.colonist_ship = 1

    apply_action(state, ChoosePlantation(market_index=0))
    apply_action(state, UseHospice())

    assert state.colonist_supply == 0
    assert state.colonist_ship == 0
    assert state.players[0].plantations[-1].colonists == 1


def test_h6_hospice_has_no_effect_without_a_colonist_source() -> None:
    state = _settler_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    state.colonist_supply = 0
    state.colonist_ship = 0

    apply_action(state, ChoosePlantation(market_index=0))

    assert state.players[0].plantations[-1].colonists == 0
    assert state.pending_decision is not None
    assert state.pending_decision.kind is not DecisionKind.HOSPICE_OPTION


# University ---------------------------------------------------------------


def test_u1_staffed_university_offers_one_colonist_for_a_new_building() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY, colonists=1))

    apply_action(state, BuildBuilding(BuildingKind.SMALL_MARKET))

    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.UNIVERSITY_OPTION
    apply_action(state, UseUniversity())
    assert state.players[0].buildings[-1].colonists == 1


def test_u2_unstaffed_university_does_not_offer_a_colonist() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY))

    apply_action(state, BuildBuilding(BuildingKind.SMALL_MARKET))

    assert state.players[0].buildings[-1].kind is BuildingKind.SMALL_MARKET
    assert state.players[0].buildings[-1].colonists == 0
    assert state.pending_decision is not None
    assert state.pending_decision.kind is not DecisionKind.UNIVERSITY_OPTION


def test_u3_multi_circle_building_receives_exactly_one_university_colonist() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY, colonists=1))

    apply_action(state, BuildBuilding(BuildingKind.LARGE_INDIGO_PLANT))
    apply_action(state, UseUniversity())

    new_building = state.players[0].buildings[-1]
    assert new_building.kind is BuildingKind.LARGE_INDIGO_PLANT
    assert new_building.colonist_slots == 3
    assert new_building.colonists == 1


def test_u4_new_university_cannot_self_activate() -> None:
    state = _builder_state()

    apply_action(state, BuildBuilding(BuildingKind.UNIVERSITY))

    assert state.players[0].buildings[-1].kind is BuildingKind.UNIVERSITY
    assert state.players[0].buildings[-1].colonists == 0
    assert state.pending_decision is not None
    assert state.pending_decision.kind is not DecisionKind.UNIVERSITY_OPTION


def test_u5_university_uses_colonist_ship_when_supply_is_empty() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY, colonists=1))
    state.colonist_supply = 0
    state.colonist_ship = 1

    apply_action(state, BuildBuilding(BuildingKind.SMALL_MARKET))
    apply_action(state, UseUniversity())

    assert state.colonist_supply == 0
    assert state.colonist_ship == 0
    assert state.players[0].buildings[-1].colonists == 1


# Captain ------------------------------------------------------------------


def _hide_middle_ship(state: GameState) -> None:
    state.cargo_ships[1].good = Good.INDIGO
    state.cargo_ships[1].load = state.cargo_ships[1].capacity


def test_canonical_5_6_7_empty_ships_with_6_corn_keeps_exact_max_load_set() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 6

    assert _ship_ids(state) == {1, 2}


def test_c1_six_goods_with_empty_5_and_7_ships_allows_only_7() -> None:
    state = _captain_state()
    _hide_middle_ship(state)
    state.players[0].goods[Good.CORN] = 6

    assert _ship_ids(state) == {2}


def test_c2_four_goods_with_empty_5_and_7_ships_allows_both() -> None:
    state = _captain_state()
    _hide_middle_ship(state)
    state.players[0].goods[Good.CORN] = 4

    assert _ship_ids(state) == {0, 2}


def test_c3_eight_goods_with_empty_5_and_7_ships_allows_only_7() -> None:
    state = _captain_state()
    _hide_middle_ship(state)
    state.players[0].goods[Good.CORN] = 8

    assert _ship_ids(state) == {2}


def test_c4_six_goods_with_empty_6_and_7_ships_allows_both() -> None:
    state = _captain_state()
    state.cargo_ships[0].good = Good.INDIGO
    state.cargo_ships[0].load = state.cargo_ships[0].capacity
    state.players[0].goods[Good.CORN] = 6

    assert _ship_ids(state) == {1, 2}


def test_c5_existing_good_must_continue_on_its_existing_ship() -> None:
    state = _captain_state()
    state.cargo_ships[0].good = Good.CORN
    state.cargo_ships[0].load = 2
    state.players[0].goods[Good.CORN] = 6

    assert _ship_ids(state) == {0}


def test_c6_a_good_type_cannot_be_split_across_multiple_physical_ships() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 12
    state.players[1].goods[Good.SUGAR] = 1

    assert _ship_ids(state) == {2}
    apply_action(state, ShipGoods(Good.CORN, ship_id=2))

    assert [ship.good for ship in state.cargo_ships].count(Good.CORN) == 1
    assert state.cargo_ships[2].load == 7


def test_c7_shipment_updates_capacity_and_leaves_full_ship_in_phase() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 6
    state.players[1].goods[Good.SUGAR] = 1

    apply_action(state, ShipGoods(Good.CORN, ship_id=1))

    ship = state.cargo_ships[1]
    assert ship.good is Good.CORN
    assert ship.load == ship.capacity == 6
    assert ship.remaining_capacity == 0
    assert state.players[0].goods[Good.CORN] == 0


def test_c8_captain_cannot_pass_when_a_legal_shipment_exists() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 1

    assert PassOptionalAction() not in legal_actions(state, 0)


def test_c9_clearing_full_ships_keeps_partial_ships_loaded() -> None:
    state = _captain_state()
    state.cargo_ships[0].good = Good.CORN
    state.cargo_ships[0].load = state.cargo_ships[0].capacity
    state.cargo_ships[1].good = Good.SUGAR
    state.cargo_ships[1].load = 2
    corn_supply_before = state.goods_supply[Good.CORN]
    sugar_supply_before = state.goods_supply[Good.SUGAR]

    _clear_full_ships(state)

    assert state.cargo_ships[0].good is None
    assert state.cargo_ships[0].load == 0
    assert state.goods_supply[Good.CORN] == corn_supply_before + 5
    assert state.cargo_ships[1].good is Good.SUGAR
    assert state.cargo_ships[1].load == 2
    assert state.goods_supply[Good.SUGAR] == sugar_supply_before


# Craftsman ---------------------------------------------------------------


def _add_occupied_indigo_engine(state: GameState, player_id: int) -> None:
    player = state.players[player_id]
    player.plantations.append(IslandTile(PlantationType.INDIGO, colonists=1))
    player.buildings.append(BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT, colonists=1))


def test_p1_later_normal_production_can_exhaust_the_choosers_corn_bonus() -> None:
    state = _craftsman_state()
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    state.players[1].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    state.goods_supply[Good.CORN] = 2

    apply_action(state, ProduceGoods())
    assert state.pending_decision is not None
    assert state.pending_decision.actor == 1
    assert state.pending_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION
    apply_action(state, ProduceGoods())

    assert state.goods_supply[Good.CORN] == 0
    assert state.players[0].goods[Good.CORN] == 1
    assert state.players[1].goods[Good.CORN] == 1
    assert state.current_role is None


def test_p2_remaining_indigo_is_legal_only_after_all_normal_production() -> None:
    state = _craftsman_state()
    _add_occupied_indigo_engine(state, 0)
    state.goods_supply[Good.INDIGO] = 2

    apply_action(state, ProduceGoods())

    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD
    assert set(legal_actions(state, 0)) == {
        ChooseCraftsmanBonusGood(Good.INDIGO),
        PassOptionalAction(),
    }


def test_p3_multiple_produced_types_keep_only_supply_available_bonus_type() -> None:
    state = _craftsman_state()
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    _add_occupied_indigo_engine(state, 0)
    _add_occupied_indigo_engine(state, 1)
    state.goods_supply[Good.CORN] = 2
    state.goods_supply[Good.INDIGO] = 2

    apply_action(state, ProduceGoods())
    assert state.pending_decision is not None
    assert state.pending_decision.actor == 1
    apply_action(state, ProduceGoods())

    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD
    assert set(legal_actions(state, 0)) == {
        ChooseCraftsmanBonusGood(Good.CORN),
        PassOptionalAction(),
    }


def test_p4_choosers_own_production_consumes_last_barrel_before_privilege() -> None:
    state = _craftsman_state()
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    state.goods_supply[Good.CORN] = 1

    apply_action(state, ProduceGoods())

    assert state.goods_supply[Good.CORN] == 0
    assert state.current_role is None
    assert state.players[0].goods[Good.CORN] == 1


def test_p5_later_player_supply_change_is_reflected_in_final_bonus_set() -> None:
    state = _craftsman_state()
    _add_occupied_indigo_engine(state, 0)
    _add_occupied_indigo_engine(state, 1)
    state.goods_supply[Good.INDIGO] = 3

    apply_action(state, ProduceGoods())
    assert state.pending_decision is not None
    assert state.pending_decision.actor == 1
    apply_action(state, ProduceGoods())

    assert state.goods_supply[Good.INDIGO] == 1
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD
    assert ChooseCraftsmanBonusGood(Good.INDIGO) in legal_actions(state, 0)


def test_p6_craftsman_bonus_is_optional_and_consumes_supply_only_when_used() -> None:
    state = _craftsman_state()
    state.players[0].plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    state.goods_supply[Good.CORN] = 2

    apply_action(state, ProduceGoods())
    supply_before_pass = state.goods_supply[Good.CORN]
    assert PassOptionalAction() in legal_actions(state, 0)
    apply_action(state, PassOptionalAction())

    assert state.goods_supply[Good.CORN] == supply_before_pass
    assert state.players[0].goods[Good.CORN] == 1
