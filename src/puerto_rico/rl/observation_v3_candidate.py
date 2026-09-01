"""Optimized Observation v3 candidate encoder for the Stage F.7 ablation.

The F.6 prototype intentionally favored auditability over throughput and
recomputed the same public summaries for every relational group.  F.7 uses a
separate, explicitly versioned candidate encoder for ``V2+R2+R3+R4``.  The
implementation below computes the shared public summaries once with NumPy;
it does not alter the formal Observation v2 schema or the F.6 prototype.

Only rules-visible Observation v2 fields are accepted.  No GameState, hidden
deck order, RNG state, opponent secret VP, terminal outcome, or future action
is available to this module.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, Final

import numpy as np

from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.rl.observation import (
    POLICY_OBSERVATION_SPEC,
    validate_policy_observation,
)
from puerto_rico.rl.ppo import _FIELD_SCALE, ENCODER_FIELDS

V3_CANDIDATE_ID: Final[str] = "observation-v3-candidate-r2r3r4-v1"
V2_INPUT_DIMENSION: Final[int] = sum(
    math.prod(POLICY_OBSERVATION_SPEC.shapes[field]) for field in ENCODER_FIELDS
)
RELATIONAL_INPUT_DIMENSION: Final[int] = 17
V3_CANDIDATE_INPUT_DIMENSION: Final[int] = V2_INPUT_DIMENSION + RELATIONAL_INPUT_DIMENSION
RELATIONAL_GROUPS: Final[tuple[str, ...]] = (
    "R2_NEXT_ROUND_CONTROL",
    "R3_ROLE_BENEFICIARY",
    "R4_PUBLIC_THREAT",
)
RELATIONAL_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "NEXT_ROUND_POSITION",
    "NEXT_ROUND_INITIATIVE",
    "NEXT_ROUND_ROLE_AVAILABILITY",
    "NEXT_ROUND_ROLE_CONTROL_RISK",
    *(f"ROLE_BENEFICIARY_GAP_{role.value.upper()}" for role in Role),
    "PUBLIC_THREAT_RANK",
    "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_1",
    "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_2",
    "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_3",
    "PUBLIC_THREAT_GAP_TO_STRONGEST",
    "PUBLIC_THREAT_GAP_TO_SECOND",
)

_ALLOWED_INPUT_FIELDS: Final[frozenset[str]] = frozenset(POLICY_OBSERVATION_SPEC.shapes)
_FORBIDDEN_INPUT_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "secret_vp",
        "vp_chips",
        "plantation_deck",
        "hidden_deck",
        "rng",
        "rng_state",
        "future_rng",
        "future_action",
        "future_role_controller",
    }
)
_FORBIDDEN_TERMINAL_FIELDS: Final[frozenset[str]] = frozenset(
    {"final_scores", "rank_by_player"}
)

_BUILDINGS: Final[tuple[BuildingKind, ...]] = tuple(BUILDING_CATALOG)
_GOODS: Final[tuple[Good, ...]] = tuple(Good)
_PLANTATIONS: Final[tuple[PlantationType, ...]] = tuple(PlantationType)
_ROLES: Final[tuple[Role, ...]] = tuple(Role)
_BUILDING_INDEX: Final[Mapping[BuildingKind, int]] = MappingProxyType(
    {kind: index for index, kind in enumerate(_BUILDINGS)}
)
_GOOD_INDEX: Final[Mapping[Good, int]] = MappingProxyType(
    {good: index for index, good in enumerate(_GOODS)}
)
_ROLE_INDEX: Final[Mapping[Role, int]] = MappingProxyType(
    {role: index for index, role in enumerate(_ROLES)}
)
_PRODUCTION_BUILDING_INDICES: Final[tuple[tuple[int, ...], ...]] = (
    (),
    tuple(
        _BUILDING_INDEX[kind]
        for kind in (BuildingKind.SMALL_INDIGO_PLANT, BuildingKind.LARGE_INDIGO_PLANT)
    ),
    tuple(
        _BUILDING_INDEX[kind]
        for kind in (BuildingKind.SMALL_SUGAR_MILL, BuildingKind.LARGE_SUGAR_MILL)
    ),
    (_BUILDING_INDEX[BuildingKind.TOBACCO_STORAGE],),
    (_BUILDING_INDEX[BuildingKind.COFFEE_ROASTER],),
)
_KEY_ROLE_INDICES: Final[np.ndarray[Any, Any]] = np.asarray(
    [
        _ROLE_INDEX[Role.BUILDER],
        _ROLE_INDEX[Role.MAYOR],
        _ROLE_INDEX[Role.CRAFTSMAN],
        _ROLE_INDEX[Role.TRADER],
        _ROLE_INDEX[Role.CAPTAIN],
    ],
    dtype=np.intp,
)
_OFFICE_INDEX: Final[int] = _BUILDING_INDEX[BuildingKind.OFFICE]
_SMALL_MARKET_INDEX: Final[int] = _BUILDING_INDEX[BuildingKind.SMALL_MARKET]
_LARGE_MARKET_INDEX: Final[int] = _BUILDING_INDEX[BuildingKind.LARGE_MARKET]
_WHARF_INDEX: Final[int] = _BUILDING_INDEX[BuildingKind.WHARF]
_QUARRY_PLANTATION_INDEX: Final[int] = _PLANTATIONS.index(PlantationType.QUARRY)
_BUILDING_VP: Final[np.ndarray[Any, Any]] = np.asarray(
    [BUILDING_CATALOG[kind].vp for kind in _BUILDINGS], dtype=np.float64
)
_BUILDING_SLOTS: Final[np.ndarray[Any, Any]] = np.asarray(
    [BUILDING_CATALOG[kind].colonist_slots for kind in _BUILDINGS], dtype=np.float64
)
_GOOD_PRICES: Final[np.ndarray[Any, Any]] = np.asarray(
    [GOODS_CATALOG[good].trading_price for good in _GOODS], dtype=np.float64
)
_GOOD_SUPPLIES: Final[np.ndarray[Any, Any]] = np.asarray(
    [GOODS_CATALOG[good].supply for good in _GOODS], dtype=np.int64
)
_GOOD_CODES: Final[np.ndarray[Any, Any]] = np.arange(1, len(_GOODS) + 1, dtype=np.int64)
_BUILDING_VP_VALUES: Final[tuple[float, ...]] = tuple(
    float(BUILDING_CATALOG[kind].vp) for kind in _BUILDINGS
)
_BUILDING_SLOT_VALUES: Final[tuple[float, ...]] = tuple(
    float(BUILDING_CATALOG[kind].colonist_slots) for kind in _BUILDINGS
)
_GOOD_PRICE_VALUES: Final[tuple[float, ...]] = tuple(
    float(GOODS_CATALOG[good].trading_price) for good in _GOODS
)
_GOOD_SUPPLY_VALUES: Final[tuple[int, ...]] = tuple(
    int(GOODS_CATALOG[good].supply) for good in _GOODS
)


def _make_encoder_field_slices() -> tuple[tuple[str, int, int], ...]:
    result: list[tuple[str, int, int]] = []
    start = 0
    for field in ENCODER_FIELDS:
        end = start + math.prod(POLICY_OBSERVATION_SPEC.shapes[field])
        result.append((field, start, end))
        start = end
    return tuple(result)


_ENCODER_FIELD_SLICES: Final[tuple[tuple[str, int, int], ...]] = _make_encoder_field_slices()


def _validate_input(observation: Mapping[str, Any]) -> None:
    forbidden = _FORBIDDEN_INPUT_FIELDS.intersection(observation)
    if forbidden:
        raise ValueError(f"forbidden feature input keys: {sorted(forbidden)}")
    missing = _ALLOWED_INPUT_FIELDS.difference(observation)
    if missing:
        raise ValueError(f"Observation v2 is missing fields: {sorted(missing)}")
    unexpected = set(observation).difference(_ALLOWED_INPUT_FIELDS)
    if unexpected:
        raise ValueError(f"unexpected feature input keys: {sorted(unexpected)}")
    arrays = dict(observation)
    validate_policy_observation(arrays)
    terminal_values = {
        field: np.asarray(arrays[field])
        for field in _FORBIDDEN_TERMINAL_FIELDS
        if np.any(np.asarray(arrays[field]) != -1)
    }
    if terminal_values:
        raise ValueError(
            "terminal outcome fields are not allowed in relational features: "
            f"{sorted(terminal_values)}"
        )


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _gap(own: float, reference: float, scale: float) -> float:
    return max(-1.0, min(1.0, math.tanh((float(own) - float(reference)) / max(1.0, scale))))


def _encode_v2_valid(observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
    chunks = [
        np.asarray(observation[field], dtype=np.float32).reshape(-1) / _FIELD_SCALE[field]
        for field in ENCODER_FIELDS
    ]
    encoded = np.concatenate(chunks, dtype=np.float32)
    if encoded.shape != (V2_INPUT_DIMENSION,) or not np.isfinite(encoded).all():
        raise ValueError("encoded policy observation contains NaN or Inf")
    return encoded


def _public_summaries(
    observation: Mapping[str, Any],
) -> tuple[Any, list[list[float]], list[float], int]:
    """Compute all public summaries shared by R2, R3 and R4 once.

    This deliberately uses scalar indexing over the small fixed game schema.
    For these 4x25 arrays, avoiding many temporary NumPy arrays is materially
    faster than broad vectorization while preserving the prototype formulas.
    """

    players = observation["players"]
    goods = observation["player_goods"]
    island = observation["island"]
    buildings = observation["buildings"]
    roles = observation["roles"]
    ships = observation["ships"]
    trading_house = observation["trading_house"]

    building_counts: list[list[int]] = []
    building_occupied: list[list[int]] = []
    planted: list[list[int]] = []
    island_counts: list[int] = []
    for seat in range(4):
        building_counts.append([int(buildings[seat][index][0]) for index in range(len(_BUILDINGS))])
        building_occupied.append(
            [int(buildings[seat][index][1]) for index in range(len(_BUILDINGS))]
        )
        planted.append([int(island[seat][index][1]) for index in range(len(_GOODS))])
        island_counts.append(sum(int(island[seat][index][0]) for index in range(len(_PLANTATIONS))))

    theoretical: list[list[int]] = []
    for seat in range(4):
        values = [planted[seat][0]]
        for good_index in range(1, len(_GOODS)):
            production_capacity = sum(
                building_occupied[seat][index]
                for index in _PRODUCTION_BUILDING_INDICES[good_index]
            )
            values.append(min(planted[seat][good_index], production_capacity))
        theoretical.append(values)

    held = [
        sum(int(goods[seat][good_index]) for seat in range(4))
        for good_index in range(len(_GOODS))
    ]
    shipped = [0] * len(_GOODS)
    for ship in range(3):
        code = int(ships[ship][1])
        if 1 <= code <= len(_GOODS):
            shipped[code - 1] += int(ships[ship][2])
    in_house = [0] * len(_GOODS)
    for slot in range(4):
        code = int(trading_house[slot])
        if 1 <= code <= len(_GOODS):
            in_house[code - 1] += 1
    public_supply = [
        max(0, _GOOD_SUPPLY_VALUES[index] - held[index] - shipped[index] - in_house[index])
        for index in range(len(_GOODS))
    ]

    current_governor = int(observation["global_features"][3]) % 4
    current_positions = [(seat - current_governor) % 4 + 1 for seat in range(4)]
    order = sorted(range(4), key=current_positions.__getitem__)
    expected = [[0] * len(_GOODS) for _ in range(4)]
    for good_index in range(len(_GOODS)):
        remaining = public_supply[good_index]
        for seat in order:
            amount = min(theoretical[seat][good_index], remaining)
            expected[seat][good_index] = amount
            remaining -= amount

    adjusted_quantity = [float(sum(values)) for values in expected]
    adjusted_value = [
        sum(expected[seat][index] * _GOOD_PRICE_VALUES[index] for index in range(len(_GOODS)))
        for seat in range(4)
    ]

    house_present = [False] * len(_GOODS)
    for slot in range(4):
        code = int(trading_house[slot])
        if 1 <= code <= len(_GOODS):
            house_present[code - 1] = True
    trade_value: list[float] = []
    shipping_value: list[float] = []
    empty_capacity: list[float] = []
    for seat in range(4):
        office_active = building_occupied[seat][_OFFICE_INDEX] > 0
        market_bonus = (
            building_occupied[seat][_SMALL_MARKET_INDEX]
            + 2.0 * building_occupied[seat][_LARGE_MARKET_INDEX]
        )
        trade_value.append(
            sum(
                int(goods[seat][index]) * (_GOOD_PRICE_VALUES[index] + market_bonus)
                for index in range(len(_GOODS))
                if int(goods[seat][index]) > 0 and (not house_present[index] or office_active)
            )
        )
        wharf_active = building_occupied[seat][_WHARF_INDEX] > 0
        shipping_total = 0.0
        for good_index in range(len(_GOODS)):
            code = good_index + 1
            shipping_capacity: float = max(
                (
                    float(ships[ship][3])
                    for ship in range(3)
                    if int(ships[ship][1]) in (0, code)
                ),
                default=0.0,
            )
            goods_amount = float(goods[seat][good_index])
            shipping_amount: float = (
                goods_amount
                if wharf_active
                else min(goods_amount, shipping_capacity)
            )
            shipping_total += shipping_amount * (1.0 + _GOOD_PRICE_VALUES[good_index])
        shipping_value.append(shipping_total)
        empty_capacity.append(
            sum(
                max(
                    0.0,
                    building_counts[seat][index] * _BUILDING_SLOT_VALUES[index]
                    - building_occupied[seat][index],
                )
                for index in range(len(_BUILDINGS))
            )
        )

    role_values: list[list[float]] = [[0.0] * len(_ROLES) for _ in range(4)]
    for seat in range(4):
        island_pressure = max(0.0, 12.0 - island_counts[seat])
        role_values[seat][_ROLE_INDEX[Role.SETTLER]] = island_pressure * 1.2
        role_values[seat][_ROLE_INDEX[Role.MAYOR]] = (
            empty_capacity[seat] * 1.5 + island_pressure * 0.25
        )
        role_values[seat][_ROLE_INDEX[Role.BUILDER]] = (
            float(players[seat][1]) * 1.4
            + float(island[seat][_QUARRY_PLANTATION_INDEX][1]) * 2.0
            + empty_capacity[seat] * 0.25
        )
        role_values[seat][_ROLE_INDEX[Role.CRAFTSMAN]] = adjusted_value[seat] + sum(
            amount > 0 for amount in theoretical[seat]
        ) * 2.0
        role_values[seat][_ROLE_INDEX[Role.TRADER]] = (
            trade_value[seat]
            + building_occupied[seat][_SMALL_MARKET_INDEX]
            + 2.0 * building_occupied[seat][_LARGE_MARKET_INDEX]
        )
        role_values[seat][_ROLE_INDEX[Role.CAPTAIN]] = (
            shipping_value[seat] + adjusted_quantity[seat]
        )
        role_values[seat][_ROLE_INDEX[Role.PROSPECTOR]] = 0.5 + float(
            roles[_ROLE_INDEX[Role.PROSPECTOR]][1]
        )

    assets: list[float] = []
    for seat in range(4):
        building_points = sum(
            building_counts[seat][index] * _BUILDING_VP_VALUES[index]
            for index in range(len(_BUILDINGS))
        )
        public_goods_value = sum(
            int(goods[seat][index]) * (1.0 + _GOOD_PRICE_VALUES[index])
            for index in range(len(_GOODS))
        )
        assets.append(
            building_points
            + shipping_value[seat] * 0.45
            + trade_value[seat] * 0.30
            + float(players[seat][1]) * 0.20
            + public_goods_value * 0.10
            + float(players[seat][11]) * 0.05
        )
    return roles, role_values, assets, current_governor


def _build_relational_valid(observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
    roles, role_values, assets, current_governor = _public_summaries(observation)

    next_governor = (current_governor + 1) % 4
    next_position = (-next_governor) % 4 + 1
    initiative = (5.0 - next_position) / 4.0
    available = float(roles[_KEY_ROLE_INDICES, 0].sum()) / len(_KEY_ROLE_INDICES)
    contested = 0.0
    for role_index in _KEY_ROLE_INDICES.tolist():
        if roles[role_index, 0] <= 0:
            continue
        opponent_best = max(role_values[seat][role_index] for seat in range(1, 4))
        contested += _clip01(
            (opponent_best - float(role_values[0][role_index]) + 4.0) / 12.0
        )
    contested /= len(_KEY_ROLE_INDICES)
    risk = _clip01(
        ((next_position - 1) / 3.0) * 0.55
        + (1.0 - available) * 0.25
        + contested * 0.20
    )
    r2 = [1.0 - (next_position - 1) / 3.0, initiative, available, risk]

    role_gaps = [
        _gap(
            float(role_values[0][index]),
            max(role_values[seat][index] for seat in range(1, 4)),
            12.0,
        )
        for index in range(len(_ROLES))
    ]

    opponent_order = sorted(
        range(1, 4), key=lambda seat: (-float(assets[seat]), seat)
    )
    rank = 1 + sum(float(score) > float(assets[0]) for score in assets)
    strongest = opponent_order[0]
    second = opponent_order[1]
    r4 = [
        1.0 - (rank - 1) / 3.0,
        float(strongest == 1),
        float(strongest == 2),
        float(strongest == 3),
        _gap(float(assets[0]), float(assets[strongest]), 15.0),
        _gap(float(assets[0]), float(assets[second]), 15.0),
    ]
    vector = np.asarray([*r2, *role_gaps, *r4], dtype=np.float32)
    if vector.shape != (RELATIONAL_INPUT_DIMENSION,):
        raise ValueError(f"candidate relational vector has unexpected shape {vector.shape}")
    if not np.isfinite(vector).all() or np.any(vector < -1.000001) or np.any(vector > 1.000001):
        raise ValueError("candidate relational vector is outside finite [-1, 1] bounds")
    return vector


def build_candidate_relational_features(
    observation: Mapping[str, Any], *, validate: bool = True
) -> np.ndarray[Any, Any]:
    """Build the frozen-data-equivalent R2+R3+R4 feature vector."""

    if validate:
        _validate_input(observation)
    return _build_relational_valid(observation)


def validate_candidate_input(observation: Mapping[str, Any]) -> None:
    """Validate the public Observation v2 boundary used by the fast path."""

    _validate_input(observation)


def encode_candidate_observation(
    observation: Mapping[str, Any], *, validate: bool = True
) -> np.ndarray[Any, Any]:
    """Encode v2's exact 447 dimensions followed by the 17 candidate values."""

    if validate:
        _validate_input(observation)
    base = _encode_v2_valid(observation)
    relational = _build_relational_valid(observation)
    encoded = np.concatenate((base, relational), dtype=np.float32)
    if encoded.shape != (V3_CANDIDATE_INPUT_DIMENSION,) or not np.isfinite(encoded).all():
        raise ValueError("candidate policy observation contains NaN or Inf")
    return encoded


