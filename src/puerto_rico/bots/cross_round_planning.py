"""Public-information cross-round planning and production timing signals.

The functions in this module are deliberately lightweight.  They do not
search a game tree, sample future RNG, or inspect a :class:`GameState`.
Instead they turn the fixed rules-visible policy observation into named
signals that a heuristic can combine with its own style weights.

The module also keeps the distinction between a current-turn benefit and a
future opportunity explicit.  This is important for the Stage F.1 scenarios:
an action may be worth taking because it creates a next-round window even when
its immediate score is small.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES, GOODS_CATALOG
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec

P01_RELATIVE_ADVANTAGE = "RELATIVE_ADVANTAGE"
P02_NEXT_ROUND_INITIATIVE = "NEXT_ROUND_INITIATIVE"
P03_GOVERNOR_RESERVE = "GOVERNOR_RESERVE"
P04_CROSS_ROUND_SETUP = "CROSS_ROUND_SETUP"
P05_PRODUCTION_HANDOFF_RISK = "PRODUCTION_HANDOFF_RISK"
P06_PRODUCTION_WINDOW_CONTROL = "PRODUCTION_WINDOW_CONTROL"
P07_GOODS_SUPPLY_PRESSURE = "GOODS_SUPPLY_PRESSURE"

INDUCED_RESPONSE = "INDUCED_RESPONSE"
INCENTIVE_ALIGNMENT = "INCENTIVE_ALIGNMENT"
FOLLOW_UP_CONTROL = "FOLLOW_UP_CONTROL"
TEMPORARY_PRODUCTION_MONOPOLY = "TEMPORARY_PRODUCTION_MONOPOLY"
ONE_PRODUCTION_CYCLE_LEAD = "ONE_PRODUCTION_CYCLE_LEAD"
MISSED_PRODUCTION_CYCLE = "MISSED_PRODUCTION_CYCLE"
PRODUCTION_ROLE_SCARCITY = "PRODUCTION_ROLE_SCARCITY"
GOODS_SUPPLY_PRESSURE = "GOODS_SUPPLY_PRESSURE"
PRODUCTION_ORDER_ADVANTAGE = "PRODUCTION_ORDER_ADVANTAGE"
GOODS_TOKEN_DENIAL = "GOODS_TOKEN_DENIAL"
SUPPLY_ADJUSTED_PRODUCTION = "SUPPLY_ADJUSTED_PRODUCTION"
GOODS_EXIT_SAFETY = "GOODS_EXIT_SAFETY"
LUXURY_PROTECTION = "LUXURY_PROTECTION"
OPPONENT_ACTIVATION_THREAT = "OPPONENT_ACTIVATION_THREAT"

ResponseLikelihood = Literal["LOW", "MEDIUM", "HIGH"]
Observation = Mapping[str, Any]

_BUILDINGS = tuple(BUILDING_CATALOG)
_GOODS = tuple(Good)
_PLANTATIONS = tuple(PlantationType)
_ROLES = tuple(FOUR_PLAYER_ROLES)
_BUILDING_INDEX = {kind: index for index, kind in enumerate(_BUILDINGS)}
_PLANTATION_INDEX = {kind: index for index, kind in enumerate(_PLANTATIONS)}
_ROLE_INDEX = {role: index for index, role in enumerate(_ROLES)}
_ROLE_IDS = {role: ActionCodec.encode(ChooseRole(role)) for role in _ROLES}
_ROLE_BY_ID = {action_id: role for role, action_id in _ROLE_IDS.items()}
_PRODUCTION_BUILDINGS = {
    Good.INDIGO: (BuildingKind.SMALL_INDIGO_PLANT, BuildingKind.LARGE_INDIGO_PLANT),
    Good.SUGAR: (BuildingKind.SMALL_SUGAR_MILL, BuildingKind.LARGE_SUGAR_MILL),
    Good.TOBACCO: (BuildingKind.TOBACCO_STORAGE,),
    Good.COFFEE: (BuildingKind.COFFEE_ROASTER,),
}
_LUXURY_GOODS = (Good.COFFEE, Good.TOBACCO)


def _value(observation: Observation, field: str, *indices: int) -> int:
    value: Any = observation[field]
    for index in indices:
        value = value[index]
    return int(value)


def _round(observation: Observation) -> int:
    return _value(observation, "global_features", 0)


def _money(observation: Observation, relative: int = 0) -> int:
    return _value(observation, "players", relative, 1)


def _goods(observation: Observation, relative: int = 0, good: Good | None = None) -> int:
    if good is not None:
        return _value(observation, "player_goods", relative, _GOODS.index(good))
    return _value(observation, "players", relative, 5)


def _building(observation: Observation, relative: int, kind: BuildingKind, column: int) -> int:
    return _value(observation, "buildings", relative, _BUILDING_INDEX[kind], column)


def _plantation(observation: Observation, relative: int, kind: PlantationType, column: int) -> int:
    return _value(observation, "island", relative, _PLANTATION_INDEX[kind], column)


def _empty_capacity(observation: Observation, relative: int = 0) -> int:
    return sum(
        max(
            0,
            _value(observation, "buildings", relative, index, 0)
            * _value(observation, "buildings", relative, index, 2)
            - _value(observation, "buildings", relative, index, 1),
        )
        for index in range(len(_BUILDINGS))
    )


def _current_governor_relative(observation: Observation) -> int:
    return _value(observation, "global_features", 3) % 4


def _next_governor_relative(observation: Observation) -> int:
    return (_current_governor_relative(observation) + 1) % 4


def next_round_governor_relative_seat(observation: Observation) -> int:
    """Return the next Governor's relative seat using public seat rotation."""

    return _next_governor_relative(observation)


