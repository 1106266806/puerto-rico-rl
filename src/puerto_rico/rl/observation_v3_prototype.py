"""Public-information relational features for the Stage F.6 prototype.

This module is deliberately not part of the formal policy observation schema.
It accepts a rules-visible Observation v2, derives bounded relational features,
and returns a separate prototype vector for frozen-data probes.  It never
accepts a ``GameState`` and never reads hidden deck order, RNG state, opponent
secret VP, terminal outcomes, or future actions.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np

from puerto_rico.bots.cross_round_planning import (
    ONE_PRODUCTION_CYCLE_LEAD,
    current_round_positions,
    next_round_position,
    production_handoff_risk,
    production_role_scarcity,
    production_window_control,
    public_goods_supply,
)
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind, Good, PlantationType, Role
from puerto_rico.rl.observation import (
    POLICY_OBSERVATION_SPEC,
    validate_policy_observation,
)

PROTOTYPE_ID: Final[str] = "observation-v3-prototype-1"
PROTOTYPE_MAX_DIMENSIONS: Final[int] = 64
PUBLIC_FEATURE_INPUTS: Final[frozenset[str]] = frozenset(
    {
        "global_features",
        "players",
        "player_goods",
        "island",
        "buildings",
        "roles",
        "ships",
        "visible_plantations",
        "trading_house",
    }
)
FORBIDDEN_FEATURE_INPUTS: Final[frozenset[str]] = frozenset(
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
FORBIDDEN_TERMINAL_FIELDS: Final[frozenset[str]] = frozenset({"final_scores", "rank_by_player"})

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
_PLANTATION_INDEX: Final[Mapping[PlantationType, int]] = MappingProxyType(
    {kind: index for index, kind in enumerate(_PLANTATIONS)}
)
_KEY_ROLES: Final[tuple[Role, ...]] = (
    Role.BUILDER,
    Role.MAYOR,
    Role.CRAFTSMAN,
    Role.TRADER,
    Role.CAPTAIN,
)
_PRODUCTION_BUILDINGS: Final[Mapping[Good, tuple[BuildingKind, ...]]] = MappingProxyType(
    {
        Good.INDIGO: (BuildingKind.SMALL_INDIGO_PLANT, BuildingKind.LARGE_INDIGO_PLANT),
        Good.SUGAR: (BuildingKind.SMALL_SUGAR_MILL, BuildingKind.LARGE_SUGAR_MILL),
        Good.TOBACCO: (BuildingKind.TOBACCO_STORAGE,),
        Good.COFFEE: (BuildingKind.COFFEE_ROASTER,),
    }
)

FEATURE_GROUPS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "R1_RELATIVE_ADVANTAGE": (
            "RELATIVE_PRODUCTION_VALUE_VS_STRONGEST",
            "RELATIVE_PRODUCTION_VALUE_VS_AVERAGE",
            "RELATIVE_PRODUCTION_QUANTITY_VS_STRONGEST",
            "RELATIVE_PRODUCTION_QUANTITY_VS_AVERAGE",
            "RELATIVE_TRADE_VALUE_VS_STRONGEST",
            "RELATIVE_TRADE_VALUE_VS_AVERAGE",
            "RELATIVE_SHIPPING_VALUE_VS_STRONGEST",
            "RELATIVE_SHIPPING_VALUE_VS_AVERAGE",
            "RELATIVE_PRODUCTION_SUPPLY_HEADROOM",
        ),
        "R2_NEXT_ROUND_CONTROL": (
            "NEXT_ROUND_POSITION",
            "NEXT_ROUND_INITIATIVE",
            "NEXT_ROUND_ROLE_AVAILABILITY",
            "NEXT_ROUND_ROLE_CONTROL_RISK",
        ),
        "R3_ROLE_BENEFICIARY": tuple(
            f"ROLE_BENEFICIARY_GAP_{role.value.upper()}" for role in _ROLES
        ),
        "R4_PUBLIC_THREAT": (
            "PUBLIC_THREAT_RANK",
            "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_1",
            "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_2",
            "PUBLIC_THREAT_STRONGEST_OPPONENT_REL_3",
            "PUBLIC_THREAT_GAP_TO_STRONGEST",
            "PUBLIC_THREAT_GAP_TO_SECOND",
        ),
        "R5_PRODUCTION_TIMING": (
            "PRODUCTION_HANDOFF_RISK",
            "PRODUCTION_WINDOW_URGENCY",
            "PRODUCTION_ROLE_SCARCITY",
        ),
        "R6_GOODS_EXIT_SAFETY": (
            *(f"GOODS_EXIT_SAFETY_{good.value.upper()}" for good in _GOODS),
            "GOODS_EXIT_SAFETY_GENERAL",
            "GOODS_EXIT_SAFETY_LUXURY_PROTECTION",
        ),
        "R7_ENDGAME_RELATIONAL": (
            "ENDGAME_LEADER_GAP",
            "ENDGAME_CITY_PRESSURE",
            "ENDGAME_COLONIST_PRESSURE",
            "ENDGAME_VP_SUPPLY_PRESSURE",
            "ENDGAME_TRIGGER_CONTROL",
        ),
        "R8_ECONOMIC_CONVERSION": (
            "PRODUCTION_TO_TRADE_CONVERSION",
            "PRODUCTION_TO_SHIP_CONVERSION",
            "MONEY_TO_BUILDING_CONVERSION",
            "STAFFED_CAPACITY_TO_GOODS_CONVERSION",
            "COMBINED_ECONOMIC_CONVERSION",
        ),
    }
)

GROUP_ORDER: Final[tuple[str, ...]] = tuple(FEATURE_GROUPS)
PROTOTYPE_FEATURE_NAMES: Final[tuple[str, ...]] = tuple(
    name for group in GROUP_ORDER for name in FEATURE_GROUPS[group]
)

_GROUP_SOURCE_FIELDS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "R1_RELATIVE_ADVANTAGE": (
            "players",
            "player_goods",
            "island",
            "buildings",
            "ships",
            "trading_house",
            "global_features",
        ),
        "R2_NEXT_ROUND_CONTROL": ("global_features", "roles", "players", "buildings"),
        "R3_ROLE_BENEFICIARY": (
            "players",
            "player_goods",
            "island",
            "buildings",
            "roles",
            "ships",
            "trading_house",
            "global_features",
        ),
        "R4_PUBLIC_THREAT": (
            "players",
            "player_goods",
            "island",
            "buildings",
            "ships",
            "trading_house",
        ),
        "R5_PRODUCTION_TIMING": (
            "global_features",
            "players",
            "player_goods",
            "island",
            "buildings",
            "ships",
            "trading_house",
        ),
        "R6_GOODS_EXIT_SAFETY": (
            "player_goods",
            "buildings",
            "ships",
            "trading_house",
        ),
        "R7_ENDGAME_RELATIONAL": (
            "global_features",
            "players",
            "player_goods",
            "island",
            "buildings",
            "ships",
            "trading_house",
        ),
        "R8_ECONOMIC_CONVERSION": (
            "players",
            "player_goods",
            "island",
            "buildings",
            "ships",
            "trading_house",
            "global_features",
        ),
    }
)
_GROUP_PROOFS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "R1_RELATIVE_ADVANTAGE": (
            "Only current public player, resource, building and ship state "
            "is aggregated by relative seat."
        ),
        "R2_NEXT_ROUND_CONTROL": (
            "Seat order and currently available public roles are rotated "
            "from the viewer perspective."
        ),
        "R3_ROLE_BENEFICIARY": (
            "Role values are deterministic public structural estimates, "
            "not future actions or outcomes."
        ),
        "R4_PUBLIC_THREAT": (
            "Threat rank uses public assets and conversion potential, "
            "never secret VP or winning probability."
        ),
        "R5_PRODUCTION_TIMING": (
            "Timing signals are derived from current public production, "
            "order, supply and exit state."
        ),
        "R6_GOODS_EXIT_SAFETY": (
            "Exit fractions use visible goods, physical ships, Warehouse and Wharf state."
        ),
        "R7_ENDGAME_RELATIONAL": (
            "Endgame pressure uses public city, colonist, VP-supply and current-role state."
        ),
        "R8_ECONOMIC_CONVERSION": (
            "Conversion features describe current legal structural paths "
            "and do not inspect terminal results."
        ),
    }
)
_GROUP_ASSUMPTIONS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "R1_RELATIVE_ADVANTAGE": (
            "catalog prices and production capacities are current Basic Game facts",
        ),
        "R2_NEXT_ROUND_CONTROL": ("next Governor follows the public canonical seat rotation",),
        "R3_ROLE_BENEFICIARY": ("role benefit is a bounded proxy rather than a policy oracle",),
        "R4_PUBLIC_THREAT": ("public asset pressure is not equivalent to winning probability",),
        "R5_PRODUCTION_TIMING": (
            "public goods supply can be reconstructed from visible token locations",
        ),
        "R6_GOODS_EXIT_SAFETY": (
            "Warehouse is residual storage protection and does not cancel mandatory shipment",
        ),
        "R7_ENDGAME_RELATIONAL": ("terminal pressure is estimated from current public resources",),
        "R8_ECONOMIC_CONVERSION": ("conversion is potential, not realized terminal conversion",),
    }
)


@dataclass(frozen=True, slots=True)
class FeatureSpec:
    """Registry metadata for one scalar prototype feature."""

    feature_id: str
    name: str
    group: str
    normalization: str
    source_fields: tuple[str, ...]
    public_info_proof: str
    rule_assumptions: tuple[str, ...]
    status: str = "PROPOSED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature_id": self.feature_id,
            "name": self.name,
            "group": self.group,
            "dimension": 1,
            "normalization": self.normalization,
            "source_fields": list(self.source_fields),
            "public_info_proof": self.public_info_proof,
            "rule_assumptions": list(self.rule_assumptions),
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class ObservationV3Prototype:
    """A separate, non-formal Observation v3 feature vector."""

    prototype_id: str
    groups: Mapping[str, np.ndarray[Any, Any]]
    all_features: np.ndarray[Any, Any]
    feature_names: tuple[str, ...]


def feature_registry(*, status: str = "PROPOSED") -> tuple[FeatureSpec, ...]:
    """Return the versioned public feature registry."""

    if status not in {"PROPOSED", "ADMITTED", "STRONG", "WEAK", "REJECTED"}:
        raise ValueError(f"unsupported feature status {status!r}")
    output: list[FeatureSpec] = []
    for group in GROUP_ORDER:
        for index, name in enumerate(FEATURE_GROUPS[group], start=1):
            output.append(
                FeatureSpec(
                    feature_id=f"{group.split('_', 1)[0]}_{index:02d}",
                    name=name,
                    group=group,
                    normalization="bounded_float32[-1,1]",
                    source_fields=_GROUP_SOURCE_FIELDS[group],
                    public_info_proof=_GROUP_PROOFS[group],
                    rule_assumptions=_GROUP_ASSUMPTIONS[group],
                    status=status,
                )
            )
    return tuple(output)


def _validate_input(observation: Mapping[str, Any]) -> None:
    forbidden = FORBIDDEN_FEATURE_INPUTS.intersection(observation)
    if forbidden:
        raise ValueError(f"forbidden feature input keys: {sorted(forbidden)}")
    missing = set(POLICY_OBSERVATION_SPEC.shapes).difference(observation)
    if missing:
        raise ValueError(f"Observation v2 is missing fields: {sorted(missing)}")
    arrays = {key: np.asarray(value) for key, value in observation.items()}
    validate_policy_observation(arrays)
    terminal_values = {
        field: arrays[field] for field in FORBIDDEN_TERMINAL_FIELDS if np.any(arrays[field] != -1)
    }
    if terminal_values:
        raise ValueError(
            "terminal outcome fields are not allowed in relational features: "
            f"{sorted(terminal_values)}"
        )


def public_info_audit(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Audit the input boundary without inspecting any private state."""

    forbidden = sorted(FORBIDDEN_FEATURE_INPUTS.intersection(observation))
    accessed = sorted({field for group in GROUP_ORDER for field in _GROUP_SOURCE_FIELDS[group]})
    missing = sorted(set(accessed).difference(observation))
    unexpected_private = sorted(
        key for key in observation if key not in POLICY_OBSERVATION_SPEC.shapes
    )
    terminal_outcomes = sorted(
        field
        for field in FORBIDDEN_TERMINAL_FIELDS
        if field in observation and np.any(np.asarray(observation[field]) != -1)
    )
    return {
        "status": (
            "PASS"
            if not forbidden and not missing and not unexpected_private and not terminal_outcomes
            else "FAIL"
        ),
        "prototype_id": PROTOTYPE_ID,
        "accessed_fields": accessed,
        "missing_fields": missing,
        "forbidden_input_keys": forbidden,
        "unexpected_input_keys": unexpected_private,
        "terminal_outcome_fields": terminal_outcomes,
        "formal_observation_schema_unchanged": True,
    }


