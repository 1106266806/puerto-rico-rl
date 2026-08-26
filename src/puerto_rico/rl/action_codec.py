"""Versioned action mappings and bounded RL adapters for composite turns."""

from dataclasses import dataclass
from typing import Final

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
from puerto_rico.core.catalog import BUILDING_CATALOG, FOUR_PLAYER_ROLES
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.engine import legal_actions
from puerto_rico.core.enums import DecisionKind, Good
from puerto_rico.core.model import GameState

ACTION_SCHEMA_VERSION: Final[int] = 3

# Existing ids 0..123 are intentionally unchanged from action schema v2.
_ROLE_BASE = 0
_PLANTATION_BASE = 16
_BUILDING_BASE = 32
_GOOD_BASE = 82
_SHIP_BASE = 96
_PASS_ID = 112
_HACIENDA_ID = 113
_UNIVERSITY_ID = 114
_WHARF_BASE = 115
_STORAGE_ID = 120  # deprecated macro id; retained for replay compatibility
_ALLOCATION_ID = 121  # deprecated macro id; retained for replay compatibility
_PRODUCE_ID = 122
_HOSPICE_ID = 123

# Composite decisions use parameterized, bounded micro-actions.  The target
# ordinal is the canonical order supplied by the core DecisionRequest; it is
# not an index into the current legal-action list.
MAYOR_TARGET_SLOTS: Final[int] = 25
MAYOR_VALUE_RANGE: Final[int] = 128
MAYOR_SET_BASE: Final[int] = 128
MAYOR_CONFIRM_ID: Final[int] = MAYOR_SET_BASE + MAYOR_TARGET_SLOTS * MAYOR_VALUE_RANGE
STORAGE_SET_BASE: Final[int] = MAYOR_CONFIRM_ID + 4
STORAGE_VALUE_RANGE: Final[int] = 12
STORAGE_CONFIRM_ID: Final[int] = STORAGE_SET_BASE + len(Good) * STORAGE_VALUE_RANGE
ACTION_SPACE_SIZE: Final[int] = STORAGE_CONFIRM_ID + 1


@dataclass(slots=True)
class MayorAllocationMicroState:
    """Finite sequential assignment state for one Mayor allocation."""

    targets: tuple[tuple[str, int], ...]
    expected_total: int
    values: list[int]
    index: int = 0

    @property
    def max_steps(self) -> int:
        return len(self.targets) + 1


@dataclass(slots=True)
class StorageMicroState:
    """Finite sequential assignment state for one Captain storage plan."""

    goods: tuple[Good, ...]
    current: tuple[int, ...]
    valid_plans: tuple[tuple[int, ...], ...]
    values: list[int]
    index: int = 0

    @property
    def max_steps(self) -> int:
        return len(self.goods) + 1


MicroState = MayorAllocationMicroState | StorageMicroState


@dataclass(frozen=True, slots=True)
class SetMayorAllocation:
    target_index: int
    amount: int


@dataclass(frozen=True, slots=True)
class ConfirmMayorAllocation:
    pass


@dataclass(frozen=True, slots=True)
class SetStorageAmount:
    good_index: int
    amount: int


@dataclass(frozen=True, slots=True)
class ConfirmStoragePlan:
    pass


MicroAction = SetMayorAllocation | ConfirmMayorAllocation | SetStorageAmount | ConfirmStoragePlan


