from puerto_rico.core.actions import PassOptionalAction, ShipGoods, SubmitStoragePlan, UseWharf
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, Role
from puerto_rico.core.model import BuildingInstance


def _captain_state() -> object:
    state = new_game(seed=13, governor=0)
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


def test_empty_ship_selection_keeps_all_ships_tied_for_maximum_load() -> None:
    state = _captain_state()
    state.players[0].goods[Good.INDIGO] = 5
    actions = [action for action in legal_actions(state, 0) if isinstance(action, ShipGoods)]
    assert set(actions) == {
        ShipGoods(Good.INDIGO, ship_id=0),
        ShipGoods(Good.INDIGO, ship_id=1),
        ShipGoods(Good.INDIGO, ship_id=2),
    }


def test_one_good_type_cannot_be_split_across_physical_ships() -> None:
    state = _captain_state()
    state.players[0].goods[Good.INDIGO] = 12
    apply_action(state, ShipGoods(Good.INDIGO, ship_id=2))
    # The remaining indigo cannot choose another empty ship. It must wait for
    # a later phase / Wharf; the engine never creates a duplicate cargo type.
    assert [ship.good for ship in state.cargo_ships].count(Good.INDIGO) == 1


def test_wharf_returns_goods_to_supply_and_can_ship_when_physical_ships_cannot() -> None:
    state = _captain_state()
    state.players[0].buildings.append(BuildingInstance(BuildingKind.WHARF, colonists=1))
    state.players[0].goods[Good.INDIGO] = 3
    for ship, good in zip(state.cargo_ships, (Good.CORN, Good.SUGAR, Good.TOBACCO), strict=True):
        ship.good = good
        ship.load = ship.capacity
    supply_before = state.goods_supply[Good.INDIGO]
    assert UseWharf(Good.INDIGO) in legal_actions(state, 0)
    assert PassOptionalAction() not in legal_actions(state, 0)
    apply_action(state, UseWharf(Good.INDIGO))
    assert state.goods_supply[Good.INDIGO] == supply_before + 3
    assert state.players[0].secret_vp >= 3


def test_storage_plan_respects_small_warehouse_bulk_rule() -> None:
    state = _captain_state()
    state.current_actor = 0
    state.players[0].buildings.append(BuildingInstance(BuildingKind.SMALL_WAREHOUSE, colonists=1))
    state.players[0].goods[Good.INDIGO] = 3
    state.players[0].goods[Good.SUGAR] = 2
    state.pending_decision = DecisionRequest(
        actor=0, kind=DecisionKind.STORAGE_PLAN, round_index=1, role=Role.CAPTAIN
    )
    state.phase_context["storage_order"] = [0, 1, 2, 3]
    state.phase_context["storage_cursor"] = 0
    apply_action(
        state,
        SubmitStoragePlan(goods_by_type=((Good.INDIGO, 3), (Good.SUGAR, 1))),
    )
    assert state.players[0].goods[Good.INDIGO] == 3
    assert state.players[0].goods[Good.SUGAR] == 1
