"""Short synthetic role roots compared with the real engine's public rules."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from scripts.n05_role_economy_policy import (
    ARMS,
    CAPTAIN_ID,
    CRAFTSMAN_ID,
    ROLE_IDS,
    select_role_action,
)

from puerto_rico.core.actions import ChooseCraftsmanBonusGood, ChooseRole, ProduceGoods, UseWharf
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.events import GameEndTriggered
from puerto_rico.core.model import BuildingInstance, GameState, IslandTile
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

FOCAL = 2


def _state() -> GameState:
    state = new_game(seed=37, governor=FOCAL)
    for player in state.players:
        player.plantations.clear()
    return state


def _logits(**scores: float) -> list[float]:
    values = [-50.0] * ActionCodec.action_space_size
    for name, score in scores.items():
        values[ROLE_IDS[Role(name)]] = score
    return values


def _root(state: GameState) -> tuple[DecisionRequest, tuple[bool, ...], dict[str, Any]]:
    decision = state.pending_decision
    assert decision is not None and decision.actor == FOCAL
    return decision, ActionCodec.legal_action_mask(state), observe(state, FOCAL)


def overlap_fixture() -> tuple[
    GameState, DecisionRequest, tuple[bool, ...], dict[str, Any], list[float], int
]:
    state = _state()
    state.players[FOCAL].plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    state.players[3].goods[Good.SUGAR] = 1
    state.role_bonuses.update({Role.CAPTAIN: 2, Role.TRADER: 2})
    decision, mask, observation = _root(state)
    return (
        state,
        decision,
        mask,
        observation,
        _logits(captain=10, trader=5, craftsman=4),
        CAPTAIN_ID,
    )


def test_combined_arm_prefers_craftsman_and_ending_holds() -> None:
    state, decision, mask, observation, logits, original = overlap_fixture()
    before = deepcopy(observation)
    expected = {
        "A": (CAPTAIN_ID, None),
        "B": (ROLE_IDS[Role.TRADER], "captain"),
        "C": (CRAFTSMAN_ID, "craftsman"),
        "D": (CRAFTSMAN_ID, "craftsman"),
    }
    for arm, choice in expected.items():
        result = select_role_action(
            observation, decision, mask, logits, arm=arm, original_action_id=original
        )
        assert (result.actual_action_id, result.rule_applied) == choice
        assert result.captain_eligible and result.craftsman_eligible and result.overlap
        assert result.evidence["original_logit"] == logits[original]
        assert result.evidence["actual_logit"] == logits[choice[0]]
    assert observation == before
    altered = deepcopy(observation)
    altered["players"][0]["secret_vp"] = 600
    altered["hidden_plantations"] = ["corn", "sugar"]
    assert select_role_action(
        altered, decision, mask, logits, arm="D", original_action_id=original
    ) == (
        select_role_action(
            observation, decision, mask, logits, arm="D", original_action_id=original
        )
    )

    state.events.append(GameEndTriggered(901, state.round_index - 1, None, "twelfth_city_space"))
    earlier = observe(state, FOCAL)
    assert select_role_action(
        earlier, decision, mask, logits, arm="D", original_action_id=original
    ).overlap
    state.events.append(GameEndTriggered(902, state.round_index, None, "vp_supply_exhausted"))
    ending = observe(state, FOCAL)
    for arm in ARMS:
        result = select_role_action(
            ending, decision, mask, logits, arm=arm, original_action_id=original
        )
        assert result.actual_action_id == original and result.rule_applied is None
        assert not result.captain_eligible and not result.craftsman_eligible
        assert result.evidence["captain"]["qualifies_before_ending"]
        assert result.evidence["craftsman"]["qualifies_before_ending"]
        assert result.evidence["ending_events"] == [
            {"sequence": 902, "condition": "vp_supply_exhausted"}
        ]


def test_captain_cash_keeps_prospector_privilege_and_obeys_legal_mask_and_raw_ties() -> None:
    state = _state()
    state.players[1].goods[Good.SUGAR] = 1
    state.role_bonuses.update({Role.CAPTAIN: 1, Role.BUILDER: 5, Role.TRADER: 1})
    decision, mask, observation = _root(state)
    builder_id, trader_id, prospector_id = (
        ROLE_IDS[r] for r in (Role.BUILDER, Role.TRADER, Role.PROSPECTOR)
    )
    mask = tuple(legal and action_id != builder_id for action_id, legal in enumerate(mask))
    logits = _logits(captain=10, builder=30, trader=3, prospector=3, mayor=9)
    result = select_role_action(
        observation, decision, mask, logits, arm="B", original_action_id=CAPTAIN_ID
    )
    assert result.actual_action_id == min(trader_id, prospector_id)
    assert set(result.evidence["captain"]["eligible_alternative_action_ids"]) == {
        trader_id,
        prospector_id,
    }
    prospect = next(
        row for row in result.evidence["role_candidates"] if row["action_id"] == prospector_id
    )
    assert (
        prospect["immediate_cash"],
        prospect["card_doubloons"],
        prospect["prospector_privilege"],
    ) == (1, 0, 1)

    state.role_bonuses[Role.CAPTAIN] = 2
    hold = select_role_action(
        observe(state, FOCAL), decision, mask, logits, arm="B", original_action_id=CAPTAIN_ID
    )
    assert not hold.captain_eligible and hold.actual_action_id == CAPTAIN_ID


def test_captain_full_matching_ship_warehouse_limits_and_new_wharf() -> None:
    state = _state()
    focal = state.players[FOCAL]
    focal.goods[Good.CORN] = 2
    focal.buildings = [
        BuildingInstance(BuildingKind.SMALL_WAREHOUSE, 1),
        BuildingInstance(BuildingKind.LARGE_WAREHOUSE, 1),
    ]
    state.players[3].goods[Good.SUGAR] = 7
    matching = state.cargo_ships[0]
    matching.good, matching.load = Good.CORN, matching.capacity
    decision, mask, observation = _root(state)
    args = {"arm": "B", "original_action_id": CAPTAIN_ID}
    blocked = select_role_action(observation, decision, mask, _logits(captain=10), **args)
    own, other, *_ = blocked.evidence["captain"]["load_by_seat"]
    assert own["occupied_small_warehouse"] and own["occupied_large_warehouse"]
    assert not own["can_load"] and blocked.captain_eligible
    assert other["physical_ship_options"] == [{"good": "sugar", "ship_id": 2, "barrels": 7}]

    matching.load -= 1
    able = select_role_action(observe(state, FOCAL), decision, mask, _logits(captain=10), **args)
    assert not able.captain_eligible
    options = able.evidence["captain"]["load_by_seat"][0]["physical_ship_options"]
    assert options == [{"good": "corn", "ship_id": 0, "barrels": 1}]

    matching.load = matching.capacity
    focal.buildings.append(BuildingInstance(BuildingKind.WHARF, 1))
    focal.used_wharf_this_captain_phase = True
    via_wharf = select_role_action(
        observe(state, FOCAL), decision, mask, _logits(captain=10), **args
    )
    assert not via_wharf.captain_eligible
    assert via_wharf.evidence["captain"]["load_by_seat"][0]["wharf_goods"] == {"corn": 2}
    apply_action(state, ChooseRole(Role.CAPTAIN))
    assert not focal.used_wharf_this_captain_phase and UseWharf(Good.CORN) in legal_actions(
        state, FOCAL
    )


def test_opponent_occupied_wharf_is_a_legal_load_without_a_physical_ship() -> None:
    state = _state()
    other = state.players[1]
    other.goods[Good.CORN] = 1
    state.cargo_ships[0].good = Good.CORN
    state.cargo_ships[0].load = state.cargo_ships[0].capacity
    other.buildings.append(BuildingInstance(BuildingKind.WHARF, 0))
    decision, mask, observation = _root(state)
    args = {"arm": "B", "original_action_id": CAPTAIN_ID}
    assert not select_role_action(
        observation, decision, mask, _logits(captain=10), **args
    ).captain_eligible
    other.buildings[0].colonists = 1
    result = select_role_action(observe(state, FOCAL), decision, mask, _logits(captain=10), **args)
    assert result.captain_eligible and result.evidence["captain"]["any_opponent_can_load"]


@pytest.mark.parametrize("opponent_sugar", [False, True])
def test_craftsman_clockwise_supply_and_bonus_match_engine(opponent_sugar: bool) -> None:
    state = _state()
    focal, clockwise, starved = (state.players[seat] for seat in (2, 3, 0))
    focal.plantations = (
        [IslandTile(PlantationType.CORN, 1) for _ in range(2)]
        + [IslandTile(PlantationType.SUGAR, 1) for _ in range(3)]
        + [IslandTile(PlantationType.INDIGO, 0)]
    )
    focal.buildings = [
        BuildingInstance(BuildingKind.SMALL_SUGAR_MILL, 1),
        BuildingInstance(BuildingKind.LARGE_INDIGO_PLANT, 2),
    ]
    clockwise.plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    starved.plantations = [IslandTile(PlantationType.CORN, 1)]
    if opponent_sugar:
        starved.plantations.append(IslandTile(PlantationType.SUGAR, 1))
        starved.buildings.append(BuildingInstance(BuildingKind.SMALL_SUGAR_MILL, 1))
    state.goods_supply.update({Good.CORN: 4, Good.SUGAR: 2})
    decision, mask, observation = _root(state)
    original = ROLE_IDS[Role.TRADER]
    result = select_role_action(
        observation, decision, mask, _logits(trader=10), arm="C", original_action_id=original
    )
    forecast = result.evidence["craftsman"]
    assert forecast["production_order"] == [2, 3, 0, 1]
    assert forecast["by_seat"][0]["before_supply_cap"]["sugar"] == 1
    assert forecast["by_seat"][0]["before_supply_cap"]["indigo"] == 0
    assert forecast["by_seat"][1]["produced_by_good"]["corn"] == 2
    assert forecast["by_seat"][2]["produced_by_good"]["corn"] == 0
    assert forecast["bonus_goods_available"] == ([] if opponent_sugar else ["sugar"])
    assert result.craftsman_eligible is (not opponent_sugar)
    assert result.actual_action_id == (original if opponent_sugar else CRAFTSMAN_ID)

    original_goods = {p.seat: sum(p.goods.values()) for p in state.players}
    apply_action(state, ChooseRole(Role.CRAFTSMAN))
    for _ in range(5):
        if state.phase is not Phase.CRAFTSMAN:
            break
        phase_decision = state.pending_decision
        assert phase_decision is not None
        if phase_decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
            assert not opponent_sugar
            assert ChooseCraftsmanBonusGood(Good.SUGAR) in legal_actions(state, FOCAL)
            apply_action(state, ChooseCraftsmanBonusGood(Good.SUGAR))
        else:
            apply_action(state, ProduceGoods())
    assert state.phase is Phase.ROLE_SELECTION
    assert sum(focal.goods.values()) - original_goods[FOCAL] == forecast["focal_barrels_with_bonus"]
    assert all(
        sum(state.players[row["seat"]].goods.values()) - original_goods[row["seat"]]
        == row["barrels"]
        for row in forecast["by_seat"][1:]
    )


def test_craftsman_requires_a_different_original_and_a_legal_role() -> None:
    _, decision, mask, observation, logits, original = overlap_fixture()
    same = select_role_action(
        observation, decision, mask, _logits(craftsman=10), arm="C", original_action_id=CRAFTSMAN_ID
    )
    assert not same.craftsman_eligible and same.actual_action_id == CRAFTSMAN_ID
    role_mask = tuple(legal and action_id != CRAFTSMAN_ID for action_id, legal in enumerate(mask))
    limited = select_role_action(
        observation, decision, role_mask, logits, arm="C", original_action_id=original
    )
    assert not limited.craftsman_eligible and limited.actual_action_id == original