def _build_relational_batch(observations: Sequence[Mapping[str, Any]]) -> np.ndarray[Any, Any]:
    """Build R2+R3+R4 for a small vectorized policy batch."""

    count = len(observations)
    if count == 0:
        return np.empty((0, RELATIONAL_INPUT_DIMENSION), dtype=np.float32)
    # The observation fields already have fixed NumPy shapes and dtypes.  A
    # single array conversion per field avoids the extra per-lane ``asarray``
    # and stack dispatches that dominated the batch-size-four profile.
    players = np.asarray([item["players"] for item in observations], dtype=np.int32)
    goods = np.asarray([item["player_goods"] for item in observations], dtype=np.int32)
    island = np.asarray([item["island"] for item in observations], dtype=np.int32)
    buildings = np.asarray([item["buildings"] for item in observations], dtype=np.int32)
    roles = np.asarray([item["roles"] for item in observations], dtype=np.int32)
    ships = np.asarray([item["ships"] for item in observations], dtype=np.int32)
    trading_house = np.asarray(
        [item["trading_house"] for item in observations], dtype=np.int32
    )
    row_indices = np.arange(count)

    planted = island[:, :, : len(_GOODS), 1]
    building_occupied = buildings[:, :, :, 1]
    building_count = buildings[:, :, :, 0]
    theoretical = np.empty((count, 4, len(_GOODS)), dtype=np.int64)
    theoretical[:, :, 0] = planted[:, :, 0]
    for good_index in range(1, len(_GOODS)):
        capacity = building_occupied[:, :, _PRODUCTION_BUILDING_INDICES[good_index]].sum(axis=2)
        theoretical[:, :, good_index] = np.minimum(planted[:, :, good_index], capacity)

    held = goods.sum(axis=1)
    shipped = np.where(
        ships[:, :, 1, None] == _GOOD_CODES[None, None, :],
        ships[:, :, 2, None],
        0,
    ).sum(axis=1)
    in_house = (
        trading_house[:, :, None] == _GOOD_CODES[None, None, :]
    ).sum(axis=1)
    public_supply = np.maximum(0, _GOOD_SUPPLIES[None, :] - held - shipped - in_house)

    current_governor = np.asarray(
        [int(item["global_features"][3]) % 4 for item in observations], dtype=np.int64
    )
    current_positions = (np.arange(4)[None, :] - current_governor[:, None]) % 4 + 1
    order = np.argsort(current_positions, axis=1, kind="stable")
    expected = np.zeros_like(theoretical)
    for good_index in range(len(_GOODS)):
        remaining = public_supply[:, good_index].astype(np.int64, copy=True)
        for order_index in range(4):
            seats = order[:, order_index]
            amount = np.minimum(
                theoretical[row_indices, seats, good_index],
                remaining,
            )
            expected[row_indices, seats, good_index] = amount
            remaining -= amount

    adjusted_quantity = expected.sum(axis=2).astype(np.float64)
    adjusted_value = expected @ _GOOD_PRICES
    house_present = np.any(
        trading_house[:, :, None] == _GOOD_CODES[None, None, :], axis=1
    )
    office_active = building_occupied[:, :, _OFFICE_INDEX] > 0
    market_bonus = building_occupied[:, :, _SMALL_MARKET_INDEX] + 2.0 * building_occupied[
        :, :, _LARGE_MARKET_INDEX
    ]
    sellable = (goods > 0) & (~house_present[:, None, :] | office_active[:, :, None])
    trade_value = (
        goods * (_GOOD_PRICES[None, None, :] + market_bonus[:, :, None]) * sellable
    ).sum(axis=2)

    ship_codes = ships[:, :, 1]
    ship_remaining = ships[:, :, 3].astype(np.float64, copy=False)
    compatible = (ship_codes[:, None, :] == 0) | (
        ship_codes[:, None, :] == _GOOD_CODES[None, :, None]
    )
    shipping_capacity = np.where(compatible, ship_remaining[:, None, :], 0.0).max(axis=2)
    direct = np.minimum(goods, shipping_capacity[:, None, :])
    wharf_active = building_occupied[:, :, _WHARF_INDEX] > 0
    direct = np.where(wharf_active[:, :, None], goods, direct)
    shipping_value = (direct * (1.0 + _GOOD_PRICES[None, None, :])).sum(axis=2)

    empty_capacity = np.maximum(
        0.0,
        building_count * _BUILDING_SLOTS[None, None, :] - building_occupied,
    ).sum(axis=2)
    island_count = island[:, :, :, 0].sum(axis=2)
    quarry_occupied = island[:, :, _QUARRY_PLANTATION_INDEX, 1]
    pressure = np.maximum(0.0, 12.0 - island_count)
    role_values = np.empty((count, 4, len(_ROLES)), dtype=np.float64)
    role_values[:, :, _ROLE_INDEX[Role.SETTLER]] = pressure * 1.2
    role_values[:, :, _ROLE_INDEX[Role.MAYOR]] = empty_capacity * 1.5 + pressure * 0.25
    role_values[:, :, _ROLE_INDEX[Role.BUILDER]] = (
        players[:, :, 1] * 1.4 + quarry_occupied * 2.0 + empty_capacity * 0.25
    )
    role_values[:, :, _ROLE_INDEX[Role.CRAFTSMAN]] = adjusted_value + (
        theoretical > 0
    ).sum(axis=2) * 2.0
    role_values[:, :, _ROLE_INDEX[Role.TRADER]] = trade_value + market_bonus
    role_values[:, :, _ROLE_INDEX[Role.CAPTAIN]] = shipping_value + adjusted_quantity
    role_values[:, :, _ROLE_INDEX[Role.PROSPECTOR]] = (
        0.5 + roles[:, None, _ROLE_INDEX[Role.PROSPECTOR], 1]
    )

    building_points = building_count @ _BUILDING_VP
    public_goods_value = goods @ (1.0 + _GOOD_PRICES)
    assets = (
        building_points
        + shipping_value * 0.45
        + trade_value * 0.30
        + players[:, :, 1] * 0.20
        + public_goods_value * 0.10
        + players[:, :, 11] * 0.05
    )

    next_governor = (current_governor + 1) % 4
    next_position = (-next_governor) % 4 + 1
    initiative = (5.0 - next_position) / 4.0
    available = roles[:, _KEY_ROLE_INDICES, 0].sum(axis=1) / len(_KEY_ROLE_INDICES)
    role_available = roles[:, _KEY_ROLE_INDICES, 0] > 0
    opponent_best = role_values[:, 1:, _KEY_ROLE_INDICES].max(axis=1)
    contested = np.where(
        role_available,
        np.clip(
            (
                opponent_best
                - role_values[:, 0, _KEY_ROLE_INDICES]
                + 4.0
            )
            / 12.0,
            0.0,
            1.0,
        ),
        0.0,
    ).sum(axis=1) / len(_KEY_ROLE_INDICES)
    risk = np.clip(
        ((next_position - 1) / 3.0) * 0.55
        + (1.0 - available) * 0.25
        + contested * 0.20,
        0.0,
        1.0,
    )
    role_gaps = np.tanh(
        (role_values[:, 0, :] - role_values[:, 1:, :].max(axis=1)) / 12.0
    )
    opponent_order = np.argsort(-assets[:, 1:], axis=1, kind="stable") + 1
    rank = 1 + (assets > assets[:, 0, None]).sum(axis=1)
    strongest = opponent_order[:, 0]
    second = opponent_order[:, 1]
    r4 = np.column_stack(
        (
            1.0 - (rank - 1) / 3.0,
            strongest == 1,
            strongest == 2,
            strongest == 3,
            np.tanh((assets[:, 0] - assets[row_indices, strongest]) / 15.0),
            np.tanh((assets[:, 0] - assets[row_indices, second]) / 15.0),
        )
    )
    relational = np.concatenate(
        (
            np.column_stack((1.0 - (next_position - 1) / 3.0, initiative, available, risk)),
            role_gaps,
            r4,
        ),
        axis=1,
    ).astype(np.float32, copy=False)
    if relational.shape != (count, RELATIONAL_INPUT_DIMENSION):
        raise ValueError(f"candidate relational batch has unexpected shape {relational.shape}")
    if not np.isfinite(relational).all() or np.any(relational < -1.000001) or np.any(
        relational > 1.000001
    ):
        raise ValueError("candidate relational batch is outside finite [-1, 1] bounds")
    return relational