def _position_for_governor(governor_relative: int, relative_seat: int) -> int:
    """Return the 1-based role-selection position for a relative seat."""

    return (relative_seat - governor_relative) % 4 + 1


def current_round_positions(observation: Observation) -> tuple[int, ...]:
    """Return public role-selection positions for the current round."""

    governor = _current_governor_relative(observation)
    return tuple(_position_for_governor(governor, seat) for seat in range(4))


def next_round_positions(observation: Observation) -> tuple[int, ...]:
    """Return public role-selection positions for the next round."""

    governor = _next_governor_relative(observation)
    return tuple(_position_for_governor(governor, seat) for seat in range(4))


def next_round_initiative(observation: Observation, relative_seat: int = 0) -> float:
    """Score future initiative; position 1 is strongest and position 4 weakest."""

    position = next_round_positions(observation)[relative_seat]
    return float(5 - position)


def next_round_position(observation: Observation, relative_seat: int = 0) -> int:
    """Return one player's next-round position, primarily for diagnostics."""

    return next_round_positions(observation)[relative_seat]


def _role_available(observation: Observation, role: Role) -> bool:
    return _value(observation, "roles", _ROLE_INDEX[role], 0) > 0


def _production_capacity(observation: Observation, relative: int, good: Good) -> int:
    """Estimate occupied production capacity from public worker/tile counts."""

    plantation = PlantationType(good.value)
    planted = _plantation(observation, relative, plantation, 1)
    if good is Good.CORN:
        return planted
    building_capacity = sum(
        _building(observation, relative, kind, 1) for kind in _PRODUCTION_BUILDINGS[good]
    )
    return min(planted, building_capacity)


def theoretical_production(observation: Observation, relative: int = 0) -> dict[Good, int]:
    """Return public theoretical production before goods-token scarcity."""

    return {good: _production_capacity(observation, relative, good) for good in _GOODS}


def public_goods_supply(observation: Observation) -> dict[Good, int]:
    """Reconstruct the public goods supply without adding an observation field.

    Every good token is in exactly one public place: a player's inventory, a
    cargo ship, the Trading House, or the public supply.  The subtraction is
    therefore exact for the fixed rules-visible observation and does not use
    hidden deck state.
    """

    result: dict[Good, int] = {}
    for good in _GOODS:
        held = sum(
            _value(observation, "player_goods", seat, _GOODS.index(good)) for seat in range(4)
        )
        shipped = 0
        for ship in range(3):
            ship_good = _value(observation, "ships", ship, 1)
            if ship_good == _GOODS.index(good) + 1:
                shipped += _value(observation, "ships", ship, 2)
        in_house = sum(
            _value(observation, "trading_house", index) == _GOODS.index(good) + 1
            for index in range(4)
        )
        result[good] = max(0, GOODS_CATALOG[good].supply - held - shipped - in_house)
    return result