def _value(observation: Mapping[str, Any], field: str, *indices: int) -> float:
    value: Any = observation[field]
    for index in indices:
        value = value[index]
    return float(value)


def _building(
    observation: Mapping[str, Any], relative: int, kind: BuildingKind, column: int
) -> float:
    return _value(observation, "buildings", relative, _BUILDING_INDEX[kind], column)


def _plantation(
    observation: Mapping[str, Any], relative: int, kind: PlantationType, column: int
) -> float:
    return _value(observation, "island", relative, _PLANTATION_INDEX[kind], column)


def _money(observation: Mapping[str, Any], relative: int) -> float:
    return _value(observation, "players", relative, 1)


def _goods(observation: Mapping[str, Any], relative: int, good: Good | None = None) -> float:
    if good is None:
        return _value(observation, "players", relative, 5)
    return _value(observation, "player_goods", relative, _GOOD_INDEX[good])


def _role_available(observation: Mapping[str, Any], role: Role) -> bool:
    return _value(observation, "roles", _ROLES.index(role), 0) > 0


def _role_bonus(observation: Mapping[str, Any], role: Role) -> float:
    return _value(observation, "roles", _ROLES.index(role), 1)


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _clip11(value: float) -> float:
    return max(-1.0, min(1.0, float(value)))


