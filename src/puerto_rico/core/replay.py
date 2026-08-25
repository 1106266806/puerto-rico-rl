"""Replay metadata and deterministic state hashing."""

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, is_dataclass
from typing import Any, cast

from puerto_rico.core.actions import (
    Action,
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    SubmitColonistAllocation,
    SubmitStoragePlan,
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.core.events import Event, event_to_dict
from puerto_rico.core.model import GameState

REPLAY_SCHEMA_VERSION = 2


def _jsonable(value: Any) -> Any:
    if isinstance(value, (Role, Good, PlantationType, BuildingKind)):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {key: _jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(_jsonable(key)): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return value


def action_to_dict(action: Action) -> dict[str, Any]:
    """Serialize a semantic action with a stable action type field."""

    payload = cast(dict[str, Any], _jsonable(action))
    payload["action_type"] = action.action_type.value
    return payload


def action_from_dict(payload: Mapping[str, Any]) -> Action:
    """Parse a replay / API semantic action payload."""

    from puerto_rico.core.enums import ActionType

    action_type = ActionType(payload["action_type"])
    if action_type is ActionType.CHOOSE_ROLE:
        return ChooseRole(Role(payload["role"]))
    if action_type is ActionType.CHOOSE_PLANTATION:
        plantation = payload.get("plantation")
        return ChoosePlantation(
            plantation=PlantationType(plantation) if plantation else None,
            take_quarry=bool(payload.get("take_quarry", False)),
            market_index=payload.get("market_index"),
        )
    if action_type is ActionType.USE_HACIENDA:
        return UseHacienda()
    if action_type is ActionType.USE_HOSPICE:
        return UseHospice()
    if action_type is ActionType.USE_UNIVERSITY:
        return UseUniversity()
    if action_type is ActionType.SUBMIT_COLONIST_ALLOCATION:
        return SubmitColonistAllocation(
            placements=tuple((str(target), int(amount)) for target, amount in payload["placements"])
        )
    if action_type is ActionType.BUILD_BUILDING:
        return BuildBuilding(BuildingKind(payload["building"]))
    if action_type is ActionType.PASS_OPTIONAL_ACTION:
        return PassOptionalAction()
    if action_type is ActionType.PRODUCE_GOODS:
        return ProduceGoods()
    if action_type is ActionType.CHOOSE_CRAFTSMAN_BONUS_GOOD:
        return ChooseCraftsmanBonusGood(Good(payload["good"]))
    if action_type is ActionType.SELL_GOOD:
        return SellGood(Good(payload["good"]))
    if action_type is ActionType.SHIP_GOODS:
        return ShipGoods(Good(payload["good"]), int(payload["ship_id"]))
    if action_type is ActionType.USE_WHARF:
        return UseWharf(Good(payload["good"]))
    if action_type is ActionType.SUBMIT_STORAGE_PLAN:
        return SubmitStoragePlan(
            goods_by_type=tuple(
                (Good(good), int(amount)) for good, amount in payload["goods_by_type"]
            )
        )
    raise ValueError(f"unsupported action type {action_type.value}")


def _state_payload(state: GameState) -> dict[str, Any]:
    """Select all state that affects deterministic replay, including secrets."""

    return {
        "seed": state.seed,
        "round_index": state.round_index,
        "governor": state.governor,
        "initial_governor": state.initial_governor,
        "requested_governor": state.requested_governor,
        "phase": state.phase.value,
        "current_actor": state.current_actor,
        "current_role": state.current_role.value if state.current_role else None,
        "role_selection_position": state.role_selection_position,
        "available_roles": sorted(role.value for role in state.available_roles),
        "role_bonuses": {role.value: amount for role, amount in state.role_bonuses.items()},
        "face_up_plantations": [item.value for item in state.face_up_plantations],
        "plantation_deck": [item.value for item in state.plantation_deck],
        "plantation_discard": [item.value for item in state.plantation_discard],
        "quarry_supply": state.quarry_supply,
        "colonist_supply": state.colonist_supply,
        "colonist_ship": state.colonist_ship,
        "vp_supply": state.vp_supply,
        "vp_overflow": state.vp_overflow,
        "building_supply": {kind.value: amount for kind, amount in state.building_supply.items()},
        "goods_supply": {good.value: amount for good, amount in state.goods_supply.items()},
        "trading_house": [good.value for good in state.trading_house],
        "cargo_ships": [
            {
                "ship_id": ship.ship_id,
                "capacity": ship.capacity,
                "good": ship.good.value if ship.good else None,
                "load": ship.load,
            }
            for ship in state.cargo_ships
        ],
        "players": [
            {
                "seat": player.seat,
                "doubloons": player.doubloons,
                "secret_vp": player.secret_vp,
                "vp_chips_acquired": player.vp_chips_acquired,
                "vp_overflow": player.vp_overflow,
                "goods": {good.value: amount for good, amount in player.goods.items()},
                "plantations": [
                    {"kind": tile.kind.value, "colonists": tile.colonists}
                    for tile in player.plantations
                ],
                "quarries": [{"colonists": tile.colonists} for tile in player.quarries],
                "buildings": [
                    {"kind": building.kind.value, "colonists": building.colonists}
                    for building in player.buildings
                ],
                "san_juan_colonists": player.san_juan_colonists,
                "selected_role": player.selected_role.value if player.selected_role else None,
            }
            for player in state.players
        ],
        "selected_roles": [role.value for role in state.selected_roles],
        "triggered_end_conditions": sorted(state.triggered_end_conditions),
        "game_over": state.game_over,
        "final_scores": state.final_scores,
        "ranking": state.ranking,
        "ranking_groups": state.ranking_groups,
        "event_sequence": state.event_sequence,
        "events": [event_to_dict(event) for event in state.events],
        "phase_context": _jsonable(state.phase_context),
        "pending_decision": _jsonable(state.pending_decision),
        "rng_state": _jsonable(state.rng.getstate()),
        "vp_chips_acquired": {
            str(player.seat): player.vp_chips_acquired for player in state.players
        },
    }


def state_hash(state: GameState) -> str:
    """Return a stable SHA-256 hash of all rule-relevant state."""

    encoded = json.dumps(_state_payload(state), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Replay:
    """Serializable replay envelope."""

    ruleset_version: str
    engine_version: str
    replay_schema_version: int
    action_schema_version: int
    observation_schema_version: int
    seed: int
    requested_governor: int | None
    initial_governor: int
    seat_configuration: tuple[str, ...]
    semantic_actions: tuple[dict[str, Any], ...]
    events: tuple[dict[str, Any], ...]
    final_scores: tuple[tuple[int, int], ...]
    ranking_groups: tuple[tuple[int, ...], ...]
    state_hash: str

    @classmethod
    def from_state(
        cls,
        state: GameState,
        actions: Iterable[Action] = (),
        events: Iterable[Event] | None = None,
    ) -> "Replay":
        selected_events = tuple(events if events is not None else state.events)
        return cls(
            ruleset_version=state.config.ruleset_version,
            engine_version=state.config.engine_version,
            replay_schema_version=REPLAY_SCHEMA_VERSION,
            action_schema_version=state.config.action_schema_version,
            observation_schema_version=state.config.observation_schema_version,
            seed=state.seed,
            requested_governor=state.requested_governor,
            initial_governor=state.initial_governor,
            seat_configuration=state.config.player_names,
            semantic_actions=tuple(action_to_dict(action) for action in actions),
            events=tuple(event_to_dict(event) for event in selected_events),
            final_scores=tuple(sorted(state.final_scores.items())),
            ranking_groups=tuple(tuple(group) for group in state.ranking_groups),
            state_hash=state_hash(state),
        )

    def to_dict(self) -> dict[str, Any]:
        return cast(dict[str, Any], _jsonable(self))

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize a player replay without internal randomization metadata.

        Public replays intentionally never expose the seed.  The seed is
        sufficient to reconstruct the hidden plantation draw order, so it is
        retained only by the internal/debug envelope returned by ``to_dict``.
        """

        payload = self.to_dict()
        payload.pop("seed", None)
        return payload
