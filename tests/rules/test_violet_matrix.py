"""Independent rule-evidence matrix for every violet building."""

from puerto_rico.core.actions import (
    BuildBuilding,
    ChoosePlantation,
    ChooseRole,
    SellGood,
    ShipGoods,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import (
    _produce_player,
    _warehouse_bulk_limit,
    apply_action,
    legal_actions,
    new_game,
)
from puerto_rico.core.enums import (
    BuildingCategory,
    BuildingKind,
    DecisionKind,
    Good,
    Phase,
    PlantationType,
    Role,
)
from puerto_rico.core.events import VictoryPointsEarned
from puerto_rico.core.model import BuildingInstance, IslandTile
from puerto_rico.core.scoring import large_building_bonus, score_player

SMALL_VIOLET = (
    BuildingKind.SMALL_MARKET,
    BuildingKind.HACIENDA,
    BuildingKind.CONSTRUCTION_HUT,
    BuildingKind.SMALL_WAREHOUSE,
    BuildingKind.HOSPICE,
    BuildingKind.OFFICE,
    BuildingKind.LARGE_MARKET,
    BuildingKind.LARGE_WAREHOUSE,
    BuildingKind.FACTORY,
    BuildingKind.UNIVERSITY,
    BuildingKind.HARBOR,
    BuildingKind.WHARF,
)
LARGE_VIOLET = (
    BuildingKind.GUILD_HALL,
    BuildingKind.RESIDENCE,
    BuildingKind.FORTRESS,
    BuildingKind.CUSTOMS_HOUSE,
    BuildingKind.CITY_HALL,
)


def test_all_violet_buildings_have_independent_catalog_entries() -> None:
    assert set(SMALL_VIOLET) | set(LARGE_VIOLET) == {
        kind
        for kind, spec in BUILDING_CATALOG.items()
        if spec.category is not BuildingCategory.PRODUCTION
    }
    assert all(BUILDING_CATALOG[kind].quantity == 2 for kind in SMALL_VIOLET)
    assert all(BUILDING_CATALOG[kind].quantity == 1 for kind in LARGE_VIOLET)
    assert all(BUILDING_CATALOG[kind].colonist_slots == 1 for kind in SMALL_VIOLET + LARGE_VIOLET)
    assert all(BUILDING_CATALOG[kind].city_spaces == 1 for kind in SMALL_VIOLET)
    assert all(BUILDING_CATALOG[kind].city_spaces == 2 for kind in LARGE_VIOLET)


def _trader_state(buildings: list[BuildingKind]) -> object:
    state = new_game(seed=931, governor=0)
    player = state.players[0]
    player.goods[Good.CORN] = 1
    player.buildings.extend(BuildingInstance(kind, colonists=1) for kind in buildings)
    state.current_role = Role.TRADER
    state.phase = Phase.TRADER
    state.phase_context = {"chooser": 1, "order": [0, 1, 2, 3], "cursor": 0}
    state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.CHOOSE_GOOD_OR_PASS, round_index=1, role=Role.TRADER
    )
    return state


def test_market_and_office_occupied_trader_interactions() -> None:
    base = _trader_state([])
    small = _trader_state([BuildingKind.SMALL_MARKET])
    large = _trader_state([BuildingKind.LARGE_MARKET])
    both = _trader_state([BuildingKind.SMALL_MARKET, BuildingKind.LARGE_MARKET])
    office = _trader_state([BuildingKind.OFFICE])
    base.trading_house.append(Good.CORN)  # type: ignore[union-attr]
    assert SellGood(Good.CORN) not in legal_actions(base, 0)
    assert SellGood(Good.CORN) in legal_actions(office, 0)
    for state, expected in ((small, 1), (large, 2), (both, 3)):
        before = state.players[0].doubloons
        apply_action(state, SellGood(Good.CORN))
        assert state.players[0].doubloons - before == expected


def test_hacienda_and_construction_hut_are_occupied_settler_privileges() -> None:
    hacienda = new_game(seed=932, governor=0)
    hacienda.players[0].buildings.append(BuildingInstance(BuildingKind.HACIENDA, colonists=1))
    apply_action(hacienda, ChooseRole(Role.SETTLER))
    assert hacienda.pending_decision is not None
    assert hacienda.pending_decision.kind is DecisionKind.HACIENDA_OPTION

    construction = new_game(seed=933, governor=0)
    construction.players[0].buildings.append(
        BuildingInstance(BuildingKind.CONSTRUCTION_HUT, colonists=1)
    )
    construction.current_role = Role.SETTLER
    construction.phase = Phase.SETTLER
    construction.phase_context = {"chooser": 1, "order": [0, 1, 2, 3], "cursor": 0}
    construction.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_PLANTATION_OR_QUARRY,
        round_index=1,
        role=Role.SETTLER,
    )
    assert ChoosePlantation(take_quarry=True) in legal_actions(construction, 0)