def _bounded(value: float, scale: float = 1.0) -> float:
    return _clip11(math.tanh(float(value) / max(1.0, scale)))


def _gap(own: float, reference: float, scale: float = 10.0) -> float:
    return _bounded(float(own) - float(reference), scale)


def _ratio(numerator: float, denominator: float) -> float:
    return _clip01(float(numerator) / max(1.0, float(denominator)))


def _market_bonus(observation: Mapping[str, Any], relative: int) -> float:
    return _building(observation, relative, BuildingKind.SMALL_MARKET, 1) + 2.0 * _building(
        observation, relative, BuildingKind.LARGE_MARKET, 1
    )


def _office_active(observation: Mapping[str, Any], relative: int) -> bool:
    return _building(observation, relative, BuildingKind.OFFICE, 1) > 0


def _production_profiles(observation: Mapping[str, Any]) -> list[dict[str, Any]]:
    supply = public_goods_supply(observation)
    theoretical: list[dict[Good, int]] = []
    for relative in range(4):
        profile: dict[Good, int] = {}
        for good in _GOODS:
            planted = int(_plantation(observation, relative, PlantationType(good.value), 1))
            if good is Good.CORN:
                profile[good] = planted
            else:
                capacity = sum(
                    int(_building(observation, relative, kind, 1))
                    for kind in _PRODUCTION_BUILDINGS[good]
                )
                profile[good] = min(planted, capacity)
        theoretical.append(profile)
    order = sorted(range(4), key=lambda seat: current_round_positions(observation)[seat])
    expected: list[dict[Good, int]] = [{good: 0 for good in _GOODS} for _ in range(4)]
    for good in _GOODS:
        remaining = int(supply[good])
        for relative in order:
            amount = min(theoretical[relative][good], remaining)
            expected[relative][good] = amount
            remaining -= amount
    output: list[dict[str, Any]] = []
    for relative in range(4):
        values = theoretical[relative]
        adjusted = expected[relative]
        output.append(
            {
                "theoretical": values,
                "expected": adjusted,
                "quantity": sum(values.values()),
                "value": sum(values[good] * GOODS_CATALOG[good].trading_price for good in _GOODS),
                "adjusted_quantity": sum(adjusted.values()),
                "adjusted_value": sum(
                    adjusted[good] * GOODS_CATALOG[good].trading_price for good in _GOODS
                ),
            }
        )
    return output


