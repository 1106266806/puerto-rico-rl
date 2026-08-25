"""Measure RL observation/mask/encoding throughput separately from core speed."""

from __future__ import annotations

import argparse
import time

import numpy as np

from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import encode_policy_observation


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=20)
    args = parser.parse_args()
    if args.games <= 0:
        raise SystemExit("--games must be positive")
    env_steps = 0
    encoding_seconds = 0.0
    mask_seconds = 0.0
    episode_lengths: list[int] = []
    started = time.perf_counter()
    for seed in range(args.games):
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        decisions = 0
        while not env.done:
            actor = env.agent_selection
            observation = env.observe(actor)
            mask_start = time.perf_counter()
            mask = env.action_mask(actor)
            mask_seconds += time.perf_counter() - mask_start
            encode_start = time.perf_counter()
            encoded = encode_policy_observation(observation)
            encoding_seconds += time.perf_counter() - encode_start
            if encoded.dtype != np.float32 or not any(mask):
                raise RuntimeError("RL benchmark saw an invalid observation or empty mask")
            action_id = next(index for index, legal in enumerate(mask) if legal)
            env.step(action_id)
            env_steps += 1
            decisions += 1
        episode_lengths.append(decisions)
    elapsed = max(time.perf_counter() - started, 1e-9)
    print(f"games={args.games}")
    print(f"rl_env_steps={env_steps}")
    print(f"rl_env_steps_per_second={env_steps / elapsed:.2f}")
    print(f"episodes_per_second={args.games / elapsed:.2f}")
    print(f"mean_rl_steps_per_game={float(np.mean(episode_lengths)):.2f}")
    print(f"observation_encoding_seconds={encoding_seconds:.6f}")
    print(f"mask_generation_seconds={mask_seconds:.6f}")
    print("core_decisions_per_second=report separately with scripts/benchmark_env.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
