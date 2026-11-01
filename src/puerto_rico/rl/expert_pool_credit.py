"""Credit-clock experiment: paired schedules and isolated random opponents."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from pathlib import Path
from typing import Any

from puerto_rico.rl.expert_pool_p2 import INPUT_CONTRACT as INPUT_CONTRACT
from puerto_rico.rl.expert_pool_p2 import ActorCritic as ActorCritic
from puerto_rico.rl.expert_pool_p2 import combinations
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert
from puerto_rico.rl.expert_pool_storage_v2 import Lane as StorageLane

CONTRACT = "expert-pool-credit-training-v1"
ID = "EXPERT_POOL_CREDIT_01"
GROUPS = ("C0S", "C1M", "C1S", "C0M")
EXPERTS = ("s0M", "s1M", "s2M", "E6", "E1973", "E1996", "E1910")
TABLES = tuple(f"T{i}" for i in range(1, 7)) + ("R", "Bridge")


def seed(*labels: Any) -> int:
    raw = json.dumps([ID, 9400000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def choices(table: str) -> list[tuple[str, ...]]:
    if table == "R":
        return [("Random",) * 3]
    if table == "Bridge":
        return sorted(("Random", "Random", expert) for expert in EXPERTS)
    return sorted(combinations(table, "dev"))


def training_episode(index: int, run_seed: int, distribution: str = "S") -> dict[str, Any]:
    if distribution not in ("S", "M") or type(index) is not int or index < 0:
        raise ValueError("invalid credit schedule identity")
    template = (
        ("T1", "T2", "T3", "T4") * 2
        if distribution == "S"
        else ("T1", "T2", "T3", "T4", "R", "R", "Bridge", "Bridge")
    )
    group, seat = divmod(index, 4)
    block, position = divmod(group, 8)
    table = template[position]
    h = block * template.count(table) + template[:position].count(table)
    pool = choices(table)
    c = h % len(pool)
    permutation = (h // len(pool) + c) % 6
    return dict(
        episode=index,
        table=table,
        seat=seat,
        opponents=list(itertools.permutations(pool[c]))[permutation],
        seed=seed("train-game", run_seed, group),
        stream=f"credit/train/{run_seed}",
        scene_group=group,
        table_group=h,
        combination=c,
        permutation=permutation,
    )


def evaluation_episode(table: str, index: int, seat: int) -> dict[str, Any]:
    pool = choices(table)
    c = int((index + 0.5) * len(pool) // 4)
    return dict(
        episode=index,
        table=table,
        seat=seat,
        opponents=list(itertools.permutations(pool[c]))[index % 6],
        seed=seed("eval-game", table, index),
        stream="credit/evaluation",
        combination=c,
        permutation=index % 6,
    )


class RandomPolicy:
    def __init__(self, rng_seed: int) -> None:
        self.rng = random.Random(rng_seed)

    def act(self, observation: Any, decision: Any, mask: Any) -> int:
        return self.rng.choice([i for i, legal in enumerate(mask) if legal])


class Lane(StorageLane):
    def __init__(self, assets: Path, specification: dict[str, Any], focal_id: str | None = None):
        self.decision_sequence = 0
        self.last_semantic_commit = False
        super().__init__(assets, specification, focal_id)

    def _make_bots(self) -> None:
        self.bots = {}
        from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
        from puerto_rico.rl.expert_pool_storage_v2 import State

        for offset, policy in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            stream = seed(
                "opponent", self.spec["stream"], self.spec["table"], self.spec["episode"], seat
            )
            if policy == "Random":
                bot = RandomPolicy(stream)
            elif policy == "Strategic":
                bot = StrategicHeuristicBot()
            else:
                bot = FrozenExpert(self.assets, policy, seed=stream, seat=seat)
                State.compact(bot)
            self.bots[seat] = bot

    def step(self, action: int) -> None:
        focal = self.env.agent_selection == self.seat
        if not self.env.action_mask()[action]:
            raise ValueError("illegal credit action")
        _, _, _, _, info = self.env.step(action)
        committed = not info["micro_step"]
        self.micro_actions += 1
        if committed:
            from puerto_rico.core.replay import action_to_dict

            self.actions.append(action_to_dict(self.env._last_action))
        if focal:
            self.last_semantic_commit = committed
            self.decision_sequence += int(committed)
        if self.micro_actions > 10000:
            raise RuntimeError("game micro-action safety limit exceeded")

    def frame(self) -> dict[str, Any]:
        result = super().frame()
        result["decision_uid"] = (self.spec["episode"], self.seat, self.decision_sequence)
        return result

    def snapshot(self) -> dict[str, Any]:
        result = super().snapshot()
        result.update(
            credit_contract=CONTRACT,
            decision_sequence=self.decision_sequence,
            last_semantic_commit=self.last_semantic_commit,
            random_bots={
                s: b.rng.getstate() for s, b in self.bots.items() if isinstance(b, RandomPolicy)
            },
        )
        return result

    @classmethod
    def restore(cls, assets: Path, value: dict[str, Any]) -> Lane:
        if value.get("credit_contract") != CONTRACT:
            raise ValueError("credit lane contract mismatch")
        lane = super().restore(assets, value)
        lane.decision_sequence = value["decision_sequence"]
        lane.last_semantic_commit = value["last_semantic_commit"]
        expected = {s for s, b in lane.bots.items() if isinstance(b, RandomPolicy)}
        if expected != set(value["random_bots"]):
            raise ValueError("random instance identity mismatch")
        for seat, state in value["random_bots"].items():
            lane.bots[seat].rng.setstate(state)
        return lane
