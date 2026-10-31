"""Frozen P2 schedule, policy/value networks, and learner-only game lanes."""

from __future__ import annotations

import hashlib
import itertools
import json
import pickle
from pathlib import Path
from typing import Any

import torch
from torch import nn

from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl import expert_pool_p2_state as expert_state
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_pool_p2_observation import CONTRACT as INPUT_CONTRACT
from puerto_rico.rl.expert_pool_p2_observation import encode
from puerto_rico.rl.rewards import terminal_rank

M = ("s0M", "s1M", "s2M")
E = ("E6", "E1973", "E1996", "E1910")
CONTRACT = "expert-pool-p2-training-v3"


def seed(*parts: Any) -> int:
    """Versioned, length-safe independent random domains; never Python hash()."""
    raw = json.dumps(["P2_01", 9200000, *parts], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


def combinations(table: str, split: str = "test") -> list[tuple[str, ...]]:
    if table == "T1":
        return [M]
    if table == "T2":
        return list(itertools.combinations(E, 3))
    if table == "T3":
        return [(*a, b) for a in itertools.combinations(M, 2) for b in E]
    if table == "T4":
        return [(a, *b) for a in M for b in itertools.combinations(E, 2)]
    if table == "T5":
        a, b = ("E59", "E469") if split == "dev" else ("E1611", "E1239")
        return [(a, a, b), (a, b, b)]
    if table == "T6":
        return [("Strategic",) * 3]
    if table == "pressure":
        return [("E6",) * 3]
    raise ValueError(table)


def opponents(table: str, index: int, split: str = "test") -> tuple[str, ...]:
    choices = sorted(combinations(table, split))
    group = choices[index % len(choices)]
    # Repeated IDs remain separate instances; six positional permutations are retained.
    return list(itertools.permutations(group))[index // len(choices) % 6]


def training_episode(index: int, run_seed: int) -> dict[str, Any]:
    table = f"T{index % 4 + 1}"
    return {
        "episode": index,
        "table": table,
        "seat": index // 4 % 4,
        "opponents": opponents(table, index // 4),
        "seed": seed("train-game", run_seed, index),
        "stream": run_seed,
    }


def evaluation_episode(split: str, table: str, index: int, seat: int) -> dict[str, Any]:
    return {
        "episode": index,
        "table": table,
        "seat": seat,
        "opponents": opponents(table, index, split),
        "seed": seed("evaluation-game", split, table, index),
        "stream": split,
    }


class ActorCritic(nn.Module):
    """Same P1 backbone semantics, with an independent scalar value head."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind
        if kind == "A":
            self.encoder = nn.Sequential(
                nn.Flatten(), nn.Linear(6144, 128), nn.ReLU(), nn.Linear(128, 128), nn.ReLU()
            )
        elif kind == "B":
            self.input = nn.Linear(32, 128)
            self.encoder = nn.TransformerEncoder(
                nn.TransformerEncoderLayer(128, 4, 256, dropout=0, batch_first=True),
                2,
                enable_nested_tensor=False,
            )
        else:
            raise ValueError(kind)
        self.policy = nn.Linear(128, 3393)
        self.value = nn.Linear(128, 1)

    def forward(
        self, entities: torch.Tensor, padding: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if self.kind == "A":
            hidden = self.encoder(entities.masked_fill(padding.unsqueeze(-1), 0))
        else:
            hidden = self.encoder(self.input(entities), src_key_padding_mask=padding)
            hidden = hidden.masked_fill(padding.unsqueeze(-1), 0).sum(1) / (~padding).sum(
                1, keepdim=True
            ).clamp_min(1)
        return self.policy(hidden), self.value(hidden).squeeze(-1)


class Lane:
    """A game with exactly one learner; snapshots contain no live vendor object."""

    def __init__(
        self, assets: Path, specification: dict[str, Any], focal_id: str | None = None
    ) -> None:
        self.assets = assets
        self.spec = specification
        self.env = PuertoRicoEnv()
        self.env.reset(seed=specification["seed"])
        self.seat = specification["seat"]
        self.actions: list[dict[str, Any]] = []
        self.micro_actions = 0
        self.expert_actions = 0
        self.bots: dict[int, Any] = {}
        self._make_bots()
        self.focal = (
            None
            if focal_id is None
            else FrozenExpert(
                assets,
                focal_id,
                seed=seed(
                    "evaluation-focal",
                    specification["stream"],
                    specification["table"],
                    specification["episode"],
                    self.seat,
                ),
                seat=self.seat,
            )
        )
        if self.focal is not None:
            expert_state.compact(self.focal)
        self.advance()

    def _make_bots(self) -> None:
        for offset, policy in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            self.bots[seat] = (
                StrategicHeuristicBot()
                if policy == "Strategic"
                else FrozenExpert(
                    self.assets,
                    policy,
                    seed=seed(
                        "opponent",
                        self.spec["stream"],
                        self.spec["table"],
                        self.spec["episode"],
                        seat,
                    ),
                    seat=seat,
                )
            )
            if isinstance(self.bots[seat], FrozenExpert):
                expert_state.compact(self.bots[seat])

    def notify(self) -> None:
        for bot in [*self.bots.values(), getattr(self, "focal", None)]:
            if isinstance(bot, FrozenExpert):
                bot.notify(self.env.state)

    def step(self, action: int) -> None:
        if not self.env.action_mask()[action]:
            raise ValueError("illegal sampled action")
        _, _, _, _, info = self.env.step(action)
        self.micro_actions += 1
        if not info["micro_step"]:
            self.actions.append(action_to_dict(self.env._last_action))
        if self.micro_actions > 10000:
            raise RuntimeError("game micro-action safety limit exceeded")

    def advance(self) -> None:
        while not self.env.done:
            self.notify()
            actor = self.env.agent_selection
            if actor == self.seat:
                return
            bot = self.bots[actor]
            action = (
                bot.act_env(self.env)
                if isinstance(bot, FrozenExpert)
                else bot.act(
                    self.env.observe(actor), self.env.state.pending_decision, self.env.action_mask()
                )
            )
            self.step(action)
            self.expert_actions += 1

    def frame(self) -> dict[str, Any]:
        if self.env.done:
            raise ValueError("terminal lane has no action observation")
        self.notify()
        encoded = encode(self.env, self.seat)
        micro = self.env._micro
        return {
            "input_contract": INPUT_CONTRACT,
            "entities": encoded.entities,
            "padding": encoded.padding,
            "mask": encoded.action_mask,
            "episode": self.spec["episode"],
            "seat": self.seat,
            "decision": self.env.state.pending_decision.kind.value,
            "micro_index": micro.index if micro is not None else 0,
        }

    def transition(self, action: int) -> tuple[float, bool]:
        self.step(action)
        self.advance()
        done = self.env.done
        return (terminal_rank(self.env.ranking_groups, self.seat) if done else 0.0), done

    def result(self) -> dict[str, Any]:
        if not self.env.terminated or self.env.truncated:
            raise ValueError("evaluation requires natural termination")
        replay = new_game(seed=self.spec["seed"])
        for action in self.actions:
            apply_action(replay, action_from_dict(action))
        if state_hash(replay) != state_hash(self.env.state):
            raise ValueError("semantic replay diverged")
        groups = self.env.ranking_groups
        group_index = next(i for i, group in enumerate(groups) if self.seat in group)
        return {
            "spec": self.spec,
            "actions": self.actions,
            "state_hash": state_hash(self.env.state),
            "replay_verified": True,
            "scores": self.env.final_scores,
            "ranking_groups": groups,
            "rank": 1 + sum(len(g) for g in groups[:group_index]),
            "win": 1 / len(groups[0]) if group_index == 0 else 0,
            "micro_actions": self.micro_actions,
            "expert_actions": self.expert_actions,
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "input_contract": INPUT_CONTRACT,
            "spec": self.spec,
            "env": pickle.dumps(self.env, protocol=5),
            "actions": self.actions,
            "micro_actions": self.micro_actions,
            "expert_actions": self.expert_actions,
            "expert_state_codec": expert_state.CODEC,
            "bots": {
                seat: expert_state.dumps(bot)
                for seat, bot in self.bots.items()
                if isinstance(bot, FrozenExpert)
            },
            "focal": (expert_state.dumps(self.focal) if getattr(self, "focal", None) else None),
        }

    @classmethod
    def restore(cls, assets: Path, value: dict[str, Any]) -> Lane:
        if value.get("input_contract") != INPUT_CONTRACT:
            raise ValueError("lane input contract mismatch")
        if value.get("expert_state_codec") != expert_state.CODEC:
            raise ValueError("legacy/lossy expert checkpoint refused")
        lane = cls.__new__(cls)
        lane.assets, lane.spec = assets, value["spec"]
        lane.seat = lane.spec["seat"]
        lane.env = pickle.loads(value["env"])
        lane.actions, lane.micro_actions = value["actions"], value["micro_actions"]
        lane.expert_actions = value["expert_actions"]
        lane.bots = {}
        lane._make_bots()
        focal = value.get("focal")
        if focal is not None:
            focal = expert_state.loads(focal)
        lane.focal = (
            None
            if focal is None
            else FrozenExpert(
                assets,
                focal["policy_id"],
                seat=lane.seat,
            )
        )
        if focal is not None:
            expert_state.compact(lane.focal)
            expert_state.restore(lane.focal, focal)
        if set(value["bots"]) != {s for s, b in lane.bots.items() if isinstance(b, FrozenExpert)}:
            raise ValueError("expert seat set mismatch")
        for seat, snapshot in value["bots"].items():
            expert_state.restore(lane.bots[seat], expert_state.loads(snapshot))
        return lane
