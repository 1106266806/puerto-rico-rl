"""Public, deterministic N05 interventions on focal role choices."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_SETUP
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import (
    BuildingKind,
    DecisionKind,
    EventType,
    Good,
    InformationMode,
    Phase,
    Role,
)
from puerto_rico.rl.action_codec import ActionCodec

ARMS = ("A", "B", "C", "D")
ROLE_IDS = {role: ActionCodec.encode(ChooseRole(role)) for role in Role}
CAPTAIN_ID = ROLE_IDS[Role.CAPTAIN]
CRAFTSMAN_ID = ROLE_IDS[Role.CRAFTSMAN]
MINIMUM_CRAFTSMAN_LEAD = 2


@dataclass(frozen=True, slots=True)
class RoleEconomyResult:
    original_action_id: int
    actual_action_id: int
    captain_eligible: bool
    craftsman_eligible: bool
    rule_applied: str | None
    evidence: dict[str, Any]

    @property
    def chosen_action_id(self) -> int:
        return self.actual_action_id

    @property
    def overlap(self) -> bool:
        return self.captain_eligible and self.craftsman_eligible


def _players_clockwise(
    observation: Mapping[str, Any], decision: DecisionRequest
) -> list[Mapping[str, Any]]:
    if (
        observation.get("information_mode") != InformationMode.RULES_VISIBLE.value
        or observation.get("debug") is not False
        or observation.get("game_over") is not False
        or observation["phase"] != Phase.ROLE_SELECTION.value
        or decision.kind is not DecisionKind.CHOOSE_ROLE
        or observation["current_actor"] != decision.actor
        or observation["round"] != decision.round_index
    ):
        raise ValueError("N05 needs the focal player's public role-selection root")
    players = {player["seat"]: player for player in observation["players"]}
    count = FOUR_PLAYER_SETUP.player_count
    if set(players) != set(range(count)) or len(observation["players"]) != count:
        raise ValueError("N05 requires all four distinct public player boards")
    return [players[(decision.actor + offset) % count] for offset in range(count)]


def _occupied(player: Mapping[str, Any], kind: BuildingKind) -> bool:
    return any(tile["kind"] == kind.value and tile["colonists"] > 0 for tile in player["buildings"])


def _load_options(player: Mapping[str, Any], ships: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    physical = []
    held = {good.value: player["goods"][good.value] for good in Good}
    for good, amount in held.items():
        if amount <= 0:
            continue
        matching = [ship for ship in ships if ship["good"] == good]
        if matching:
            ships_for_good = [ship for ship in matching if ship["load"] < ship["capacity"]]
        else:
            ships_for_good = [ship for ship in ships if ship["good"] is None and ship["load"] == 0]
        loadable = [
            (ship["ship_id"], min(amount, ship["capacity"] - ship["load"]))
            for ship in ships_for_good
        ]
        best = max((quantity for _, quantity in loadable), default=0)
        physical.extend(
            {"good": good, "ship_id": ship_id, "barrels": quantity}
            for ship_id, quantity in loadable
            if quantity == best and quantity > 0
        )
    active_wharf = _occupied(player, BuildingKind.WHARF)
    # Entering Captain resets the Wharf use flag for each seat.
    wharf_goods = {good: amount for good, amount in held.items() if active_wharf and amount > 0}
    return {
        "seat": player["seat"],
        "held_goods": held,
        "physical_ship_options": physical,
        "active_wharf": active_wharf,
        "wharf_goods": wharf_goods,
        "occupied_small_warehouse": _occupied(player, BuildingKind.SMALL_WAREHOUSE),
        "occupied_large_warehouse": _occupied(player, BuildingKind.LARGE_WAREHOUSE),
        "can_load": bool(physical or wharf_goods),
    }


def _forecast_production(
    players: Sequence[Mapping[str, Any]], public_supply: Mapping[str, int]
) -> dict[str, Any]:
    """Forecast each seat taking its maximum legally available production."""
    supply = {good.value: public_supply[good.value] for good in Good}
    initial_supply = dict(supply)
    rows = []
    for player in players:
        planted = {good.value: 0 for good in Good}
        capacity = {good.value: 0 for good in Good if good is not Good.CORN}
        for tile in player["plantations"]:
            planted[tile["kind"]] += tile["colonists"]
        for tile in player["buildings"]:
            good = BUILDING_CATALOG[BuildingKind(tile["kind"])].production_good
            if good is not None:
                capacity[good.value] += tile["colonists"]
        potential = {Good.CORN.value: planted[Good.CORN.value]}
        potential.update({good: min(planted[good], staffed) for good, staffed in capacity.items()})
        realized = {good: min(quantity, supply[good]) for good, quantity in potential.items()}
        for good, quantity in realized.items():
            supply[good] -= quantity
        rows.append(
            {
                "seat": player["seat"],
                "occupied_plantations": planted,
                "staffed_production_capacity": capacity,
                "before_supply_cap": potential,
                "produced_by_good": realized,
                "barrels": sum(realized.values()),
            }
        )
    focal = rows[0]
    bonus_options = [
        good
        for good, quantity in focal["produced_by_good"].items()
        if quantity > 0 and supply[good] > 0
    ]
    maximum_opponent = max(row["barrels"] for row in rows[1:])
    bonus_quantity = int(bool(bonus_options))
    focal_total = focal["barrels"] + bonus_quantity
    return {
        "production_order": [row["seat"] for row in rows],
        "initial_supply": initial_supply,
        "before_bonus_remaining_supply": supply,
        "by_seat": rows,
        "bonus_goods_available": bonus_options,
        "bonus_barrels": bonus_quantity,
        "focal_barrels_with_bonus": focal_total,
        "maximum_single_opponent_barrels": maximum_opponent,
        "lead_barrels": focal_total - maximum_opponent,
        "minimum_lead_barrels": MINIMUM_CRAFTSMAN_LEAD,
    }


def _role_candidates(
    observation: Mapping[str, Any], action_mask: Sequence[bool], logits: Sequence[float]
) -> dict[int, dict[str, Any]]:
    if not len(action_mask) == len(logits) == ActionCodec.action_space_size:
        raise ValueError("N05 logits and legal mask must use the original action width")
    legal_ids = {index for index, valid in enumerate(action_mask) if valid}
    if not legal_ids or not legal_ids.issubset(ROLE_IDS.values()):
        raise ValueError("N05 only accepts a nonempty legal role mask")
    candidates = {}
    for role, action_id in ROLE_IDS.items():
        if action_id not in legal_ids:
            continue
        raw = float(logits[action_id])
        if not math.isfinite(raw):
            raise ValueError("N05 requires finite original logits for every legal role")
        bonus = observation["role_doubloon_bonuses"][role.value]
        prospect = int(role is Role.PROSPECTOR)
        candidates[action_id] = {
            "action_id": action_id,
            "role": role.value,
            "raw_logit": raw,
            "card_doubloons": bonus,
            "prospector_privilege": prospect,
            "immediate_cash": bonus + prospect,
        }
    return candidates


def select_role_action(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    action_mask: Sequence[bool],
    logits: Sequence[float],
    *,
    original_action_id: int,
    arm: str,
) -> RoleEconomyResult:
    """Select an arm's action using the original logits and only live public evidence."""
    if arm not in ARMS:
        raise ValueError("unregistered N05 arm")
    players = _players_clockwise(observation, decision)
    candidates = _role_candidates(observation, action_mask, logits)
    if original_action_id not in candidates:
        raise ValueError("original N05 action is not in the original legal mask")
    endings = [
        {"sequence": item["sequence"], "condition": item["condition"]}
        for item in observation["events"]
        if item["event_type"] == EventType.GAME_END_TRIGGERED.value
        and item["round_index"] == decision.round_index
    ]

    ships = [
        {key: ship[key] for key in ("ship_id", "good", "capacity", "load")}
        for ship in observation["cargo_ships"]
    ]
    loading = [_load_options(player, ships) for player in players]
    others_load = any(row["can_load"] for row in loading[1:])
    captain_cash = observation["role_doubloon_bonuses"][Role.CAPTAIN.value]
    alternatives = [
        action_id
        for action_id, row in candidates.items()
        if action_id != CAPTAIN_ID and row["immediate_cash"] >= captain_cash
    ]
    best_alternative = max(
        alternatives,
        default=None,
        key=lambda action_id: (candidates[action_id]["raw_logit"], -action_id),
    )
    captain_candidate = (
        original_action_id == CAPTAIN_ID
        and not loading[0]["can_load"]
        and others_load
        and best_alternative is not None
    )
    forecast = _forecast_production(players, observation["goods_supply"])
    craftsman_candidate = (
        CRAFTSMAN_ID in candidates
        and CRAFTSMAN_ID != original_action_id
        and forecast["lead_barrels"] >= MINIMUM_CRAFTSMAN_LEAD
    )
    captain_eligible = captain_candidate and not endings
    craftsman_eligible = craftsman_candidate and not endings
    if arm in ("C", "D") and craftsman_eligible:
        action_id, rule = CRAFTSMAN_ID, "craftsman"
    elif arm in ("B", "D") and captain_eligible and best_alternative is not None:
        action_id, rule = best_alternative, "captain"
    else:
        action_id, rule = original_action_id, None

    evidence = {
        "round": decision.round_index,
        "focal_seat": decision.actor,
        "arm": arm,
        "ending_events": endings,
        "ending_suppresses_changes": bool(endings),
        "original_action_id": original_action_id,
        "actual_action_id": action_id,
        "original_logit": candidates[original_action_id]["raw_logit"],
        "actual_logit": candidates[action_id]["raw_logit"],
        "role_candidates": list(candidates.values()),
        "captain": {
            "original_is_captain": original_action_id == CAPTAIN_ID,
            "focal_can_load": loading[0]["can_load"],
            "any_opponent_can_load": others_load,
            "ships": ships,
            "load_by_seat": loading,
            "captain_immediate_cash": captain_cash,
            "eligible_alternative_action_ids": alternatives,
            "best_alternative_action_id": best_alternative,
            "qualifies_before_ending": captain_candidate,
            "eligible": captain_eligible,
        },
        "craftsman": {
            **forecast,
            "legal": CRAFTSMAN_ID in candidates,
            "original_is_craftsman": original_action_id == CRAFTSMAN_ID,
            "qualifies_before_ending": craftsman_candidate,
            "eligible": craftsman_eligible,
        },
        "overlap": captain_eligible and craftsman_eligible,
        "rule_applied": rule,
    }
    return RoleEconomyResult(
        original_action_id, action_id, captain_eligible, craftsman_eligible, rule, evidence
    )
