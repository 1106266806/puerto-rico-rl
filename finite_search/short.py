"""Two-focal-action root search over the existing public-state simulator."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Any

import torch

from finite_search.public import SearchContext, world
from finite_search.search import BudgetExpired, candidates, logits, stream
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import encode_policy_observation
from puerto_rico.rl.rewards import terminal_rank

HORIZON = 2
GAMMA = 0.99
MIN_BATCHES = 2
MAX_BATCHES = {0: 0, 1: 8, 3: 32}
STOP_MARGIN_SECONDS = 0.05


@dataclass(frozen=True)
class ShortDecision:
    action: int
    original: int
    candidates: tuple[int, ...]
    value_sums: tuple[float, ...]
    complete_batches: int
    discarded_rollouts: int
    interrupted_rollout: bool
    terminal_rollouts: int
    elapsed: float
    fallback: str | None

    def replay_key(self) -> tuple[Any, ...]:
        return (
            self.action,
            self.original,
            self.candidates,
            self.value_sums,
            self.complete_batches,
            self.terminal_rollouts,
        )


def _value(policy: PPOModelPolicy, observation: dict[str, Any]) -> float:
    encoded = torch.as_tensor(
        encode_policy_observation(observation), dtype=torch.float32, device=policy.device
    ).unsqueeze(0)
    with torch.inference_mode():
        _, value = policy.model(encoded)
    result = float(value.item())
    if not math.isfinite(result):
        raise ValueError("nonfinite frozen critic")
    return result


def _rollout(
    context: SearchContext,
    action: int,
    policy: PPOModelPolicy,
    seed: int,
    cutoff: float,
) -> tuple[float, bool]:
    """Score the next focal observation using the checkpoint's PPO time scale."""
    if time.perf_counter() >= cutoff:
        raise BudgetExpired
    env = world(context, stream(seed, "hidden-world"))
    focal = env.agent_selection
    rng = random.Random(stream(seed, "opponents"))
    opponents = ("Strategic", "SLD_v3", "QB_v3", "HHE_v3")
    policies: dict[int, Any] = {focal: policy}
    for seat in range(4):
        if seat != focal:
            label = rng.choice(opponents)
            policies[seat] = (
                StrategicHeuristicBot() if label == "Strategic" else expert_bot_for_label(label)
            )

    observation, *_ = env.step(action)
    focal_actions = 1
    for _ in range(100_000):
        if time.perf_counter() >= cutoff:
            raise BudgetExpired
        if env.terminated:
            if not any(focal in group for group in env.ranking_groups):
                raise ValueError("focal actor missing from terminal ranking")
            reward = terminal_rank(env.ranking_groups, focal)
            return GAMMA ** (focal_actions - 1) * reward, True
        if env.truncated or env.state is None or env.state.pending_decision is None:
            raise ValueError("simulation lost a valid pending decision")
        actor = env.agent_selection
        if actor == focal and focal_actions == HORIZON:
            return GAMMA**focal_actions * _value(policy, observation), False
        decision = env.state.pending_decision
        mask = tuple(observation["action_mask"].tolist())
        move = policies[actor].act(observation, decision, mask)
        observation, *_ = env.step(move)
        focal_actions += actor == focal
    raise ValueError("simulation action bound exceeded")


def choose(
    context: SearchContext,
    observation: dict[str, Any],
    policy: PPOModelPolicy,
    seed: int,
    seconds: int,
    *,
    replay_batches: int | None = None,
    started: float | None = None,
) -> ShortDecision:
    start = time.perf_counter() if started is None else started
    if seconds not in MAX_BATCHES:
        raise ValueError("only the registered 0, 1, and 3 second profiles are supported")
    maximum = MAX_BATCHES[seconds]
    if replay_batches is not None and not 0 <= replay_batches <= maximum:
        raise ValueError("replay batches exceed the profile")
    if context.legal != tuple(observation["action_mask"].tolist()):
        raise ValueError("root observation mask conflicts with public context")

    scores = logits(policy, observation)
    if len(scores) != len(context.legal):
        raise ValueError("policy logits do not match the root mask")
    legal = [i for i, allowed in enumerate(context.legal) if allowed]
    original = min(legal, key=lambda i: (-scores[i], i))
    if seconds == 0:
        return ShortDecision(
            original, original, (), (), 0, 0, False, 0, time.perf_counter() - start, None
        )

    options = candidates(context, scores, seed)
    if original not in options or len(set(options)) != len(options):
        raise ValueError("candidate set must include the original exactly once")

    cutoff = math.inf if replay_batches is not None else start + seconds - STOP_MARGIN_SECONDS
    maximum = maximum if replay_batches is None else replay_batches
    totals = [0.0] * len(options)
    completed = terminal_rollouts = discarded = 0
    interrupted = False
    for batch in range(maximum):
        if time.perf_counter() >= cutoff:
            break
        order = list(range(len(options)))
        random.Random(stream(seed, batch, "evaluation-order")).shuffle(order)
        values = [0.0] * len(options)
        evaluated = terminal_in_batch = 0
        try:
            for i in order:
                values[i], terminal = _rollout(
                    context, options[i], policy, stream(seed, batch, "batch"), cutoff
                )
                if time.perf_counter() >= cutoff:
                    raise BudgetExpired
                evaluated += 1
                terminal_in_batch += terminal
        except BudgetExpired:
            discarded = evaluated
            interrupted = True
            break
        totals = [x + y for x, y in zip(totals, values, strict=True)]
        terminal_rollouts += terminal_in_batch
        completed += 1

    fallback = None if completed >= MIN_BATCHES else "INSUFFICIENT_COMPLETE_BATCHES"
    selected = original
    if fallback is None:
        selected = min(
            zip(totals, options, strict=True),
            key=lambda pair: (-pair[0], pair[1] != original, -scores[pair[1]], pair[1]),
        )[1]
    return ShortDecision(
        selected,
        original,
        options,
        tuple(totals),
        completed,
        discarded,
        interrupted,
        terminal_rollouts,
        time.perf_counter() - start,
        fallback,
    )
