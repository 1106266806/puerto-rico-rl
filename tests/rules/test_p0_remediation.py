from collections import Counter

from puerto_rico.core.actions import (
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ShipGoods,
)
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.model import BuildingInstance
from puerto_rico.rl.action_codec import ActionCodec


def _finish_settler_with_passes(state):
    apply_action(state, ChooseRole(Role.SETTLER))
    for _ in range(4):
        decision = state.pending_decision
        assert decision is not None
        assert decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY
        apply_action(state, PassOptionalAction())


def test_mayor_privilege_comes_from_general_supply() -> None:
    state = new_game(seed=704, governor=0)
    apply_action(state, ChooseRole(Role.MAYOR))

    assert state.colonist_supply == 74
    assert state.colonist_ship == 0
    assert state.phase_context["mayor_received"] == {0: 2, 1: 1, 2: 1, 3: 1}


def test_mayor_privilege_does_not_reduce_colonist_ship() -> None:
    state = new_game(seed=705, governor=0)
    state.colonist_ship = 5
    apply_action(state, ChooseRole(Role.MAYOR))

    assert state.colonist_supply == 74
    assert sum(state.phase_context["mayor_received"].values()) == 6
    assert state.phase_context["mayor_received"][0] == 3
    assert {
        seat: state.phase_context["mayor_received"][seat] for seat in (1, 2, 3)
    } == {1: 1, 2: 1, 3: 1}


def test_mayor_distribution_starts_with_mayor_after_privilege() -> None:
    state = new_game(seed=706, governor=0)
    state.colonist_ship = 1
    apply_action(state, ChooseRole(Role.MAYOR))

    assert state.phase_context["mayor_received"] == {0: 2, 1: 0, 2: 0, 3: 0}


def test_mayor_colonist_conservation() -> None:
    state = new_game(seed=707, governor=0)
    before = state.colonist_supply + state.total_colonists_in_play
    apply_action(state, ChooseRole(Role.MAYOR))
    received = state.phase_context["mayor_received"]

    assert state.colonist_supply + sum(received.values()) == before


def test_mayor_supply_boundary_skips_privilege_without_taking_from_ship() -> None:
    state = new_game(seed=708, governor=0)
    state.colonist_supply = 0
    state.colonist_ship = 4
    apply_action(state, ChooseRole(Role.MAYOR))

    assert state.colonist_supply == 0
    assert state.phase_context["mayor_received"] == {0: 1, 1: 1, 2: 1, 3: 1}


def test_settler_discards_all_unselected_face_up_tiles_at_phase_end() -> None:
    state = new_game(seed=703, governor=0)
    before_market = tuple(state.face_up_plantations)
    before_deck_size = len(state.plantation_deck)

    _finish_settler_with_passes(state)

    assert state.plantation_discard == list(before_market)
    assert len(state.face_up_plantations) == 5
    assert len(state.plantation_deck) == before_deck_size - 5


def test_settler_does_not_replace_market_until_phase_end() -> None:
    state = new_game(seed=713, governor=0)
    before_deck_size = len(state.plantation_deck)
    plantation = state.face_up_plantations[0]

    apply_action(state, ChooseRole(Role.SETTLER))
    apply_action(
        state,
        ChoosePlantation(plantation=plantation, market_index=0),
    )

    assert len(state.face_up_plantations) == 4
    assert len(state.plantation_deck) == before_deck_size


def test_settler_pass_does_not_preserve_market_for_next_round() -> None:
    state = new_game(seed=709, governor=0)
    before_market = Counter(state.face_up_plantations)

    _finish_settler_with_passes(state)

    assert Counter(state.plantation_discard) == before_market
    assert Counter(state.face_up_plantations) != before_market


def test_settler_market_cleanup_preserves_tile_conservation() -> None:
    state = new_game(seed=710, governor=0)
    before = Counter(state.face_up_plantations + state.plantation_deck + state.plantation_discard)

    _finish_settler_with_passes(state)

    after = Counter(state.face_up_plantations + state.plantation_deck + state.plantation_discard)
    assert after == before


def test_settler_reshuffles_discard_when_draw_pile_is_insufficient() -> None:
    state = new_game(seed=711, governor=0)
    state.face_up_plantations = [
        PlantationType.CORN,
        PlantationType.INDIGO,
        PlantationType.SUGAR,
        PlantationType.TOBACCO,
        PlantationType.COFFEE,
    ]
    state.plantation_deck = [PlantationType.CORN, PlantationType.SUGAR]
    state.plantation_discard = []
    before = Counter(state.face_up_plantations + state.plantation_deck)

    _finish_settler_with_passes(state)

    assert len(state.face_up_plantations) == 5
    assert not state.plantation_discard
    assert Counter(state.face_up_plantations + state.plantation_deck) == before


def test_settler_hacienda_path_still_cleans_market() -> None:
    state = new_game(seed=712, governor=0)
    before_market = Counter(state.face_up_plantations)
    state.players[0].buildings.append(BuildingInstance(BuildingKind.HACIENDA, colonists=1))
    apply_action(state, ChooseRole(Role.SETTLER))
    assert state.pending_decision is not None
    assert state.pending_decision.kind is DecisionKind.HACIENDA_OPTION
    apply_action(state, PassOptionalAction())
    assert state.pending_decision is not None
    apply_action(state, PassOptionalAction())
    for _ in range(3):
        apply_action(state, PassOptionalAction())

    assert Counter(state.plantation_discard) == before_market
    assert len(state.face_up_plantations) == 5


def _captain_state():
    state = new_game(seed=701, governor=0)
    state.current_role = Role.CAPTAIN
    state.phase = Phase.CAPTAIN
    state.phase_context = {
        "chooser": 0,
        "order": [0, 1, 2, 3],
        "cursor": 0,
        "captain_privilege_used": False,
    }
    state.pending_decision = DecisionRequest(
        actor=0,
        kind=DecisionKind.CHOOSE_SHIPMENT,
        round_index=1,
        role=Role.CAPTAIN,
    )
    return state


def _ship_ids(state) -> set[int]:
    return {
        action.ship_id
        for action in legal_actions(state, 0)
        if isinstance(action, ShipGoods)
    }


def test_captain_allows_all_ships_tied_for_max_load() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 2

    assert _ship_ids(state) == {0, 1, 2}


def test_captain_does_not_equate_max_load_with_max_ship_capacity() -> None:
    state = _captain_state()
    state.players[0].goods[Good.SUGAR] = 6
    state.cargo_ships[1].good = Good.CORN
    state.cargo_ships[1].load = state.cargo_ships[1].capacity

    assert _ship_ids(state) == {2}


def test_captain_requires_unique_max_load_ship() -> None:
    state = _captain_state()
    state.players[0].goods[Good.SUGAR] = 8

    assert _ship_ids(state) == {2}


def test_captain_partial_ship_max_load_rule() -> None:
    state = _captain_state()
    state.cargo_ships[0].good = Good.INDIGO
    state.cargo_ships[0].load = 3
    state.players[0].goods[Good.INDIGO] = 4

    assert _ship_ids(state) == {0}


def test_captain_ship_choice_engine_mask_equivalence() -> None:
    state = _captain_state()
    state.players[0].goods[Good.CORN] = 2
    expected = {ActionCodec.encode(action) for action in legal_actions(state, 0)}
    actual = {
        action_id
        for action_id, is_legal in enumerate(ActionCodec.legal_action_mask(state))
        if is_legal
    }

    assert actual == expected
    assert {ActionCodec.decode(action_id, state) for action_id in actual} == set(
        legal_actions(state, 0)
    )