def encode_candidate_observations(
    observations: Sequence[Mapping[str, Any]], *, validate: bool = True
) -> np.ndarray[Any, Any]:
    """Encode a small batch, amortizing relational aggregation over lanes."""

    items = tuple(observations)
    if validate:
        for observation in items:
            _validate_input(observation)
    if not items:
        return np.empty((0, V3_CANDIDATE_INPUT_DIMENSION), dtype=np.float32)
    # The formal v2 encoder validates each mapping independently.  After the
    # The caller has completed the same boundary check for every lane.  Fill
    # one fixed buffer directly to avoid 11 small Python-level concatenations
    # per inference batch.
    base = np.empty((len(items), V2_INPUT_DIMENSION), dtype=np.float32)
    for field, start, end in _ENCODER_FIELD_SLICES:
        values = np.asarray(
            [item[field] for item in items], dtype=np.float32
        ).reshape(len(items), -1)
        base[:, start:end] = values / _FIELD_SCALE[field]
    relational = _build_relational_batch(items)
    encoded = np.empty((len(items), V3_CANDIDATE_INPUT_DIMENSION), dtype=np.float32)
    encoded[:, :V2_INPUT_DIMENSION] = base
    encoded[:, V2_INPUT_DIMENSION:] = relational
    if (
        encoded.shape != (len(items), V3_CANDIDATE_INPUT_DIMENSION)
        or not np.isfinite(encoded).all()
    ):
        raise ValueError("candidate policy observation batch contains NaN or Inf")
    return encoded


def validate_candidate_observation_vector(vector: np.ndarray[Any, Any]) -> None:
    """Validate the candidate input width and finite-value contract."""

    values = np.asarray(vector)
    if values.shape != (V3_CANDIDATE_INPUT_DIMENSION,):
        raise ValueError(f"invalid candidate observation shape {values.shape}")
    if str(values.dtype) != "float32":
        raise ValueError(f"candidate observation dtype must be float32, got {values.dtype}")
    if not np.isfinite(values).all():
        raise ValueError("candidate observation contains NaN or Inf")


__all__ = [
    "RELATIONAL_FEATURE_NAMES",
    "RELATIONAL_GROUPS",
    "RELATIONAL_INPUT_DIMENSION",
    "V2_INPUT_DIMENSION",
    "V3_CANDIDATE_ID",
    "V3_CANDIDATE_INPUT_DIMENSION",
    "build_candidate_relational_features",
    "encode_candidate_observation",
    "encode_candidate_observations",
    "validate_candidate_input",
    "validate_candidate_observation_vector",
]
