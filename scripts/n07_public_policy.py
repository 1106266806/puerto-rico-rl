"""Apply the fixed N07 public features to original legal s0M scores."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from puerto_rico.core.actions import ChooseRole, PassOptionalAction, SellGood
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import (
    BuildingCategory,
    BuildingKind,
    DecisionKind,
    EventType,
    Good,
    InformationMode,
    Phase,
    PlantationType,
    Role,
)
from puerto_rico.core.model import BuildingInstance, IslandTile, PlayerState
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.rl.action_codec import ActionCodec
from scripts.n03_builder_gate import _options as _builder_options
from scripts.n05_role_economy_policy import (
    _forecast_production,
    _load_options,
    _occupied,
    _players_clockwise,
)

FEATURE_NAMES = (
    "craftsman_relative_production",
    "captain_relative_opening_load",
    "role_immediate_cash",
    "building_printed_vp",
    "building_price_cash_fraction",
    "production_building_crop_capacity_fit",
    "large_building_projected_bonus",
    "sale_receipts_cash_urgency",
)
FEATURE_COUNT = len(FEATURE_NAMES)
INTERVENTION_DECISIONS = (
    DecisionKind.CHOOSE_ROLE,
    DecisionKind.CHOOSE_BUILDING_OR_PASS,
    DecisionKind.CHOOSE_GOOD_OR_PASS,
)
_ZERO = (0.0,) * FEATURE_COUNT


@dataclass(frozen=True, slots=True)
class PublicPolicyResult:
    original_action_id: int
    actual_action_id: int
    eligible: bool
    adjusted: bool
    evidence: dict[str, Any]

    @property
    def chosen_action_id(self) -> int:
        return self.actual_action_id

    @property
    def changed(self) -> bool:
        return self.actual_action_id != self.original_action_id


def _legal_ids(action_mask: Sequence[bool]) -> tuple[int, ...]:
    if len(action_mask) != ActionCodec.action_space_size:
        raise ValueError("N07 must retain the original action mask width")
    legal = tuple(action_id for action_id, allowed in enumerate(action_mask) if allowed)
    if not legal:
        raise ValueError("N07 needs at least one legal action")
    return legal


def _focal_player(observation: Mapping[str, Any], decision: DecisionRequest) -> Mapping[str, Any]:
    if (
        observation.get("information_mode") != InformationMode.RULES_VISIBLE.value
        or observation.get("debug") is not False
        or observation.get("game_over") is not False
        or observation["current_actor"] != decision.actor
        or observation["round"] != decision.round_index
    ):
        raise ValueError("N07 requires the current focal rules-visible observation")
    player = observation["players"][0]
    if (player["seat"], player["relative_seat"]) != (decision.actor, 0):
        raise ValueError("N07 structured observation is not in the focal player's order")
    return player


def public_ending_conditions(observation: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            item["condition"]
            for item in observation["events"]
            if item["event_type"] == EventType.GAME_END_TRIGGERED.value
        )
    )


def _clip_relative(lead: int) -> float:
    return max(-1.0, min(1.0, lead / 3))


def _opening_load(row: Mapping[str, Any]) -> int:
    return max(
        (
            0,
            *(item["barrels"] for item in row["physical_ship_options"]),
            *row["wharf_goods"].values(),
        )
    )


def _role_features(
    observation: Mapping[str, Any], decision: DecisionRequest, legal: Sequence[int]
) -> dict[int, tuple[float, ...]]:
    players = _players_clockwise(observation, decision)
    forecast = _forecast_production(players, observation["goods_supply"])
    loads = [_opening_load(_load_options(player, observation["cargo_ships"])) for player in players]
    production = _clip_relative(forecast["lead_barrels"])
    opening = _clip_relative(loads[0] - max(loads[1:]))
    role_bonuses = observation["role_doubloon_bonuses"]
    result = {}
    for action_id in legal:
        action = ActionCodec.decode(action_id)
        if not isinstance(action, ChooseRole):
            raise ValueError("non-role action in the legal role mask")
        role = action.role
        cash = role_bonuses[role.value] + int(role is Role.PROSPECTOR)
        result[action_id] = (
            production if role is Role.CRAFTSMAN else 0.0,
            opening if role is Role.CAPTAIN else 0.0,
            min(cash, 3) / 3,
            *_ZERO[3:],
        )
    return result


def _production_build_fit(own: Mapping[str, Any], good: Good) -> float:
    matches = sum(tile["kind"] == good.value for tile in own["plantations"])
    if matches == 0:
        return -1.0
    existing_specs = (BUILDING_CATALOG[BuildingKind(tile["kind"])] for tile in own["buildings"])
    capacity = sum(
        spec.production_capacity for spec in existing_specs if spec.production_good is good
    )
    return float(matches > capacity)


def _staffed_candidate_bonus(own: Mapping[str, Any], candidate: BuildingKind) -> int:
    """Invoke the canonical scorer on a public projection with only the candidate enabled."""
    own_vp = own["secret_vp"]
    if type(own_vp) is not int or own_vp < 0:
        raise ValueError("the focal player must see their own accrued VP")
    # Isolate the candidate's bonus using owned assets and the present colonist stock.
    current_colonists = own["san_juan_colonists"] + sum(
        tile["colonists"] for zone in ("plantations", "quarries", "buildings") for tile in own[zone]
    )
    projection = PlayerState(
        seat=own["seat"],
        name="",
        vp_chips_acquired=own_vp,
        san_juan_colonists=max(0, current_colonists - 1),
        plantations=[IslandTile(PlantationType(tile["kind"])) for tile in own["plantations"]],
        quarries=[IslandTile(PlantationType.QUARRY) for _ in own["quarries"]],
        buildings=[BuildingInstance(BuildingKind(tile["kind"])) for tile in own["buildings"]],
    )
    projection.buildings.append(BuildingInstance(candidate, 1))
    return large_building_bonus(projection)


def _build_features(
    observation: Mapping[str, Any], decision: DecisionRequest, legal: Sequence[int]
) -> dict[int, tuple[float, ...]]:
    own, _, _, options = _builder_options(observation, decision, legal)
    cash = max(1, own["doubloons"])
    result = {}
    for action_id, option in options.items():
        if option.building is None:
            result[action_id] = _ZERO
            continue
        kind = BuildingKind(option.building)
        spec = BUILDING_CATALOG[kind]
        good = spec.production_good
        fit = 0.0 if good is None else _production_build_fit(own, good)
        is_large_violet = spec.category is BuildingCategory.LARGE_VIOLET
        bonus = min(8, _staffed_candidate_bonus(own, kind)) / 8 if is_large_violet else 0.0
        result[action_id] = (
            *_ZERO[:3],
            option.printed_vp / 4,
            option.effective_price / cash,
            fit,
            bonus,
            0.0,
        )
    return result


def _sale_features(
    observation: Mapping[str, Any], own: Mapping[str, Any], legal: Sequence[int]
) -> dict[int, tuple[float, ...]]:
    if observation["phase"] != Phase.TRADER.value:
        raise ValueError("N07 sale scoring must use a Trader decision")
    markets = int(_occupied(own, BuildingKind.SMALL_MARKET)) + 2 * int(
        _occupied(own, BuildingKind.LARGE_MARKET)
    )
    trader_privilege = int(own["selected_role"] == Role.TRADER.value)
    urgency = 1.0 if own["doubloons"] <= 4 else 0.5
    result = {}
    for action_id in legal:
        action = ActionCodec.decode(action_id)
        if isinstance(action, PassOptionalAction):
            result[action_id] = _ZERO
        elif isinstance(action, SellGood):
            cash = GOODS_CATALOG[action.good].trading_price + markets + trader_privilege
            result[action_id] = (*_ZERO[:7], min(cash, 5) / 5 * urgency)
        else:
            raise ValueError("non-sale action in the legal Trader mask")
    return result


def _features(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    legal: Sequence[int],
    own: Mapping[str, Any],
    eligible: bool,
) -> dict[int, tuple[float, ...]]:
    if not eligible:
        return dict.fromkeys(legal, _ZERO)
    if decision.kind is DecisionKind.CHOOSE_ROLE:
        return _role_features(observation, decision, legal)
    if decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS:
        return _build_features(observation, decision, legal)
    return _sale_features(observation, own, legal)


def public_action_features(
    observation: Mapping[str, Any], decision: DecisionRequest, action_mask: Sequence[bool]
) -> dict[int, tuple[float, ...]]:
    """Return eight ordered features for each legal action, including explicit zeros."""
    own = _focal_player(observation, decision)
    ending = public_ending_conditions(observation)
    return _features(
        observation,
        decision,
        _legal_ids(action_mask),
        own,
        decision.kind in INTERVENTION_DECISIONS and not ending,
    )


def select_public_action(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    action_mask: Sequence[bool],
    logits: Sequence[float],
    theta: Sequence[float],
    *,
    original_action_id: int,
) -> PublicPolicyResult:
    """Preserve the exact given s0M action when the score adjustment is inactive."""
    own = _focal_player(observation, decision)
    legal = _legal_ids(action_mask)
    if original_action_id not in legal or len(logits) != len(action_mask):
        raise ValueError("N07 original choice or scores do not match the legal mask")
    weights = tuple(map(float, theta))
    if len(weights) != FEATURE_COUNT or not all(map(math.isfinite, weights)):
        raise ValueError("N07 requires eight finite coefficients")
    original = {action_id: float(logits[action_id]) for action_id in legal}
    if not all(map(math.isfinite, original.values())):
        raise ValueError("N07 requires finite original legal logits")
    endings = public_ending_conditions(observation)
    eligible = decision.kind in INTERVENTION_DECISIONS and not endings
    features = _features(observation, decision, legal, own, eligible)
    offsets = {
        action_id: math.fsum(w * x for w, x in zip(weights, row, strict=True))
        for action_id, row in features.items()
    }
    updated = {action_id: original[action_id] + offsets[action_id] for action_id in legal}
    if not all(map(math.isfinite, updated.values())):
        raise ValueError("N07 adjustments produced a nonfinite legal logit")
    adjusted = any(offsets.values())
    actual = (
        max(legal, key=lambda action_id: (updated[action_id], -action_id))
        if adjusted
        else original_action_id
    )
    evidence = {
        "round": decision.round_index,
        "focal_seat": decision.actor,
        "decision_kind": decision.kind.value,
        "ending_conditions": list(endings),
        "original_action_id": original_action_id,
        "actual_action_id": actual,
        "original_logit": original[original_action_id],
        "actual_original_logit": original[actual],
        "actual_adjusted_logit": updated[actual],
        "actions": [
            {
                "action_id": action_id,
                "original_logit": original[action_id],
                "features": list(features[action_id]),
                "offset": offsets[action_id],
                "adjusted_logit": updated[action_id],
            }
            for action_id in legal
        ],
    }
    return PublicPolicyResult(original_action_id, actual, eligible, adjusted, evidence)