class ActionCodec:
    """Encode core actions and bounded composite-turn micro-actions."""

    schema_version: Final[int] = ACTION_SCHEMA_VERSION
    action_space_size: Final[int] = ACTION_SPACE_SIZE
    # Public aliases let fixed policies reason about the versioned composite
    # domains without depending on the module's private layout.
    mayor_set_base: Final[int] = MAYOR_SET_BASE
    mayor_value_range: Final[int] = MAYOR_VALUE_RANGE
    mayor_confirm_id: Final[int] = MAYOR_CONFIRM_ID
    storage_set_base: Final[int] = STORAGE_SET_BASE
    storage_value_range: Final[int] = STORAGE_VALUE_RANGE
    storage_confirm_id: Final[int] = STORAGE_CONFIRM_ID

    @staticmethod
    def encode(action: Action) -> int:
        """Encode a core semantic action using a stable schema-v2-compatible id."""

        if isinstance(action, ChooseRole):
            return _ROLE_BASE + FOUR_PLAYER_ROLES.index(action.role)
        if isinstance(action, ChoosePlantation):
            if action.take_quarry:
                return _PLANTATION_BASE
            if action.market_index is None or action.market_index not in range(5):
                raise ValueError("visible plantation actions require a market_index from 0 to 4")
            return _PLANTATION_BASE + 1 + action.market_index
        if isinstance(action, BuildBuilding):
            return _BUILDING_BASE + list(BUILDING_CATALOG).index(action.building)
        if isinstance(action, ChooseCraftsmanBonusGood):
            return _GOOD_BASE + list(Good).index(action.good)
        if isinstance(action, SellGood):
            return _GOOD_BASE + 8 + list(Good).index(action.good)
        if isinstance(action, ShipGoods):
            if action.ship_id not in range(3):
                raise ValueError("ship_id must be 0, 1 or 2")
            return _SHIP_BASE + list(Good).index(action.good) * 3 + action.ship_id
        if isinstance(action, PassOptionalAction):
            return _PASS_ID
        if isinstance(action, ProduceGoods):
            return _PRODUCE_ID
        if isinstance(action, UseHacienda):
            return _HACIENDA_ID
        if isinstance(action, UseHospice):
            return _HOSPICE_ID
        if isinstance(action, UseUniversity):
            return _UNIVERSITY_ID
        if isinstance(action, UseWharf):
            return _WHARF_BASE + list(Good).index(action.good)
        if isinstance(action, SubmitStoragePlan):
            return _STORAGE_ID
        if isinstance(action, SubmitColonistAllocation):
            return _ALLOCATION_ID
        raise TypeError(f"unsupported action type: {type(action).__name__}")

    @classmethod
    def decode(cls, action_id: int, state: GameState | None = None) -> Action:
        """Decode a core action id.

        Composite micro ids are intentionally decoded by ``decode_micro`` only;
        silently turning them into a default macro action would lose strategy
        space, so this method rejects them explicitly.
        """

        if action_id >= MAYOR_SET_BASE:
            raise ValueError("composite micro-action ids require a MicroState")
        if (
            state is not None
            and state.pending_decision is not None
            and action_id in (_STORAGE_ID, _ALLOCATION_ID)
        ):
            for candidate in legal_actions(state, state.pending_decision.actor):
                if cls.encode(candidate) == action_id:
                    return candidate
        if action_id in range(_ROLE_BASE, _ROLE_BASE + len(FOUR_PLAYER_ROLES)):
            return ChooseRole(FOUR_PLAYER_ROLES[action_id - _ROLE_BASE])
        if action_id == _PLANTATION_BASE:
            return ChoosePlantation(take_quarry=True)
        if action_id in range(_PLANTATION_BASE + 1, _PLANTATION_BASE + 6):
            return ChoosePlantation(market_index=action_id - _PLANTATION_BASE - 1)
        if action_id in range(_BUILDING_BASE, _BUILDING_BASE + len(BUILDING_CATALOG)):
            return BuildBuilding(list(BUILDING_CATALOG)[action_id - _BUILDING_BASE])
        if action_id in range(_GOOD_BASE, _GOOD_BASE + len(Good)):
            return ChooseCraftsmanBonusGood(list(Good)[action_id - _GOOD_BASE])
        if action_id in range(_GOOD_BASE + 8, _GOOD_BASE + 8 + len(Good)):
            return SellGood(list(Good)[action_id - _GOOD_BASE - 8])
        if action_id in range(_SHIP_BASE, _SHIP_BASE + len(Good) * 3):
            offset = action_id - _SHIP_BASE
            return ShipGoods(list(Good)[offset // 3], offset % 3)
        if action_id == _PASS_ID:
            return PassOptionalAction()
        if action_id == _PRODUCE_ID:
            return ProduceGoods()
        if action_id == _HACIENDA_ID:
            return UseHacienda()
        if action_id == _HOSPICE_ID:
            return UseHospice()
        if action_id == _UNIVERSITY_ID:
            return UseUniversity()
        if action_id in range(_WHARF_BASE, _WHARF_BASE + len(Good)):
            return UseWharf(list(Good)[action_id - _WHARF_BASE])
        if action_id == _STORAGE_ID:
            return SubmitStoragePlan(goods_by_type=())
        if action_id == _ALLOCATION_ID:
            return SubmitColonistAllocation(placements=())
        raise ValueError(f"unknown action id {action_id}")

    @classmethod
    def begin_micro(cls, state: GameState, decision: DecisionRequest) -> MicroState:
        """Create a bounded adapter state for a composite core decision."""

        if decision.kind is DecisionKind.COLONIST_ALLOCATION:
            raw_targets = decision.context.get("targets", ())
            targets = tuple((str(target), int(capacity)) for target, capacity in raw_targets)
            if not targets or len(targets) > MAYOR_TARGET_SLOTS:
                raise ValueError("Mayor target domain exceeds the versioned micro-action space")
            player = state.players[decision.actor]
            expected_total = player.total_colonists + int(decision.context.get("received", 0))
            return MayorAllocationMicroState(
                targets=targets,
                expected_total=expected_total,
                values=[0] * len(targets),
            )
        if decision.kind is DecisionKind.STORAGE_PLAN:
            candidates = [
                action
                for action in legal_actions(state, decision.actor)
                if isinstance(action, SubmitStoragePlan)
            ]
            vectors = {
                tuple(dict(action.goods_by_type).get(good, 0) for good in Good)
                for action in candidates
            }
            if not vectors:
                raise ValueError("storage decision has no valid core plans")
            current = tuple(state.players[decision.actor].goods[good] for good in Good)
            return StorageMicroState(
                goods=tuple(Good),
                current=current,
                valid_plans=tuple(sorted(vectors)),
                values=[0] * len(Good),
            )
        raise ValueError(f"decision kind {decision.kind.value} is not composite")

    @classmethod
    def micro_action_mask(cls, micro: MicroState) -> ActionMask:
        """Return the fixed mask for the current bounded micro-step."""

        mask = [False] * cls.action_space_size
        if isinstance(micro, MayorAllocationMicroState):
            if micro.index < len(micro.targets):
                target_index = micro.index
                capacity = min(micro.targets[target_index][1], micro.expected_total)
                for amount in range(capacity + 1):
                    if cls._mayor_prefix_extendable(micro, target_index, amount):
                        mask[MAYOR_SET_BASE + target_index * MAYOR_VALUE_RANGE + amount] = True
            elif cls._mayor_complete(micro):
                mask[MAYOR_CONFIRM_ID] = True
            return tuple(mask)
        if micro.index < len(micro.goods):
            for amount in range(micro.current[micro.index] + 1):
                if any(
                    plan[: micro.index + 1]
                    == tuple(micro.values[: micro.index] + [amount])
                    for plan in micro.valid_plans
                ):
                    mask[STORAGE_SET_BASE + micro.index * STORAGE_VALUE_RANGE + amount] = True
        elif tuple(micro.values) in micro.valid_plans:
            mask[STORAGE_CONFIRM_ID] = True
        return tuple(mask)

    @classmethod
    def decode_micro(cls, action_id: int, micro: MicroState) -> MicroAction:
        """Decode an id against the current bounded micro-state."""

        if isinstance(micro, MayorAllocationMicroState):
            if MAYOR_SET_BASE <= action_id < MAYOR_CONFIRM_ID:
                offset = action_id - MAYOR_SET_BASE
                target_index, amount = divmod(offset, MAYOR_VALUE_RANGE)
                if target_index < len(micro.targets) and cls.micro_action_mask(micro)[action_id]:
                    return SetMayorAllocation(target_index, amount)
            if action_id == MAYOR_CONFIRM_ID and cls.micro_action_mask(micro)[action_id]:
                return ConfirmMayorAllocation()
        else:
            if STORAGE_SET_BASE <= action_id < STORAGE_CONFIRM_ID:
                offset = action_id - STORAGE_SET_BASE
                good_index, amount = divmod(offset, STORAGE_VALUE_RANGE)
                if good_index < len(micro.goods) and cls.micro_action_mask(micro)[action_id]:
                    return SetStorageAmount(good_index, amount)
            if action_id == STORAGE_CONFIRM_ID and cls.micro_action_mask(micro)[action_id]:
                return ConfirmStoragePlan()
        raise ValueError(f"micro action id {action_id} is not legal for the current micro-state")

    @classmethod
    def apply_micro_action(cls, micro: MicroState, action_id: int) -> Action | None:
        """Apply one micro-step, returning a core action only on confirmation."""

        action = cls.decode_micro(action_id, micro)
        if isinstance(action, SetMayorAllocation):
            if not isinstance(micro, MayorAllocationMicroState):
                raise ValueError("Mayor assignment requires a Mayor micro-state")
            if action.target_index != micro.index:
                raise ValueError("Mayor micro-actions must follow canonical target order")
            micro.values[action.target_index] = action.amount
            micro.index += 1
            return None
        if isinstance(action, ConfirmMayorAllocation):
            if not isinstance(micro, MayorAllocationMicroState):
                raise ValueError("Mayor confirmation requires a Mayor micro-state")
            placements = tuple(
                (target, amount)
                for (target, _), amount in zip(micro.targets, micro.values, strict=True)
                if amount
            )
            return SubmitColonistAllocation(placements=placements)
        if isinstance(action, SetStorageAmount):
            if not isinstance(micro, StorageMicroState):
                raise ValueError("storage assignment requires a storage micro-state")
            if action.good_index != micro.index:
                raise ValueError("storage micro-actions must follow canonical good order")
            micro.values[action.good_index] = action.amount
            micro.index += 1
            return None
        if isinstance(action, ConfirmStoragePlan):
            if not isinstance(micro, StorageMicroState):
                raise ValueError("storage confirmation requires a storage micro-state")
            return SubmitStoragePlan(
                goods_by_type=tuple(
                    (good, amount)
                    for good, amount in zip(micro.goods, micro.values, strict=True)
                    if amount
                )
            )
        raise TypeError(f"unsupported micro-action {type(action).__name__}")

    @staticmethod
    def _mayor_prefix_extendable(
        micro: MayorAllocationMicroState, target_index: int, amount: int
    ) -> bool:
        values = micro.values[:target_index] + [amount]
        prefix_total = sum(values)
        if prefix_total > micro.expected_total:
            return False
        last_index = len(micro.targets) - 1
        if target_index < last_index:
            remaining = micro.expected_total - prefix_total
            remaining_non_san_juan = sum(
                capacity for _, capacity in micro.targets[target_index + 1 : last_index]
            )
            san_juan_capacity = min(MAYOR_VALUE_RANGE - 1, micro.targets[last_index][1])
            prefix_non_san_juan_full = all(
                value == capacity
                for value, (_, capacity) in zip(values, micro.targets, strict=False)
            )
            can_finish_without_san_juan = remaining <= remaining_non_san_juan
            can_finish_with_san_juan = prefix_non_san_juan_full and (
                remaining <= remaining_non_san_juan + san_juan_capacity
            )
            return can_finish_without_san_juan or can_finish_with_san_juan
        non_san_juan_full = all(
            value == capacity
            for value, (_, capacity) in zip(micro.values[:last_index], micro.targets, strict=False)
        )
        return prefix_total == micro.expected_total and (amount == 0 or non_san_juan_full)

    @classmethod
    def _mayor_complete(cls, micro: MayorAllocationMicroState) -> bool:
        if micro.index != len(micro.targets):
            return False
        last_index = len(micro.targets) - 1
        non_san_juan_full = all(
            value == capacity
            for value, (_, capacity) in zip(micro.values[:last_index], micro.targets, strict=False)
        )
        san_juan = micro.values[last_index]
        return sum(micro.values) == micro.expected_total and (san_juan == 0 or non_san_juan_full)

    @classmethod
    def legal_action_mask(
        cls, state: GameState, decision: DecisionRequest | None = None
    ) -> ActionMask:
        """Build a fixed-length mask from core-generated semantic actions."""

        current_decision = decision or state.pending_decision
        if not isinstance(current_decision, DecisionRequest):
            return (False,) * cls.action_space_size
        mask = [False] * cls.action_space_size
        for action in legal_actions(state, current_decision.actor):
            mask[cls.encode(action)] = True
        return tuple(mask)