def production_profiles(observation: Observation) -> dict[int, dict[str, Any]]:
    """Return theoretical and supply-adjusted production for all public seats."""

    supply = public_goods_supply(observation)
    profiles: dict[int, dict[str, Any]] = {}
    theoretical_by_seat = {
        relative: theoretical_production(observation, relative) for relative in range(4)
    }
    expected_by_seat: dict[int, dict[Good, int]] = {
        relative: {good: 0 for good in _GOODS} for relative in range(4)
    }
    # Craftsman resolves in role-selection order.  Allocate each public token
    # supply to the earliest producer first so P07 reflects both scarcity and
    # the visible production-order advantage.
    order = sorted(range(4), key=lambda relative: current_round_positions(observation)[relative])
    for good in _GOODS:
        remaining = supply[good]
        for relative in order:
            amount = min(theoretical_by_seat[relative][good], remaining)
            expected_by_seat[relative][good] = amount
            remaining -= amount
    for relative in range(4):
        theoretical = theoretical_by_seat[relative]
        expected = expected_by_seat[relative]
        profiles[relative] = {
            "theoretical": theoretical,
            "expected_actual": expected,
            "quantity": sum(theoretical.values()),
            "value": sum(
                amount * GOODS_CATALOG[good].trading_price for good, amount in theoretical.items()
            ),
            "variety": sum(amount > 0 for amount in theoretical.values()),
            "supply_adjusted_quantity": sum(expected.values()),
            "supply_adjusted_value": sum(
                amount * GOODS_CATALOG[good].trading_price for good, amount in expected.items()
            ),
        }
    return profiles


def _opponent_average(values: Mapping[int, float]) -> float:
    return sum(float(values[index]) for index in range(1, 4)) / 3.0


def production_advantage_breakdown(observation: Observation) -> dict[str, float]:
    """Compare structural, value, timing and supply-adjusted production.

    Quantity alone is intentionally only one term.  Variety, differentiated
    value, temporary monopoly, production order, and the ability to exit goods
    are separately exposed for diagnostics and scenario tests.
    """

    profiles = production_profiles(observation)
    own = profiles[0]
    opponents = [profiles[index] for index in range(1, 4)]
    quantity_advantage = float(own["quantity"] - sum(item["quantity"] for item in opponents) / 3.0)
    value_advantage = float(own["value"] - sum(item["value"] for item in opponents) / 3.0)
    variety_advantage = float(own["variety"] - sum(item["variety"] for item in opponents) / 3.0)
    supply_adjusted = float(
        own["supply_adjusted_value"]
        - sum(item["supply_adjusted_value"] for item in opponents) / 3.0
    )
    supply_quantity = float(
        own["supply_adjusted_quantity"]
        - sum(item["supply_adjusted_quantity"] for item in opponents) / 3.0
    )
    monopoly = 0.0
    denial = 0.0
    for good in _GOODS:
        own_capacity = int(own["theoretical"][good])
        other_capacity = [int(item["theoretical"][good]) for item in opponents]
        if own_capacity > 0 and max(other_capacity, default=0) == 0:
            monopoly += GOODS_CATALOG[good].trading_price + 1.0
        if own_capacity > max(other_capacity, default=0):
            denial += max(0, min(own_capacity, public_goods_supply(observation)[good])) * (
                GOODS_CATALOG[good].trading_price + 1.0
            )
    positions = current_round_positions(observation)
    order_advantage = float(sum(positions[index] - positions[0] for index in range(1, 4)) / 3.0)
    next_positions = next_round_positions(observation)
    next_order_advantage = float(
        sum(next_positions[index] - next_positions[0] for index in range(1, 4)) / 3.0
    )
    exit_safety = goods_exit_safety(observation)
    protection = luxury_protection(observation)
    return {
        "quantity_advantage": quantity_advantage,
        "value_advantage": value_advantage,
        "variety_advantage": variety_advantage,
        "temporary_monopoly": monopoly,
        "production_order_advantage": order_advantage,
        "next_round_order_advantage": next_order_advantage,
        "goods_token_denial": denial,
        "supply_adjusted_production": supply_quantity,
        "supply_adjusted_value": supply_adjusted,
        "goods_exit_safety": exit_safety,
        "luxury_protection": protection,
    }


def production_advantage(observation: Observation) -> float:
    """Return a scaled structural production advantage for P01."""

    values = production_advantage_breakdown(observation)
    return (
        values["supply_adjusted_value"] * 0.55
        + values["value_advantage"] * 0.25
        + values["variety_advantage"] * 1.5
        + values["temporary_monopoly"] * 1.5
        + values["production_order_advantage"] * 0.75
        + values["goods_token_denial"] * 0.35
    )


