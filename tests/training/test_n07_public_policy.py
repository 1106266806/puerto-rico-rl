"""Short public decision roots that exercise all eight N07 feature slots."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from scripts.n07_public_policy import FEATURE_COUNT, public_action_features, select_public_action

from puerto_rico.core.actions import BuildBuilding, ChooseRole, PassOptionalAction, SellGood
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, building_cost, new_game
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.core.events import GameEndTriggered
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

PASS = ActionCodec.encode(PassOptionalAction())
ZERO = (0.0,) * FEATURE_COUNT


def _root(state: GameState) -> tuple[DecisionRequest, tuple[bool, ...], dict[str, Any]]:
    decision = state.pending_decision
    assert decision is not None
    return decision, ActionCodec.legal_action_mask(state), observe(state, decision.actor)


def _features(state: GameState) -> dict[int, tuple[float, ...]]:
    decision, mask, public = _root(state)
    result = public_action_features(public, decision, mask)
    assert set(result) == {idx for idx, allowed in enumerate(mask) if allowed}
    return result


def _role(role: Role) -> int:
    return ActionCodec.encode(ChooseRole(role))


def _build(kind: BuildingKind) -> int:
    return ActionCodec.encode(BuildBuilding(kind))


def test_role_features_follow_sequential_supply_optional_bonus_and_wharf() -> None:
    state = new_game(seed=2, governor=2)
    focal, clockwise = state.players[2], state.players[3]
    for player in state.players:
        player.plantations.clear()
    focal.plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(2)] + [
        IslandTile(PlantationType.SUGAR, 1)
    ]
    clockwise.plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    focal.buildings = [
        BuildingInstance(BuildingKind.SMALL_SUGAR_MILL, 1),
        BuildingInstance(BuildingKind.WHARF, 1),
    ]
    focal.goods[Good.TOBACCO], clockwise.goods[Good.COFFEE] = 8, 7
    first = state.cargo_ships[0]
    first.good, first.load = Good.TOBACCO, first.capacity
    state.goods_supply.update({Good.CORN: 4, Good.SUGAR: 2})
    state.role_bonuses[Role.MAYOR] = 4

    rows = _features(state)
    assert rows[_role(Role.CRAFTSMAN)] == (2 / 3, 0.0, 0.0, *ZERO[3:])
    assert rows[_role(Role.CAPTAIN)] == (0.0, 1 / 3, 0.0, *ZERO[3:])
    assert rows[_role(Role.PROSPECTOR)][2] == 1 / 3
    assert rows[_role(Role.MAYOR)][2] == 1.0
    assert rows[_role(Role.TRADER)] == ZERO

    focal.buildings[1].colonists = 0
    clockwise.buildings.append(BuildingInstance(BuildingKind.WHARF, 1))
    focal.plantations.clear()
    state.goods_supply[Good.CORN] = 4
    rows = _features(state)
    assert rows[_role(Role.CAPTAIN)][1] == -1.0
    assert rows[_role(Role.CRAFTSMAN)][0] == -1.0


def test_build_features_use_actual_price_and_printed_existing_capacity() -> None:
    state = new_game(seed=2, governor=0)
    player = state.players[0]
    player.doubloons = 12
    player.plantations = [IslandTile(PlantationType.SUGAR, 0), IslandTile(PlantationType.SUGAR, 0)]
    player.quarries = [IslandTile(PlantationType.QUARRY, 1), IslandTile(PlantationType.QUARRY, 0)]
    player.buildings = [BuildingInstance(BuildingKind.SMALL_SUGAR_MILL, 0)]
    apply_action(state, ChooseRole(Role.BUILDER))
    rows = _features(state)
    assert rows[PASS] == ZERO
    for action_id, features in rows.items():
        action = ActionCodec.decode(action_id)
        if isinstance(action, BuildBuilding):
            assert features[3] == BUILDING_CATALOG[action.building].vp / 4
            assert features[4] == building_cost(state, 0, action.building) / player.doubloons
    assert rows[_build(BuildingKind.LARGE_SUGAR_MILL)][5] == 1.0
    assert rows[_build(BuildingKind.LARGE_INDIGO_PLANT)][5] == -1.0
    player.plantations.pop()
    assert _features(state)[_build(BuildingKind.LARGE_SUGAR_MILL)][5] == 0.0

    no_cash = new_game(seed=2, governor=0)
    no_cash.players[0].doubloons = 0
    apply_action(no_cash, ChooseRole(Role.BUILDER))
    assert _features(no_cash)[_build(BuildingKind.SMALL_MARKET)][4] == 0.0


def test_five_large_violet_bonus_slots_use_exact_current_owned_assets() -> None:
    state = new_game(seed=2, governor=0)
    player = state.players[0]
    player.doubloons = 20
    player.san_juan_colonists = 8
    player.secret_vp = player.vp_chips_acquired = 42
    player.plantations = [IslandTile(PlantationType.CORN)] * 9
    player.quarries = [IslandTile(PlantationType.QUARRY)]
    player.buildings = [
        BuildingInstance(kind)
        for kind in (
            BuildingKind.SMALL_SUGAR_MILL,
            BuildingKind.LARGE_INDIGO_PLANT,
            BuildingKind.SMALL_MARKET,
            BuildingKind.LARGE_WAREHOUSE,
        )
    ]
    apply_action(state, ChooseRole(Role.BUILDER))
    rows = _features(state)
    expected = {
        BuildingKind.GUILD_HALL: 3,
        BuildingKind.RESIDENCE: 5,
        BuildingKind.FORTRESS: 2,
        BuildingKind.CUSTOMS_HOUSE: 10,
        BuildingKind.CITY_HALL: 3,
    }
    for kind, bonus in expected.items():
        owned = deepcopy(player)
        owned.san_juan_colonists -= 1
        owned.buildings.append(BuildingInstance(kind, 1))
        assert large_building_bonus(owned) == bonus
        assert rows[_build(kind)][6] == min(8, bonus) / 8

    decision, mask, public = _root(state)
    other = deepcopy(public)
    other["players"][1]["secret_vp"] = 200
    other["plantation_deck"] = ["sugar"]
    other["seed"] = 500
    assert public_action_features(other, decision, mask) == rows


@pytest.mark.parametrize(
    ("chooser", "money", "good", "cash"),
    [
        (True, 4, Good.COFFEE, 8),
        (True, 5, Good.INDIGO, 5),
        (False, 4, Good.INDIGO, 4),
        (False, 5, Good.INDIGO, 4),
    ],
)
def test_sale_receipts_use_live_rules_and_cash_boundary(
    chooser: bool, money: int, good: Good, cash: int
) -> None:
    state = new_game(seed=2, governor=2 if chooser else 1)
    player = state.players[2]
    player.doubloons = money
    player.goods[good] = 1
    player.buildings = [
        BuildingInstance(BuildingKind.SMALL_MARKET, 1),
        BuildingInstance(BuildingKind.LARGE_MARKET, 1),
    ]
    apply_action(state, ChooseRole(Role.TRADER))
    assert state.pending_decision is not None and state.pending_decision.actor == 2
    action = SellGood(good)
    rows = _features(state)
    assert rows[PASS] == ZERO
    assert rows[ActionCodec.encode(action)] == (
        *ZERO[:7],
        min(cash, 5) / 5 * (1 if money <= 4 else 0.5),
    )
    apply_action(state, action)
    assert player.doubloons - money == cash


def test_zero_theta_reuses_scalar_action_and_exact_adjusted_tie_uses_stable_id() -> None:
    state = new_game(seed=2, governor=0)
    decision, mask, public = _root(state)
    settler, mayor = _role(Role.SETTLER), _role(Role.MAYOR)
    raw = [-100.0] * len(mask)
    raw[settler], raw[mayor] = (
        0.0,
        2**-149,
    )  # Distinct raw float32 logits can share a softmax score.
    held = select_public_action(public, decision, mask, raw, ZERO, original_action_id=settler)
    assert held.eligible and not held.adjusted and held.actual_action_id == settler

    state.role_bonuses[Role.SETTLER] = 1
    decision, mask, public = _root(state)
    raw[mayor], raw[PASS] = 1.0, 1e20
    original, prior = list(raw), deepcopy(public)
    weights = (0.0, 0.0, 3.0, *ZERO[3:])
    adjusted = select_public_action(public, decision, mask, raw, weights, original_action_id=mayor)
    assert (
        adjusted.adjusted and adjusted.changed and adjusted.actual_action_id == min(settler, mayor)
    )
    assert adjusted.evidence["actual_adjusted_logit"] == 1.0
    assert adjusted.evidence["actual_original_logit"] == 0.0
    assert {r["action_id"] for r in adjusted.evidence["actions"]} == {
        i for i, legal in enumerate(mask) if legal
    }
    assert raw == original and public == prior and not mask[PASS]


def test_any_public_ending_and_other_decision_hold_the_supplied_original() -> None:
    state = new_game(seed=2, governor=0)
    state.events.append(GameEndTriggered(901, state.round_index - 1, None, "twelfth_city_space"))
    decision, mask, public = _root(state)
    result = select_public_action(
        public,
        decision,
        mask,
        [0.0] * len(mask),
        (1.0,) * FEATURE_COUNT,
        original_action_id=_role(Role.MAYOR),
    )
    assert not result.eligible and not result.adjusted and not result.changed
    assert result.evidence["ending_conditions"] == ["twelfth_city_space"]
    assert set(_features(state).values()) == {ZERO}

    outside = new_game(seed=2, governor=0)
    apply_action(outside, ChooseRole(Role.SETTLER))
    decision, mask, public = _root(outside)
    original = max(i for i, legal in enumerate(mask) if legal)
    result = select_public_action(
        public,
        decision,
        mask,
        [0.0] * len(mask),
        (1.0,) * FEATURE_COUNT,
        original_action_id=original,
    )
    assert not result.eligible and not result.adjusted and result.actual_action_id == original
    assert set(_features(outside).values()) == {ZERO}
