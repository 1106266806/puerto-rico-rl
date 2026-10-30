"""Shared-engine forward model for imported search algorithms (engineering).

Real hidden RNG/order never enters a search tree. VP totals are reconstructed
from public earning events. This adapter is not yet a qualified opponent pool.
"""

from __future__ import annotations

import copy
import importlib.util
import random
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.core.catalog import FOUR_PLAYER_SETUP
from puerto_rico.core.engine import apply_action
from puerto_rico.core.events import VictoryPointsEarned
from puerto_rico.core.scoring import score_player
from puerto_rico.rl.env import PuertoRicoEnv


def advance(env: PuertoRicoEnv, action_id: int) -> None:
    """Use the existing codec/core without serializing unused step responses."""
    if env.state is None or env.done:
        raise ValueError("cannot advance an uninitialized or terminal environment")
    env._ensure_micro()
    mask = env.action_mask()
    if action_id not in range(len(mask)) or not mask[action_id]:
        raise ValueError(f"illegal search action {action_id}")
    if env._micro is not None:
        action = env.codec.apply_micro_action(env._micro, action_id)
        if action is None:
            return
        env._micro = None
    else:
        action = env.codec.decode(action_id, env.state)
    transition = apply_action(env.state, action)
    env._last_action = action
    env.terminated = transition.terminal
    env._ensure_micro()


def clone_environment(env: PuertoRicoEnv) -> PuertoRicoEnv:
    """Clone a search branch, omitting immutable historical action/event logs."""
    if env.state is None:
        raise ValueError("environment has not been initialized")
    result = copy.copy(env)
    result.state = copy.deepcopy(
        env.state,
        {
            id(env.state.events): [],
            id(env.state.semantic_actions): [],
        },
    )
    result._micro = copy.deepcopy(env._micro)
    return result


def determinize(env: PuertoRicoEnv, seed: int) -> PuertoRicoEnv:
    """Sample hidden order from public tile counts, independently of its true order.

    Discard identities and the remaining multiset can be tracked from public tile
    reveals; their order is not retained. This trusted boundary must never return the
    original state or its RNG. Cloning this resulting sampled world preserves it.
    """
    if env.state is None:
        raise ValueError("environment has not been initialized")
    result = clone_environment(env)
    assert result.state is not None
    state = result.state
    state.seed = seed
    state.rng = random.Random(seed)
    state.plantation_deck.sort(key=lambda tile: tile.value)
    state.rng.shuffle(state.plantation_deck)
    state.plantation_discard.sort(key=lambda tile: tile.value)
    recall = [0] * 4
    overflow = [0] * 4
    supply = FOUR_PLAYER_SETUP.vp_supply
    for event in env.state.events:
        if isinstance(event, VictoryPointsEarned):
            recall[event.player] += event.amount
            overflow[event.player] += max(0, event.amount - supply)
            supply = max(0, supply - event.amount)
    for player in state.players:
        player.secret_vp = recall[player.seat]
        player.vp_chips_acquired = recall[player.seat]
        player.vp_overflow = overflow[player.seat]
    return result


class ForwardModel:
    """Duck-typed interface used unchanged by the competition Max-N UCT agent."""

    def __init__(self, sampled_env: PuertoRicoEnv) -> None:
        self.env = sampled_env

    def clone(self) -> ForwardModel:
        return ForwardModel(clone_environment(self.env))

    def current_player(self) -> int:
        return self.env.agent_selection

    def is_terminal(self) -> bool:
        return self.env.done

    def legal_actions(self) -> list[int]:
        return [i for i, legal in enumerate(self.env.action_mask()) if legal]

    def step(self, action_id: int) -> None:
        advance(self.env, action_id)

    def scores(self) -> list[tuple[int, int]]:
        assert self.env.state is not None
        return [(score_player(p), p.doubloons + p.total_goods) for p in self.env.state.players]

    def winners(self) -> list[int]:
        if not self.is_terminal():
            raise ValueError("winners require a terminal game")
        return self.env.ranking_groups[0]


def load_competition_agent(source: Path) -> Any:
    """Load the original MIT agent files without importing its colliding engine."""
    if "agents" in sys.modules:
        package = sys.modules["agents"]
        if list(package.__path__) != [str(source / "agents")]:
            raise ImportError("another agents package is already loaded")
    else:
        package = types.ModuleType("agents")
        package.__path__ = [str(source / "agents")]
        sys.modules["agents"] = package
    for name in ("base", "mcts_agent"):
        qualified = f"agents.{name}"
        if qualified in sys.modules:
            continue
        spec = importlib.util.spec_from_file_location(qualified, source / "agents" / f"{name}.py")
        if spec is None or spec.loader is None:
            raise ImportError(qualified)
        module = importlib.util.module_from_spec(spec)
        sys.modules[qualified] = module
        spec.loader.exec_module(module)
    return sys.modules["agents.mcts_agent"].MctsAgent


class CompetitionPolicy:
    """Original Max-N UCT, using schema-3 micro actions and our forward model."""

    def __init__(self, source: Path, seed: int, simulations: int = 60, depth: int = 40) -> None:
        self.agent = load_competition_agent(source)(
            num_simulations=simulations,
            max_rollout_depth=depth,
            seed=seed,
        )
        self.rng = random.Random(seed)

    def act(self, env: PuertoRicoEnv) -> int:
        mask = env.action_mask()
        self.agent.on_game_start(ForwardModel(determinize(env, self.rng.randrange(2**63))))
        result = int(self.agent.act(np.empty(0), np.asarray(mask)))
        if not mask[result]:
            raise ValueError("competition MCTS returned an illegal action")
        return result
