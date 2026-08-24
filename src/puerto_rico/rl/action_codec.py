"""Versioned stable mapping between semantic actions and integer ids."""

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
from puerto_rico.core.enums import Good
from puerto_rico.core.model import GameState

ACTION_SCHEMA_VERSION: Final[int] = 2
ACTION_SPACE_SIZE: Final[int] = 128
_ROLE_BASE = 0
_PLANTATION_BASE = 16
_BUILDING_BASE = 32
_GOOD_BASE = 82
_SHIP_BASE = 96
_PASS_ID = 112
_HACIENDA_ID = 113
_UNIVERSITY_ID = 114
_WHARF_BASE = 115
_STORAGE_ID = 120
_ALLOCATION_ID = 121
_PRODUCE_ID = 122
_HOSPICE_ID = 123


class ActionCodec:
    """Encode semantic actions into a fixed, versioned action space."""

    schema_version: Final[int] = ACTION_SCHEMA_VERSION
    action_space_size: Final[int] = ACTION_SPACE_SIZE

    @staticmethod
    def encode(action: Action) -> int:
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
        # Composite macro-actions keep a fixed domain id. When a live state is
        # available, select the engine-provided canonical payload for that
        # domain; the id itself is not an index into the current legal list.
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
    def legal_action_mask(
        cls, state: GameState, decision: DecisionRequest | None = None
    ) -> ActionMask:
        """Build a fixed-length mask from engine-validated semantic actions."""

        current_decision = decision or state.pending_decision
        if not isinstance(current_decision, DecisionRequest):
            return (False,) * cls.action_space_size
        mask = [False] * cls.action_space_size
        for action in legal_actions(state, current_decision.actor):
            mask[cls.encode(action)] = True
        return tuple(mask)
