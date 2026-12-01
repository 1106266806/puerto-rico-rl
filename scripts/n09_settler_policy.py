"""N09 Settler choice using owned crop counts and printed production capacity."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from experiment_ops.core import encoded

from puerto_rico.core.actions import ChoosePlantation, PassOptionalAction
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, InformationMode, Phase
from puerto_rico.rl.action_codec import ActionCodec
from scripts.n03_builder_gate import public_root_sha256
from scripts.n07_public_policy import public_ending_conditions

SETTLER_DECISION = DecisionKind.CHOOSE_PLANTATION_OR_QUARRY
FIRST_MATCH = "first_match"
CORN_OR_CAPACITY = "corn_or_capacity"


@dataclass(frozen=True, slots=True)
class SettlerPolicyResult:
    original_action_id: int
    actual_action_id: int
    eligible: bool
    reason: str
    evidence: dict[str, Any]

    @property
    def chosen_action_id(self) -> int:
        return self.actual_action_id

    @property
    def changed(self) -> bool:
        return self.actual_action_id != self.original_action_id


@dataclass(frozen=True, slots=True)
class SettlerOption:
    action_id: int
    classification: str
    plantation: str | None
    market_index: int | None
    owned_plantation_count: int | None
    owned_printed_capacity: int | None


def _public_focal_player(
    observation: Mapping[str, Any], decision: DecisionRequest
) -> Mapping[str, Any]:
    if (
        observation.get("information_mode") != InformationMode.RULES_VISIBLE.value
        or observation.get("debug") is not False
        or observation.get("game_over") is not False
        or (observation["current_actor"], observation["round"])
        != (decision.actor, decision.round_index)
    ):
        raise ValueError("N09 requires the live focal rules-visible observation")
    own = observation["players"][0]
    if (own["seat"], own["relative_seat"]) != (decision.actor, 0):
        raise ValueError("N09 observation perspective differs from its focal actor")
    return own


def _legal_ids(action_mask: Sequence[bool]) -> tuple[int, ...]:
    if len(action_mask) != ActionCodec.action_space_size:
        raise ValueError("N09 must retain the original action width")
    legal = tuple(action_id for action_id, allowed in enumerate(action_mask) if allowed)
    if not legal:
        raise ValueError("N09 cannot select from an empty action mask")
    return legal


def _assets(own: Mapping[str, Any]) -> tuple[dict[str, int], dict[str, int]]:
    plantations = {good.value: 0 for good in Good}
    capacity = {good.value: 0 for good in Good}
    for tile in own["plantations"]:
        plantations[tile["kind"]] += 1
    for tile in own["buildings"]:
        spec = BUILDING_CATALOG[BuildingKind(tile["kind"])]
        if spec.production_good is not None:
            capacity[spec.production_good.value] += spec.production_capacity
    return plantations, capacity


def _option(
    action_id: int,
    market: Sequence[str],
    plantations: Mapping[str, int],
    capacity: Mapping[str, int],
) -> SettlerOption:
    action = ActionCodec.decode(action_id)
    if isinstance(action, PassOptionalAction):
        return SettlerOption(action_id, "pass", None, None, None, None)
    if not isinstance(action, ChoosePlantation):
        raise ValueError("non-Settler action in the ordinary Settler legal mask")
    if action.take_quarry:
        return SettlerOption(action_id, "quarry", "quarry", None, None, None)
    index = action.market_index
    if index is None or not 0 <= index < len(market):
        raise ValueError("N09 legal code points outside the current visible plantation market")
    good = market[index]
    count, printed = plantations[good], capacity[good]
    if good == Good.CORN.value:
        classification = "corn"
    elif printed > count:
        classification = FIRST_MATCH if count == 0 else "capacity"
    else:
        classification = "no_capacity"
    return SettlerOption(action_id, classification, good, index, count, printed)


def settler_root_sha256(
    observation: Mapping[str, Any], decision: DecisionRequest, action_mask: Sequence[bool]
) -> str:
    """Bind the visible game and legal slots, including public ending signals."""
    _public_focal_player(observation, decision)
    payload = {
        "visible_board_sha256": public_root_sha256(observation, action_mask),
        "ending_conditions": list(public_ending_conditions(observation)),
        "decision_kind": decision.kind.value,
        "focal_seat": decision.actor,
    }
    return hashlib.sha256(encoded(payload)).hexdigest()


def select_settler_action(
    observation: Mapping[str, Any],
    decision: DecisionRequest,
    action_mask: Sequence[bool],
    logits: Sequence[float],
    *,
    original_action_id: int,
) -> SettlerPolicyResult:
    """Preserve H except for a missed tile opportunity with a legal substitute."""
    own = _public_focal_player(observation, decision)
    legal = _legal_ids(action_mask)
    if (
        type(original_action_id) is not int
        or original_action_id not in legal
        or len(logits) != len(action_mask)
    ):
        raise ValueError("N09 original action or s0M scores disagree with the legal mask")
    scores = {action_id: float(logits[action_id]) for action_id in legal}
    if not all(map(math.isfinite, scores.values())):
        raise ValueError("N09 requires finite raw s0M scores for every legal slot")
    endings = public_ending_conditions(observation)
    ordinary = decision.kind is SETTLER_DECISION
    actual, tier = original_action_id, None
    plantations, capacity = _assets(own)
    market = list(observation["visible_plantations"])
    options: dict[int, SettlerOption] = {}
    first_match: list[int] = []
    corn_or_capacity: list[int] = []
    if ordinary:
        if observation["phase"] != Phase.SETTLER.value:
            raise ValueError("N09 ordinary plantation choice is outside the Settler phase")
        options = {
            action_id: _option(action_id, market, plantations, capacity) for action_id in legal
        }
        first_match = [
            action_id for action_id, row in options.items() if row.classification == FIRST_MATCH
        ]
        corn_or_capacity = [
            action_id
            for action_id, row in options.items()
            if row.classification in ("corn", FIRST_MATCH, "capacity")
        ]
    if not ordinary:
        reason = "outside_settler"
    elif endings:
        reason = "public_ending"
    elif options[original_action_id].classification not in ("pass", "no_capacity"):
        reason = "kept_original_tile"
    elif first_match or corn_or_capacity:
        tier = FIRST_MATCH if first_match else CORN_OR_CAPACITY
        candidates = first_match or corn_or_capacity
        actual = max(candidates, key=lambda action_id: (scores[action_id], -action_id))
        reason = tier
    else:
        reason = "no_qualifying_tile"
    original_row = asdict(options[original_action_id]) if ordinary else None
    actual_row = asdict(options[actual]) if ordinary else None
    evidence = {
        "round": decision.round_index,
        "focal_seat": decision.actor,
        "decision_kind": decision.kind.value,
        "ending_conditions": list(endings),
        "original_action_id": original_action_id,
        "actual_action_id": actual,
        "reason": reason,
        "original": original_row,
        "actual": actual_row,
        "replacement": actual_row if actual != original_action_id else None,
        "owned_plantation_counts": plantations,
        "owned_printed_capacities": capacity,
        "visible_plantations": market,
        "legal_action_ids": list(legal),
        "options": [asdict(option) for option in options.values()],
        "first_match_action_ids": first_match,
        "corn_or_capacity_action_ids": corn_or_capacity,
        "active_tier": tier,
        "raw_s0m_legal_logits": [[action_id, scores[action_id]] for action_id in legal],
    }
    return SettlerPolicyResult(
        original_action_id, actual, ordinary and not endings, reason, evidence
    )
