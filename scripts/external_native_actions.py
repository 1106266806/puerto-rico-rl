"""Search-only native Mayor/storage choices; final plans use the shared core.

Competition allows windrose/warehouse choices in either order. TAG fills
warehouses first. Both place one worker at a time, deduplicating crop kinds.
No new action IDs are exposed to trained policies or persisted in replays.
"""

from __future__ import annotations

import copy
from typing import Any

from puerto_rico.core.actions import Action, SubmitColonistAllocation, SubmitStoragePlan
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.engine import apply_action
from puerto_rico.core.enums import BuildingKind, Good
from puerto_rico.core.scoring import score_player
from puerto_rico.rl.action_codec import MayorAllocationMicroState, StorageMicroState
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_search_bridge import ForwardModel, clone_environment
from scripts.external_tag_bridge import action_value

PLACE = 4000
BULK = 4100
SINGLE = 4110
FINISH = 4120
# Pinned TAG v4 enum values differ from our authoritative Basic Game catalog.
# Preserve these *heuristic weights* without changing actual purchase prices.
TAG_COST_WEIGHTS = {BuildingKind.SMALL_MARKET: 2, BuildingKind.SMALL_WAREHOUSE: 2}


class NativeModel(ForwardModel):
    """Native decision geometry, with authoritative macro transitions."""

    def __init__(self, sampled_env: PuertoRicoEnv, dialect: str = "competition") -> None:
        super().__init__(sampled_env)
        self.dialect = dialect
        self.partial: Any = None
        self.completed: Action | None = None

    def clone(self) -> NativeModel:
        result = NativeModel(clone_environment(self.env), self.dialect)
        result.partial = copy.deepcopy(self.partial)
        result.completed = self.completed
        return result

    def prepare(self) -> None:
        self.env._ensure_micro()
        micro: Any = self.env._micro
        if self.partial is None and isinstance(micro, MayorAllocationMicroState):
            if micro.index:
                raise ValueError("native allocation must start at a semantic boundary")
            self.partial = {"kind": "mayor", "values": [0] * len(micro.targets)}
        elif self.partial is None and isinstance(micro, StorageMicroState):
            if micro.index:
                raise ValueError("native storage must start at a semantic boundary")
            self.partial = {"kind": "storage", "bulk": [], "single": None}

    def legal_actions(self) -> list[int]:
        if self.is_terminal():
            return []
        self.prepare()
        if self.partial is None:
            return super().legal_actions()
        micro: Any = self.env._micro
        assert self.env.state is not None
        player = self.env.state.players[self.current_player()]
        assert self.env.state is not None and self.env.state.pending_decision is not None
        if self.partial["kind"] == "mayor":
            values = self.partial["values"]
            remaining = micro.expected_total - sum(values)
            vacancies = sum(
                c - n for (_, c), n in zip(micro.targets[:-1], values[:-1], strict=True)
            )
            if remaining == 0 or remaining >= vacancies:
                return [FINISH]
            result, seen = [], set()
            for i, (target, capacity) in enumerate(micro.targets[:-1]):
                kind, index = target.split(":")
                key = (
                    (kind, Good(player.plantations[int(index)].kind.value))
                    if kind == "plantation"
                    else (kind, index if kind == "building" else "quarry")
                )
                if values[i] < capacity and key not in seen:
                    seen.add(key)
                    result.append(PLACE + i)
            return result
        goods = list(Good)
        current = player.goods
        bulk = self.partial["bulk"]
        single = self.partial["single"]
        slots = self.env.state.pending_decision.context["bulk_limit"]
        available = [i for i, g in enumerate(goods) if current[g] and i not in bulk and i != single]
        # Upstream automatically keeps everything when it fits, even without assignments.
        kinds = [g for g in goods if current[g]]
        if self.dialect == "competition" and (
            not bulk
            and single is None
            and (
                len(kinds) <= slots
                or (len(kinds) == slots + 1 and any(current[g] == 1 for g in kinds))
            )
        ):
            return [FINISH]
        if self.dialect == "tag" and len(bulk) < slots and len(available) <= slots - len(bulk):
            bulk.extend(available)
            return [FINISH]
        if not available or (len(bulk) >= slots and single is not None):
            return [FINISH]
        result = [BULK + i for i in available] if len(bulk) < slots else []
        if single is None and (self.dialect == "competition" or len(bulk) >= slots):
            result += [SINGLE + i for i in available]
        return result or [FINISH]

    def step_once(self, action_id: int) -> None:
        if action_id not in self.legal_actions():
            raise ValueError(f"illegal native action {action_id}")
        if self.partial is None:
            super().step(action_id)
            return
        micro: Any = self.env._micro
        if action_id != FINISH:
            if action_id >= SINGLE:
                self.partial["single"] = action_id - SINGLE
            elif action_id >= BULK:
                self.partial["bulk"].append(action_id - BULK)
            else:
                self.partial["values"][action_id - PLACE] += 1
            return
        assert self.env.state is not None and self.env.state.pending_decision is not None
        if self.partial["kind"] == "mayor":
            values = self.partial["values"]
            remaining = micro.expected_total - sum(values)
            for i, (_, capacity) in enumerate(micro.targets):
                added = min(remaining, capacity - values[i])
                values[i] += added
                remaining -= added
            action: Action = SubmitColonistAllocation(
                tuple((t, v) for (t, _), v in zip(micro.targets, values, strict=True))
            )
        else:
            goods = list(Good)
            current = self.env.state.players[self.current_player()].goods
            bulk = self.partial["bulk"]
            single = self.partial["single"]
            # FINISH with no selections is the native all-fit shortcut.
            keep = (
                dict(current)
                if not bulk and single is None
                else {g: current[g] if i in bulk else int(i == single) for i, g in enumerate(goods)}
            )
            action = SubmitStoragePlan(tuple((g, n) for g, n in keep.items() if n))
        transition = apply_action(self.env.state, action)
        self.env.terminated = transition.terminal
        self.env._last_action = action
        self.env._micro = None
        self.partial = None
        self.completed = action
        self.env._ensure_micro()

    def step(self, action_id: int) -> None:
        self.step_once(action_id)
        for _ in range(10000):
            if self.is_terminal():
                return
            legal = self.legal_actions()
            if len(legal) != 1:
                return
            self.step_once(legal[0])
        raise RuntimeError("native automatic continuation exceeded bound")

    def action_value(self, action_id: int) -> float:
        self.prepare()
        assert self.env.state is not None
        player = self.env.state.players[self.current_player()]
        if action_id == FINISH:
            return 0.0
        if PLACE <= action_id < BULK:
            assert isinstance(self.env._micro, MayorAllocationMicroState)
            target = self.env._micro.targets[action_id - PLACE][0]
            kind, index = target.split(":")
            if kind == "building":
                building = player.buildings[int(index)].kind
                return float(TAG_COST_WEIGHTS.get(building, BUILDING_CATALOG[building].cost))
            return (
                float(GOODS_CATALOG[Good(player.plantations[int(index)].kind.value)].trading_price)
                if kind == "plantation"
                else 0.0
            )
        if BULK <= action_id < SINGLE:
            good = list(Good)[action_id - BULK]
            return float(GOODS_CATALOG[good].trading_price * player.goods[good])
        if SINGLE <= action_id < FINISH:
            excluded = set(self.partial["bulk"]) | {action_id - SINGLE}
            return float(-5 * sum(player.goods[g] for i, g in enumerate(Good) if i not in excluded))
        return action_value(self.env, action_id)

    def scores(self) -> list[tuple[int, int]]:
        result = super().scores()
        self.prepare()
        if self.partial is not None and self.partial["kind"] == "mayor":
            assert self.env.state is not None
            seat = self.current_player()
            player = copy.deepcopy(self.env.state.players[seat])
            micro: Any = self.env._micro
            for (target, _), value in zip(
                micro.targets[:-1], self.partial["values"][:-1], strict=True
            ):
                kind, index = target.split(":")
                items: Any = {
                    "plantation": player.plantations,
                    "quarry": player.quarries,
                    "building": player.buildings,
                }
                items[kind][int(index)].colonists = value
            player.san_juan_colonists = micro.expected_total - sum(self.partial["values"])
            result[seat] = (score_player(player), player.doubloons + player.total_goods)
        return result