def _role_value(observation: Observation, relative: int, role: Role) -> float:
    profile = production_profiles(observation)[relative]
    goods = _goods(observation, relative)
    empty = _empty_capacity(observation, relative)
    money = _money(observation, relative)
    islands = sum(_plantation(observation, relative, kind, 0) for kind in _PLANTATIONS)
    if role is Role.CRAFTSMAN:
        return float(profile["supply_adjusted_value"]) + float(profile["variety"]) * 2.0
    if role is Role.TRADER:
        market_bonus = sum(
            _building(observation, relative, kind, 1)
            for kind in (BuildingKind.SMALL_MARKET, BuildingKind.LARGE_MARKET)
        )
        return goods * 2.0 + market_bonus * 3.0
    if role is Role.CAPTAIN:
        return goods * 2.5 + float(profile["supply_adjusted_quantity"]) * 1.5
    if role is Role.MAYOR:
        return empty * 1.5 + islands * 0.25
    if role is Role.BUILDER:
        quarry = _plantation(observation, relative, PlantationType.QUARRY, 1)
        return money * 1.4 + quarry * 2.0 + empty * 0.25
    if role is Role.SETTLER:
        return max(0, 12 - islands) * 1.2
    return 0.5


def relative_advantage(observation: Observation, role: Role) -> float:
    """Return own public role value relative to the other three seats."""

    if role is Role.CRAFTSMAN:
        return production_advantage(observation)
    own = _role_value(observation, 0, role)
    opponent_values = [_role_value(observation, index, role) for index in range(1, 4)]
    return float(own - sum(opponent_values) / 3.0)


def governor_reserve_value(observation: Observation) -> float:
    """Value preserving a strong first-choice window for the next round."""

    position = next_round_position(observation)
    if position != 1:
        return 0.0
    profile = production_profiles(observation)[0]
    conversion = _goods(observation) * 0.4 + profile["supply_adjusted_value"] * 0.15
    role_window = sum(
        _role_available(observation, role) for role in (Role.TRADER, Role.CAPTAIN, Role.MAYOR)
    )
    return float(2.0 + conversion + role_window * 0.75)


def _opponent_sale_incentive(observation: Observation, relative: int) -> float:
    house = {
        _GOODS[index - 1]
        for index in (_value(observation, "trading_house", slot) for slot in range(4))
        if 1 <= index <= len(_GOODS)
    }
    office = _building(observation, relative, BuildingKind.OFFICE, 1) > 0
    incentive = 0.0
    for good in _GOODS:
        amount = _goods(observation, relative, good)
        if amount <= 0 or (good in house and not office):
            continue
        incentive += amount * GOODS_CATALOG[good].trading_price
        if good is Good.CORN:
            incentive += 1.0
    market_count = sum(
        _building(observation, relative, kind, 1)
        for kind in (BuildingKind.SMALL_MARKET, BuildingKind.LARGE_MARKET)
    )
    return incentive + (market_count * 2.0 if incentive > 0.0 else 0.0)


def induced_response_likelihood(
    observation: Observation, relative_seat: int = 1
) -> ResponseLikelihood:
    """Classify whether a downstream player has a self-interested response."""

    incentive = _opponent_sale_incentive(observation, relative_seat)
    # A Corn sale is normally low value, but a Small Market bonus plus an
    # otherwise stranded Corn token is already a rational downstream action.
    if incentive >= 3.0:
        return "HIGH"
    if incentive > 0.0:
        return "MEDIUM"
    return "LOW"


def incentive_alignment(observation: Observation, relative_seat: int = 1) -> float:
    """Return an explainable 0–1 estimate of induced response alignment."""

    return min(1.0, _opponent_sale_incentive(observation, relative_seat) / 10.0)


def cross_round_setup_value(observation: Observation) -> float:
    """Value a market-reset setup when the next player can rationally fill it."""

    if next_round_position(observation) != 1:
        return 0.0
    house_codes = [
        _value(observation, "trading_house", slot)
        for slot in range(4)
        if _value(observation, "trading_house", slot) > 0
    ]
    if len(house_codes) < 3:
        return 0.0
    blocked_luxury = sum(
        _goods(observation, 0, good) > 0 and _GOODS.index(good) + 1 in house_codes
        for good in _LUXURY_GOODS
    )
    if blocked_luxury == 0:
        return 0.0
    response = incentive_alignment(observation, 1)
    if response <= 0.0:
        return 0.0
    denied = sum(
        _goods(observation, relative, good) > 0 and _GOODS.index(good) + 1 in house_codes
        for relative in range(1, 4)
        for good in _LUXURY_GOODS
    )
    return float((blocked_luxury * 5.0 + denied * 1.5) * response)


