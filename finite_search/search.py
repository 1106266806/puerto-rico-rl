"""Deadline-bounded, common-world root Monte Carlo search without weight updates."""

from __future__ import annotations

import hashlib
import math
import os
import random
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

import torch

from finite_search.public import SearchContext, world
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import encode_policy_observation


def stream(*parts: Any) -> int:
    return int.from_bytes(hashlib.sha256(repr(parts).encode()).digest()[:16])


@dataclass(frozen=True)
class SearchBudget:
    seconds: float = 10
    batches: int = 8

    def validate(self) -> None:
        if (self.seconds, self.batches) not in ((10, 8), (30, 32)):
            raise ValueError("only registered 10s/8 and 30s/32 budgets")


DEFAULT_BUDGET = SearchBudget()


@dataclass(frozen=True)
class SearchDecision:
    action: int
    original: int
    candidates: tuple[int, ...]
    rank_sums: tuple[int, ...]
    batches: int
    elapsed: float
    fallback: str | None
    search_seed: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BudgetExpired(Exception):
    """Only a computational limit; rule and numeric errors never become fallback."""


def logits(policy: Any, observation: dict[str, Any]) -> list[float]:
    tensor = torch.as_tensor(encode_policy_observation(observation), dtype=torch.float32).unsqueeze(
        0
    )
    with torch.inference_mode():
        values, _ = policy.model(tensor)
    result = [float(v) for v in values[0].tolist()]
    if not all(math.isfinite(x) for x in result):
        raise ValueError("nonfinite policy logits")
    return result


def candidates(context: SearchContext, scores: list[float], seed: int) -> tuple[int, ...]:
    ordered = sorted(
        (i for i, yes in enumerate(context.legal) if yes), key=lambda i: (-scores[i], i)
    )
    if not ordered:
        raise ValueError("empty legal root")
    if context.kind == "choose_role":
        return tuple(ordered)
    chosen = list(ordered[:4])
    env = world(context, stream(seed, "candidate-mask"))
    from puerto_rico.core.actions import PassOptionalAction

    for i in ordered:
        if isinstance(env.codec.decode(i, env.state), PassOptionalAction) and i not in chosen:
            chosen.append(i)
    remaining = [i for i in ordered if i not in chosen]
    if remaining:
        chosen.append(random.Random(stream(seed, "extra-building")).choice(remaining))
    return tuple(chosen)


def rollout(context: SearchContext, action: int, policy: Any, seed: int, cutoff: float) -> int:
    """Terminal competition rank of focal policy; other seats keep independent goals."""
    env = world(context, stream(seed, "hidden-world"))
    actor = env.agent_selection
    rng = random.Random(stream(seed, "opponents"))
    labels = ("Strategic", "SLD_v3", "QB_v3", "HHE_v3")
    policies = {actor: policy}
    for seat in range(4):
        if seat != actor:
            label = rng.choice(labels)
            policies[seat] = (
                StrategicHeuristicBot() if label == "Strategic" else expert_bot_for_label(label)
            )
    env.step(action)
    count = 0
    while not env.done:
        if time.perf_counter() >= cutoff:
            raise BudgetExpired
        who = env.agent_selection
        if env.state is None or env.state.pending_decision is None:
            raise ValueError("simulation missing decision")
        move = policies[who].act(env.observe(who), env.state.pending_decision, env.action_mask(who))
        env.step(move)
        count += 1
        if count >= 100000:
            raise ValueError("simulation action bound exceeded")
    rank = 1
    for group in env.ranking_groups:
        if actor in group:
            return rank
        rank += len(group)
    raise ValueError("focal absent from ranking")


def _choose(
    context: SearchContext,
    observation: dict[str, Any],
    policy: Any,
    seed: int,
    budget: SearchBudget = DEFAULT_BUDGET,
    *,
    replay_batches: int | None = None,
    started: float | None = None,
) -> SearchDecision:
    start = time.perf_counter() if started is None else started
    budget.validate()
    if replay_batches is not None and not 0 <= replay_batches <= budget.batches:
        raise ValueError("invalid replay batch count")
    cutoff = math.inf if replay_batches is not None else start + budget.seconds - 0.5
    scores = logits(policy, observation)
    options = candidates(context, scores, seed)
    original = min(options, key=lambda i: (-scores[i], i))
    totals = [0] * len(options)
    complete = 0
    maximum = budget.batches if replay_batches is None else replay_batches
    for batch in range(maximum):
        if time.perf_counter() >= cutoff:
            break
        order = list(range(len(options)))
        random.Random(stream(seed, batch, "evaluation-order")).shuffle(order)
        values = [0] * len(options)
        try:
            for k in order:
                values[k] = rollout(
                    context, options[k], policy, stream(seed, batch, "batch"), cutoff
                )
        except BudgetExpired:
            break
        totals = [a + b for a, b in zip(totals, values, strict=True)]
        complete += 1
    selected = (
        original
        if complete < 2
        else min(options, key=lambda i: (totals[options.index(i)], i != original, -scores[i], i))
    )
    return SearchDecision(
        selected,
        original,
        options,
        tuple(totals),
        complete,
        time.perf_counter() - start,
        "INSUFFICIENT_COMPLETE_BATCHES" if complete < 2 else None,
        str(seed),
    )


def choose(
    context: SearchContext,
    observation: dict[str, Any],
    policy: Any,
    seed: int,
    budget: SearchBudget = DEFAULT_BUDGET,
    *,
    replay_batches: int | None = None,
    started: float | None = None,
) -> SearchDecision:
    """Independent deadline kills the owning worker if cooperative return fails."""
    budget.validate()
    begin = time.perf_counter() if started is None else started
    timer = None
    if replay_batches is None:
        timer = threading.Timer(
            max(0.001, budget.seconds - (time.perf_counter() - begin)), lambda: os._exit(125)
        )
        timer.daemon = True
        timer.start()
    try:
        return _choose(
            context, observation, policy, seed, budget, replay_batches=replay_batches, started=begin
        )
    finally:
        if timer is not None:
            timer.cancel()