def _trade_value(observation: Mapping[str, Any], relative: int) -> float:
    house = {
        int(_value(observation, "trading_house", slot))
        for slot in range(4)
        if int(_value(observation, "trading_house", slot)) > 0
    }
    office = _office_active(observation, relative)
    bonus = _market_bonus(observation, relative)
    total = 0.0
    for good in _GOODS:
        code = _GOOD_INDEX[good] + 1
        amount = _goods(observation, relative, good)
        if amount > 0 and (code not in house or office):
            total += amount * (GOODS_CATALOG[good].trading_price + bonus)
    return total


def _shipping_capacity(observation: Mapping[str, Any], good: Good) -> float:
    code = _GOOD_INDEX[good] + 1
    remaining: list[float] = []
    for ship in range(3):
        ship_good = int(_value(observation, "ships", ship, 1))
        if ship_good in (0, code):
            remaining.append(_value(observation, "ships", ship, 3))
    return max(remaining, default=0.0)


def _shipping_value(observation: Mapping[str, Any], relative: int) -> float:
    wharf = _building(observation, relative, BuildingKind.WHARF, 1) > 0
    total = 0.0
    for good in _GOODS:
        amount = _goods(observation, relative, good)
        direct = min(amount, _shipping_capacity(observation, good))
        if wharf:
            direct = max(direct, amount)
        total += direct * (1.0 + GOODS_CATALOG[good].trading_price)
    return total