def follow_up_control(observation: Observation) -> float:
    """Estimate control over the next Trader/Captain/Mayor/Builder window."""

    position = next_round_position(observation)
    base = max(0.0, (5 - position) / 4.0)
    available = sum(
        _role_available(observation, role)
        for role in (Role.TRADER, Role.CAPTAIN, Role.MAYOR, Role.BUILDER)
    )
    return min(1.0, base + available * 0.08)


def opponent_activation_threat(observation: Observation) -> float:
    """Estimate public opponent ability to remove our production edge next round."""

    threat = 0.0
    for relative in range(1, 4):
        position = next_round_positions(observation)[relative]
        for good in _LUXURY_GOODS:
            plantation = PlantationType(good.value)
            building_ready = sum(
                _building(observation, relative, kind, 1) for kind in _PRODUCTION_BUILDINGS[good]
            )
            planted = _plantation(observation, relative, plantation, 1)
            if planted > 0 and building_ready == 0 and position <= 2:
                threat += 1.5
            if planted > 0 and building_ready > 0 and position <= 2:
                threat += 0.75
    return threat


def production_role_scarcity(observation: Observation) -> float:
    """Estimate the risk that nobody else wants to select Craftsman."""

    profiles = production_profiles(observation)
    own = float(profiles[0]["supply_adjusted_value"])
    opponent_values = [float(profiles[index]["supply_adjusted_value"]) for index in range(1, 4)]
    if own <= 0.0:
        return 0.0
    low_opponent_ratio = sum(value <= 2.0 for value in opponent_values) / 3.0
    return max(0.0, own / 4.0) * low_opponent_ratio


def goods_exit_safety(observation: Observation) -> float:
    """Estimate the safe exit fraction of current goods.

    Physical ships and Wharf count as exits.  Warehouses only contribute
    residual storage capacity after Captain's mandatory shipment; they never
    turn a legal physical shipment into an optional one.
    """

    total = _goods(observation)
    if total <= 0:
        return 1.0
    house_codes = {
        _value(observation, "trading_house", slot)
        for slot in range(4)
        if _value(observation, "trading_house", slot) > 0
    }
    office = _building(observation, 0, BuildingKind.OFFICE, 1) > 0
    physical_capacity: dict[Good, int] = {good: 0 for good in _GOODS}
    for ship in range(3):
        code = _value(observation, "ships", ship, 1)
        remaining = _value(observation, "ships", ship, 3)
        if remaining <= 0:
            continue
        if code == 0:
            for good in _GOODS:
                physical_capacity[good] = max(physical_capacity[good], remaining)
        elif 1 <= code <= len(_GOODS):
            physical_capacity[_GOODS[code - 1]] = max(
                physical_capacity[_GOODS[code - 1]], remaining
            )
    wharf = _building(observation, 0, BuildingKind.WHARF, 1) > 0
    warehouse_slots = _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 0)
    warehouse_slots += 2 * _building(observation, 0, BuildingKind.LARGE_WAREHOUSE, 0)
    safe = 0.0
    residual = 0
    for good in _GOODS:
        amount = _goods(observation, 0, good)
        if amount <= 0:
            continue
        trade_exit = int(((_GOODS.index(good) + 1) not in house_codes) or office)
        ship_exit = physical_capacity[good]
        private_exit = amount if wharf else 0
        direct = min(amount, max(trade_exit, 0) + ship_exit + private_exit)
        safe += direct
        residual += max(0, amount - direct)
    safe += min(residual, warehouse_slots)
    return min(1.0, safe / total)


def luxury_protection(observation: Observation) -> float:
    """Return the visible protection fraction for Coffee/Tobacco goods."""

    luxury = sum(_goods(observation, 0, good) for good in _LUXURY_GOODS)
    if luxury <= 0:
        luxury = sum(
            production_profiles(observation)[0]["expected_actual"][good] for good in _LUXURY_GOODS
        )
    if luxury <= 0:
        return 0.0
    warehouse = _building(observation, 0, BuildingKind.SMALL_WAREHOUSE, 0)
    warehouse += 2 * _building(observation, 0, BuildingKind.LARGE_WAREHOUSE, 0)
    wharf = int(_building(observation, 0, BuildingKind.WHARF, 1) > 0)
    return min(1.0, (warehouse + wharf) / luxury)


