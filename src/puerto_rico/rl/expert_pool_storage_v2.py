# ruff: noqa: E402 -- explicit repository and versioned factory imports.
"""Versioned, per-instance storage overlay; the original expert assets stay immutable."""

from __future__ import annotations

import hashlib
import pickle
import zlib
from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_pool.policies import FrozenExpert as LegacyExpert
from puerto_rico.bots.expert_pool.policies import vendor
from puerto_rico.core.catalog import GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind, Good
from puerto_rico.rl import expert_pool_p2_state as typed
from puerto_rico.rl.action_codec import ActionCodec

BEHAVIOR = "evolver-storage-int-v2"
GOODS = tuple(Good)


def fingerprint() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def validate(player: dict[str, Any]) -> tuple[list[int], int]:
    if type(player["seat"]) is not int or not 0 <= player["seat"] < 4:
        raise ValueError("invalid absolute storage seat")
    raw = player["goods"]
    if set(raw) != set(GOODS):
        raise ValueError("storage requires exactly five named goods")
    counts = [raw[g] for g in GOODS]
    if any(
        type(n) is not int or not 0 <= n <= GOODS_CATALOG[g].supply
        for g, n in zip(GOODS, counts, strict=True)
    ):
        raise ValueError("invalid storage count")
    owned = {BuildingKind(b["kind"]) for b in player["buildings"] if b["colonists"]}
    spaces = int(BuildingKind.SMALL_WAREHOUSE in owned) + 2 * int(
        BuildingKind.LARGE_WAREHOUSE in owned
    )
    return counts, spaces


def integer_plan(counts: list[int], spaces: int) -> list[int]:
    if len(counts) != 5 or type(spaces) is not int or not 0 <= spaces <= 3:
        raise ValueError("invalid integer storage domain")
    if any(
        type(n) is not int or not 0 <= n <= GOODS_CATALOG[g].supply
        for g, n in zip(GOODS, counts, strict=True)
    ):
        raise ValueError("invalid integer storage counts")
    # All counts >1 require a bulk slot; at most one singleton can be outside.
    nonzero = sum(n > 0 for n in counts)
    if nonzero <= spaces or (nonzero == spaces + 1 and 1 in counts):
        return counts.copy()
    remaining, kept = counts.copy(), [0] * 5
    for _ in range(spaces):
        i = max(range(5), key=lambda i: (remaining[i], i))
        if not remaining[i]:
            break
        kept[i], remaining[i] = counts[i], 0
    choices = [i for i, n in enumerate(remaining) if n]
    if choices:
        kept[max(choices)] = 1
    return kept


_CLASSES: dict[tuple[type, str], type] = {}


def policy_class(root: Path) -> type:
    base = vendor(root).EvolverPolicy
    key = (base, fingerprint())
    if key not in _CLASSES:

        class StoragePolicy(base):
            def storage(self, player):
                counts, spaces = validate(player)
                if max(counts) <= 9:
                    return super().storage(player)
                kept = integer_plan(counts, spaces)
                return [
                    ActionCodec.storage_set_base + i * ActionCodec.storage_value_range + n
                    for i, n in enumerate(kept)
                ] + [ActionCodec.storage_confirm_id]

        _CLASSES[key] = StoragePolicy
    return _CLASSES[key]


class FrozenExpert(LegacyExpert):
    """Only this instance's policy class changes; no global vendor is modified."""

    def __init__(self, root: Path, policy_id: str, seed: int = 0, seat: int = 0):
        super().__init__(root, policy_id, seed, seat)
        if self.entry["row"] is not None:
            original = self.policy
            replacement = policy_class(root).__new__(policy_class(root))
            replacement.__dict__.update(original.__dict__)
            self.policy = replacement
        self.behavior = BEHAVIOR
        self.implementation_sha256 = fingerprint()


class State:
    CODEC = "p2-expert-storage-v2-envelope"
    compact = staticmethod(typed.compact)

    @staticmethod
    def dumps(bot):
        value = dict(
            codec=State.CODEC,
            behavior=BEHAVIOR,
            implementation_sha256=fingerprint(),
            state=typed.capture(bot),
        )
        return zlib.compress(pickle.dumps(value, protocol=5), level=1)

    @staticmethod
    def loads(raw):
        value = pickle.loads(zlib.decompress(raw))
        if (
            type(value) is not dict
            or set(value) != {"codec", "behavior", "implementation_sha256", "state"}
            or (value["codec"], value["behavior"], value["implementation_sha256"])
            != (State.CODEC, BEHAVIOR, fingerprint())
        ):
            raise ValueError("storage behavior checkpoint identity conflict")
        return value["state"]

    restore = staticmethod(typed.restore)


# Lane is the frozen P2 implementation with explicit revised factories/state imports.
from puerto_rico.rl.expert_pool_p2 import (
    INPUT_CONTRACT,
    PuertoRicoEnv,
    StrategicHeuristicBot,
    action_from_dict,
    action_to_dict,
    apply_action,
    encode,
    new_game,
    seed,
    state_hash,
    terminal_rank,
)

expert_state = State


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
