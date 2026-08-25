"""Golden replays for each supported end-condition trigger."""

from copy import deepcopy

from puerto_rico.core.actions import BuildBuilding, ShipGoods
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, Role
from puerto_rico.core.events import GameEnded, GameEndTriggered
from puerto_rico.core.model import BuildingInstance, GameState
from puerto_rico.core.replay import Replay, state_hash


def _fourth_role_fixture(role: Role) -> GameState:
    state = new_game(seed=970, governor=0)
    state.current_role = role
    state.phase = {
        Role.MAYOR: Phase.MAYOR,
        Role.BUILDER: Phase.BUILDER,
        Role.CAPTAIN: Phase.CAPTAIN,
    }[role]
    state.selected_roles = [Role.SETTLER, Role.BUILDER, Role.CRAFTSMAN, role]
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    return state


def _run_and_replay(
    fixture: GameState,
    prefix: tuple[object, ...] = (),
) -> tuple[GameState, tuple[object, ...]]:
    """Run a fixture and replay its semantic actions from the same checkpoint."""

    state = deepcopy(fixture)
    actions: list[object] = []
    for action in prefix:
        apply_action(state, action)  # type: ignore[arg-type]
        actions.append(action)
    while not state.game_over:
        assert state.current_actor is not None
        available = legal_actions(state, state.current_actor)
        assert available
        action = available[0]
        apply_action(state, action)
        actions.append(action)
        assert len(actions) < 100

    replayed = deepcopy(fixture)
    for action in actions:
        apply_action(replayed, action)  # type: ignore[arg-type]
    assert state_hash(replayed) == state_hash(state)
    replay = Replay.from_state(state, actions)  # type: ignore[arg-type]
    assert replay.state_hash == state_hash(state)
    assert replay.to_dict()["ranking_groups"] == [list(group) for group in state.ranking_groups]
    return state, tuple(actions)


def test_mayor_colonist_shortage_end_condition_replays() -> None:
    state = _fourth_role_fixture(Role.MAYOR)
    state.colonist_supply = 0
    state.colonist_ship = 4
    state.phase_context["mayor_received"] = {seat: 0 for seat in range(4)}
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.COLONIST_ALLOCATION,
        round_index=state.round_index,
        role=Role.MAYOR,
        context={"received": 0, "targets": (("san_juan", 10**9),)},
    )
    state.current_actor = 0

    final, actions = _run_and_replay(state)

    assert len(actions) == 4
    assert "colonist_ship_refill_shortage" in final.triggered_end_conditions
    assert isinstance(final.events[-2], GameEndTriggered)
    assert isinstance(final.events[-1], GameEnded)
    assert final.game_over


def test_builder_twelfth_city_space_end_condition_replays() -> None:
    state = _fourth_role_fixture(Role.BUILDER)
    prior_buildings = [
        BuildingKind.SMALL_MARKET,
        BuildingKind.HACIENDA,
        BuildingKind.CONSTRUCTION_HUT,
        BuildingKind.SMALL_WAREHOUSE,
        BuildingKind.HOSPICE,
        BuildingKind.OFFICE,
        BuildingKind.LARGE_MARKET,
        BuildingKind.LARGE_WAREHOUSE,
        BuildingKind.FACTORY,
        BuildingKind.LARGE_INDIGO_PLANT,
    ]
    player = state.players[0]
    player.doubloons = 100
    player.buildings = [BuildingInstance(kind) for kind in prior_buildings]
    for kind in prior_buildings:
        state.building_supply[kind] -= 1
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_BUILDING_OR_PASS,
        round_index=state.round_index,
        role=Role.BUILDER,
    )
    state.current_actor = 0

    final, actions = _run_and_replay(state, (BuildBuilding(BuildingKind.GUILD_HALL),))

    assert actions[0] == BuildBuilding(BuildingKind.GUILD_HALL)
    assert player.city_spaces_used == 10
    assert final.players[0].city_spaces_used == 12
    assert "twelfth_city_space" in final.triggered_end_conditions
    assert isinstance(final.events[-1], GameEnded)


def test_vp_supply_exhaustion_end_condition_replays() -> None:
    state = _fourth_role_fixture(Role.CAPTAIN)
    state.vp_supply = 1
    player = state.players[0]
    player.goods[Good.INDIGO] = 1
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_SHIPMENT,
        round_index=state.round_index,
        role=Role.CAPTAIN,
    )
    state.current_actor = 0

    final, actions = _run_and_replay(state, (ShipGoods(Good.INDIGO, 0),))

    assert actions[0] == ShipGoods(Good.INDIGO, 0)
    assert "vp_supply_exhausted" in final.triggered_end_conditions
    assert final.vp_supply == 0
    assert isinstance(final.events[-1], GameEnded)