def production_handoff_risk(observation: Observation) -> float:
    """Score production handed to opponents before our next conversion window."""

    if next_round_position(observation) == 1:
        return 0.0
    profile = production_profiles(observation)[0]
    opponent_conversion = sum(
        _goods(observation, relative)
        * (1.0 + 0.4 * _building(observation, relative, BuildingKind.LARGE_MARKET, 1))
        for relative in range(1, 4)
    )
    follow_up_loss = max(0.0, 1.0 - follow_up_control(observation))
    return float(
        max(
            0.0,
            float(profile["supply_adjusted_value"]) * 0.25
            + opponent_conversion * 0.18
            + opponent_activation_threat(observation) * 0.5
            + follow_up_loss * 2.0
            - luxury_protection(observation),
        )
    )


def production_window_control(observation: Observation) -> dict[str, float]:
    """Expose temporary monopoly, missed-cycle, scarcity and exit signals."""

    profiles = production_profiles(observation)
    own = profiles[0]
    threat = opponent_activation_threat(observation)
    temporary = 0.0
    for good in _LUXURY_GOODS:
        own_ready = int(own["theoretical"][good])
        opponent_ready = max(
            int(profiles[relative]["theoretical"][good]) for relative in range(1, 4)
        )
        if own_ready > 0 and opponent_ready == 0:
            temporary += GOODS_CATALOG[good].trading_price + 1.0
    one_cycle_lead = temporary if threat > 0.0 else 0.0
    missed = max(0.0, temporary * 0.75 + threat * 0.8) if own_ready_any(own) else 0.0
    scarcity = production_role_scarcity(observation)
    return {
        TEMPORARY_PRODUCTION_MONOPOLY: temporary,
        ONE_PRODUCTION_CYCLE_LEAD: one_cycle_lead,
        MISSED_PRODUCTION_CYCLE: missed,
        PRODUCTION_ROLE_SCARCITY: scarcity,
        OPPONENT_ACTIVATION_THREAT: threat,
    }


def own_ready_any(profile: Mapping[str, Any]) -> bool:
    """Return whether a profile has at least one production opportunity."""

    return bool(profile.get("supply_adjusted_quantity", 0))


def goods_supply_pressure(observation: Observation) -> dict[str, float]:
    """Compute supply pressure, order advantage, denial and adjusted output."""

    supply = public_goods_supply(observation)
    profiles = production_profiles(observation)
    order = current_round_positions(observation)[0]
    demand = sum(
        int(profiles[relative]["theoretical"][good]) for relative in range(4) for good in _GOODS
    )
    pressure = 0.0
    denial = 0.0
    for good in _GOODS:
        demand_good = sum(int(profiles[relative]["theoretical"][good]) for relative in range(4))
        if demand_good > supply[good]:
            pressure += (demand_good - supply[good]) * (GOODS_CATALOG[good].trading_price + 1.0)
            own = int(profiles[0]["theoretical"][good])
            opponents = sum(
                int(profiles[relative]["theoretical"][good]) for relative in range(1, 4)
            )
            if own > 0 and order <= 2 and own + opponents > supply[good]:
                denial += min(own, supply[good]) * (GOODS_CATALOG[good].trading_price + 1.0)
    own_adjusted = float(profiles[0]["supply_adjusted_value"])
    average_adjusted = (
        sum(float(profiles[relative]["supply_adjusted_value"]) for relative in range(1, 4)) / 3.0
    )
    return {
        "supply_pressure": pressure / max(1, demand),
        PRODUCTION_ORDER_ADVANTAGE: max(0.0, float(5 - order) / 4.0),
        GOODS_TOKEN_DENIAL: denial,
        SUPPLY_ADJUSTED_PRODUCTION: own_adjusted - average_adjusted,
    }