def test_hospice_and_university_open_occupied_optional_decisions() -> None:
    hospice = new_game(seed=934, governor=0)
    hospice.players[0].buildings.append(BuildingInstance(BuildingKind.HOSPICE, colonists=1))
    hospice.current_role = Role.SETTLER
    hospice.phase = Phase.SETTLER
    hospice.phase_context = {"chooser": 0, "order": [0, 1, 2, 3], "cursor": 0}
    hospice.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_PLANTATION_OR_QUARRY,
        round_index=1,
        role=Role.SETTLER,
    )
    apply_action(hospice, ChoosePlantation(market_index=0))
    assert hospice.pending_decision is not None
    assert hospice.pending_decision.kind is DecisionKind.HOSPICE_OPTION

    university = new_game(seed=935, governor=0)
    university.players[0].doubloons = 20
    university.players[0].buildings.append(BuildingInstance(BuildingKind.UNIVERSITY, colonists=1))
    university.current_role = Role.BUILDER
    university.phase = Phase.BUILDER
    university.phase_context = {"chooser": 1, "order": [0, 1, 2, 3], "cursor": 0}
    university.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_BUILDING_OR_PASS,
        round_index=1,
        role=Role.BUILDER,
    )
    apply_action(university, BuildBuilding(BuildingKind.SMALL_MARKET))
    assert university.pending_decision is not None
    assert university.pending_decision.kind is DecisionKind.UNIVERSITY_OPTION


def test_warehouse_factory_harbor_and_wharf_boundaries() -> None:
    state = new_game(seed=936, governor=0)
    player = state.players[0]
    assert _warehouse_bulk_limit(player) == 0
    player.buildings.append(BuildingInstance(BuildingKind.SMALL_WAREHOUSE, colonists=1))
    assert _warehouse_bulk_limit(player) == 1
    player.buildings.append(BuildingInstance(BuildingKind.LARGE_WAREHOUSE, colonists=1))
    assert _warehouse_bulk_limit(player) == 3

    factory = new_game(seed=937, governor=0)
    factory_player = factory.players[0]
    factory_player.plantations[0].colonists = 1
    factory_player.plantations.append(IslandTile(PlantationType.CORN, colonists=1))
    factory_player.buildings.extend(
        [
            BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT, colonists=1),
            BuildingInstance(BuildingKind.FACTORY, colonists=1),
        ]
    )
    before_money = factory_player.doubloons
    produced = _produce_player(factory, 0)
    assert set(produced) == {Good.CORN, Good.INDIGO}
    assert factory_player.doubloons == before_money + 1

    captain = new_game(seed=938, governor=0)
    captain.current_role = Role.CAPTAIN
    captain.phase = Phase.CAPTAIN
    captain.phase_context = {
        "chooser": 1,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    captain.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.CHOOSE_SHIPMENT, round_index=1, role=Role.CAPTAIN
    )
    captain.players[0].goods[Good.INDIGO] = 1
    captain.players[0].buildings.extend(
        [
            BuildingInstance(BuildingKind.HARBOR, colonists=1),
            BuildingInstance(BuildingKind.WHARF, colonists=1),
        ]
    )
    transition = apply_action(captain, ShipGoods(Good.INDIGO, 2))
    vp_events = [event for event in transition.events if isinstance(event, VictoryPointsEarned)]
    assert vp_events[-1].amount == 2


def test_five_large_buildings_have_precise_occupied_scoring() -> None:
    guild = new_game(seed=939, governor=0).players[0]
    guild.buildings.extend(
        [
            BuildingInstance(BuildingKind.GUILD_HALL, colonists=1),
            BuildingInstance(BuildingKind.SMALL_INDIGO_PLANT),
            BuildingInstance(BuildingKind.LARGE_INDIGO_PLANT),
            BuildingInstance(BuildingKind.COFFEE_ROASTER),
        ]
    )
    assert large_building_bonus(guild) == 5
    assert score_player(guild) == 4 + 1 + 2 + 3 + 5

    residence = new_game(seed=940, governor=0).players[0]
    residence.buildings.append(BuildingInstance(BuildingKind.RESIDENCE, colonists=1))
    for expected, spaces in ((4, 1), (5, 10), (6, 11), (7, 12)):
        residence.plantations = [IslandTile(PlantationType.CORN) for _ in range(spaces)]
        residence.quarries.clear()
        assert large_building_bonus(residence) == expected

    fortress = new_game(seed=941, governor=0).players[0]
    fortress.buildings.append(BuildingInstance(BuildingKind.FORTRESS, colonists=1))
    # The occupied Fortress itself contributes one colonist, so use 17 in
    # San Juan for an exact eighteen-colonist / six-point scenario.
    fortress.san_juan_colonists = 17
    assert large_building_bonus(fortress) == 6

    customs = new_game(seed=942, governor=0).players[0]
    customs.buildings.append(BuildingInstance(BuildingKind.CUSTOMS_HOUSE, colonists=1))
    customs.vp_chips_acquired = 23
    assert large_building_bonus(customs) == 5

    city_hall = new_game(seed=943, governor=0).players[0]
    city_hall.buildings.extend(
        [BuildingInstance(BuildingKind.CITY_HALL, colonists=1)]
        + [BuildingInstance(kind) for kind in SMALL_VIOLET[:6]]
    )
    assert large_building_bonus(city_hall) == 7


def test_unoccupied_large_buildings_only_score_printed_vp() -> None:
    for kind in LARGE_VIOLET:
        player = new_game(seed=944, governor=0).players[0]
        player.buildings.append(BuildingInstance(kind))
        assert large_building_bonus(player) == 0
        assert score_player(player) == BUILDING_CATALOG[kind].vp
