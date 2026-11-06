"""Approved, fixed old-P objective experiment; no execution at import."""

import math
from typing import Any

from scripts.objective_binding import bind

from puerto_rico.rl import generalist_spec as original
from puerto_rico.rl.rewards import terminal_rank

TASK = "EXPERT_POOL_OBJECTIVE_REFINEMENT_01"
WINDOW = "OBJECTIVE_20261106_20261109_0830"
CONTRACT = "objective-refinement-training-v1"
ARMS = ("A", "B", "C")
UPDATES = 128
E, M, P = original.E, original.M, original.P
TEMPLATE, FAMILIES = original.TEMPLATE, original.FAMILIES


def kind(arm: str) -> str:
    if arm not in ARMS:
        raise ValueError("unregistered objective arm")
    return "A"


def objective(arm: str) -> dict[str, Any]:
    kind(arm)
    return dict(
        version=CONTRACT,
        gamma=0.99 if arm == "A" else 1.0,
        gae_lambda=0.95,
        reward_id="rank" if arm != "C" else "rank_margin",
        margin_coefficient=0.1 if arm == "C" else 0.0,
        margin_scale=20.0,
    )


def reward(arm: str, groups: Any, scores: Any, seat: int) -> float:
    value = terminal_rank(groups, seat)
    config = objective(arm)
    if config["margin_coefficient"]:
        other = [v for k, v in scores.items() if int(k) != seat]
        own = scores.get(seat, scores.get(str(seat)))
        if own is None or len(other) != 3:
            raise ValueError("four final scores required")
        value += config["margin_coefficient"] * math.tanh((own - sum(other) / 3) / 20)
    return float(value)


_reference = bind(
    original, TASK=TASK, WINDOW=WINDOW, CONTRACT=CONTRACT, ARMS=ARMS, UPDATES=UPDATES, kind=kind
)
seed = _reference.seed
fixed = _reference.fixed
episode = _reference.episode
pool = _reference.pool
combinations = _reference.combinations
scenarios = _reference.scenarios
evaluation = _reference.evaluation


def midpoint(table: str) -> tuple[int, ...]:
    if table not in ("D1", "D2", "D3", "D7"):
        raise ValueError("unregistered midpoint table")
    return (0, 8, 16, 24) if table == "D2" else (0, 2, 4, 6)