def production_timing_engine(observation: Observation) -> dict[str, float]:
    """Combine the named production timing signals into an explainable score."""

    advantage = production_advantage_breakdown(observation)
    window = production_window_control(observation)
    pressure = goods_supply_pressure(observation)
    handoff = production_handoff_risk(observation)
    control = follow_up_control(observation)
    timing = (
        production_advantage(observation) * 0.35
        + window[TEMPORARY_PRODUCTION_MONOPOLY] * 2.0
        + window[ONE_PRODUCTION_CYCLE_LEAD] * 1.5
        + window[PRODUCTION_ROLE_SCARCITY] * 0.8
        + pressure[GOODS_TOKEN_DENIAL] * 0.35
        + pressure[SUPPLY_ADJUSTED_PRODUCTION] * 0.25
        + control * 2.0
        + advantage["luxury_protection"] * 2.0
        - window[MISSED_PRODUCTION_CYCLE] * 0.25
        - handoff * 1.2
        - max(0.0, 0.45 - advantage["goods_exit_safety"]) * 4.0
    )
    return {
        P01_RELATIVE_ADVANTAGE: production_advantage(observation),
        P02_NEXT_ROUND_INITIATIVE: next_round_initiative(observation),
        P03_GOVERNOR_RESERVE: governor_reserve_value(observation),
        P04_CROSS_ROUND_SETUP: cross_round_setup_value(observation),
        P05_PRODUCTION_HANDOFF_RISK: handoff,
        P06_PRODUCTION_WINDOW_CONTROL: timing,
        P07_GOODS_SUPPLY_PRESSURE: pressure["supply_pressure"],
        TEMPORARY_PRODUCTION_MONOPOLY: window[TEMPORARY_PRODUCTION_MONOPOLY],
        ONE_PRODUCTION_CYCLE_LEAD: window[ONE_PRODUCTION_CYCLE_LEAD],
        MISSED_PRODUCTION_CYCLE: window[MISSED_PRODUCTION_CYCLE],
        PRODUCTION_ROLE_SCARCITY: window[PRODUCTION_ROLE_SCARCITY],
        GOODS_TOKEN_DENIAL: pressure[GOODS_TOKEN_DENIAL],
        SUPPLY_ADJUSTED_PRODUCTION: pressure[SUPPLY_ADJUSTED_PRODUCTION],
        PRODUCTION_ORDER_ADVANTAGE: pressure[PRODUCTION_ORDER_ADVANTAGE],
        GOODS_EXIT_SAFETY: advantage["goods_exit_safety"],
        LUXURY_PROTECTION: advantage["luxury_protection"],
        FOLLOW_UP_CONTROL: control,
        OPPONENT_ACTIVATION_THREAT: window[OPPONENT_ACTIVATION_THREAT],
        INDUCED_RESPONSE: incentive_alignment(observation),
    }


def cross_round_breakdown(observation: Observation, role: Role | None = None) -> dict[str, float]:
    """Return all P01–P07 and supporting values for reports and explanations."""

    timing = production_timing_engine(observation)
    selected_role_advantage = relative_advantage(observation, role) if role is not None else 0.0
    timing[P01_RELATIVE_ADVANTAGE] = (
        selected_role_advantage if role is not None else timing[P01_RELATIVE_ADVANTAGE]
    )
    if role is Role.TRADER:
        timing[P04_CROSS_ROUND_SETUP] = cross_round_setup_value(observation)
    return dict(timing)


def score_cross_round_role(
    observation: Observation,
    role: Role,
    *,
    timing: Mapping[str, float] | None = None,
) -> float:
    """Score a role's cross-round value without replacing style-specific scoring."""

    timing = timing or production_timing_engine(observation)
    score = relative_advantage(observation, role) * 0.35 + next_round_initiative(observation) * 0.35
    if role is Role.TRADER:
        score += cross_round_setup_value(observation) * 1.5
    if role is Role.CRAFTSMAN:
        score += timing[P06_PRODUCTION_WINDOW_CONTROL] * 0.6
        score += timing[GOODS_TOKEN_DENIAL] * 0.25
        score -= timing[P05_PRODUCTION_HANDOFF_RISK] * 0.8
    if role is Role.CAPTAIN:
        score += timing[GOODS_EXIT_SAFETY] * 2.0 + timing[GOODS_TOKEN_DENIAL] * 0.15
    if role is Role.MAYOR:
        score += governor_reserve_value(observation) * 0.2
    if role is Role.BUILDER:
        score += timing[OPPONENT_ACTIVATION_THREAT] * 0.25
    return float(score)


