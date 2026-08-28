"""A deterministic, rules-visible hand-authored evaluation opponent."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from puerto_rico.bots.cross_round_planning import (
    production_timing_engine,
    score_cross_round_action,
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

_BUILDING_KINDS = tuple(BUILDING_CATALOG)
_PLANTATION_KINDS = tuple(PlantationType)
_GOOD_KINDS = tuple(Good)
_ROLE_ACTIONS = {role: ActionCodec.encode(ChooseRole(role)) for role in FOUR_PLAYER_ROLES}
_PLANTATION_ACTIONS = {
    index: ActionCodec.encode(ChoosePlantation(market_index=index)) for index in range(5)
}
_QUARRY_ACTION = ActionCodec.encode(ChoosePlantation(take_quarry=True))
_PASS_ACTION = ActionCodec.encode(PassOptionalAction())
_PRODUCE_ACTION = ActionCodec.encode(ProduceGoods())
_HACIENDA_ACTION = ActionCodec.encode(UseHacienda())
_HOSPICE_ACTION = ActionCodec.encode(UseHospice())
_UNIVERSITY_ACTION = ActionCodec.encode(UseUniversity())
_BUILDING_ACTIONS = {kind: ActionCodec.encode(BuildBuilding(kind)) for kind in _BUILDING_KINDS}
_BONUS_ACTIONS = {good: ActionCodec.encode(ChooseCraftsmanBonusGood(good)) for good in _GOOD_KINDS}
_SELL_ACTIONS = {good: ActionCodec.encode(SellGood(good)) for good in _GOOD_KINDS}
_SHIP_ACTIONS = {
    (good, ship_id): ActionCodec.encode(ShipGoods(good, ship_id))
    for good in _GOOD_KINDS
    for ship_id in range(3)
}
_WHARF_ACTIONS = {good: ActionCodec.encode(UseWharf(good)) for good in _GOOD_KINDS}

_PRODUCTION_PLANTATIONS = {
    BuildingKind.SMALL_INDIGO_PLANT: PlantationType.INDIGO,
    BuildingKind.LARGE_INDIGO_PLANT: PlantationType.INDIGO,
    BuildingKind.SMALL_SUGAR_MILL: PlantationType.SUGAR,
    BuildingKind.LARGE_SUGAR_MILL: PlantationType.SUGAR,
    BuildingKind.TOBACCO_STORAGE: PlantationType.TOBACCO,
    BuildingKind.COFFEE_ROASTER: PlantationType.COFFEE,
}
_GOOD_FOR_BUILDING = {
    BuildingKind.SMALL_INDIGO_PLANT: Good.INDIGO,
    BuildingKind.LARGE_INDIGO_PLANT: Good.INDIGO,
    BuildingKind.SMALL_SUGAR_MILL: Good.SUGAR,
    BuildingKind.LARGE_SUGAR_MILL: Good.SUGAR,
    BuildingKind.TOBACCO_STORAGE: Good.TOBACCO,
    BuildingKind.COFFEE_ROASTER: Good.COFFEE,
}


def _scalar(observation: dict[str, Any], field: str, *indices: int) -> int:
    value: Any = observation[field]
    for index in indices:
        value = value[index]
    return int(value)


def _legal_ids(mask: ActionMask) -> tuple[int, ...]:
    return tuple(index for index, legal in enumerate(mask) if legal)


def _best(ids: Iterable[int], score: Any) -> int:
    """Choose the highest score, then the lowest stable action id."""

    candidates = tuple(ids)
    if not candidates:
        raise ValueError("StrategicHeuristicBot received no candidate actions")
    return max(candidates, key=lambda action_id: (score(action_id), -action_id))


class StrategicHeuristicBot:
    """Choose legal actions with simple resource-aware strategic priorities.

    This is intentionally a transparent fixed evaluation opponent, not a
    claim of human-level play. It consumes only the same rules-visible policy
    observation as PPO: no hidden plantation deck, RNG state, or opponent
    secret VP is consulted.
    """

    cross_round_enabled = True

    def __init__(self, *, cross_round_enabled: bool = True) -> None:
        self.cross_round_enabled = bool(cross_round_enabled)
        self.last_explanation: dict[str, Any] = {}
        self._cross_round_observation: object | None = None
        self._cross_round_timing: dict[str, float] | None = None

    def reset(self) -> None:
        """Clear the per-decision planning cache and visible explanation."""

        self.last_explanation = {}
        self._cross_round_observation = None
        self._cross_round_timing = None

    def _cached_cross_round_timing(self, observation: dict[str, Any]) -> dict[str, float]:
        if self._cross_round_observation is not observation or self._cross_round_timing is None:
            self._cross_round_observation = observation
            self._cross_round_timing = production_timing_engine(observation)
        return self._cross_round_timing

    def _cross_round_bonus(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        action_id: int,
        role: Role | None = None,
    ) -> float:
        if not self.cross_round_enabled:
            return 0.0
        return score_cross_round_action(
            observation,
            decision,
            action_id,
            role=role,
            timing=self._cached_cross_round_timing(observation),
        )

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        legal = _legal_ids(legal_action_mask)
        if not legal:
            raise ValueError("StrategicHeuristicBot received an empty legal action mask")

        handlers = {
            DecisionKind.CHOOSE_ROLE: self._choose_role,
            DecisionKind.CHOOSE_PLANTATION_OR_QUARRY: self._choose_plantation,
            DecisionKind.CHOOSE_BUILDING_OR_PASS: self._choose_building,
            DecisionKind.CHOOSE_CRAFTSMAN_BONUS_GOOD: self._choose_bonus_good,
            DecisionKind.CHOOSE_GOOD_OR_PASS: self._choose_sale,
            DecisionKind.CHOOSE_SHIPMENT: self._choose_shipment,
            DecisionKind.COLONIST_ALLOCATION: self._choose_mayor_micro,
            DecisionKind.STORAGE_PLAN: self._choose_storage_micro,
        }
        handler = handlers.get(decision.kind)
        if handler is not None:
            selected = handler(observation, decision, legal)
            self.last_explanation = {
                "strategy": "StrategicHeuristicBot",
                "cross_round_enabled": self.cross_round_enabled,
                "decision": decision.kind.value,
                "selected_action_id": selected,
            }
            return selected
        if decision.kind is DecisionKind.HACIENDA_OPTION:
            return self._prefer(legal, (_HACIENDA_ACTION, _PASS_ACTION))
        if decision.kind is DecisionKind.HOSPICE_OPTION:
            return self._prefer(legal, (_HOSPICE_ACTION, _PASS_ACTION))
        if decision.kind is DecisionKind.UNIVERSITY_OPTION:
            return self._prefer(legal, (_UNIVERSITY_ACTION, _PASS_ACTION))
        if decision.kind is DecisionKind.CHOOSE_CRAFTSMAN_PRODUCTION:
            return self._prefer(legal, (_PRODUCE_ACTION, _PASS_ACTION))
        if decision.kind is DecisionKind.WHARF_OPTION:
            return self._prefer(legal, (_WHARF_ACTIONS[Good.COFFEE], _PASS_ACTION))
        if decision.kind is DecisionKind.WHARF_SHIPMENT:
            return self._choose_wharf(observation, legal)
        selected = legal[0]
        self.last_explanation = {
            "strategy": "StrategicHeuristicBot",
            "cross_round_enabled": self.cross_round_enabled,
            "decision": decision.kind.value,
            "selected_action_id": selected,
        }
        return selected

    @staticmethod
    def _prefer(legal: Sequence[int], preferred: Sequence[int]) -> int:
        legal_set = set(legal)
        for action_id in preferred:
            if action_id in legal_set:
                return action_id
        return legal[0]

    @staticmethod
    def _own_money(observation: dict[str, Any]) -> int:
        return _scalar(observation, "players", 0, 1)

    @staticmethod
    def _own_goods(observation: dict[str, Any]) -> tuple[int, ...]:
        return tuple(_scalar(observation, "player_goods", 0, index) for index in range(5))

    @staticmethod
    def _own_buildings(observation: dict[str, Any]) -> tuple[tuple[int, int, int], ...]:
        return tuple(
            (
                _scalar(observation, "buildings", 0, index, 0),
                _scalar(observation, "buildings", 0, index, 1),
                _scalar(observation, "buildings", 0, index, 2),
            )
            for index in range(len(_BUILDING_KINDS))
        )

    @staticmethod
    def _own_plantations(observation: dict[str, Any]) -> tuple[tuple[int, int], ...]:
        return tuple(
            (
                _scalar(observation, "island", 0, index, 0),
                _scalar(observation, "island", 0, index, 1),
            )
            for index in range(len(_PLANTATION_KINDS))
        )

    def _choose_role(
        self, observation: dict[str, Any], decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        goods = self._own_goods(observation)
        plantations = self._own_plantations(observation)
        buildings = self._own_buildings(observation)
        money = self._own_money(observation)
        total_goods = sum(goods)
        production_ready = (
            sum(
                min(
                    plantations[_PLANTATION_KINDS.index(plantation)][1],
                    buildings[_BUILDING_KINDS.index(kind)][2],
                )
                for kind, plantation in _PRODUCTION_PLANTATIONS.items()
            )
            + plantations[_PLANTATION_KINDS.index(PlantationType.CORN)][1]
        )
        empty_circles = sum(slots - occupied for _, occupied, slots in buildings)
        island_spaces = sum(count for count, _ in plantations)

        def score(action_id: int) -> float:
            role = next(
                (
                    candidate
                    for candidate, candidate_id in _ROLE_ACTIONS.items()
                    if candidate_id == action_id
                ),
                Role.PROSPECTOR,
            )
            role_score = {
                Role.SETTLER: 34 - island_spaces * 2,
                Role.MAYOR: 18 + empty_circles * 3,
                Role.BUILDER: 20 + min(money, 10) * 2,
                Role.CRAFTSMAN: 18 + production_ready * 4,
                Role.TRADER: 12 + total_goods * 4,
                Role.CAPTAIN: 16 + total_goods * 5,
                Role.PROSPECTOR: 2,
            }[role]
            role_index = FOUR_PLAYER_ROLES.index(role)
            bonus = _scalar(observation, "roles", role_index, 1)
            return (
                role_score
                + bonus * 7
                + self._cross_round_bonus(observation, decision, action_id, role)
            )

        return _best(legal, score)

    def _choose_plantation(
        self, observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        plantations = self._own_plantations(observation)
        buildings = self._own_buildings(observation)
        own_kinds = {kind for kind, row in zip(_BUILDING_KINDS, buildings, strict=True) if row[0]}

        def score(action_id: int) -> int:
            if action_id == _QUARRY_ACTION:
                # Quarries are most valuable before an affordable Builder turn.
                return 24 + min(self._own_money(observation), 8)
            market_index = next(
                (
                    index
                    for index, candidate_id in _PLANTATION_ACTIONS.items()
                    if candidate_id == action_id
                ),
                -1,
            )
            if market_index < 0:
                return -1000
            code = _scalar(observation, "visible_plantations", market_index)
            if code <= 0:
                return -1000
            kind = _PLANTATION_KINDS[code - 1]
            kind_index = _PLANTATION_KINDS.index(kind)
            current_count, occupied = plantations[kind_index]
            score_by_kind = {
                PlantationType.CORN: 42,
                PlantationType.INDIGO: 30,
                PlantationType.SUGAR: 34,
                PlantationType.TOBACCO: 38,
                PlantationType.COFFEE: 40,
                PlantationType.QUARRY: 20,
            }
            value = score_by_kind[kind] - current_count * 5 + occupied * 3
            for building, plantation in _PRODUCTION_PLANTATIONS.items():
                if plantation is kind and building in own_kinds:
                    value += 20
            return value

        return _best(legal, score)

    def _choose_building(
        self, observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        goods = self._own_goods(observation)
        plantations = self._own_plantations(observation)
        buildings = self._own_buildings(observation)
        total_goods = sum(goods)
        used_spaces = sum(row[0] for row in buildings)

        def score(action_id: int) -> int:
            if action_id == _PASS_ACTION:
                return -1000
            kind_index = action_id - 32
            if kind_index not in range(len(_BUILDING_KINDS)):
                return -1000
            kind = _BUILDING_KINDS[kind_index]
            spec = BUILDING_CATALOG[kind]
            value = spec.vp * 10 - spec.cost
            if kind in _GOOD_FOR_BUILDING:
                good = _GOOD_FOR_BUILDING[kind]
                plantation = _PRODUCTION_PLANTATIONS[kind]
                plant_count, occupied = plantations[_PLANTATION_KINDS.index(plantation)]
                value += plant_count * 12 + occupied * 18
                value += GOODS_CATALOG[good].trading_price * 2
                if not plant_count:
                    value -= 18
            else:
                utility = {
                    BuildingKind.SMALL_MARKET: 16,
                    BuildingKind.LARGE_MARKET: 18,
                    BuildingKind.HACIENDA: 15,
                    BuildingKind.CONSTRUCTION_HUT: 13,
                    BuildingKind.SMALL_WAREHOUSE: 14,
                    BuildingKind.LARGE_WAREHOUSE: 16,
                    BuildingKind.HOSPICE: 12,
                    BuildingKind.OFFICE: 12,
                    BuildingKind.FACTORY: 16,
                    BuildingKind.UNIVERSITY: 17,
                    BuildingKind.HARBOR: 18,
                    BuildingKind.WHARF: 17,
                    BuildingKind.GUILD_HALL: 14,
                    BuildingKind.RESIDENCE: 15,
                    BuildingKind.FORTRESS: 13,
                    BuildingKind.CUSTOMS_HOUSE: 15,
                    BuildingKind.CITY_HALL: 16,
                }
                value += utility[kind]
                if kind in {BuildingKind.SMALL_MARKET, BuildingKind.LARGE_MARKET}:
                    value += total_goods * 3
                if kind in {BuildingKind.SMALL_WAREHOUSE, BuildingKind.LARGE_WAREHOUSE}:
                    value += total_goods * 2
                if kind in {BuildingKind.HARBOR, BuildingKind.WHARF}:
                    value += total_goods * 2
                if kind is BuildingKind.FACTORY:
                    value += sum(amount > 0 for amount in goods) * 4
                if kind is BuildingKind.CONSTRUCTION_HUT:
                    value += plantations[-1][0] * 3
                if kind in {
                    BuildingKind.GUILD_HALL,
                    BuildingKind.RESIDENCE,
                    BuildingKind.FORTRESS,
                    BuildingKind.CUSTOMS_HOUSE,
                    BuildingKind.CITY_HALL,
                }:
                    value += max(0, used_spaces - 6) * 2
            return value

        return _best(legal, score)

    def _choose_bonus_good(
        self, observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        goods = self._own_goods(observation)
        return _best(
            legal,
            lambda action_id: (
                GOODS_CATALOG[_GOOD_KINDS[action_id - 82]].trading_price * 10
                + goods[action_id - 82]
                if 82 <= action_id < 82 + len(_GOOD_KINDS)
                else -1000
            ),
        )

    def _choose_sale(
        self, observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        goods = self._own_goods(observation)

        def score(action_id: int) -> int:
            good_index = action_id - 90
            if good_index not in range(len(_GOOD_KINDS)):
                return -1000
            good = _GOOD_KINDS[good_index]
            return GOODS_CATALOG[good].trading_price * 20 + goods[good_index]

        return _best(legal, score)

    def _choose_shipment(
        self, observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        goods = self._own_goods(observation)

        def score(action_id: int) -> int:
            if 96 <= action_id < 111:
                offset = action_id - 96
                good_index, ship_id = divmod(offset, 3)
                quantity = min(goods[good_index], _scalar(observation, "ships", ship_id, 3))
                return quantity * 100 + GOODS_CATALOG[_GOOD_KINDS[good_index]].trading_price * 3
            if 115 <= action_id < 120:
                good_index = action_id - 115
                return (
                    goods[good_index] * 100
                    + GOODS_CATALOG[_GOOD_KINDS[good_index]].trading_price * 4
                )
            return -1000

        return _best(legal, score)

    def _choose_wharf(self, observation: dict[str, Any], legal: Sequence[int]) -> int:
        goods = self._own_goods(observation)
        return _best(
            legal,
            lambda action_id: (
                goods[action_id - 115] * 100
                + GOODS_CATALOG[_GOOD_KINDS[action_id - 115]].trading_price * 4
                if 115 <= action_id < 120
                else -1000
            ),
        )

    def _choose_mayor_micro(
        self, _observation: dict[str, Any], _decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        base = ActionCodec.mayor_set_base
        end = ActionCodec.mayor_confirm_id
        set_actions = tuple(action_id for action_id in legal if base <= action_id < end)
        if set_actions:
            return _best(
                set_actions,
                lambda action_id: (action_id - base) % ActionCodec.mayor_value_range,
            )
        return self._prefer(legal, (ActionCodec.mayor_confirm_id,))

    def _choose_storage_micro(
        self, _observation: dict[str, Any], decision: DecisionRequest, legal: Sequence[int]
    ) -> int:
        base = ActionCodec.storage_set_base
        end = ActionCodec.storage_confirm_id
        set_actions = tuple(action_id for action_id in legal if base <= action_id < end)
        if not set_actions:
            return self._prefer(legal, (ActionCodec.storage_confirm_id,))

        raw_goods = decision.context.get("goods", {})
        amounts = tuple(int(raw_goods.get(good.value, 0)) for good in _GOOD_KINDS)
        bulk_limit = max(0, int(decision.context.get("bulk_limit", 0)))
        nonzero = [index for index, amount in enumerate(amounts) if amount]
        bulk = set(
            sorted(
                nonzero,
                key=lambda index: (
                    amounts[index] * GOODS_CATALOG[_GOOD_KINDS[index]].trading_price,
                    GOODS_CATALOG[_GOOD_KINDS[index]].trading_price,
                    -index,
                ),
                reverse=True,
            )[:bulk_limit]
        )
        extra_candidates = [index for index in nonzero if index not in bulk]
        extra = max(
            extra_candidates,
            key=lambda index: (
                GOODS_CATALOG[_GOOD_KINDS[index]].trading_price,
                amounts[index],
                -index,
            ),
            default=-1,
        )

        current_index = (set_actions[0] - base) // ActionCodec.storage_value_range
        desired = amounts[current_index] if current_index in bulk else int(current_index == extra)
        return _best(
            set_actions,
            lambda action_id: -abs((action_id - base) % ActionCodec.storage_value_range - desired),
        )


class LegacyStrategicHeuristicBot(StrategicHeuristicBot):
    """Prompt 15-compatible scorer used only for paired old/new diagnostics."""

    cross_round_enabled = False

    def __init__(self) -> None:
        super().__init__(cross_round_enabled=False)


__all__ = ["LegacyStrategicHeuristicBot", "StrategicHeuristicBot"]
