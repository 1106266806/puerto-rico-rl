"""Structured and fixed-shape policy observations."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np

from puerto_rico.core.enums import BuildingKind, Good, InformationMode, Phase, PlantationType, Role
from puerto_rico.core.model import GameState
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.action_codec import ActionCodec

OBSERVATION_SCHEMA_VERSION: Final[int] = 2
PLAYER_FEATURES: Final[int] = 12
GLOBAL_FEATURES: Final[int] = 12


@dataclass(frozen=True, slots=True)
class ObservationSpec:
    """Versioned shape and dtype contract for policy observations."""

    schema_version: int
    shapes: Mapping[str, tuple[int, ...]]
    dtypes: Mapping[str, str]


_BUILDING_INDEX = {kind: index for index, kind in enumerate(BuildingKind)}
_PLANTATION_INDEX = {kind: index for index, kind in enumerate(PlantationType)}
_ROLE_INDEX = {role: index for index, role in enumerate(Role)}
_PHASE_INDEX = {phase: index for index, phase in enumerate(Phase)}

POLICY_OBSERVATION_SPEC = ObservationSpec(
    schema_version=OBSERVATION_SCHEMA_VERSION,
    shapes=MappingProxyType(
        {
            "global_features": (GLOBAL_FEATURES,),
            "players": (4, PLAYER_FEATURES),
            "player_goods": (4, len(Good)),
            "island": (4, len(PlantationType), 2),
            "buildings": (4, len(_BUILDING_INDEX), 3),
            "roles": (len(Role), 2),
            "ships": (3, 4),
            "visible_plantations": (5,),
            "trading_house": (4,),
            "final_scores": (4,),
            "rank_by_player": (4,),
            "action_mask": (ActionCodec.action_space_size,),
            "observation_schema_version": (1,),
        }
    ),
    dtypes=MappingProxyType(
        {
            "global_features": "int32",
            "players": "int32",
            "player_goods": "int32",
            "island": "int32",
            "buildings": "int32",
            "roles": "int32",
            "ships": "int32",
            "visible_plantations": "int32",
            "trading_house": "int32",
            "final_scores": "int32",
            "rank_by_player": "int32",
            "action_mask": "bool",
            "observation_schema_version": "int32",
        }
    ),
)


def _relative_seat(viewer_id: int, absolute_seat: int, player_count: int = 4) -> int:
    return (absolute_seat - viewer_id) % player_count


def _canonical_order(viewer_id: int, player_count: int = 4) -> list[int]:
    return [(viewer_id + offset) % player_count for offset in range(player_count)]


def _relative_event(event: dict[str, Any], viewer_id: int) -> dict[str, Any]:
    """Keep public absolute ids while adding canonical relative ids."""

    result = dict(event)
    for field in ("actor", "player"):
        value = event.get(field)
        if isinstance(value, int):
            result[f"relative_{field}"] = _relative_seat(viewer_id, value)
    return result


def observe(state: GameState, player_id: int) -> dict[str, Any]:
    """Return a canonical rules-visible structured observation.

    ``seat`` and other public ids remain absolute for replay/debug consumers;
    ``relative_seat`` and the ordering of ``players`` provide the canonical
    policy perspective.  Fixed-shape training tensors are produced by
    :func:`policy_observation`.
    """

    result = serialize_view(state, player_id, InformationMode.RULES_VISIBLE)
    order = _canonical_order(player_id, len(state.players))
    players_by_seat = {int(player["seat"]): player for player in result["players"]}
    canonical_players: list[dict[str, Any]] = []
    for relative_seat, absolute_seat in enumerate(order):
        player = dict(players_by_seat[absolute_seat])
        player["absolute_seat"] = absolute_seat
        player["relative_seat"] = relative_seat
        canonical_players.append(player)
    result["players"] = canonical_players
    result["governor_relative_seat"] = _relative_seat(player_id, state.governor)
    result["current_actor_relative_seat"] = (
        None
        if state.current_actor is None
        else _relative_seat(player_id, state.current_actor)
    )
    result["events"] = [_relative_event(event, player_id) for event in result["events"]]
    result["observation_schema_version"] = OBSERVATION_SCHEMA_VERSION
    return result


def _good_index(good: Any) -> int:
    return list(Good).index(good)


def _role_code(role: Role | None) -> int:
    return 0 if role is None else _ROLE_INDEX[role] + 1


def _phase_code(phase: Phase) -> int:
    return _PHASE_INDEX[phase]


def policy_observation(
    state: GameState,
    player_id: int,
    action_mask: tuple[bool, ...] | None = None,
) -> dict[str, np.ndarray[Any, Any]]:
    """Encode a rules-visible observation into fixed-shape NumPy arrays.

    The player axis is canonicalized to ``viewer, clockwise next, opposite,
    clockwise previous``.  Secret opponent VP is represented only by ``-1``
    plus a hidden flag; hidden deck order, RNG state, and event history are not
    encoded in the policy contract.
    """

    if player_id not in range(len(state.players)):
        raise ValueError("player_id must identify one of the four players")
    order = _canonical_order(player_id, len(state.players))
    players = np.zeros((4, PLAYER_FEATURES), dtype=np.int32)
    player_goods = np.zeros((4, len(Good)), dtype=np.int32)
    island = np.zeros((4, len(PlantationType), 2), dtype=np.int32)
    buildings = np.zeros((4, len(_BUILDING_INDEX), 3), dtype=np.int32)
    for relative_seat, absolute_seat in enumerate(order):
        player = state.players[absolute_seat]
        visible_vp = player.secret_vp if absolute_seat == player_id else -1
        players[relative_seat] = (
            relative_seat,
            player.doubloons,
            visible_vp,
            int(absolute_seat != player_id),
            player.san_juan_colonists,
            player.total_goods,
            len(player.plantations),
            len(player.quarries),
            int(absolute_seat == state.governor),
            int(absolute_seat == state.current_actor),
            _role_code(player.selected_role),
            player.total_colonists,
        )
        for good, amount in player.goods.items():
            player_goods[relative_seat, _good_index(good)] = amount
        for tile in (*player.plantations, *player.quarries):
            index = _PLANTATION_INDEX[tile.kind]
            island[relative_seat, index, 0] += 1
            island[relative_seat, index, 1] += tile.colonists
        for building in player.buildings:
            index = _BUILDING_INDEX[building.kind]
            buildings[relative_seat, index, 0] += 1
            buildings[relative_seat, index, 1] += building.colonists
            buildings[relative_seat, index, 2] += building.colonist_slots

    roles = np.zeros((len(Role), 2), dtype=np.int32)
    for role, index in _ROLE_INDEX.items():
        roles[index] = (int(role in state.available_roles), state.role_bonuses[role])

    ships = np.zeros((3, 4), dtype=np.int32)
    for index, ship in enumerate(state.cargo_ships):
        ships[index] = (
            ship.capacity,
            0 if ship.good is None else _good_index(ship.good) + 1,
            ship.load,
            ship.remaining_capacity,
        )

    visible_plantations = np.zeros(5, dtype=np.int32)
    for index, plantation in enumerate(state.face_up_plantations[:5]):
        visible_plantations[index] = _PLANTATION_INDEX[plantation] + 1
    trading_house = np.zeros(4, dtype=np.int32)
    for index, good in enumerate(state.trading_house[:4]):
        trading_house[index] = _good_index(good) + 1

    current_role = 0 if state.current_role is None else _ROLE_INDEX[state.current_role] + 1
    current_actor_relative = (
        -1 if state.current_actor is None else _relative_seat(player_id, state.current_actor)
    )
    global_features = np.array(
        [
            state.round_index,
            _phase_code(state.phase),
            current_role,
            _relative_seat(player_id, state.governor),
            current_actor_relative,
            state.colonist_supply,
            state.colonist_ship,
            state.quarry_supply,
            state.vp_supply,
            state.vp_overflow,
            len(state.trading_house),
            int(state.game_over),
        ],
        dtype=np.int32,
    )

    final_scores = np.full(4, -1, dtype=np.int32)
    rank_values = np.full(4, -1, dtype=np.int32)
    if state.game_over:
        competition_ranks: dict[int, int] = {}
        competition_rank = 1
        for group in state.ranking_groups:
            competition_ranks.update({seat: competition_rank for seat in group})
            competition_rank += len(group)
        for relative_seat, absolute_seat in enumerate(order):
            final_scores[relative_seat] = state.final_scores[absolute_seat]
            rank_values[relative_seat] = competition_ranks[absolute_seat]

    if action_mask is None:
        action_mask = ActionCodec.legal_action_mask(state)
    if len(action_mask) != ActionCodec.action_space_size:
        raise ValueError("action mask does not match the current action schema")

    result: dict[str, np.ndarray[Any, Any]] = {
        "global_features": global_features,
        "players": players,
        "player_goods": player_goods,
        "island": island,
        "buildings": buildings,
        "roles": roles,
        "ships": ships,
        "visible_plantations": visible_plantations,
        "trading_house": trading_house,
        "final_scores": final_scores,
        "rank_by_player": rank_values,
        "action_mask": np.asarray(action_mask, dtype=np.bool_),
        "observation_schema_version": np.asarray([OBSERVATION_SCHEMA_VERSION], dtype=np.int32),
    }
    validate_policy_observation(result)
    return result


def validate_policy_observation(observation: Mapping[str, np.ndarray[Any, Any]]) -> None:
    """Raise if a policy observation violates the versioned contract."""

    for name, shape in POLICY_OBSERVATION_SPEC.shapes.items():
        value = observation.get(name)
        if value is None or tuple(value.shape) != shape:
            raise ValueError(f"observation field {name} has shape {getattr(value, 'shape', None)}")
        if str(value.dtype) != POLICY_OBSERVATION_SPEC.dtypes[name]:
            raise ValueError(f"observation field {name} has dtype {value.dtype}")
    version = observation.get("observation_schema_version")
    if (
        version is None
        or tuple(version.shape) != (1,)
        or int(version[0]) != OBSERVATION_SCHEMA_VERSION
    ):
        raise ValueError("observation_schema_version field is invalid")
