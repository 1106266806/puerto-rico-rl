"""First qualifying Builder intervention using only public state and original logits."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from puerto_rico.core.actions import BuildBuilding, PassOptionalAction
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, InformationMode, Phase, Role
from puerto_rico.rl.action_codec import ActionCodec

_PASS_ID = ActionCodec.encode(PassOptionalAction())


@dataclass(frozen=True, slots=True)
class BuilderGateResult:
    original_action_id: int
    chosen_action_id: int
    masked_action_ids: tuple[int, ...] = ()

    @property
    def triggered(self) -> bool:
        return bool(self.masked_action_ids)


@dataclass(frozen=True, slots=True)
class BuilderOption:
    action_id: int
    action_type: str
    building: str | None
    category: str
    production_good: str | None
    printed_vp: int
    effective_price: int
    own_matching_plantations: int
    face_up_matching_plantations: int

    @property
    def blocked(self) -> bool:
        return (
            self.production_good is not None
            and self.own_matching_plantations == 0
            and self.effective_price >= 2
        )


def _legal_ids(action_mask: Sequence[bool]) -> tuple[int, ...]:
    if len(action_mask) != ActionCodec.action_space_size:
        raise ValueError("invalid action mask width")
    return tuple(action_id for action_id, is_legal in enumerate(action_mask) if is_legal)


def _require_public_view(observation: Mapping[str, Any]) -> None:
    if (
        observation.get("information_mode") != InformationMode.RULES_VISIBLE.value
        or observation.get("debug") is not False
    ):
        raise ValueError("the Builder rule requires the structured rules-visible observation")


def _builder_owner(observation: Mapping[str, Any], decision: DecisionRequest) -> Mapping[str, Any]:
    _require_public_view(observation)
    own = observation["players"][0]
    if (
        decision.kind is not DecisionKind.CHOOSE_BUILDING_OR_PASS
        or observation["phase"] != Phase.BUILDER.value
        or observation["current_actor"] != decision.actor
        or own["seat"] != decision.actor
        or own["relative_seat"] != 0
        or observation["round"] != decision.round_index
    ):
        raise ValueError("observation and focal Builder decision disagree")
    return own


def _option(
    action_id: int,
    occupied_quarries: int,
    privilege: bool,
    own_plantations: Sequence[str],
    face_up_plantations: Sequence[str],
) -> BuilderOption:
    action = ActionCodec.decode(action_id)
    if isinstance(action, PassOptionalAction):
        return BuilderOption(action_id, action.action_type.value, None, "pass", None, 0, 0, 0, 0)
    if not isinstance(action, BuildBuilding):
        raise ValueError(f"non-Builder action in the Builder mask: {action_id}")
    spec = BUILDING_CATALOG[action.building]
    good = spec.production_good.value if spec.is_production and spec.production_good else None
    # The engine applies the printed board-column cap and the chooser's privilege.
    price = max(0, spec.cost - min(occupied_quarries, spec.quarry_discount_limit) - int(privilege))
    return BuilderOption(
        action_id,
        action.action_type.value,
        action.building.value,
        spec.category.value,
        good,
        spec.vp,
        price,
        own_plantations.count(good) if good is not None else 0,
        face_up_plantations.count(good) if good is not None else 0,
    )


def _options(
    observation: Mapping[str, Any], decision: DecisionRequest, legal_ids: Sequence[int]
) -> tuple[Mapping[str, Any], int, bool, dict[int, BuilderOption]]:
    own = _builder_owner(observation, decision)
    if _PASS_ID not in legal_ids:
        raise ValueError("a legal Builder mask must retain Pass")
    occupied_quarries = sum(tile["colonists"] > 0 for tile in own["quarries"])
    privilege = own["selected_role"] == Role.BUILDER.value
    plantations = tuple(tile["kind"] for tile in own["plantations"])
    face_up = tuple(observation["visible_plantations"])
    options = {
        action_id: _option(action_id, occupied_quarries, privilege, plantations, face_up)
        for action_id in legal_ids
    }
    return own, occupied_quarries, privilege, options


def select_builder_action(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    action_mask: Sequence[bool],
    logits: Sequence[float],
    *,
    original_action_id: int,
    intervention_applied: bool = False,
) -> BuilderGateResult:
    """Preserve the supplied policy choice unless the first qualifying rule fires."""
    legal_ids = _legal_ids(action_mask)
    if original_action_id not in legal_ids:
        raise ValueError("the original choice is outside its original legal mask")
    hold = BuilderGateResult(original_action_id, original_action_id)
    if intervention_applied or decision.kind is not DecisionKind.CHOOSE_BUILDING_OR_PASS:
        return hold
    _, _, _, options = _options(observation, decision, legal_ids)
    if not options[original_action_id].blocked:
        return hold
    if len(logits) != len(action_mask) or not all(
        math.isfinite(float(logits[action_id])) for action_id in legal_ids
    ):
        raise ValueError("original logits must be finite on the original legal mask")
    masked = tuple(action_id for action_id, option in options.items() if option.blocked)
    chosen = max(
        (action_id for action_id in legal_ids if action_id not in masked),
        key=lambda action_id: (float(logits[action_id]), -action_id),
    )
    return BuilderGateResult(original_action_id, chosen, masked)


def root_features(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    action_mask: Sequence[bool],
    original_action_id: int,
    chosen_action_id: int,
) -> dict[str, Any]:
    """Describe both offered actions in the same public Builder root."""
    own, occupied_quarries, privilege, options = _options(
        observation, decision, _legal_ids(action_mask)
    )
    if original_action_id not in options or chosen_action_id not in options:
        raise ValueError("both recorded options must be legal at the same root")
    return {
        "round": observation["round"],
        "own_doubloons": own["doubloons"],
        "used_city_spaces": sum(
            BUILDING_CATALOG[BuildingKind(item["kind"])].city_spaces for item in own["buildings"]
        ),
        "occupied_quarries": occupied_quarries,
        "builder_privilege": privilege,
        "vp_supply": observation["vp_supply"],
        "colonist_supply": observation["colonist_supply"],
        "legal_option_count": len(options),
        "original": asdict(options[original_action_id]),
        "chosen": asdict(options[chosen_action_id]),
    }


def public_root_sha256(observation: Mapping[str, Any], action_mask: Sequence[bool]) -> str:
    """Hash the public board and legal options, with no secret scores or history."""
    _require_public_view(observation)
    board_keys = (
        "round",
        "governor",
        "phase",
        "current_role",
        "current_actor",
        "role_availability",
        "role_doubloon_bonuses",
        "visible_plantations",
        "quarry_supply",
        "colonist_supply",
        "colonist_ship",
        "vp_supply",
        "goods_supply",
        "trading_house",
    )
    player_keys = ("seat", "doubloons", "goods", "san_juan_colonists", "selected_role")
    payload = {key: observation[key] for key in board_keys}
    payload["players"] = [
        {
            **{key: player[key] for key in player_keys},
            "plantations": [(tile["kind"], tile["colonists"]) for tile in player["plantations"]],
            "quarries": [tile["colonists"] for tile in player["quarries"]],
            "buildings": [(tile["kind"], tile["colonists"]) for tile in player["buildings"]],
        }
        for player in observation["players"]
    ]
    payload["cargo_ships"] = [
        {key: ship[key] for key in ("ship_id", "capacity", "good", "load")}
        for ship in observation["cargo_ships"]
    ]
    payload["legal_action_ids"] = _legal_ids(action_mask)
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
