"""Small dependency-free batch wrapper for parallel Puerto Rico episodes."""

from collections.abc import Sequence
from typing import Any

from puerto_rico.core.model import GameConfig
from puerto_rico.rl.env import PuertoRicoEnv


class VectorPuertoRicoEnv:
    """Run several independent ``PuertoRicoEnv`` instances side by side.

    This intentionally exposes plain Python lists and tuples rather than a
    framework-specific tensor API. A finished lane accepts ``None`` in
    ``step`` and returns its terminal observation unchanged.
    """

    def __init__(self, num_envs: int, config: GameConfig | None = None) -> None:
        if num_envs <= 0:
            raise ValueError("num_envs must be positive")
        self.envs = [PuertoRicoEnv(config=config) for _ in range(num_envs)]

    @property
    def num_envs(self) -> int:
        return len(self.envs)

    def reset(
        self, seeds: Sequence[int | None] | None = None
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if seeds is None:
            seeds = [None] * self.num_envs
        if len(seeds) != self.num_envs:
            raise ValueError("seeds must contain one entry per environment")
        results = [env.reset(seed=seed) for env, seed in zip(self.envs, seeds, strict=True)]
        observations, infos = zip(*results, strict=True)
        return list(observations), list(infos)

    def action_masks(self) -> tuple[tuple[bool, ...], ...]:
        return tuple(env.action_mask() for env in self.envs)

    def step(
        self, action_ids: Sequence[int | None]
    ) -> tuple[
        list[dict[str, Any]],
        list[float],
        list[bool],
        list[bool],
        list[dict[str, Any]],
    ]:
        if len(action_ids) != self.num_envs:
            raise ValueError("action_ids must contain one entry per environment")

        observations: list[dict[str, Any]] = []
        rewards: list[float] = []
        terminated: list[bool] = []
        truncated: list[bool] = []
        infos: list[dict[str, Any]] = []
        for env, action_id in zip(self.envs, action_ids, strict=True):
            if env.done:
                if action_id is not None:
                    raise ValueError("finished environments require action_id=None")
                observations.append(env.observe(0))
                rewards.append(0.0)
                terminated.append(env.terminated)
                truncated.append(env.truncated)
                infos.append({"already_done": True, "replay_id": env.replay_id})
                continue
            if action_id is None:
                raise ValueError("active environments require an integer action id")
            observation, reward, is_terminated, is_truncated, info = env.step(action_id)
            observations.append(observation)
            rewards.append(reward)
            terminated.append(is_terminated)
            truncated.append(is_truncated)
            infos.append(info)
        return observations, rewards, terminated, truncated, infos