def score_cross_round_action(
    observation: Observation,
    decision: DecisionRequest,
    action_id: int,
    *,
    role: Role | None = None,
    timing: Mapping[str, float] | None = None,
) -> float:
    """Return a small additive cross-round score for any supported decision."""

    if decision.kind is DecisionKind.CHOOSE_ROLE:
        selected = role if role is not None else _ROLE_BY_ID.get(action_id)
        return (
            0.0
            if selected is None
            else score_cross_round_role(observation, selected, timing=timing)
        )
    if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
        timing = timing or production_timing_engine(observation)
        return timing[P06_PRODUCTION_WINDOW_CONTROL] * (1.0 if action_id == 122 else -0.25)
    if decision.kind in {DecisionKind.CHOOSE_SHIPMENT, DecisionKind.WHARF_SHIPMENT}:
        timing = timing or production_timing_engine(observation)
        return timing[GOODS_EXIT_SAFETY] * 1.5 + timing[GOODS_TOKEN_DENIAL] * 0.1
    if decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS:
        timing = timing or production_timing_engine(observation)
        return timing[GOODS_EXIT_SAFETY] * 0.75 + timing[P04_CROSS_ROUND_SETUP] * 0.2
    return 0.0


def legal_cross_round_scores(
    observation: Observation, decision: DecisionRequest, mask: ActionMask
) -> dict[int, float]:
    """Return stable scores for a legal mask, useful for evaluator diagnostics."""

    return {
        action_id: score_cross_round_action(observation, decision, action_id)
        for action_id, legal in enumerate(mask)
        if legal
    }


@dataclass(frozen=True, slots=True)
class CrossRoundSignals:
    """Serializable cross-round position and production summary."""

    next_governor_relative_seat: int
    current_positions: tuple[int, ...]
    next_positions: tuple[int, ...]
    production_timing: dict[str, float]

    @classmethod
    def from_observation(cls, observation: Observation) -> CrossRoundSignals:
        return cls(
            next_governor_relative_seat=next_round_governor_relative_seat(observation),
            current_positions=current_round_positions(observation),
            next_positions=next_round_positions(observation),
            production_timing=cross_round_breakdown(observation),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "next_governor_relative_seat": self.next_governor_relative_seat,
            "current_positions": list(self.current_positions),
            "next_positions": list(self.next_positions),
            "production_timing": {
                key: round(float(value), 6) for key, value in self.production_timing.items()
            },
        }


__all__ = [
    "CrossRoundSignals",
    "FOLLOW_UP_CONTROL",
    "GOODS_EXIT_SAFETY",
    "GOODS_SUPPLY_PRESSURE",
    "GOODS_TOKEN_DENIAL",
    "INDUCED_RESPONSE",
    "INCENTIVE_ALIGNMENT",
    "LUXURY_PROTECTION",
    "MISSED_PRODUCTION_CYCLE",
    "ONE_PRODUCTION_CYCLE_LEAD",
    "OPPONENT_ACTIVATION_THREAT",
    "P01_RELATIVE_ADVANTAGE",
    "P02_NEXT_ROUND_INITIATIVE",
    "P03_GOVERNOR_RESERVE",
    "P04_CROSS_ROUND_SETUP",
    "P05_PRODUCTION_HANDOFF_RISK",
    "P06_PRODUCTION_WINDOW_CONTROL",
    "P07_GOODS_SUPPLY_PRESSURE",
    "PRODUCTION_ORDER_ADVANTAGE",
    "PRODUCTION_ROLE_SCARCITY",
    "SUPPLY_ADJUSTED_PRODUCTION",
    "TEMPORARY_PRODUCTION_MONOPOLY",
    "cross_round_breakdown",
    "current_round_positions",
    "cross_round_setup_value",
    "follow_up_control",
    "goods_exit_safety",
    "goods_supply_pressure",
    "governor_reserve_value",
    "induced_response_likelihood",
    "incentive_alignment",
    "legal_cross_round_scores",
    "luxury_protection",
    "next_round_governor_relative_seat",
    "next_round_initiative",
    "next_round_position",
    "next_round_positions",
    "opponent_activation_threat",
    "production_advantage",
    "production_advantage_breakdown",
    "production_handoff_risk",
    "production_profiles",
    "production_role_scarcity",
    "production_timing_engine",
    "production_window_control",
    "public_goods_supply",
    "score_cross_round_action",
    "score_cross_round_role",
    "theoretical_production",
]
