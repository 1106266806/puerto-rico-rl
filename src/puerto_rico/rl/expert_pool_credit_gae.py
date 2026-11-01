"""Terminal-aware, per-transition credit clock; the old scalar path remains exact."""

from __future__ import annotations

from typing import Any

import numpy as np


def compute_gae(
    rewards: Any,
    values: Any,
    dones: Any,
    last_value: Any,
    gamma: Any = 0.99,
    gae_lambda: Any = 0.95,
) -> tuple[np.ndarray, np.ndarray]:
    reward = np.asarray(rewards, dtype=np.float32)
    value = np.asarray(values, dtype=np.float32)
    done = np.asarray(dones, dtype=np.bool_)
    if reward.shape != value.shape or reward.shape != done.shape or reward.ndim not in (1, 2):
        raise ValueError("credit GAE layout mismatch")
    if np.ndim(gamma) == 0 and np.ndim(gae_lambda) == 0:
        from puerto_rico.rl.ppo import compute_gae as original

        return original(reward, value, done, last_value, float(gamma), float(gae_lambda))
    g, l = np.asarray(gamma, dtype=np.float32), np.asarray(gae_lambda, dtype=np.float32)
    if g.shape != reward.shape or l.shape != reward.shape:
        raise ValueError("credit clock shape mismatch")
    if not (
        np.isfinite(g).all()
        and np.isfinite(l).all()
        and ((g > 0) & (g <= 1)).all()
        and ((l > 0) & (l <= 1)).all()
    ):
        raise ValueError("invalid credit clock")
    last = np.asarray(last_value, dtype=np.float32)
    running = np.zeros_like(last, dtype=np.float32)
    advantages = np.zeros_like(reward)
    for i in range(len(reward) - 1, -1, -1):
        following = last if i == len(reward) - 1 else value[i + 1]
        active = 1.0 - done[i].astype(np.float32)
        delta = reward[i] + g[i] * following * active - value[i]
        running = delta + g[i] * l[i] * active * running
        advantages[i] = running
    return advantages, advantages + value