def _empty_capacity(observation: Mapping[str, Any], relative: int) -> float:
    return sum(
        max(
            0.0,
            _building(observation, relative, kind, 0) * float(BUILDING_CATALOG[kind].colonist_slots)
            - _building(observation, relative, kind, 1),
        )
        for kind in _BUILDINGS
    )


def _city_spaces_used(observation: Mapping[str, Any], relative: int) -> float:
    return sum(
        _building(observation, relative, kind, 0) * BUILDING_CATALOG[kind].city_spaces
        for kind in _BUILDINGS
    )


def _role_value(
    observation: Mapping[str, Any],
    relative: int,
    role: Role,
    profiles: Sequence[Mapping[str, Any]],
) -> float:
    profile = profiles[relative]
    empty = _empty_capacity(observation, relative)
    money = _money(observation, relative)
    island_count = sum(_plantation(observation, relative, kind, 0) for kind in _PLANTATIONS)
    if role is Role.CRAFTSMAN:
        return (
            float(profile["adjusted_value"])
            + sum(int(amount > 0) for amount in profile["theoretical"].values()) * 2.0
        )
    if role is Role.TRADER:
        return _trade_value(observation, relative) + _market_bonus(observation, relative)
    if role is Role.CAPTAIN:
        return _shipping_value(observation, relative) + float(profile["adjusted_quantity"])
    if role is Role.MAYOR:
        return empty * 1.5 + max(0.0, 12.0 - island_count) * 0.25
    if role is Role.BUILDER:
        quarry = _plantation(observation, relative, PlantationType.QUARRY, 1)
        return money * 1.4 + quarry * 2.0 + empty * 0.25
    if role is Role.SETTLER:
        return max(0.0, 12.0 - island_count) * 1.2
    return 0.5 + _role_bonus(observation, role)


def _role_values(
    observation: Mapping[str, Any], profiles: Sequence[Mapping[str, Any]]
) -> list[list[float]]:
    return [
        [_role_value(observation, seat, role, profiles) for role in _ROLES] for seat in range(4)
    ]


def _public_asset_score(
    observation: Mapping[str, Any], relative: int, profiles: Sequence[Mapping[str, Any]]
) -> float:
    building_points = sum(
        _building(observation, relative, kind, 0) * BUILDING_CATALOG[kind].vp for kind in _BUILDINGS
    )
    public_goods_value = sum(
        _goods(observation, relative, good) * (1.0 + GOODS_CATALOG[good].trading_price)
        for good in _GOODS
    )
    return (
        building_points
        + _shipping_value(observation, relative) * 0.45
        + _trade_value(observation, relative) * 0.30
        + _money(observation, relative) * 0.20
        + public_goods_value * 0.10
        + _value(observation, "players", relative, 11) * 0.05
    )


def _next_round_control_risk(
    observation: Mapping[str, Any], role_values: Sequence[Sequence[float]]
) -> float:
    position = next_round_position(observation)
    position_risk = (position - 1) / 3.0
    available = sum(_role_available(observation, role) for role in _KEY_ROLES) / len(_KEY_ROLES)
    contested = 0.0
    for role in _KEY_ROLES:
        if not _role_available(observation, role):
            continue
        own = float(role_values[0][_ROLES.index(role)])
        opponent_best = max(float(role_values[seat][_ROLES.index(role)]) for seat in range(1, 4))
        contested += _clip01((opponent_best - own + 4.0) / 12.0)
    contested /= len(_KEY_ROLES)
    return _clip01(position_risk * 0.55 + (1.0 - available) * 0.25 + contested * 0.20)


