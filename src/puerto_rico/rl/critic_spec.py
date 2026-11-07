"""Approved, fixed old-P critic experiment; no execution at import."""

import math
from typing import Any

from scripts.critic_binding import bind

from puerto_rico.rl import generalist_spec as original
from puerto_rico.rl.rewards import terminal_rank

TASK = "EXPERT_POOL_CRITIC_SEPARATION_01"
WINDOW = "CRITIC_20261107_20261109_0830"
CONTRACT = "critic-separation-training-v1"
ARMS = ("S", "D")
UPDATES = 128
E, M, P = original.E, original.M, original.P
TEMPLATE, FAMILIES = original.TEMPLATE, original.FAMILIES


def kind(arm: str) -> str:
    if arm not in ARMS:
        raise ValueError("unregistered critic arm")
    return "A"


def critic(arm: str) -> dict[str, Any]:
    kind(arm)
    return dict(
        version=CONTRACT,
        critic_layout="shared" if arm == "S" else "independent",
        gamma=1.0,
        gae_lambda=0.95,
        reward_id="rank",
        margin_coefficient=0.0,
        margin_scale=20.0,
    )


def reward(arm: str, groups: Any, scores: Any, seat: int) -> float:
    value = terminal_rank(groups, seat)
    config = critic(arm)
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


def pool(
    arm: str, completed: int, snapshots: Any, s: int | None = None, domain: str | None = None
) -> dict[str, Any]:
    """This experiment never admits own snapshots, including the arm named S."""
    kind(arm)
    if not 0 <= completed <= UPDATES or s is not None and s not in range(3):
        raise ValueError("invalid frozen-pool cursor")
    return dict(current=None, history=[], version=0)


combinations = _reference.combinations
scenarios = _reference.scenarios
evaluation = _reference.evaluation


def midpoint(table: str) -> tuple[int, ...]:
    if table not in ("D1", "D2", "D3", "D7"):
        raise ValueError("unregistered midpoint table")
    return (0, 1, 2, 3)
