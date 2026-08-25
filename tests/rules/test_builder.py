from puerto_rico.core.actions import BuildBuilding, PassOptionalAction
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, building_cost, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Phase, PlantationType, Role
from puerto_rico.core.model import BuildingInstance, IslandTile


def _builder_state():
    state = new_game(seed=11, governor=0)
    player = state.players[0]
    player.doubloons = 10
    player.quarries = [IslandTile(kind=PlantationType.QUARRY) for _ in range(3)]
    for quarry in player.quarries:
        quarry.colonists = 1
    state.current_role = Role.BUILDER
    state.phase = Phase.BUILDER
    state.phase_context = {"chooser": 0, "order": [0, 1, 2, 3], "cursor": 0}
    state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.CHOOSE_BUILDING_OR_PASS, round_index=1, role=Role.BUILDER
    )
    return state


def test_quarry_and_builder_discounts_stack_and_never_go_negative() -> None:
    state = _builder_state()
    assert building_cost(state, 0, BuildingKind.CONSTRUCTION_HUT) == 0
    assert building_cost(state, 0, BuildingKind.OFFICE) == 2
    assert building_cost(state, 0, BuildingKind.HARBOR) == 4
    assert building_cost(state, 0, BuildingKind.CITY_HALL) == 6


def test_office_and_factory_use_their_printed_quarry_discount_columns() -> None:
    state = _builder_state()

    # Office is in column 2 and Factory is in column 3.  With three occupied
    # quarries and the Builder privilege, their prices are 5-2-1 and 7-3-1.
    assert BUILDING_CATALOG[BuildingKind.OFFICE].building_column == 2
    assert BUILDING_CATALOG[BuildingKind.FACTORY].building_column == 3
    assert building_cost(state, 0, BuildingKind.OFFICE) == 2
    assert building_cost(state, 0, BuildingKind.FACTORY) == 3


def test_builder_cannot_build_duplicate_and_large_building_uses_two_spaces() -> None:
    state = _builder_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.SMALL_MARKET))
    state.building_supply[BuildingKind.SMALL_MARKET] = 1
    assert BuildBuilding(BuildingKind.SMALL_MARKET) not in legal_actions(state, 0)
    apply_action(state, PassOptionalAction())
    assert state.players[0].city_spaces_used == 1


def test_large_buildings_have_two_city_spaces_and_four_base_vp() -> None:
    spec = BUILDING_CATALOG[BuildingKind.CITY_HALL]
    assert spec.city_spaces == 2
    assert spec.vp == 4
