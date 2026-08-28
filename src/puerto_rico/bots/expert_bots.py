"""Human-strategy Expert Bots for the isolated calibration track.

The bots are deterministic, rules-visible policies.  They deliberately use
the same fixed-shape observation and action mask as PPO and do not receive a
``GameState`` reference, a hidden deck, or exact opponent VP.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, ClassVar

from puerto_rico.bots.cross_round_planning import (
    P04_CROSS_ROUND_SETUP,
    P05_PRODUCTION_HANDOFF_RISK,
    P06_PRODUCTION_WINDOW_CONTROL,
    CrossRoundSignals,
    production_timing_engine,
    score_cross_round_action,
)
from puerto_rico.bots.expert_tactics import (
    ENDGAME_ACCELERATION,
    ENDGAME_DELAY,
    OPPONENT_THREAT,
    SharedTacticalLayer,
    TacticalTendencies,
    choose_highest,
    legal_action_ids,
)
from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    ProduceGoods,
    SellGood,
    ShipGoods,
    UseHacienda,
    UseHospice,
    UseUniversity,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES, GOODS_CATALOG
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import ActionCodec

_BUILDINGS = tuple(BUILDING_CATALOG)
_GOODS = tuple(Good)
_PLANTATIONS = tuple(PlantationType)
_ROLES = tuple(FOUR_PLAYER_ROLES)
_ROLE_IDS = {role: ActionCodec.encode(ChooseRole(role)) for role in _ROLES}
_ROLE_BY_ID = {action_id: role for role, action_id in _ROLE_IDS.items()}
_PLANTATION_IDS = {
    index: ActionCodec.encode(ChoosePlantation(market_index=index)) for index in range(5)
}
_QUARRY_ID = ActionCodec.encode(ChoosePlantation(take_quarry=True))
_BUILDING_IDS = {kind: ActionCodec.encode(BuildBuilding(kind)) for kind in _BUILDINGS}
_BUILDING_BY_ID = {action_id: kind for kind, action_id in _BUILDING_IDS.items()}
_BONUS_IDS = {good: ActionCodec.encode(ChooseCraftsmanBonusGood(good)) for good in _GOODS}
_SALE_IDS = {good: ActionCodec.encode(SellGood(good)) for good in _GOODS}
_SHIP_IDS = {
    (good, ship_id): ActionCodec.encode(ShipGoods(good, ship_id))
    for good in _GOODS
    for ship_id in range(3)
}
_WHARF_IDS = {good: ActionCodec.encode(UseWharf(good)) for good in _GOODS}
_PASS_ID = ActionCodec.encode(PassOptionalAction())
_PRODUCE_ID = ActionCodec.encode(ProduceGoods())
_HACIENDA_ID = ActionCodec.encode(UseHacienda())
_HOSPICE_ID = ActionCodec.encode(UseHospice())
_UNIVERSITY_ID = ActionCodec.encode(UseUniversity())


def _value(observation: Mapping[str, Any], field: str, *indices: int) -> int:
    value: Any = observation[field]
    for index in indices:
        value = value[index]
    return int(value)


def _own_money(observation: Mapping[str, Any]) -> int:
    return _value(observation, "players", 0, 1)


def _round(observation: Mapping[str, Any]) -> int:
    return _value(observation, "global_features", 0)


def _own_goods(observation: Mapping[str, Any]) -> tuple[int, ...]:
    return tuple(_value(observation, "player_goods", 0, index) for index in range(len(_GOODS)))


def _own_building_count(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return _value(observation, "buildings", 0, _BUILDINGS.index(kind), 0)


def _own_building_occupied(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return _value(observation, "buildings", 0, _BUILDINGS.index(kind), 1)


def _own_building_slots(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return _value(observation, "buildings", 0, _BUILDINGS.index(kind), 2)


def _own_plantation_count(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return _value(observation, "island", 0, _PLANTATIONS.index(kind), 0)


def _own_plantation_occupied(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return _value(observation, "island", 0, _PLANTATIONS.index(kind), 1)


def _opponent_plantation_count(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return sum(
        _value(observation, "island", relative, _PLANTATIONS.index(kind), 0)
        for relative in range(1, 4)
    )


def _opponent_plantation_occupancy(observation: Mapping[str, Any], kind: PlantationType) -> int:
    return sum(
        _value(observation, "island", relative, _PLANTATIONS.index(kind), 1)
        for relative in range(1, 4)
    )


def _opponent_building_count(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return sum(
        _value(observation, "buildings", relative, _BUILDINGS.index(kind), 0)
        for relative in range(1, 4)
    )


def _opponent_building_occupied(observation: Mapping[str, Any], kind: BuildingKind) -> int:
    return sum(
        _value(observation, "buildings", relative, _BUILDINGS.index(kind), 1)
        for relative in range(1, 4)
    )


def _opponent_good_amount(observation: Mapping[str, Any], good: Good) -> int:
    return sum(
        _value(observation, "player_goods", relative, _GOODS.index(good))
        for relative in range(1, 4)
    )


def _total_empty_circles(observation: Mapping[str, Any], relative: int = 0) -> int:
    return sum(
        max(
            0,
            _value(observation, "buildings", relative, index, 0)
            * _value(observation, "buildings", relative, index, 2)
            - _value(observation, "buildings", relative, index, 1),
        )
        for index in range(len(_BUILDINGS))
    )


def _goods_from_context(decision: DecisionRequest) -> tuple[int, ...]:
    raw = decision.context.get("goods", {})
    if not isinstance(raw, Mapping):
        return (0,) * len(_GOODS)
    return tuple(int(raw.get(good.value, 0)) for good in _GOODS)


def _is_post_factory(observation: Mapping[str, Any]) -> bool:
    return _own_building_occupied(observation, BuildingKind.FACTORY) > 0


def _production_ready(observation: Mapping[str, Any], good: Good) -> int:
    if good is Good.CORN:
        return _own_plantation_occupied(observation, PlantationType.CORN)
    plantation = PlantationType(good.value)
    building = {
        Good.INDIGO: BuildingKind.SMALL_INDIGO_PLANT,
        Good.SUGAR: BuildingKind.SMALL_SUGAR_MILL,
        Good.TOBACCO: BuildingKind.TOBACCO_STORAGE,
        Good.COFFEE: BuildingKind.COFFEE_ROASTER,
    }[good]
    return min(
        _own_plantation_occupied(observation, plantation),
        _own_building_occupied(observation, building)
        + _own_building_occupied(
            observation,
            {
                BuildingKind.SMALL_INDIGO_PLANT: BuildingKind.LARGE_INDIGO_PLANT,
                BuildingKind.SMALL_SUGAR_MILL: BuildingKind.LARGE_SUGAR_MILL,
                BuildingKind.TOBACCO_STORAGE: BuildingKind.TOBACCO_STORAGE,
                BuildingKind.COFFEE_ROASTER: BuildingKind.COFFEE_ROASTER,
            }.get(building, building),
        ),
    )


class ExpertBotBase(ABC):
    """Common deterministic action scorer for the isolated expert pool."""

    strategy_id: ClassVar[str]
    tendencies: ClassVar[TacticalTendencies]

    def __init__(self) -> None:
        self._last_round: int | None = None
        self._luxury_commitment: Good | None = None
        self.last_explanation: dict[str, Any] = {}

    @property
    def tactical_tendencies(self) -> dict[str, float]:
        return self.tendencies.to_dict()

    def reset(self) -> None:
        """Reset visible-history memory when a caller reuses a bot instance."""

        self._last_round = None
        self._luxury_commitment = None
        self.last_explanation = {}

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        legal = legal_action_ids(legal_action_mask)
        if not legal:
            raise ValueError(f"{self.strategy_id} received an empty legal action mask")
        current_round = _round(observation)
        if self._last_round is not None and current_round < self._last_round:
            self.reset()
        self._last_round = current_round
        self._observe_commitment(observation)
        scores = {
            action_id: self._score_action(observation, decision, action_id) for action_id in legal
        }
        selected = choose_highest(legal, scores)
        tactical_components = SharedTacticalLayer.action_breakdown(
            observation,
            decision,
            selected,
            self.tendencies,
        )
        self.last_explanation = {
            "strategy": self.strategy_id,
            "decision": decision.kind.value,
            "round": current_round,
            "selected_action_id": selected,
            "scores": {str(action_id): round(score, 4) for action_id, score in scores.items()},
            "tactical_components": {
                key: round(value, 4) for key, value in tactical_components.items()
            },
            "active_tactics": [key for key, value in tactical_components.items() if value > 0.0],
            "luxury_commitment": self._luxury_commitment.value
            if self._luxury_commitment is not None
            else None,
            "tendencies": self.tactical_tendencies,
        }
        return selected

    def _observe_commitment(self, observation: Mapping[str, Any]) -> None:
        if self._luxury_commitment is not None:
            return
        for good in (Good.COFFEE, Good.TOBACCO):
            plantation = PlantationType(good.value)
            building = {
                Good.COFFEE: BuildingKind.COFFEE_ROASTER,
                Good.TOBACCO: BuildingKind.TOBACCO_STORAGE,
            }[good]
            if _own_plantation_count(observation, plantation) and _own_building_count(
                observation, building
            ):
                self._luxury_commitment = good

    def _score_action(
        self, observation: Mapping[str, Any], decision: DecisionRequest, action_id: int
    ) -> float:
        score = SharedTacticalLayer.score_action(observation, decision, action_id, self.tendencies)
        if decision.kind is DecisionKind.CHOOSE_ROLE:
            role = _ROLE_BY_ID.get(action_id)
            score += self._score_role(observation, role) if role is not None else -1000.0
        elif decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
            score += self._score_plantation(observation, action_id)
        elif decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS:
            score += self._score_building(observation, action_id)
        elif decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
            score += 30.0 if action_id == _PRODUCE_ID else -20.0
        elif decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD:
            score += self._score_bonus(observation, action_id)
        elif decision.kind is DecisionKind.CHOOSE_GOOD_OR_PASS:
            score += self._score_sale(observation, action_id)
        elif decision.kind in {DecisionKind.CHOOSE_SHIPMENT, DecisionKind.WHARF_SHIPMENT}:
            score += self._score_shipment(observation, action_id)
        elif decision.kind is DecisionKind.COLONIST_ALLOCATION:
            score += self._score_mayor_micro(observation, decision, action_id)
        elif decision.kind is DecisionKind.STORAGE_PLAN:
            score += self._score_storage_micro(observation, decision, action_id)
        elif decision.kind is DecisionKind.HACIENDA_OPTION:
            score += self._score_optional(observation, decision, action_id, _HACIENDA_ID, 14.0)
        elif decision.kind is DecisionKind.HOSPICE_OPTION:
            score += self._score_optional(observation, decision, action_id, _HOSPICE_ID, 8.0)
        elif decision.kind is DecisionKind.UNIVERSITY_OPTION:
            score += self._score_optional(observation, decision, action_id, _UNIVERSITY_ID, 9.0)
        elif decision.kind is DecisionKind.WHARF_OPTION:
            score += self._score_optional(observation, decision, action_id, -1, 4.0)
        return score

    def _score_optional(
        self,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        preferred_id: int,
        value: float,
    ) -> float:
        del decision
        if action_id == _PASS_ID:
            return -value * 0.5
        if preferred_id == -1:
            return self._score_shipment(observation, action_id)
        return value if action_id == preferred_id else -10.0

    def _score_role(self, observation: Mapping[str, Any], role: Role | None) -> float:
        if role is None:
            return -1000.0
        empty = _total_empty_circles(observation)
        goods_types = sum(amount > 0 for amount in _own_goods(observation))
        money = _own_money(observation)
        production = sum(self._production_value(observation, good) for good in _GOODS)
        base = {
            Role.SETTLER: 19.0,
            Role.MAYOR: 16.0 + empty * 1.5,
            Role.BUILDER: 15.0 + money * 1.8,
            Role.CRAFTSMAN: 17.0 + production * 4.0,
            Role.TRADER: 13.0 + sum(_own_goods(observation)) * 3.0,
            Role.CAPTAIN: 12.0 + sum(_own_goods(observation)) * 4.0,
            Role.PROSPECTOR: 1.0,
        }[role]
        if role is Role.CRAFTSMAN:
            base += goods_types * 1.5
        if _round(observation) >= 10 and role is Role.CAPTAIN:
            base += goods_types * 2.0
        return base + self._strategy_role_adjustment(observation, role)

    def _production_value(self, observation: Mapping[str, Any], good: Good) -> int:
        return _production_ready(observation, good)

    def _score_plantation(self, observation: Mapping[str, Any], action_id: int) -> float:
        if action_id == _PASS_ID:
            return -100.0
        if action_id == _QUARRY_ID:
            return self._score_quarry(observation)
        market_index = next(
            (index for index, candidate in _PLANTATION_IDS.items() if candidate == action_id),
            -1,
        )
        if market_index < 0:
            return -1000.0
        code = _value(observation, "visible_plantations", market_index)
        if code <= 0 or code > len(_PLANTATIONS):
            return -1000.0
        kind = _PLANTATIONS[code - 1]
        return self._score_visible_plantation(observation, kind)

    def _score_quarry(self, observation: Mapping[str, Any]) -> float:
        return 10.0

    def _score_visible_plantation(
        self, observation: Mapping[str, Any], kind: PlantationType
    ) -> float:
        return {
            PlantationType.CORN: 34.0,
            PlantationType.INDIGO: 28.0,
            PlantationType.SUGAR: 30.0,
            PlantationType.TOBACCO: 27.0,
            PlantationType.COFFEE: 25.0,
            PlantationType.QUARRY: 5.0,
        }[kind]

    def _score_building(self, observation: Mapping[str, Any], action_id: int) -> float:
        if action_id == _PASS_ID:
            return -8.0
        kind = _BUILDING_BY_ID.get(action_id)
        if kind is None:
            return -1000.0
        spec = BUILDING_CATALOG[kind]
        value = float(spec.vp * 10 - spec.cost)
        if spec.production_good is not None:
            value += self._score_production_building(observation, kind, spec.production_good)
        return value + self._score_violet_building(observation, kind)

    def _score_production_building(
        self, observation: Mapping[str, Any], kind: BuildingKind, good: Good
    ) -> float:
        plantation = PlantationType(good.value)
        return 12.0 * _own_plantation_count(observation, plantation) + 14.0 * (
            _own_plantation_occupied(observation, plantation) > 0
        )

    def _score_violet_building(self, observation: Mapping[str, Any], kind: BuildingKind) -> float:
        del observation, kind
        return 0.0

    def _score_bonus(self, observation: Mapping[str, Any], action_id: int) -> float:
        good = next(
            (candidate for candidate, value in _BONUS_IDS.items() if value == action_id),
            None,
        )
        if good is None:
            return -1000.0
        return (
            GOODS_CATALOG[good].trading_price * 10 + self._production_value(observation, good) * 4
        )

    def _score_sale(self, observation: Mapping[str, Any], action_id: int) -> float:
        if action_id == _PASS_ID:
            return -5.0 if not _is_post_factory(observation) else 1.0
        good = next(
            (candidate for candidate, value in _SALE_IDS.items() if value == action_id),
            None,
        )
        if good is None:
            return -1000.0
        amount = _own_goods(observation)[_GOODS.index(good)]
        value: float = float(GOODS_CATALOG[good].trading_price * 14 + amount)
        if not _is_post_factory(observation):
            value += 8.0
        elif good in (Good.COFFEE, Good.TOBACCO) and amount == 1:
            value -= 12.0
        return value

    def _score_shipment(self, observation: Mapping[str, Any], action_id: int) -> float:
        if 96 <= action_id < 111:
            offset = action_id - 96
            good_index, ship_index = divmod(offset, 3)
            good = _GOODS[good_index]
            amount = _own_goods(observation)[good_index]
            remaining = _value(observation, "ships", ship_index, 3)
            quantity = min(amount, remaining)
            return quantity * 100.0 + GOODS_CATALOG[good].trading_price * 5
        if 115 <= action_id < 120:
            good = _GOODS[action_id - 115]
            amount = _own_goods(observation)[action_id - 115]
            return amount * 100.0 + GOODS_CATALOG[good].trading_price * 6
        return -1000.0

    def _score_mayor_micro(
        self, observation: Mapping[str, Any], decision: DecisionRequest, action_id: int
    ) -> float:
        base = ActionCodec.mayor_set_base
        if base <= action_id < ActionCodec.mayor_confirm_id:
            offset = action_id - base
            target_index, amount = divmod(offset, ActionCodec.mayor_value_range)
            targets = decision.context.get("targets", ())
            if not isinstance(targets, Sequence) or target_index >= len(targets):
                return -1000.0
            target = str(targets[target_index][0])
            desired = int(targets[target_index][1]) if target != "san_juan" else 0
            return (20.0 if amount == desired else -20.0) + self._target_activation_value(
                observation, target
            )
        if action_id == ActionCodec.mayor_confirm_id:
            return 12.0
        return -1000.0

    def _target_activation_value(self, observation: Mapping[str, Any], target: str) -> float:
        del observation, target
        return 0.0

    def _score_storage_micro(
        self, observation: Mapping[str, Any], decision: DecisionRequest, action_id: int
    ) -> float:
        if ActionCodec.storage_set_base <= action_id < ActionCodec.storage_confirm_id:
            offset = action_id - ActionCodec.storage_set_base
            good_index, amount = divmod(offset, ActionCodec.storage_value_range)
            if good_index >= len(_GOODS):
                return -1000.0
            current = _goods_from_context(decision)
            desired = current[good_index]
            good = _GOODS[good_index]
            if good not in (Good.COFFEE, Good.TOBACCO):
                desired = min(desired, 1)
            return -abs(amount - desired) * 4.0 + GOODS_CATALOG[good].trading_price
        if action_id == ActionCodec.storage_confirm_id:
            return 12.0
        return -1000.0

    @abstractmethod
    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        """Return bot-specific role priorities."""


class SingleLuxuryDiversifiedBot(ExpertBotBase):
    """SLD: one differentiated luxury good plus a diversified economy."""

    strategy_id = "SLD"
    tendencies = TacticalTendencies(
        trade_lock=1.20,
        captain_denial=0.90,
        mayor_colonist_swing=1.10,
    )

    def _luxury_competition(self, observation: Mapping[str, Any], good: Good) -> float:
        plantation = PlantationType(good.value)
        building = {
            Good.COFFEE: BuildingKind.COFFEE_ROASTER,
            Good.TOBACCO: BuildingKind.TOBACCO_STORAGE,
        }[good]
        return (
            _opponent_plantation_count(observation, plantation) * 2.0
            + _opponent_plantation_occupancy(observation, plantation) * 2.5
            + _opponent_building_count(observation, building) * 2.0
            + _opponent_building_occupied(observation, building) * 2.0
        )

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        opening = _round(observation) <= 3
        post_factory = _is_post_factory(observation)
        goods = sum(_own_goods(observation))
        if opening and not _own_building_count(observation, BuildingKind.SMALL_MARKET):
            if role is Role.BUILDER:
                return 14.0
        if not post_factory:
            return {
                Role.TRADER: 10.0 + goods * 1.5,
                Role.CAPTAIN: 4.0,
                Role.MAYOR: 7.0,
                Role.BUILDER: 6.0 if _own_money(observation) >= 5 else 1.0,
            }.get(role, 0.0)
        return {
            Role.CAPTAIN: 13.0 + goods * 2.0,
            Role.MAYOR: 8.0,
            Role.BUILDER: 7.0 if not _own_building_count(observation, BuildingKind.HARBOR) else 1.0,
            Role.TRADER: 2.0,
        }.get(role, 0.0)

    def _score_quarry(self, observation: Mapping[str, Any]) -> float:
        # SLD may take a quarry, but it is a tendency behind its economy,
        # unlike QB's first-quarry priority.
        return 17.0 if _round(observation) <= 3 else 7.0

    def _score_visible_plantation(
        self, observation: Mapping[str, Any], kind: PlantationType
    ) -> float:
        own_count = _own_plantation_count(observation, kind)
        competition = (
            _opponent_plantation_count(observation, kind) * 3.0
            + _opponent_plantation_occupancy(observation, kind) * 2.0
        )
        if kind in (PlantationType.COFFEE, PlantationType.TOBACCO):
            good = Good(kind.value)
            if self._luxury_commitment is good:
                return 65.0 - own_count * 5.0
            other = Good.TOBACCO if good is Good.COFFEE else Good.COFFEE
            return 32.0 - competition - self._luxury_competition(observation, other) * 0.25
        if kind is PlantationType.CORN:
            return 50.0 if not own_count else 10.0
        low = 38.0 if kind in (PlantationType.INDIGO, PlantationType.SUGAR) else 8.0
        if _own_plantation_count(observation, PlantationType.CORN) and own_count:
            low -= 5.0
        return low - competition

    def _score_production_building(
        self, observation: Mapping[str, Any], kind: BuildingKind, good: Good
    ) -> float:
        plantation = PlantationType(good.value)
        value = 13.0 * _own_plantation_count(observation, plantation)
        value += 17.0 * int(_own_plantation_occupied(observation, plantation) > 0)
        if good in (Good.COFFEE, Good.TOBACCO):
            if self._luxury_commitment is good:
                value += 25.0
            elif self._luxury_commitment is not None:
                value -= 8.0
            else:
                value += 5.0 - self._luxury_competition(observation, good)
        return value

    def _score_violet_building(self, observation: Mapping[str, Any], kind: BuildingKind) -> float:
        round_index = _round(observation)
        goods = _own_goods(observation)
        good_types = sum(amount > 0 for amount in goods)
        if kind is BuildingKind.SMALL_MARKET:
            return 36.0 if round_index <= 3 else 10.0 + sum(goods) * 2.0
        if kind is BuildingKind.FACTORY:
            return 33.0 if good_types >= 2 else 7.0
        if kind is BuildingKind.HARBOR:
            return 38.0 if _is_post_factory(observation) and good_types >= 3 else 10.0
        if kind is BuildingKind.SMALL_WAREHOUSE:
            unique_luxury = sum(
                amount == 1 and _opponent_good_amount(observation, good) == 0
                for good, amount in zip(_GOODS, goods, strict=True)
                if good in (Good.COFFEE, Good.TOBACCO)
            )
            return 26.0 + unique_luxury * 12.0
        if kind is BuildingKind.LARGE_MARKET:
            return 17.0 + sum(goods) * 2.0
        if kind is BuildingKind.LARGE_WAREHOUSE:
            return 14.0 + sum(goods)
        if kind is BuildingKind.WHARF:
            return 12.0 + sum(goods) * 2.0
        if kind in {
            BuildingKind.GUILD_HALL,
            BuildingKind.RESIDENCE,
            BuildingKind.FORTRESS,
            BuildingKind.CUSTOMS_HOUSE,
            BuildingKind.CITY_HALL,
        }:
            return max(0.0, _round(observation) - 7) * 3.0
        return 3.0

    def _target_activation_value(self, observation: Mapping[str, Any], target: str) -> float:
        if target.startswith("building:"):
            index = int(target.split(":", 1)[1])
            if index < len(_BUILDINGS):
                kind = _BUILDINGS[index]
                return (
                    8.0
                    if kind
                    in {
                        BuildingKind.FACTORY,
                        BuildingKind.HARBOR,
                        BuildingKind.SMALL_MARKET,
                        BuildingKind.SMALL_WAREHOUSE,
                    }
                    else 2.0
                )
        return 2.0

    def _score_sale(self, observation: Mapping[str, Any], action_id: int) -> float:
        score = super()._score_sale(observation, action_id)
        if action_id == _PASS_ID:
            return score
        good = next(
            (candidate for candidate, value in _SALE_IDS.items() if value == action_id),
            None,
        )
        if good in (Good.COFFEE, Good.TOBACCO) and not _is_post_factory(observation):
            score += 8.0
        if good in (Good.COFFEE, Good.TOBACCO) and _is_post_factory(observation):
            score -= 8.0
        return score


class QuarryBuildingBot(ExpertBotBase):
    """QB: quarry-fuelled building economy followed by a large building race."""

    strategy_id = "QB"
    tendencies = TacticalTendencies(
        trade_lock=0.90,
        captain_denial=0.45,
        mayor_colonist_swing=1.45,
    )

    def _quarry_count(self, observation: Mapping[str, Any]) -> int:
        return _own_plantation_count(observation, PlantationType.QUARRY)

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        quarry_count = self._quarry_count(observation)
        money = _own_money(observation)
        if quarry_count == 0 and role is Role.SETTLER:
            return 22.0
        if quarry_count >= 1 and role is Role.MAYOR:
            return 11.0 + quarry_count * 2.0
        if quarry_count >= 2 and role is Role.BUILDER:
            return 12.0 + money
        if quarry_count >= 3 and role is Role.BUILDER:
            return 20.0 + money * 1.5
        if role is Role.TRADER:
            return 6.0
        if role is Role.CAPTAIN:
            return 2.0
        return 0.0

    def _score_quarry(self, observation: Mapping[str, Any]) -> float:
        count = self._quarry_count(observation)
        if count == 0:
            return 72.0
        if count == 1:
            return (
                55.0 if _own_building_occupied(observation, BuildingKind.CONSTRUCTION_HUT) else 34.0
            )
        if count == 2:
            return 43.0 if _own_money(observation) >= 5 else 25.0
        if count == 3:
            return 27.0 if _round(observation) <= 10 and _own_money(observation) >= 6 else 10.0
        return 3.0

    def _score_visible_plantation(
        self, observation: Mapping[str, Any], kind: PlantationType
    ) -> float:
        own_count = _own_plantation_count(observation, kind)
        if kind is PlantationType.CORN:
            return 52.0 if not own_count else 18.0
        if kind is PlantationType.INDIGO:
            base = 42.0 if _own_plantation_count(observation, PlantationType.INDIGO) == 0 else 18.0
        elif kind is PlantationType.SUGAR:
            base = 38.0 if _own_plantation_count(observation, PlantationType.SUGAR) == 0 else 16.0
        else:
            base = 22.0
        return base - _opponent_plantation_count(observation, kind) * 1.5

    def _score_production_building(
        self, observation: Mapping[str, Any], kind: BuildingKind, good: Good
    ) -> float:
        plantation = PlantationType(good.value)
        value = 16.0 * _own_plantation_count(observation, plantation)
        value += 15.0 * int(_own_plantation_occupied(observation, plantation) > 0)
        if good is Good.CORN:
            value += 10.0
        if good is Good.INDIGO and _own_plantation_count(observation, PlantationType.INDIGO):
            value += 9.0
        return value

    def _score_violet_building(self, observation: Mapping[str, Any], kind: BuildingKind) -> float:
        quarries = self._quarry_count(observation)
        goods = _own_goods(observation)
        types = sum(amount > 0 for amount in goods)
        money = _own_money(observation)
        if kind is BuildingKind.CONSTRUCTION_HUT:
            return 43.0 if quarries >= 1 else 12.0
        if kind is BuildingKind.SMALL_MARKET:
            return 24.0 + sum(goods) * 2.0
        if kind is BuildingKind.LARGE_MARKET:
            return 22.0 + sum(goods) * 2.5
        if kind is BuildingKind.FACTORY:
            return 31.0 if types >= 2 else 12.0
        if kind is BuildingKind.HOSPICE:
            return 14.0 if _total_empty_circles(observation) <= 2 else 4.0
        if kind is BuildingKind.SMALL_WAREHOUSE:
            return 9.0 + types * 2.0
        if kind is BuildingKind.LARGE_WAREHOUSE:
            return 10.0 + types * 2.0
        if kind is BuildingKind.HARBOR:
            return 17.0 + types * 3.0
        if kind is BuildingKind.WHARF:
            return 8.0 + sum(goods)
        if kind in {
            BuildingKind.GUILD_HALL,
            BuildingKind.RESIDENCE,
            BuildingKind.FORTRESS,
            BuildingKind.CUSTOMS_HOUSE,
            BuildingKind.CITY_HALL,
        }:
            if quarries >= 3 and money >= 4:
                return 55.0 + quarries * 4.0
            return 8.0
        return 3.0

    def _score_building(self, observation: Mapping[str, Any], action_id: int) -> float:
        score = super()._score_building(observation, action_id)
        kind = _BUILDING_BY_ID.get(action_id)
        if kind is None:
            return score
        quarries = self._quarry_count(observation)
        if quarries >= 3 and kind in {
            BuildingKind.GUILD_HALL,
            BuildingKind.RESIDENCE,
            BuildingKind.FORTRESS,
            BuildingKind.CUSTOMS_HOUSE,
            BuildingKind.CITY_HALL,
        }:
            score += 25.0
        if kind is BuildingKind.CONSTRUCTION_HUT and quarries == 0:
            score -= 8.0
        return score

    def _target_activation_value(self, observation: Mapping[str, Any], target: str) -> float:
        del observation
        if target.startswith("quarry:"):
            return 7.0
        if target.startswith("building:"):
            return 8.0
        return 2.0

    def _score_sale(self, observation: Mapping[str, Any], action_id: int) -> float:
        score = super()._score_sale(observation, action_id)
        if action_id != _PASS_ID:
            score += 3.0
        return score


class HaciendaHospiceExpansionBot(ExpertBotBase):
    """HHE: expand through Hacienda/Hospice, then convert production to VP.

    This is deliberately a public-information policy.  It scores the action
    mask and the fixed policy observation only; Hacienda's face-down tile is
    never observed before the engine emits it.  The core engine owns the
    distinction between a normal Settler tile (which may use Hospice) and the
    Hacienda extra tile (which may not).
    """

    strategy_id = "HHE"
    tendencies = TacticalTendencies(
        trade_lock=0.60,
        captain_denial=0.35,
        mayor_colonist_swing=2.00,
    )

    def _hacienda_count(self, observation: Mapping[str, Any]) -> int:
        return _own_building_count(observation, BuildingKind.HACIENDA)

    def _hospice_count(self, observation: Mapping[str, Any]) -> int:
        return _own_building_count(observation, BuildingKind.HOSPICE)

    def _combo_online(self, observation: Mapping[str, Any]) -> bool:
        return self._hacienda_count(observation) > 0 and self._hospice_count(observation) > 0

    def _production_types(self, observation: Mapping[str, Any]) -> int:
        return sum(_production_ready(observation, good) > 0 for good in _GOODS)

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        round_index = _round(observation)
        quarries = _own_plantation_count(observation, PlantationType.QUARRY)
        combo = self._combo_online(observation)
        production_types = self._production_types(observation)
        empty_slots = _total_empty_circles(observation)
        colonist_ship = _value(observation, "global_features", 5)
        own_colonists = _value(observation, "players", 0, 11)
        money = _own_money(observation)
        pressure = empty_slots + max(0, 5 - colonist_ship) + max(0, own_colonists - 3)

        if role is Role.SETTLER:
            if combo:
                return 25.0 + min(12.0, empty_slots * 1.5)
            return 15.0 if round_index <= 5 else 5.0
        if role is Role.MAYOR:
            return 22.0 + pressure * 2.5 if combo else 9.0 + pressure
        if role is Role.BUILDER:
            if self._hacienda_count(observation) == 0 or self._hospice_count(observation) == 0:
                return 21.0 + money
            return 10.0 + (6.0 if quarries <= 2 else 0.0)
        if role is Role.CRAFTSMAN:
            return 10.0 + production_types * 6.0 if combo else production_types * 2.0
        if role is Role.CAPTAIN:
            goods = sum(_own_goods(observation))
            if combo and (production_types >= 2 or goods >= 3):
                return 20.0 + production_types * 3.0 + goods
            return 3.0 if round_index <= 5 else 8.0
        if role is Role.TRADER:
            goods = sum(_own_goods(observation))
            return 8.0 + goods * 1.5 if goods >= 2 else 1.0
        if role is Role.PROSPECTOR:
            return 0.0
        return 0.0

    def _score_quarry(self, observation: Mapping[str, Any]) -> float:
        count = _own_plantation_count(observation, PlantationType.QUARRY)
        if count == 0:
            return 68.0
        if count == 1:
            combo = self._combo_online(observation)
            building_pressure = (
                _own_money(observation) >= 5 and _total_empty_circles(observation) > 0
            )
            return 39.0 if combo and building_pressure else 18.0
        if count == 2:
            # A third quarry is only defensible when the expansion engine is
            # already staffed and a large building is affordable soon.
            if self._combo_online(observation) and _own_money(observation) >= 7:
                return 12.0
            return 2.0
        return 0.0

    def _score_visible_plantation(
        self, observation: Mapping[str, Any], kind: PlantationType
    ) -> float:
        if kind is PlantationType.QUARRY:
            return self._score_quarry(observation)
        own = _own_plantation_count(observation, kind)
        occupied = _own_plantation_occupied(observation, kind)
        # Expand first, then follow the actual island composition.  The
        # missing-good bonus is intentionally dynamic rather than a fixed
        # sugar/coffee route.
        missing_good = Good(kind.value)
        score = 42.0 + (8.0 if own == 0 else 2.0) + occupied * 4.0
        score += 9.0 if _production_ready(observation, missing_good) == 0 else 0.0
        score -= _opponent_plantation_count(observation, kind) * 1.5
        if kind is PlantationType.CORN and own == 0:
            score += 8.0
        return score

    def _score_production_building(
        self, observation: Mapping[str, Any], kind: BuildingKind, good: Good
    ) -> float:
        plantation_count = _own_plantation_count(observation, PlantationType(good.value))
        occupied = _own_plantation_occupied(observation, PlantationType(good.value))
        return (
            18.0 * plantation_count
            + 22.0 * int(occupied > 0)
            + 5.0 * self._production_types(observation)
        )

    def _score_violet_building(self, observation: Mapping[str, Any], kind: BuildingKind) -> float:
        combo = self._combo_online(observation)
        hacienda = self._hacienda_count(observation)
        hospice = self._hospice_count(observation)
        goods = _own_goods(observation)
        goods_total = sum(goods)
        goods_types = sum(amount > 0 for amount in goods)
        production_types = self._production_types(observation)
        empty_slots = _total_empty_circles(observation)
        money = _own_money(observation)
        if kind is BuildingKind.HACIENDA:
            return 58.0 if not hacienda and _round(observation) <= 7 else 18.0
        if kind is BuildingKind.HOSPICE:
            return 62.0 if not hospice and (hacienda or _round(observation) <= 6) else 18.0
        if kind is BuildingKind.CONSTRUCTION_HUT:
            return 20.0 if _own_plantation_count(observation, PlantationType.QUARRY) else 8.0
        if kind is BuildingKind.FACTORY:
            return 22.0 + production_types * 14.0 if production_types >= 2 else 10.0
        if kind is BuildingKind.LARGE_MARKET:
            # Market wins when one or two valuable, sellable goods are ready;
            # Factory wins when the island can actually produce breadth.
            return 32.0 + goods_total * 5.0 if goods_types <= 2 and goods_total >= 2 else 15.0
        if kind is BuildingKind.SMALL_MARKET:
            return 16.0 + goods_total * 2.0
        if kind in {BuildingKind.SMALL_WAREHOUSE, BuildingKind.LARGE_WAREHOUSE}:
            return 13.0 + goods_types * 3.0 if goods_total >= 2 else 5.0
        if kind is BuildingKind.HARBOR:
            return 30.0 + goods_types * 7.0 if combo and goods_types >= 2 else 10.0
        if kind is BuildingKind.WHARF:
            return 17.0 + goods_total * 2.0 if combo else 5.0
        if kind is BuildingKind.RESIDENCE:
            plantations = sum(
                _own_plantation_count(observation, tile) for tile in _PLANTATIONS[:-1]
            )
            return 12.0 + plantations * 5.0 if plantations >= 4 else 5.0
        if kind is BuildingKind.FORTRESS:
            colonists = _value(observation, "players", 0, 11)
            return 12.0 + colonists * 4.0 if colonists >= 6 else 5.0
        if kind in {
            BuildingKind.GUILD_HALL,
            BuildingKind.CUSTOMS_HOUSE,
            BuildingKind.CITY_HALL,
        }:
            return 10.0 + max(0, _round(observation) - 7) * 2.0
        del empty_slots, money
        return 4.0

    def _score_building(self, observation: Mapping[str, Any], action_id: int) -> float:
        score = super()._score_building(observation, action_id)
        kind = _BUILDING_BY_ID.get(action_id)
        if kind is None:
            return score
        if kind in {BuildingKind.HACIENDA, BuildingKind.HOSPICE}:
            if self._hacienda_count(observation) and self._hospice_count(observation):
                score -= 20.0
            elif self._hacienda_count(observation) != self._hospice_count(observation):
                score += 18.0
        return score

    def _score_optional(
        self,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
        preferred_id: int,
        value: float,
    ) -> float:
        # Keep the core's normal-tile/Hacienda distinction authoritative; an
        # optional action is only scored when the engine has made it legal.
        if decision.kind is DecisionKind.HOSPICE_OPTION:
            value = 22.0 if self._combo_online(observation) else 14.0
        if decision.kind is DecisionKind.HACIENDA_OPTION:
            value = 20.0
        return super()._score_optional(observation, decision, action_id, preferred_id, value)

    def _target_activation_value(self, observation: Mapping[str, Any], target: str) -> float:
        del observation
        if target.startswith("plantation:"):
            return 12.0
        if target.startswith("quarry:"):
            return 7.0
        if target.startswith("building:"):
            return 10.0
        return 3.0

    def _score_sale(self, observation: Mapping[str, Any], action_id: int) -> float:
        score = super()._score_sale(observation, action_id)
        if action_id != _PASS_ID and self._production_types(observation) >= 2:
            score += 4.0
        return score


SLDBot = SingleLuxuryDiversifiedBot
QBBot = QuarryBuildingBot
HHEBot = HaciendaHospiceExpansionBot
ExpertBot01 = SingleLuxuryDiversifiedBot
ExpertBot02 = QuarryBuildingBot
ExpertBot03 = HaciendaHospiceExpansionBot


class GenericStrongPlayMixin:
    """Shared v3 planning and scoring layer for the isolated expert pool.

    The mixin is intentionally observation-only.  It adds interpretable
    economic, VP-conversion, worker, pace, waste, and threat terms to the
    already tested v2 strategy scorers.  Strategy classes remain responsible
    for their plan-specific priorities and can activate Plan B without
    changing the engine or the RL observation contract.
    """

    version: ClassVar[str] = "v3"
    pool_version: ClassVar[str] = "expert_pool_v3"
    primary_plan: ClassVar[str] = "generic strong play with visible conversion"
    plan_b: ClassVar[str] = "protect resources, then take the highest legal conversion"
    abort_conditions: ClassVar[tuple[str, ...]] = (
        "primary route has no public production support",
        "remaining horizon cannot repay the next purchase",
        "opponent threat makes the current conversion dominated",
    )
    endgame_policy: ClassVar[str] = (
        "convert goods, money, and large-building value before terminal checks"
    )
    tendencies: ClassVar[TacticalTendencies]
    last_explanation: dict[str, Any]

    if TYPE_CHECKING:

        def _production_value(self, observation: Mapping[str, Any], good: Good) -> int: ...

        def _target_activation_value(
            self, observation: Mapping[str, Any], target: str
        ) -> float: ...

    def __init__(self) -> None:
        super().__init__()
        self._last_generic_components: dict[str, float] = {}

    def reset(self) -> None:
        super().reset()  # type: ignore[misc]
        self._last_generic_components = {}

    def phase_name(self, observation: Mapping[str, Any]) -> str:
        """Return a stable public-information phase label."""

        round_index = _round(observation)
        if round_index <= 3:
            return "OPENING"
        if round_index <= 5 and not _is_post_factory(observation):
            return "LOW_GOODS_SETUP"
        if round_index <= 7 and not _is_post_factory(observation):
            return "PRE_FACTORY_CASH_ENGINE"
        if _is_post_factory(observation) and round_index <= 9:
            return "POST_FACTORY_SHIPPING_ENGINE"
        return "ENDGAME"

    def _plan_b_active(self, observation: Mapping[str, Any]) -> bool:
        del observation
        return False

    def plan_state(self, observation: Mapping[str, Any]) -> dict[str, Any]:
        """Expose primary/Plan B state for reports without hidden information."""

        active_plan_b = bool(self._plan_b_active(observation))
        return {
            "phase": self.phase_name(observation),
            "active_plan": "PLAN_B" if active_plan_b else "PRIMARY",
            "primary_plan": self.primary_plan,
            "plan_b": self.plan_b,
            "abort_conditions": list(self.abort_conditions),
            "endgame_policy": self.endgame_policy,
            "plan_b_active": active_plan_b,
        }

    def remaining_rounds(self, observation: Mapping[str, Any]) -> int:
        """Use a conservative visible horizon for marginal money decisions."""

        return max(1, 13 - _round(observation))

    def cash_needed_for_next_build_targets(self, observation: Mapping[str, Any]) -> int:
        """Return the visible cash reserve gap for a useful next build."""

        targets: list[tuple[BuildingKind, int]] = []
        if not _own_building_count(observation, BuildingKind.FACTORY):
            targets.append((BuildingKind.FACTORY, BUILDING_CATALOG[BuildingKind.FACTORY].cost))
        if not _own_building_count(observation, BuildingKind.HARBOR):
            targets.append((BuildingKind.HARBOR, BUILDING_CATALOG[BuildingKind.HARBOR].cost))
        if not targets:
            targets.extend(
                (kind, BUILDING_CATALOG[kind].cost)
                for kind in (
                    BuildingKind.GUILD_HALL,
                    BuildingKind.RESIDENCE,
                    BuildingKind.FORTRESS,
                    BuildingKind.CUSTOMS_HOUSE,
                    BuildingKind.CITY_HALL,
                )
                if not _own_building_count(observation, kind)
            )
        if not targets:
            return 0
        kind, cost = min(targets, key=lambda item: (item[1], item[0].value))
        del kind
        discount = min(cost, _own_plantation_occupied(observation, PlantationType.QUARRY))
        return max(0, cost - discount - _own_money(observation))

    def money_marginal_value(
        self, observation: Mapping[str, Any], *, action_id: int | None = None
    ) -> float:
        """Estimate the marginal value of one doubloon at this visible state.

        Early and mid-game money protects a planned Builder opportunity.  At
        the end of the game the value falls unless a legal action can convert
        it immediately, preventing last-round money hoarding.
        """

        del action_id
        remaining = self.remaining_rounds(observation)
        reserve_gap = self.cash_needed_for_next_build_targets(observation)
        base = 1.0 + min(3.0, reserve_gap * 0.35)
        if remaining <= 2:
            return 0.35 if reserve_gap == 0 else 0.75
        return base + min(2.0, remaining * 0.12)

    def vp_conversion_value(
        self,
        observation: Mapping[str, Any],
        decision: DecisionRequest | None = None,
        action_id: int | None = None,
    ) -> float:
        """Estimate direct VP or cash-to-VP conversion for one legal action."""

        if action_id is None:
            return 0.0
        value = 0.0
        kind = _BUILDING_BY_ID.get(action_id)
        if kind is not None:
            spec = BUILDING_CATALOG[kind]
            value += spec.vp * 2.0
            if spec.is_large:
                value += 3.0 if _round(observation) >= 8 else 1.0
        if 96 <= action_id < 111:
            good_index, ship_id = divmod(action_id - 96, 3)
            good = _GOODS[good_index]
            quantity = min(
                _own_goods(observation)[good_index],
                _value(observation, "ships", ship_id, 3),
            )
            value += quantity * (
                1.0 + 0.5 * _own_building_occupied(observation, BuildingKind.HARBOR)
            )
            value += GOODS_CATALOG[good].trading_price * 0.08
        elif 115 <= action_id < 120:
            good_index = action_id - 115
            value += _own_goods(observation)[good_index] * 1.25
        elif 90 <= action_id < 95:
            good = _GOODS[action_id - 90]
            value += GOODS_CATALOG[good].trading_price * 0.75
        if decision is not None and decision.kind is DecisionKind.CHOOSE_ROLE:
            role = _ROLE_BY_ID.get(action_id)
            if role is not None:
                value += {
                    Role.CAPTAIN: sum(_own_goods(observation)) * 0.7,
                    Role.TRADER: sum(_own_goods(observation)) * 0.45,
                    Role.BUILDER: 1.0
                    if self.cash_needed_for_next_build_targets(observation) == 0
                    else 0.0,
                }.get(role, 0.0)
        return value

    def opponent_threat_value(self, observation: Mapping[str, Any]) -> float:
        """Return the shared public opponent-threat signal."""

        return SharedTacticalLayer.score_opponent_threat(observation)

    def _generic_action_components(
        self,
        observation: Mapping[str, Any],
        decision: DecisionRequest,
        action_id: int,
    ) -> dict[str, float]:
        """Calculate the common strong-play component vector for one action."""

        kind = _BUILDING_BY_ID.get(action_id)
        role = _ROLE_BY_ID.get(action_id)
        goods = _own_goods(observation)
        goods_total = sum(goods)
        goods_types = sum(amount > 0 for amount in goods)
        money = _own_money(observation)
        remaining = self.remaining_rounds(observation)
        production = sum(self._production_value(observation, good) for good in _GOODS)
        immediate = 0.0
        expected_vp = self.vp_conversion_value(observation, decision, action_id)
        future = 0.0
        synergy = 0.0
        denial = 0.0
        flexibility = 0.0
        worker = 0.0
        opportunity = 0.0
        waste = 0.0
        endgame = 0.0
        pace = 0.0

        if role is not None:
            immediate += {
                Role.TRADER: goods_total * 0.4,
                Role.CAPTAIN: goods_total * 0.55,
                Role.BUILDER: money * 0.25,
                Role.CRAFTSMAN: production * 0.65,
                Role.MAYOR: _total_empty_circles(observation) * 0.25,
                Role.SETTLER: 0.5,
                Role.PROSPECTOR: 0.0,
            }[role]
            future += {
                Role.SETTLER: 1.2,
                Role.MAYOR: _total_empty_circles(observation) * 0.35,
                Role.BUILDER: max(
                    0.0, 2.5 - self.cash_needed_for_next_build_targets(observation) * 0.25
                ),
                Role.CRAFTSMAN: production * 0.55,
                Role.TRADER: goods_types * 0.35,
                Role.CAPTAIN: goods_total * 0.45,
                Role.PROSPECTOR: 0.0,
            }[role]
            pace = 0.5 if role in {Role.CAPTAIN, Role.BUILDER} and _round(observation) >= 9 else 0.0
            opportunity = max(0.0, 1.5 - future * 0.15)
        elif kind is not None:
            spec = BUILDING_CATALOG[kind]
            immediate += max(0.0, spec.vp * 0.7 - max(0, spec.cost - money) * 0.4)
            future += spec.vp * 0.7
            if spec.production_good is not None:
                ready = self._production_value(observation, spec.production_good)
                synergy += ready * 0.8
                worker += spec.colonist_slots * 0.3
            if kind in {BuildingKind.FACTORY, BuildingKind.HARBOR, BuildingKind.LARGE_MARKET}:
                flexibility += 1.5 + goods_types * 0.25
            opportunity = max(0.0, (spec.cost - money) * 0.35)
            if _round(observation) >= 10 and spec.cost > money:
                waste += (spec.cost - money) * 0.5
        elif decision.kind in {
            DecisionKind.CHOOSE_GOOD_OR_PASS,
            DecisionKind.CHOOSE_SHIPMENT,
            DecisionKind.WHARF_SHIPMENT,
        }:
            immediate += self.vp_conversion_value(observation, decision, action_id)
            future += goods_types * 0.35
            if action_id == _PASS_ID and goods_total:
                waste += goods_total * 0.6
        elif decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY:
            future += 1.0
            flexibility += 0.5
            worker += 0.4

        if decision.kind is DecisionKind.COLONIST_ALLOCATION:
            worker += self._target_activation_value(observation, "allocation") * 0.15
            flexibility += _total_empty_circles(observation) * 0.08
        if decision.kind is DecisionKind.STORAGE_PLAN:
            waste += max(0, goods_total - 2) * 0.15

        threat = self.opponent_threat_value(observation)
        denial = SharedTacticalLayer.score_opponent_threat_action(
            observation, decision, action_id, role
        )
        tactical = SharedTacticalLayer.action_breakdown(
            observation, decision, action_id, self.tendencies
        )
        denial += tactical.get(OPPONENT_THREAT, 0.0) * 0.15
        endgame += tactical.get(ENDGAME_ACCELERATION, 0.0) * 0.35
        future += tactical.get(ENDGAME_DELAY, 0.0) * 0.2
        if remaining <= 2:
            endgame += expected_vp * 0.55
            opportunity *= 0.35
            waste += max(0.0, self.money_marginal_value(observation) - 0.5)
        else:
            endgame += expected_vp * 0.08
        return {
            "immediate_economic_value": immediate,
            "expected_vp_value": expected_vp,
            "future_economic_value": future,
            "strategy_synergy": synergy,
            "opponent_denial": denial,
            "future_flexibility": flexibility,
            "worker_efficiency": worker,
            "role_opportunity_cost": opportunity,
            "resource_waste": waste,
            "endgame_value": endgame,
            "game_pace": pace,
            "opponent_threat": threat,
        }

    @staticmethod
    def _generic_score(components: Mapping[str, float]) -> float:
        """Combine common terms conservatively so plans remain distinguishable."""

        positive = (
            "immediate_economic_value",
            "expected_vp_value",
            "future_economic_value",
            "strategy_synergy",
            "opponent_denial",
            "future_flexibility",
            "worker_efficiency",
            "endgame_value",
            "game_pace",
        )
        return sum(float(components.get(name, 0.0)) for name in positive) - (
            float(components.get("role_opportunity_cost", 0.0))
            + float(components.get("resource_waste", 0.0))
        )

    def _score_action(
        self, observation: Mapping[str, Any], decision: DecisionRequest, action_id: int
    ) -> float:
        components = self._generic_action_components(observation, decision, action_id)
        self._last_generic_components = components
        base_score = super()._score_action(observation, decision, action_id)  # type: ignore[misc]
        return float(base_score) + self._generic_score(components)

    def _score_role(self, observation: Mapping[str, Any], role: Role | None) -> float:
        score = float(super()._score_role(observation, role))  # type: ignore[misc]
        if role is None:
            return score
        phase = self.phase_name(observation)
        if phase == "ENDGAME" and role is Role.CAPTAIN:
            score += 5.0
        if phase in {"LOW_GOODS_SETUP", "PRE_FACTORY_CASH_ENGINE"} and role is Role.BUILDER:
            score += max(0.0, 3.0 - self.cash_needed_for_next_build_targets(observation) * 0.2)
        if self._plan_b_active(observation) and role in {Role.CAPTAIN, Role.CRAFTSMAN}:
            score += 2.0
        return score

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        selected = int(super().act(observation, decision, legal_action_mask))  # type: ignore[misc]
        self._last_generic_components = self._generic_action_components(
            observation, decision, selected
        )
        self.last_explanation.update(
            {
                "version": self.version,
                "pool_version": self.pool_version,
                "phase": self.phase_name(observation),
                "plan": self.plan_state(observation),
                "generic_components": {
                    key: round(value, 4) for key, value in self._last_generic_components.items()
                },
                "generic_score": round(self._generic_score(self._last_generic_components), 4),
                "money_marginal_value": round(self.money_marginal_value(observation), 4),
                "vp_conversion_value": round(
                    self.vp_conversion_value(observation, decision, selected), 4
                ),
                "opponent_threat_value": round(self.opponent_threat_value(observation), 4),
            }
        )
        return selected


class GenericStrongPlayBot(GenericStrongPlayMixin, ExpertBotBase):
    """Fallback v3 policy that scores every supported decision domain."""

    strategy_id = "GENERIC_STRONG_PLAY_v3"
    tendencies = TacticalTendencies(0.8, 0.8, 0.8, 1.0, 0.75, 1.0)
    primary_plan = "convert the highest-value public engine while preserving a viable next action"
    plan_b = "choose the legal action with the best immediate VP/economic conversion"

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        del observation, role
        return 0.0


class SingleLuxuryDiversifiedBotV3(GenericStrongPlayMixin, SingleLuxuryDiversifiedBot):
    """SLD v2 behavior contract with explicit phases, Plan B, and endgame rules."""

    strategy_id = "SLD_v2"
    pool_id = "SLD_v2"
    tendencies = TacticalTendencies(1.20, 0.90, 1.10, 1.15, 0.65, 1.10)
    primary_plan = (
        "Corn + one low good + one differentiated luxury -> Trader/Market -> "
        "Factory -> Harbor/warehouse -> Captain"
    )
    plan_b = (
        "if luxury is blocked, diversify through Factory/shipping; "
        "if Factory is late, take direct VP actions"
    )
    abort_conditions = (
        "luxury route is contested and no differentiated production is visible",
        "Factory cannot be staffed before the remaining Captain opportunities",
        "Harbor is too late to repay its cost",
    )
    endgame_policy = (
        "ship differentiated goods first; do not save a luxury unit when "
        "Captain/VP conversion is available"
    )

    def phase_name(self, observation: Mapping[str, Any]) -> str:
        if self._plan_b_active(observation):
            return "PLAN_B_DIRECT_CONVERSION"
        if _round(observation) <= 3:
            return "OPENING"
        if self._luxury_commitment is not None:
            return "LUXURY_COMMITMENT"
        if not _is_post_factory(observation) and _round(observation) <= 7:
            return "LOW_GOODS_SETUP"
        if not _is_post_factory(observation):
            return "PRE_FACTORY_CASH_ENGINE"
        if _round(observation) <= 9:
            return "POST_FACTORY_SHIPPING_ENGINE"
        return "ENDGAME"

    def _has_public_luxury_route(self, observation: Mapping[str, Any]) -> bool:
        return any(
            _own_plantation_count(observation, PlantationType(good.value)) > 0
            and _own_building_count(
                observation,
                {
                    Good.COFFEE: BuildingKind.COFFEE_ROASTER,
                    Good.TOBACCO: BuildingKind.TOBACCO_STORAGE,
                }[good],
            )
            for good in (Good.COFFEE, Good.TOBACCO)
        )

    def _factory_harbor_abort(self, observation: Mapping[str, Any]) -> bool:
        return _round(observation) >= 9 and (
            not _own_building_count(observation, BuildingKind.FACTORY)
            or (
                not _own_building_count(observation, BuildingKind.HARBOR)
                and self.remaining_rounds(observation) <= 3
            )
        )

    def _plan_b_active(self, observation: Mapping[str, Any]) -> bool:
        if self._factory_harbor_abort(observation):
            return True
        if _round(observation) >= 7 and not self._has_public_luxury_route(observation):
            return True
        return False

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        if self._plan_b_active(observation):
            return base + {
                Role.CAPTAIN: 8.0,
                Role.CRAFTSMAN: 4.0,
                Role.TRADER: 3.0,
                Role.BUILDER: -4.0,
            }.get(role, 0.0)
        return base


class QuarryBuildingBotV3(GenericStrongPlayMixin, QuarryBuildingBot):
    """QB v2 contract with explicit quarry economics and large-building race."""

    strategy_id = "QB_v2"
    pool_id = "QB_v2"
    tendencies = TacticalTendencies(0.90, 0.55, 1.45, 1.10, 0.70, 1.05)
    primary_plan = (
        "quarry foundation -> Construction Hut/borrowed Settler -> mixed production -> "
        "Market/Factory -> three quarries -> large building"
    )
    plan_b = "if quarry timing fails, use a normal building economy and convert through Captain VP"
    abort_conditions = (
        "quarry marginal value is lower than a live production tile",
        "large-building race is lost or no longer affordable",
        "shipping conversion is available but would be ignored by the building route",
    )
    endgame_policy = (
        "take a large building when its expected VP clears the next Captain "
        "conversion; otherwise ship"
    )

    def quarry_marginal_value(self, observation: Mapping[str, Any]) -> float:
        count = self._quarry_count(observation)
        if count >= 4:
            return 0.0
        building_targets = max(0, 3 - count)
        savings = min(4.0, building_targets * 1.0)
        timing = max(0.0, 1.0 - max(0, _round(observation) - 8) * 0.12)
        return savings * timing - (0.75 if count >= 2 else 0.0)

    def large_building_expected_vp(
        self, observation: Mapping[str, Any], kind: BuildingKind | None = None
    ) -> float:
        if kind is None:
            kind = BuildingKind.GUILD_HALL
        spec = BUILDING_CATALOG[kind]
        plantations = sum(
            _own_plantation_count(observation, tile)
            for tile in _PLANTATIONS
            if tile is not PlantationType.QUARRY
        )
        colonists = _value(observation, "players", 0, 11)
        goods = sum(_own_goods(observation))
        bonus = {
            BuildingKind.RESIDENCE: plantations * 0.35,
            BuildingKind.FORTRESS: colonists * 0.35,
            BuildingKind.GUILD_HALL: sum(
                _own_building_count(observation, item)
                for item in _BUILDINGS
                if BUILDING_CATALOG[item].category.value != "production"
            )
            * 0.25,
            BuildingKind.CUSTOMS_HOUSE: max(0, 12 - _value(observation, "global_features", 8))
            * 0.15,
            BuildingKind.CITY_HALL: sum(
                _own_building_count(observation, item)
                for item in _BUILDINGS
                if BUILDING_CATALOG[item].category.value == "small_violet"
            )
            * 0.2,
        }.get(kind, 0.0)
        return float(spec.vp + bonus + goods * 0.05)

    def _plan_b_active(self, observation: Mapping[str, Any]) -> bool:
        count = self._quarry_count(observation)
        return (_round(observation) >= 8 and count < 2) or (
            _round(observation) >= 10 and self.quarry_marginal_value(observation) < 0.5
        )

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        if self._plan_b_active(observation):
            return base + {
                Role.CAPTAIN: 8.0,
                Role.CRAFTSMAN: 5.0,
                Role.BUILDER: -3.0,
                Role.SETTLER: -5.0,
            }.get(role, 0.0)
        if role is Role.BUILDER:
            return base + self.quarry_marginal_value(observation) * 1.5
        return base

    def _score_quarry(self, observation: Mapping[str, Any]) -> float:
        base = super()._score_quarry(observation)
        if self._plan_b_active(observation):
            return min(base, 8.0)
        return base + self.quarry_marginal_value(observation) * 4.0


class HaciendaHospiceExpansionBotV3(GenericStrongPlayMixin, HaciendaHospiceExpansionBot):
    """HHE v2 contract with an observable expansion stop and adaptive endgame."""

    strategy_id = "HHE_v2"
    pool_id = "HHE_v2"
    tendencies = TacticalTendencies(0.65, 0.45, 2.00, 1.05, 0.85, 1.05)
    primary_plan = (
        "one quarry -> Hacienda + Hospice -> expansion -> adaptive production -> "
        "Market/Factory -> Captain spike"
    )
    plan_b = (
        "stop expansion when the island/worker/production bottleneck dominates; "
        "switch to Craftsman/Captain conversion"
    )
    abort_conditions = (
        "island is nearly full or worker supply is severely constrained",
        "production buildings lag the accumulated plantations",
        "few rounds remain and direct Captain/VP conversion dominates a new tile",
    )
    endgame_policy = (
        "choose Residence or Fortress from public marginal value, then convert "
        "goods rather than expanding automatically"
    )

    def expansion_stop_rule(self, observation: Mapping[str, Any]) -> dict[str, Any]:
        island_tiles = sum(
            _own_plantation_count(observation, kind)
            for kind in _PLANTATIONS
            if kind is not PlantationType.QUARRY
        ) + _own_plantation_count(observation, PlantationType.QUARRY)
        production_types = self._production_types(observation)
        production_buildings = sum(
            _own_building_count(observation, kind)
            for kind in _BUILDINGS
            if BUILDING_CATALOG[kind].production_good is not None
        )
        goods_total = sum(_own_goods(observation))
        colonist_supply = _value(observation, "global_features", 5)
        reasons: list[str] = []
        if island_tiles >= 10:
            reasons.append("island_nearly_full")
        if colonist_supply <= 4 or _value(observation, "global_features", 6) <= 1:
            reasons.append("worker_shortage_severe")
        if _round(observation) >= 6 and production_buildings < max(1, production_types):
            reasons.append("production_buildings_lag")
        if _round(observation) >= 10:
            reasons.append("few_rounds_remaining")
        if goods_total >= 3 and production_types >= 2 and _round(observation) >= 8:
            reasons.append("captain_conversion_higher")
        return {
            "stop": bool(reasons),
            "reasons": reasons,
            "island_tiles": island_tiles,
            "production_types": production_types,
            "production_buildings": production_buildings,
            "goods_total": goods_total,
            "colonist_supply": colonist_supply,
        }

    def _plan_b_active(self, observation: Mapping[str, Any]) -> bool:
        return bool(self.expansion_stop_rule(observation)["stop"])

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        if self._plan_b_active(observation):
            return base + {
                Role.CRAFTSMAN: 7.0,
                Role.CAPTAIN: 8.0,
                Role.MAYOR: -5.0,
                Role.SETTLER: -7.0,
            }.get(role, 0.0)
        return base

    def _score_violet_building(self, observation: Mapping[str, Any], kind: BuildingKind) -> float:
        score = super()._score_violet_building(observation, kind)
        if kind is BuildingKind.RESIDENCE:
            score += (
                max(
                    0,
                    sum(_own_plantation_count(observation, tile) for tile in _PLANTATIONS[:-1]) - 4,
                )
                * 1.5
            )
            score -= max(0, 5 - _value(observation, "players", 0, 11)) * 1.0
        if kind is BuildingKind.FORTRESS:
            score += max(0, _value(observation, "players", 0, 11) - 5) * 1.5
            score -= (
                max(
                    0,
                    4 - sum(_own_plantation_count(observation, tile) for tile in _PLANTATIONS[:-1]),
                )
                * 0.8
            )
        if self._plan_b_active(observation) and kind in {
            BuildingKind.HACIENDA,
            BuildingKind.HOSPICE,
        }:
            score -= 18.0
        return score


class CrossRoundPlanningMixin:
    """Add the Stage F.1 planning layer to an already distinct strategy.

    The mixin is intentionally additive.  The v2 expert scorer remains the
    source of style-specific decisions, while this layer contributes public
    cross-round timing signals and records them in the explanation envelope.
    """

    version: ClassVar[str] = "v4"
    pool_version: ClassVar[str] = "expert_pool_v4"
    cross_round_weight: ClassVar[float] = 1.0
    last_explanation: dict[str, Any]

    def __init__(self) -> None:
        super().__init__()
        self._cross_round_observation: object | None = None
        self._cross_round_timing: dict[str, float] | None = None

    def reset(self) -> None:
        super().reset()  # type: ignore[misc]
        self._cross_round_observation = None
        self._cross_round_timing = None

    def _cached_cross_round_timing(self, observation: Mapping[str, Any]) -> dict[str, float]:
        if self._cross_round_observation is not observation or self._cross_round_timing is None:
            self._cross_round_observation = observation
            self._cross_round_timing = production_timing_engine(observation)
        return self._cross_round_timing

    def cross_round_signals(self, observation: Mapping[str, Any]) -> CrossRoundSignals:
        """Return the serializable planning signals for the visible state."""

        return CrossRoundSignals.from_observation(observation)

    def production_timing(self, observation: Mapping[str, Any]) -> dict[str, float]:
        """Return the production timing engine output for diagnostics."""

        return production_timing_engine(observation)

    def _score_action(
        self, observation: Mapping[str, Any], decision: DecisionRequest, action_id: int
    ) -> float:
        base = float(super()._score_action(observation, decision, action_id))  # type: ignore[misc]
        timing = None
        if decision.kind in {
            DecisionKind.CHOOSE_ROLE,
            DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION,
            DecisionKind.CHOOSE_SHIPMENT,
            DecisionKind.WHARF_SHIPMENT,
            DecisionKind.CHOOSE_GOOD_OR_PASS,
        }:
            timing = self._cached_cross_round_timing(observation)
        return base + self.cross_round_weight * score_cross_round_action(
            observation,
            decision,
            action_id,
            timing=timing,
        )

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        selected = int(super().act(observation, decision, legal_action_mask))  # type: ignore[misc]
        breakdown = dict(self._cached_cross_round_timing(observation))
        self.last_explanation.update(
            {
                "cross_round_version": self.version,
                "cross_round_pool": self.pool_version,
                "cross_round": {key: round(float(value), 4) for key, value in breakdown.items()},
                "cross_round_signals": self.cross_round_signals(observation).to_dict(),
            }
        )
        return selected


class SingleLuxuryDiversifiedBotV4(CrossRoundPlanningMixin, SingleLuxuryDiversifiedBotV3):
    """SLD v3: preserve one luxury while timing the production window."""

    strategy_id = "SLD_v3"
    pool_id = "SLD_v3"
    version = "v4"
    pool_version = "expert_pool_v4"
    tendencies = TacticalTendencies(1.25, 0.95, 1.10, 1.20, 0.65, 1.15)

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        timing = self._cached_cross_round_timing(observation)
        if role is Role.CRAFTSMAN:
            base += timing[P06_PRODUCTION_WINDOW_CONTROL] * 0.55
            base -= timing[P05_PRODUCTION_HANDOFF_RISK] * 0.45
        if role is Role.TRADER:
            base += timing[P04_CROSS_ROUND_SETUP] * 0.9
        return base


class QuarryBuildingBotV4(CrossRoundPlanningMixin, QuarryBuildingBotV3):
    """QB v3: keep the quarry plan but take supply-denial conversions."""

    strategy_id = "QB_v3"
    pool_id = "QB_v3"
    version = "v4"
    pool_version = "expert_pool_v4"
    tendencies = TacticalTendencies(0.95, 0.60, 1.45, 1.15, 0.70, 1.10)

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        timing = self._cached_cross_round_timing(observation)
        if role is Role.BUILDER:
            base += timing[P04_CROSS_ROUND_SETUP] * 0.2
        if role is Role.CRAFTSMAN:
            base += timing[P06_PRODUCTION_WINDOW_CONTROL] * 0.35
            base += timing.get("GOODS_TOKEN_DENIAL", 0.0) * 0.25
        return base


class HaciendaHospiceExpansionBotV4(CrossRoundPlanningMixin, HaciendaHospiceExpansionBotV3):
    """HHE v3: stop expansion when production timing becomes the engine."""

    strategy_id = "HHE_v3"
    pool_id = "HHE_v3"
    version = "v4"
    pool_version = "expert_pool_v4"
    tendencies = TacticalTendencies(0.70, 0.50, 2.05, 1.10, 0.85, 1.10)

    def _strategy_role_adjustment(self, observation: Mapping[str, Any], role: Role) -> float:
        base = super()._strategy_role_adjustment(observation, role)
        timing = self._cached_cross_round_timing(observation)
        if role is Role.CRAFTSMAN:
            base += timing[P06_PRODUCTION_WINDOW_CONTROL] * 0.45
        if role is Role.CAPTAIN:
            base += timing.get("GOODS_EXIT_SAFETY", 0.0) * 1.5
        if role is Role.SETTLER and timing[P05_PRODUCTION_HANDOFF_RISK] > 3.0:
            base -= 3.0
        return base


# Explicit names make the v3 registry and reports self-describing while the
# original v1/v2 class names remain available for historical replays.
SLDV2Bot = SingleLuxuryDiversifiedBotV3
QBV2Bot = QuarryBuildingBotV3
HHEV2Bot = HaciendaHospiceExpansionBotV3
SLD_v2 = SingleLuxuryDiversifiedBotV3
QB_v2 = QuarryBuildingBotV3
HHE_v2 = HaciendaHospiceExpansionBotV3
SLDV3Bot = SingleLuxuryDiversifiedBotV4
QBV3Bot = QuarryBuildingBotV4
HHEV3Bot = HaciendaHospiceExpansionBotV4
SLD_v3 = SingleLuxuryDiversifiedBotV4
QB_v3 = QuarryBuildingBotV4
HHE_v3 = HaciendaHospiceExpansionBotV4
StrongPlayBase = GenericStrongPlayMixin


__all__ = [
    "ExpertBot01",
    "ExpertBot02",
    "ExpertBot03",
    "GenericStrongPlayBot",
    "CrossRoundPlanningMixin",
    "HHEV3Bot",
    "HHE_v3",
    "HHEV2Bot",
    "HHE_v2",
    "HHEBot",
    "HaciendaHospiceExpansionBot",
    "HaciendaHospiceExpansionBotV3",
    "QBV2Bot",
    "QBV3Bot",
    "QB_v2",
    "QB_v3",
    "QBBot",
    "QuarryBuildingBot",
    "QuarryBuildingBotV3",
    "SLDV2Bot",
    "SLDV3Bot",
    "SLD_v2",
    "SLD_v3",
    "SLDBot",
    "SingleLuxuryDiversifiedBot",
    "SingleLuxuryDiversifiedBotV3",
    "SingleLuxuryDiversifiedBotV4",
    "QuarryBuildingBotV4",
    "HaciendaHospiceExpansionBotV4",
    "StrongPlayBase",
]
