"""TAG v4 MCTS callbacks for the shared authoritative Python forward model."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from puerto_rico.core import actions as a
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind, Good, Role
from puerto_rico.rl.action_codec import (
    MayorAllocationMicroState,
    SetMayorAllocation,
    SetStorageAmount,
    StorageMicroState,
)
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_search_bridge import ForwardModel, determinize


def action_value(env: PuertoRicoEnv, action_id: int) -> float:
    """TAG ActionHeuristic001 formulas, explicitly adapted for schema-3 counts.

    Macro formulas retain upstream quirks (e.g. total rather than crop-specific
    production capacity). Mayor/storage are different action representations:
    per-colonist value and per-kept-barrel price are extended linearly to counts.
    These adaptations define a new shared-core variant, not native TAG parity.
    """
    assert env.state is not None
    state = env.state
    player = state.players[env.agent_selection]
    env._ensure_micro()
    if env._micro is not None:
        micro_action = env.codec.decode_micro(action_id, env._micro)
        if isinstance(micro_action, SetMayorAllocation):
            assert isinstance(env._micro, MayorAllocationMicroState)
            target = env._micro.targets[micro_action.target_index][0]
            family, _, index = target.partition(":")
            if family == "building":
                return float(
                    BUILDING_CATALOG[player.buildings[int(index)].kind].cost * micro_action.amount
                )
            if family == "plantation":
                good = Good(player.plantations[int(index)].kind.value)
                return float(GOODS_CATALOG[good].trading_price * micro_action.amount)
            return 0.0
        if isinstance(micro_action, SetStorageAmount):
            assert isinstance(env._micro, StorageMicroState)
            return float(
                GOODS_CATALOG[tuple(Good)[micro_action.good_index]].trading_price
                * micro_action.amount
            )
        return 0.0
    action = env.codec.decode(action_id, state)
    if isinstance(action, a.BuildBuilding):
        spec = BUILDING_CATALOG[action.building]
        return float(spec.cost + spec.vp)
    if isinstance(action, a.ChoosePlantation):
        if action.take_quarry:
            return float(50 - 5 * (state.round_index - 1))
        assert action.market_index is not None
        kind = state.face_up_plantations[action.market_index]
        plantations = sum(tile.kind == kind for tile in player.plantations)
        capacity = sum(BUILDING_CATALOG[b.kind].production_capacity for b in player.buildings)
        return 40.0 if capacity > plantations else 10.0
    if isinstance(action, a.ChooseCraftsmanBonusGood):
        return float(GOODS_CATALOG[action.good].trading_price)
    if isinstance(action, a.ChooseRole):
        cash = state.role_bonuses[action.role] * max(0.0, 5.0 - player.doubloons)
        vacant = sum(1 - tile.colonists for tile in player.plantations + player.quarries)
        match action.role:
            case Role.BUILDER:
                return cash + player.doubloons * 3.0
            case Role.CAPTAIN:
                return cash + player.total_goods
            case Role.CRAFTSMAN:
                return cash + 5.0 - player.total_goods
            case Role.MAYOR:
                return cash + player.empty_building_slots + vacant
            case Role.PROSPECTOR:
                return cash * 2.0
            case Role.SETTLER:
                return cash - vacant
            case Role.TRADER:
                return cash + 5.0 * max(
                    (
                        GOODS_CATALOG[g].trading_price
                        for g in Good
                        if player.goods[g] and g not in state.trading_house
                    ),
                    default=-5,
                )
    if isinstance(action, a.SellGood):
        occupied = {b.kind for b in player.buildings if b.colonists}
        bonus = int(BuildingKind.SMALL_MARKET in occupied) + 2 * int(
            BuildingKind.LARGE_MARKET in occupied
        )
        bonus += int(player.selected_role == Role.TRADER)
        return float((GOODS_CATALOG[action.good].trading_price + bonus) * 5)
    if isinstance(action, a.ShipGoods):
        ship = state.cargo_ships[action.ship_id]
        return float(min(player.goods[action.good], ship.capacity - ship.load) * 3)
    if isinstance(action, a.UseWharf):
        return float(player.goods[action.good] * 3)
    return 0.0


class TagCallbacks:
    """Per-decision registry; all state handles are discarded after the search."""

    def __init__(self, sampled: PuertoRicoEnv) -> None:
        self.models = {0: ForwardModel(sampled)}

    def cloneState(self, handle: int) -> int:
        key = len(self.models)
        self.models[key] = self.models[handle].clone()
        return key

    def step(self, handle: int, action: int) -> None:
        self.models[handle].step(action)

    def legal(self, handle: int) -> list[int]:
        return self.models[handle].legal_actions()

    def current(self, handle: int) -> int:
        model = self.models[handle]
        return 0 if model.is_terminal() else model.current_player()

    def round(self, handle: int) -> int:
        state = self.models[handle].env.state
        assert state is not None
        return state.round_index - 1

    def terminal(self, handle: int) -> bool:
        return self.models[handle].is_terminal()

    def score(self, handle: int, player: int) -> float:
        return float(self.models[handle].scores()[player][0])

    def tiebreak(self, handle: int, player: int) -> float:
        return float(self.models[handle].scores()[player][1])

    def result(self, handle: int, player: int) -> int:
        model = self.models[handle]
        if not model.is_terminal():
            return 0
        winners = model.winners()
        return (1 if len(winners) == 1 else 2) if player in winners else 3

    def actionValue(self, handle: int, action: int) -> float:
        return action_value(self.models[handle].env, action)


class TagPolicy:
    """Official TAG v4 JAR MCTS with fixed iteration budget and explicit mappings."""

    def __init__(
        self, jar: Path, classes: Path, jvm: Path, seed: int, iterations: int = 60, depth: int = 40
    ) -> None:
        import jpype  # type: ignore[import-not-found]

        if not jpype.isJVMStarted():
            jpype.startJVM(str(jvm), classpath=[str(jar), str(classes)], convertStrings=True)
        self.bridge = jpype.JClass("SharedCoreBridge")
        self.proxy = jpype.JProxy
        self.rng = random.Random(seed)
        self.iterations = iterations
        self.depth = depth
        self.last_clones = 0

    def act(self, env: PuertoRicoEnv) -> int:
        seed = self.rng.randrange(2**63)
        callbacks = TagCallbacks(determinize(env, seed))
        proxy: Any = self.proxy("SharedCoreBridge$Callbacks", inst=callbacks)
        try:
            result = int(self.bridge.choose(proxy, 0, seed, self.iterations, self.depth))
            self.last_clones = len(callbacks.models)
        finally:
            callbacks.models.clear()
        if result not in range(env.codec.action_space_size) or not env.action_mask()[result]:
            raise ValueError("TAG MCTS produced an illegal action")
        return result