def public_relation_targets(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Return deterministic public targets used by the frozen P1 probe.

    These are descriptive labels for relation recovery, not hidden outcomes:
    the threat and beneficiary labels are computed from the same public
    structural estimates as R3/R4, while the control label is a predeclared
    bucket of the current next-round risk estimate.
    """

    _validate_input(observation)
    profiles = _production_profiles(observation)
    role_values = _role_values(observation, profiles)
    assets = [_public_asset_score(observation, seat, profiles) for seat in range(4)]
    strongest = sorted(range(1, 4), key=lambda seat: (-assets[seat], seat))[0]
    gaps = [
        role_values[0][index] - max(role_values[seat][index] for seat in range(1, 4))
        for index in range(len(_ROLES))
    ]
    available_gaps = [
        gap for gap, role in zip(gaps, _ROLES, strict=True) if _role_available(observation, role)
    ]
    beneficiary_index = max(
        (
            index
            for index, role in enumerate(_ROLES)
            if not available_gaps or _role_available(observation, role)
        ),
        key=lambda index: (gaps[index], -index),
    )
    risk = _next_round_control_risk(observation, role_values)
    risk_class = "LOW" if risk < 1.0 / 3.0 else "MEDIUM" if risk < 2.0 / 3.0 else "HIGH"
    return {
        "strongest_opponent_relative": strongest,
        "role_beneficiary_winner": _ROLES[beneficiary_index].value,
        "next_round_position": next_round_position(observation),
        "next_round_role_control_risk": risk_class,
        "next_round_role_control_risk_value": risk,
    }


def _r1(
    observation: Mapping[str, Any], profiles: Sequence[Mapping[str, Any]]
) -> np.ndarray[Any, Any]:
    production_value = [float(profile["adjusted_value"]) for profile in profiles]
    production_quantity = [float(profile["adjusted_quantity"]) for profile in profiles]
    trade_value = [_trade_value(observation, seat) for seat in range(4)]
    shipping_value = [_shipping_value(observation, seat) for seat in range(4)]
    values = [
        _gap(production_value[0], max(production_value[1:]), 12.0),
        _gap(production_value[0], sum(production_value[1:]) / 3.0, 12.0),
        _gap(production_quantity[0], max(production_quantity[1:]), 6.0),
        _gap(production_quantity[0], sum(production_quantity[1:]) / 3.0, 6.0),
        _gap(trade_value[0], max(trade_value[1:]), 15.0),
        _gap(trade_value[0], sum(trade_value[1:]) / 3.0, 15.0),
        _gap(shipping_value[0], max(shipping_value[1:]), 15.0),
        _gap(shipping_value[0], sum(shipping_value[1:]) / 3.0, 15.0),
        _ratio(production_quantity[0], sum(production_quantity[0:]) + 1.0),
    ]
    return np.asarray(values, dtype=np.float32)


def _r2(
    observation: Mapping[str, Any], role_values: Sequence[Sequence[float]]
) -> np.ndarray[Any, Any]:
    position = next_round_position(observation)
    initiative = (5.0 - position) / 4.0
    available = sum(_role_available(observation, role) for role in _KEY_ROLES) / len(_KEY_ROLES)
    risk = _next_round_control_risk(observation, role_values)
    return np.asarray([1.0 - (position - 1) / 3.0, initiative, available, risk], dtype=np.float32)


def _r3(
    observation: Mapping[str, Any], role_values: Sequence[Sequence[float]]
) -> np.ndarray[Any, Any]:
    values = [
        _gap(role_values[0][index], max(role_values[seat][index] for seat in range(1, 4)), 12.0)
        for index in range(len(_ROLES))
    ]
    return np.asarray(values, dtype=np.float32)


def _r4(
    observation: Mapping[str, Any], profiles: Sequence[Mapping[str, Any]]
) -> np.ndarray[Any, Any]:
    scores = [_public_asset_score(observation, seat, profiles) for seat in range(4)]
    opponents = sorted(range(1, 4), key=lambda seat: (-scores[seat], seat))
    rank = 1 + sum(score > scores[0] for score in scores)
    strongest = opponents[0]
    second = opponents[1]
    values = [
        1.0 - (rank - 1) / 3.0,
        float(strongest == 1),
        float(strongest == 2),
        float(strongest == 3),
        _gap(scores[0], scores[strongest], 15.0),
        _gap(scores[0], scores[second], 15.0),
    ]
    return np.asarray(values, dtype=np.float32)


def _r5(observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
    window = production_window_control(observation)
    return np.asarray(
        [
            _bounded(production_handoff_risk(observation), 10.0),
            _bounded(window[ONE_PRODUCTION_CYCLE_LEAD], 20.0),
            _bounded(production_role_scarcity(observation), 10.0),
        ],
        dtype=np.float32,
    )


def _direct_exit_fraction(observation: Mapping[str, Any], relative: int, good: Good) -> float:
    amount = _goods(observation, relative, good)
    if amount <= 0:
        return 1.0
    direct = min(amount, _shipping_capacity(observation, good))
    warehouse = _building(observation, relative, BuildingKind.SMALL_WAREHOUSE, 1)
    warehouse += 2.0 * _building(observation, relative, BuildingKind.LARGE_WAREHOUSE, 1)
    wharf = amount if _building(observation, relative, BuildingKind.WHARF, 1) > 0 else 0.0
    return _clip01((direct + warehouse + wharf) / amount)


def _r6(observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
    per_good = [_direct_exit_fraction(observation, 0, good) for good in _GOODS]
    luxury_amount = _goods(observation, 0, Good.COFFEE) + _goods(observation, 0, Good.TOBACCO)
    warehouse = _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 1)
    warehouse += 2.0 * _building(observation, 0, BuildingKind.LARGE_WAREHOUSE, 1)
    wharf = float(_building(observation, 0, BuildingKind.WHARF, 1) > 0)
    luxury_protection = _clip01((warehouse + wharf) / max(1.0, luxury_amount))
    return np.asarray(
        [*per_good, _clip01(sum(per_good) / len(per_good)), luxury_protection], dtype=np.float32
    )


def _r7(
    observation: Mapping[str, Any],
    profiles: Sequence[Mapping[str, Any]],
    role_values: Sequence[Sequence[float]],
) -> np.ndarray[Any, Any]:
    assets = [_public_asset_score(observation, seat, profiles) for seat in range(4)]
    strongest = max(assets[1:], default=0.0)
    leader_gap = _gap(assets[0], strongest, 15.0)
    city_pressure = _clip01((12.0 - _city_spaces_used(observation, 0)) / 12.0)
    colonist_pressure = _clip01(1.0 - _value(observation, "global_features", 5) / 75.0)
    vp_pressure = _clip01(1.0 - _value(observation, "global_features", 8) / 100.0)
    current_role_code = int(_value(observation, "global_features", 2))
    current_actor = int(_value(observation, "global_features", 4))
    role = _ROLES[current_role_code - 1] if 1 <= current_role_code <= len(_ROLES) else None
    pressure = 0.0
    if role is Role.BUILDER:
        pressure += city_pressure
    if role is Role.MAYOR:
        pressure += colonist_pressure
    if role is Role.CAPTAIN:
        pressure += vp_pressure
    role_control = _clip01(pressure * 0.65 + float(current_actor == 0) * 0.35)
    del role_values
    return np.asarray(
        [leader_gap, city_pressure, colonist_pressure, vp_pressure, role_control], dtype=np.float32
    )


def _r8(
    observation: Mapping[str, Any], profiles: Sequence[Mapping[str, Any]]
) -> np.ndarray[Any, Any]:
    profile = profiles[0]
    production = float(profile["adjusted_value"])
    trade = _trade_value(observation, 0)
    shipping = _shipping_value(observation, 0)
    money_conversion = _clip01(_money(observation, 0) / 10.0)
    staffed = _ratio(float(profile["adjusted_quantity"]), float(profile["quantity"]))
    production_trade = _ratio(trade, production)
    production_ship = _ratio(shipping, production)
    combined = _clip01(
        0.30 * production_trade + 0.30 * production_ship + 0.20 * money_conversion + 0.20 * staffed
    )
    return np.asarray(
        [production_trade, production_ship, money_conversion, staffed, combined], dtype=np.float32
    )


def build_feature_groups(observation: Mapping[str, Any]) -> dict[str, np.ndarray[Any, Any]]:
    """Build all public relational feature groups from Observation v2."""

    _validate_input(observation)
    profiles = _production_profiles(observation)
    role_values = _role_values(observation, profiles)
    groups: dict[str, np.ndarray[Any, Any]] = {
        "R1_RELATIVE_ADVANTAGE": _r1(observation, profiles),
        "R2_NEXT_ROUND_CONTROL": _r2(observation, role_values),
        "R3_ROLE_BENEFICIARY": _r3(observation, role_values),
        "R4_PUBLIC_THREAT": _r4(observation, profiles),
        "R5_PRODUCTION_TIMING": _r5(observation),
        "R6_GOODS_EXIT_SAFETY": _r6(observation),
        "R7_ENDGAME_RELATIONAL": _r7(observation, profiles, role_values),
        "R8_ECONOMIC_CONVERSION": _r8(observation, profiles),
    }
    for group, values in groups.items():
        if tuple(values.shape) != (len(FEATURE_GROUPS[group]),):
            raise ValueError(f"feature group {group} has unexpected shape {values.shape}")
        if not np.isfinite(values).all():
            raise ValueError(f"feature group {group} contains NaN or Inf")
        if np.any(values < -1.000001) or np.any(values > 1.000001):
            raise ValueError(f"feature group {group} is outside the normalized [-1, 1] bound")
    return groups


def build_feature_vector(
    observation: Mapping[str, Any], groups: Iterable[str] | None = None
) -> np.ndarray[Any, Any]:
    """Build a stable concatenated vector for selected groups."""

    values = build_feature_groups(observation)
    selected = GROUP_ORDER if groups is None else tuple(groups)
    unknown = set(selected).difference(GROUP_ORDER)
    if unknown:
        raise ValueError(f"unknown feature groups: {sorted(unknown)}")
    vector = np.concatenate([values[group] for group in selected], dtype=np.float32)
    if vector.size > PROTOTYPE_MAX_DIMENSIONS:
        raise ValueError("prototype exceeds the maximum feature dimension budget")
    if not np.isfinite(vector).all():
        raise ValueError("prototype vector contains NaN or Inf")
    return vector


def build_observation_v3(
    observation: Mapping[str, Any], groups: Iterable[str] | None = None
) -> ObservationV3Prototype:
    """Return the non-formal Observation v3 prototype object."""

    all_groups = build_feature_groups(observation)
    selected = GROUP_ORDER if groups is None else tuple(groups)
    unknown = set(selected).difference(GROUP_ORDER)
    if unknown:
        raise ValueError(f"unknown feature groups: {sorted(unknown)}")
    selected_groups = {group: all_groups[group] for group in selected}
    names = tuple(name for group in selected for name in FEATURE_GROUPS[group])
    vector = np.concatenate(list(selected_groups.values()), dtype=np.float32)
    return ObservationV3Prototype(PROTOTYPE_ID, selected_groups, vector, names)


def feature_group_dimensions() -> dict[str, int]:
    """Return the scalar dimension budget by group."""

    return {group: len(names) for group, names in FEATURE_GROUPS.items()}


def feature_values_to_dict(observation: Mapping[str, Any]) -> dict[str, float]:
    """Return one flat name/value mapping for artifact and audit consumers."""

    vector = build_feature_vector(observation)
    return {name: float(value) for name, value in zip(PROTOTYPE_FEATURE_NAMES, vector, strict=True)}


def validate_feature_vector(vector: np.ndarray[Any, Any]) -> None:
    """Validate finite values and the prototype normalization contract."""

    values = np.asarray(vector)
    if values.ndim != 1 or values.size > PROTOTYPE_MAX_DIMENSIONS:
        raise ValueError(f"invalid prototype vector shape {values.shape}")
    if not np.isfinite(values).all():
        raise ValueError("prototype vector contains NaN or Inf")
    if np.any(values < -1.000001) or np.any(values > 1.000001):
        raise ValueError("prototype vector is outside [-1, 1]")


__all__ = [
    "FEATURE_GROUPS",
    "FORBIDDEN_FEATURE_INPUTS",
    "FORBIDDEN_TERMINAL_FIELDS",
    "GROUP_ORDER",
    "PROTOTYPE_FEATURE_NAMES",
    "PROTOTYPE_ID",
    "PROTOTYPE_MAX_DIMENSIONS",
    "PUBLIC_FEATURE_INPUTS",
    "FeatureSpec",
    "ObservationV3Prototype",
    "build_feature_groups",
    "build_feature_vector",
    "build_observation_v3",
    "feature_group_dimensions",
    "feature_registry",
    "feature_values_to_dict",
    "public_info_audit",
    "public_relation_targets",
    "validate_feature_vector",
]
