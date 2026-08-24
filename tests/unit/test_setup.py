from puerto_rico.core.catalog import FOUR_PLAYER_ROLES, FOUR_PLAYER_SETUP
from puerto_rico.core.engine import new_game
from puerto_rico.core.enums import DecisionKind, Phase, PlantationType


def test_four_player_setup_anchors() -> None:
    state = new_game(seed=42, governor=0)

    assert len(state.players) == 4
    assert [player.doubloons for player in state.players] == [3, 3, 3, 3]
    assert [player.plantation_types for player in state.players] == [
        (PlantationType.INDIGO,),
        (PlantationType.INDIGO,),
        (PlantationType.CORN,),
        (PlantationType.CORN,),
    ]
    assert state.vp_supply == 100
    assert state.colonist_supply == 75
    assert state.colonist_ship == 4
    assert state.quarry_supply == 8
    assert [ship.capacity for ship in state.cargo_ships] == [5, 6, 7]
    assert len(state.face_up_plantations) == 5
    assert len(state.plantation_deck) == 41
    assert state.role_cards == FOUR_PLAYER_ROLES
    assert state.available_roles == set(FOUR_PLAYER_ROLES)
    assert state.role_bonuses == {role: 0 for role in FOUR_PLAYER_ROLES}


def test_governor_relative_starting_plantations_rotate() -> None:
    state = new_game(seed=42, governor=2)
    assert state.governor == 2
    assert state.players[2].plantation_types == (PlantationType.INDIGO,)
    assert state.players[3].plantation_types == (PlantationType.INDIGO,)
    assert state.players[0].plantation_types == (PlantationType.CORN,)
    assert state.players[1].plantation_types == (PlantationType.CORN,)


def test_initial_decision_is_governor_role_choice() -> None:
    state = new_game(seed=42, governor=3)
    decision = state.pending_decision
    assert state.phase is Phase.ROLE_SELECTION
    assert decision.actor == 3
    assert decision.kind is DecisionKind.CHOOSE_ROLE
    assert decision.round_index == 1
    assert FOUR_PLAYER_SETUP.player_count == 4
