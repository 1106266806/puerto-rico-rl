"""Shared, explainable tactical scoring for the human Expert Bot pool.

The tactical layer is deliberately a scorer rather than a rule override.  It
uses only the fixed rules-visible policy observation and the current public
decision context.  A bot's strategy layer remains responsible for comparing
the tactical value with its own economic plan.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES, GOODS_CATALOG
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec

TRADE_LOCK = "TRADE_LOCK"
CAPTAIN_DENIAL = "CAPTAIN_DENIAL"
MAYOR_COLONIST_SWING = "MAYOR_COLONIST_SWING"
ENDGAME_ACCELERATION = "ENDGAME_ACCELERATION"
ENDGAME_DELAY = "ENDGAME_DELAY"
OPPONENT_THREAT = "OPPONENT_THREAT"

_BUILDINGS = tuple(BUILDING_CATALOG)
_GOODS = tuple(Good)
_PLANTATIONS = tuple(PlantationType)
_ROLES = tuple(FOUR_PLAYER_ROLES)
_ROLE_IDS = {role: ActionCodec.encode(ChooseRole(role)) for role in _ROLES}


def _value(observation: Mapping[str, Any], field: str, *indices: int) -> int:
    value: Any = observation[field]
    for index in indices:
        value = value[index]
    return int(value)


def _own_good_amount(observation: Mapping[str, Any], good: Good) -> int:
    return _value(observation, "player_goods", 0, _GOODS.index(good))


def _own_building_count(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return _value(observation, "buildings", 0, _BUILDINGS.index(kind), 0)


def _own_building_occupied(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return _value(observation, "buildings", 0, _BUILDINGS.index(kind), 1)


def _own_plantation_count(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return _value(observation, "island", 0, _PLANTATIONS.index(kind), 0)


def _own_plantation_occupied(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return _value(observation, "island", 0, _PLANTATIONS.index(kind), 1)


def _opponent_good_amount(observation: Mapping[str, Any], good: Good) -> int:
    return sum(
        _value(observation, "player_goods", relative, _GOODS.index(good))
        for relative in range(1, 4)
    )


def _round(observation: Mapping[str, Any]) -> int:
    return _value(observation, "global_features", 0)


def _own_money(observation: Mapping[str, Any]) -> int:
    return _value(observation, "players", 0, 1)


def _total_goods(observation: Mapping[str, Any], relative: int = 0) -> int:
    return _value(observation, "players", relative, 5)


def _ship_can_load(observation: Mapping[str, Any], good: Good, amount: int) -> bool:
    if amount <= 0:
        return False
    good_code = _GOODS.index(good) + 1
    for ship_index in range(3):
        ship_good = _value(observation, "ships", ship_index, 1)
        remaining = _value(observation, "ships", ship_index, 3)
        if remaining and (ship_good in (0, good_code)):
            if min(amount, remaining) > 0:
                return True
    return False


def _has_trade_candidate(observation: Mapping[str, Any]) -> bool:
    office = _own_building_occupied(observation, BuildingKind.OFFICE) > 0
    house = {code - 1 for code in observation["trading_house"] if int(code) > 0}
    return any(
        _own_good_amount(observation, good) > 0 and (index not in house or office)
        for index, good in enumerate(_GOODS)
    )


@dataclass(frozen=True, slots=True)
class TacticalTendencies:
    """Profile weights applied to the shared tactical opportunities."""

    trade_lock: float
    captain_denial: float
    mayor_colonist_swing: float
    endgame_acceleration: float = 1.0
    endgame_delay: float = 0.75
    opponent_threat: float = 1.0

    def to_dict(self) -> dict[str, float]:
        return {
            TRADE_LOCK: self.trade_lock,
            CAPTAIN_DENIAL: self.captain_denial,
            MAYOR_COLONIST_SWING: self.mayor_colonist_swing,
            ENDGAME_ACCELERATION: self.endgame_acceleration,
            ENDGAME_DELAY: self.endgame_delay,
            OPPONENT_THREAT: self.opponent_threat,
        }


class SharedTacticalLayer:
    """Calculate conditional tactical scores without forcing an action."""

    @classmethod
    def action_breakdown(
        cls,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        tendencies: TacticalTendencies,
    ) -> dict[str, float]:
        """Return named T01--T06 contributions for an explainable action.

        T01--T03 are role-selection tactics.  T04--T06 are deliberately
        conditional and can also apply to a concrete shipment/building action;
        none of them is an unconditional role preference.
        """

        components = {
            TRADE_LOCK: 0.0,
            CAPTAIN_DENIAL: 0.0,
            MAYOR_COLONIST_SWING: 0.0,
            ENDGAME_ACCELERATION: 0.0,
            ENDGAME_DELAY: 0.0,
            OPPONENT_THREAT: 0.0,
        }
        role_by_id = {action_id_: role for role, action_id_ in _ROLE_IDS.items()}
        role = role_by_id.get(action_id)
        if decision.kind is DecisionKind.CHOOSE_ROLE:
            components.update(
                {
                    TRADE_LOCK: (
                        tendencies.trade_lock * cls.score_trade_lock(observation)
                        if role is Role.TRADER
                        else 0.0
                    ),
                    CAPTAIN_DENIAL: (
                        tendencies.captain_denial * cls.score_captain_denial(observation)
                        if role is Role.CAPTAIN
                        else 0.0
                    ),
                    MAYOR_COLONIST_SWING: (
                        tendencies.mayor_colonist_swing
                        * cls.score_mayor_colonist_swing(observation)
                        if role is Role.MAYOR
                        else 0.0
                    ),
                }
            )

        components[ENDGAME_ACCELERATION] = tendencies.endgame_acceleration * (
            cls.score_endgame_acceleration(observation, decision, action_id, role)
        )
        components[ENDGAME_DELAY] = tendencies.endgame_delay * (
            cls.score_endgame_delay(observation, decision, action_id, role)
        )
        components[OPPONENT_THREAT] = tendencies.opponent_threat * (
            cls.score_opponent_threat_action(observation, decision, action_id, role)
        )
        return components

    @staticmethod
    def score_opponent_threat(observation: Mapping[str, Any]) -> float:
        """Estimate public opponent pressure without reading secret VP.

        The returned value is intentionally a scalar.  Consumers can use the
        same public features to decide whether a role/action addresses the
        threat; exact opponent VP and hidden deck order are never consulted.
        """

        threat = 0.0
        coffee_tobacco = sum(
            _opponent_good_amount(observation, good) for good in (Good.COFFEE, Good.TOBACCO)
        )
        market = sum(
            _value(observation, "buildings", relative, _BUILDINGS.index(kind), 1)
            for relative in range(1, 4)
            for kind in (BuildingKind.SMALL_MARKET, BuildingKind.LARGE_MARKET)
        )
        if coffee_tobacco and market:
            threat += 4.0 + coffee_tobacco * 1.5
        opponent_goods = sum(
            _value(observation, "players", relative, 5) for relative in range(1, 4)
        )
        if opponent_goods >= 4:
            threat += 3.0 + opponent_goods * 0.5
        opponent_empty = sum(
            max(
                0,
                _value(observation, "players", relative, 6)
                + _value(observation, "players", relative, 7),
            )
            for relative in range(1, 4)
        )
        if opponent_empty >= 4:
            threat += 2.0 + opponent_empty * 0.35
        large_cost = 10
        affordable_large = sum(
            int(_value(observation, "players", relative, 1) >= large_cost)
            for relative in range(1, 4)
        )
        if affordable_large:
            threat += affordable_large * 1.5
        factory_harbor = sum(
            _value(observation, "buildings", relative, _BUILDINGS.index(kind), 1)
            for relative in range(1, 4)
            for kind in (BuildingKind.FACTORY, BuildingKind.HARBOR)
        )
        threat += factory_harbor * 1.25
        return threat

    @classmethod
    def score_endgame_acceleration(
        cls,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        role: Any,
    ) -> float:
        """Value a legal action that converts an existing engine before time runs out."""

        del cls
        round_index = _round(observation)
        vp_supply = _value(observation, "global_features", 8)
        late_pressure = max(0.0, (round_index - 7) * 0.8) + max(0.0, (20 - vp_supply) * 0.12)
        role_pressure = float(role in {Role.CAPTAIN, Role.BUILDER, Role.CRAFTSMAN})
        action_pressure = float(
            role is Role.CAPTAIN
            or 96 <= action_id < 111
            or 115 <= action_id < 120
            or 32 <= action_id < 57
        )
        if decision.kind in {
            DecisionKind.CHOOSE_SHIPMENT,
            DecisionKind.WHARF_SHIPMENT,
            DecisionKind.CHOOSE_BUILDING_OR_PASS,
        }:
            action_pressure = max(action_pressure, 1.0)
        return late_pressure * (0.5 * role_pressure + action_pressure)

    @classmethod
    def score_endgame_delay(
        cls,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        role: Any,
    ) -> float:
        """Value preserving time when conversion is premature and the engine is weak."""

        del cls, action_id
        round_index = _round(observation)
        own_goods = _value(observation, "players", 0, 5)
        own_empty = sum(
            max(
                0,
                _value(observation, "buildings", 0, index, 0)
                * _value(observation, "buildings", 0, index, 2)
                - _value(observation, "buildings", 0, index, 1),
            )
            for index in range(len(_BUILDINGS))
        )
        weak_engine = float(own_goods == 0 and own_empty >= 2)
        early = max(0.0, 7.0 - round_index) * 0.35
        role_fit = float(role in {Role.MAYOR, Role.CRAFTSMAN, Role.SETTLER})
        return (
            weak_engine * (early + role_fit) if decision.kind is DecisionKind.CHOOSE_ROLE else 0.0
        )

    @classmethod
    def score_opponent_threat_action(
        cls,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        role: Any,
    ) -> float:
        """Return a conditional denial score for an action addressing public threats."""

        threat = cls.score_opponent_threat(observation)
        if threat <= 0.0:
            return 0.0
        if decision.kind is DecisionKind.CHOOSE_ROLE:
            if role is Role.TRADER and _has_trade_candidate(observation):
                return threat * 0.8
            if role is Role.CAPTAIN and _value(observation, "players", 0, 5) > 0:
                return threat * 0.9
            if role is Role.MAYOR and _value(observation, "players", 0, 6) > 0:
                return threat * 0.5
            if role is Role.BUILDER:
                return threat * 0.35
            if role is Role.CRAFTSMAN:
                return threat * 0.3
            return 0.0
        if decision.kind in {
            DecisionKind.CHOOSE_SHIPMENT,
            DecisionKind.WHARF_SHIPMENT,
            DecisionKind.CHOOSE_GOOD_OR_PASS,
        }:
            return threat * 0.25
        if decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS and 32 <= action_id < 57:
            return threat * 0.2
        return 0.0

    @staticmethod
    def score_trade_lock(observation: Mapping[str, Any]) -> float:
        """Score the value of taking Trader when a sale can deny the house."""

        if not _has_trade_candidate(observation):
            return 0.0
        house = {int(code) - 1 for code in observation["trading_house"] if int(code) > 0}
        remaining = max(0, 4 - len(house))
        own_values = sorted(
            (
                GOODS_CATALOG[good].trading_price * _own_good_amount(observation, good)
                for index, good in enumerate(_GOODS)
                if _own_good_amount(observation, good) > 0
                and (index not in house or _own_building_occupied(observation, BuildingKind.OFFICE))
            ),
            reverse=True,
        )
        if not own_values:
            return 0.0
        own_sale = own_values[0]
        denied = sorted(
            (
                GOODS_CATALOG[good].trading_price * _opponent_good_amount(observation, good)
                for index, good in enumerate(_GOODS)
                if index not in house and _opponent_good_amount(observation, good) > 0
            ),
            reverse=True,
        )
        fill_pressure = int(remaining > 0 and len(own_values) >= remaining)
        denial_value = sum(denied[: max(1, remaining)]) if fill_pressure else 0
        market_bonus = 2 * _own_building_occupied(observation, BuildingKind.SMALL_MARKET)
        market_bonus += 3 * _own_building_occupied(observation, BuildingKind.LARGE_MARKET)
        score = float(own_sale + market_bonus + 2 * denial_value + 3 * fill_pressure)
        # Money is a major early/mid-game resource.  Near an exhausted VP pool
        # the same sale should not drown out a direct scoring opportunity.
        if _round(observation) >= 10 or _value(observation, "global_features", 8) < 20:
            score *= 0.55
        return score

    @staticmethod
    def score_captain_denial(observation: Mapping[str, Any]) -> float:
        """Score a Captain opportunity that can force valuable opponent goods."""

        pressure = 0.0
        for good in (Good.COFFEE, Good.TOBACCO):
            amount = _opponent_good_amount(observation, good)
            if amount and _ship_can_load(observation, good, amount):
                pressure += GOODS_CATALOG[good].trading_price * amount
        own_shipping = sum(
            GOODS_CATALOG[good].trading_price * _own_good_amount(observation, good)
            for good in _GOODS
            if _ship_can_load(observation, good, _own_good_amount(observation, good))
        )
        if pressure <= 0 and own_shipping <= 0:
            return 0.0
        escape_value = _own_building_occupied(observation, BuildingKind.WHARF) * 2
        score = pressure * 2.5 + own_shipping * 0.75 + escape_value
        if _round(observation) >= 11:
            score *= 0.7
        return score

    @staticmethod
    def score_mayor_colonist_swing(observation: Mapping[str, Any]) -> float:
        """Score Mayor only when colonists can activate a meaningful engine."""

        own_empty = 0
        own_valuable_empty = 0
        for kind in _BUILDINGS:
            count = _own_building_count(observation, kind)
            occupied = _own_building_occupied(observation, kind)
            slots = _value(observation, "buildings", 0, _BUILDINGS.index(kind), 2)
            empty = max(0, count * slots - occupied)
            own_empty += empty
            if kind in {
                BuildingKind.FACTORY,
                BuildingKind.HARBOR,
                BuildingKind.SMALL_MARKET,
                BuildingKind.LARGE_MARKET,
                BuildingKind.SMALL_WAREHOUSE,
                BuildingKind.LARGE_WAREHOUSE,
            }:
                own_valuable_empty += empty
        own_empty += sum(
            max(
                0,
                _own_plantation_count(observation, kind)
                - _own_plantation_occupied(observation, kind),
            )
            for kind in _PLANTATIONS
        )
        if own_empty <= 0:
            return 0.0
        opponent_empty = sum(
            max(
                0,
                _value(observation, "players", relative, 6)
                + _value(observation, "players", relative, 7),
            )
            for relative in range(1, 4)
        )
        ship = _value(observation, "global_features", 6)
        craftsmen_index = _ROLES.index(Role.CRAFTSMAN)
        craftsman_available = _value(observation, "roles", craftsmen_index, 0) > 0
        immediate = int(craftsman_available) * (
            sum(
                int(
                    _own_plantation_occupied(observation, plantation) > 0
                    and (
                        plantation is PlantationType.CORN
                        or _own_building_occupied(
                            observation,
                            {
                                PlantationType.INDIGO: BuildingKind.SMALL_INDIGO_PLANT,
                                PlantationType.SUGAR: BuildingKind.SMALL_SUGAR_MILL,
                                PlantationType.TOBACCO: BuildingKind.TOBACCO_STORAGE,
                                PlantationType.COFFEE: BuildingKind.COFFEE_ROASTER,
                            }.get(plantation, BuildingKind.SMALL_INDIGO_PLANT),
                        )
                        > 0
                    )
                )
                for plantation in _PLANTATIONS
                if plantation is not PlantationType.QUARRY
            )
        )
        swing = max(0.0, own_valuable_empty * 2.0 + own_empty - opponent_empty * 0.25)
        if ship == 5:
            swing += max(0.0, own_empty - opponent_empty / 3.0) * 2.0
        return swing + immediate * 2.0

    @classmethod
    def score_action(
        cls,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        tendencies: TacticalTendencies,
    ) -> float:
        """Return tactical contribution for one action id.

        Contributions are zero when the corresponding opportunity is absent;
        this is the central guard against ``always Trader/Captain/Mayor``
        behavior.
        """

        return sum(cls.action_breakdown(observation, decision, action_id, tendencies).values())


def legal_action_ids(mask: ActionMask) -> tuple[int, ...]:
    """Return stable legal ids in ascending order."""

    return tuple(index for index, legal in enumerate(mask) if legal)


def choose_highest(legal: Sequence[int], scores: Mapping[int, float]) -> int:
    """Choose max score with the stable smallest-id tie break."""

    if not legal:
        raise ValueError("expert bot received an empty legal action mask")
    return max(legal, key=lambda action_id: (float(scores.get(action_id, 0.0)), -action_id))


__all__ = [
    "CAPTAIN_DENIAL",
    "ENDGAME_ACCELERATION",
    "ENDGAME_DELAY",
    "MAYOR_COLONIST_SWING",
    "OPPONENT_THREAT",
    "TRADE_LOCK",
    "SharedTacticalLayer",
    "TacticalTendencies",
    "choose_highest",
    "legal_action_ids",
]
