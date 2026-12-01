"""Headless vector rollout and fixed-opponent evaluation for Shared PPO."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.bots.heuristic_bot import HeuristicBot
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.model import GameConfig
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import (
    PPOConfig,
    RolloutBuffer,
    encode_policy_observation,
    policy_input_size,
    require_torch,
)
from puerto_rico.rl.rewards import terminal_rank, terminal_score_margin, winner_only
from puerto_rico.rl.vector_env import VectorPuertoRicoEnv

OpponentKind = Literal["random", "heuristic", "strategic"]


@dataclass(slots=True)
class Lane:
    env: PuertoRicoEnv
    opponent: Policy
    episode_id: int = 0
    ppo_seat: int = 0


def terminal_reward(env: PuertoRicoEnv, player_id: int, reward_type: str) -> float:
    """Read a terminal reward without adding shaping to the core."""

    if reward_type == "winner_only":
        return winner_only(env.final_scores, player_id, env.ranking_groups)
    if reward_type == "terminal_rank":
        return terminal_rank(env.ranking_groups, player_id)
    if reward_type == "terminal_score_margin":
        return terminal_score_margin(env.final_scores, player_id)
    raise ValueError(f"unknown reward type {reward_type!r}")


def _policy_step(
    model: Any,
    env: PuertoRicoEnv,
    player_id: int,
    device: Any,
    deterministic: bool,
    *,
    observation_encoder: Callable[
        [Mapping[str, Any]], np.ndarray[Any, Any]
    ] = encode_policy_observation,
) -> tuple[int, float, float, np.ndarray[Any, Any], tuple[bool, ...]]:
    """Run one masked actor/value inference for the current PPO actor."""

    return _policy_steps(
        model,
        (env,),
        (player_id,),
        device,
        deterministic,
        observation_encoder=observation_encoder,
    )[0]


def _policy_steps(
    model: Any,
    envs: Sequence[PuertoRicoEnv],
    player_ids: Sequence[int],
    device: Any,
    deterministic: bool,
    *,
    observation_encoder: Callable[
        [Mapping[str, Any]], np.ndarray[Any, Any]
    ] = encode_policy_observation,
    batch_observation_encoder: Callable[[Sequence[Mapping[str, Any]]], np.ndarray[Any, Any]]
    | None = None,
) -> list[tuple[int, float, float, np.ndarray[Any, Any], tuple[bool, ...]]]:
    """Run masked actor/value inference for several independent lanes at once."""

    if len(envs) != len(player_ids):
        raise ValueError("policy environments and player ids must have equal lengths")
    if not envs:
        return []
    t = require_torch()
    observations = [env.observe(player_id) for env, player_id in zip(envs, player_ids, strict=True)]
    encoded_batch = (
        np.asarray(batch_observation_encoder(observations), dtype=np.float32)
        if batch_observation_encoder is not None
        else np.stack(
            [observation_encoder(observation) for observation in observations],
            axis=0,
        )
    )
    if encoded_batch.ndim != 2 or encoded_batch.shape[0] != len(envs):
        raise ValueError("policy observation encoder returned an invalid batch shape")
    if not np.isfinite(encoded_batch).all():
        raise ValueError("encoded policy observation contains NaN or Inf")
    mask_batch = np.asarray(
        [env.action_mask(player_id) for env, player_id in zip(envs, player_ids, strict=True)],
        dtype=np.bool_,
    )
    with t.no_grad():
        tensor = t.as_tensor(encoded_batch, dtype=t.float32, device=device)
        logits, value = model(tensor)
        from puerto_rico.rl.ppo import select_masked_action

        action, log_prob, _ = select_masked_action(
            logits,
            t.as_tensor(mask_batch, dtype=t.bool, device=device),
            deterministic=deterministic,
        )
    return [
        (
            int(action[index].item()),
            float(log_prob[index].item()),
            float(value[index].item()),
            encoded_batch[index],
            tuple(bool(item) for item in mask_batch[index]),
        )
        for index in range(len(envs))
    ]


def _make_opponent(kind: OpponentKind, seed: int) -> Policy:
    """Construct a deterministic fixed opponent for one evaluation game."""

    if kind == "random":
        return RandomBot(seed=seed)
    if kind == "heuristic":
        return HeuristicBot()
    if kind == "strategic":
        return StrategicHeuristicBot()
    raise ValueError(f"unsupported opponent kind {kind!r}")


def _advance_opponents(lane: Lane) -> None:
    """Let fixed opponents advance until PPO acts or the game ends."""

    while not lane.env.done and lane.env.agent_selection != lane.ppo_seat:
        actor = lane.env.agent_selection
        decision = lane.env.state.pending_decision  # type: ignore[union-attr]
        if decision is None:
            raise RuntimeError("active environment has no decision for an opponent")
        mask = lane.env.action_mask(actor)
        action = lane.opponent.act(lane.env.observe(actor), decision, mask)
        lane.env.step(action)


class SharedPPORollout:
    """Collect one fixed-length vectorized rollout with one PPO seat per game."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        game_config: GameConfig | None = None,
        episode_start: int = 0,
        *,
        semantic_gae: bool = False,
    ) -> None:
        if episode_start < 0:
            raise ValueError("episode_start must be non-negative")
        self.model = model
        self.config = config
        self.semantic_gae = semantic_gae
        self.game_config = game_config or GameConfig()
        self.vector_env = VectorPuertoRicoEnv(config.num_envs, self.game_config)
        self.lanes = [
            Lane(
                env=env,
                opponent=RandomBot(config.seed + episode_start * 10007 + index * 1009),
            )
            for index, env in enumerate(self.vector_env.envs)
        ]
        self._next_episode_id = episode_start
        self.episodes_started = 0
        self.episodes_completed = 0
        self.episode_returns: list[float] = []
        self.episode_lengths: list[int] = []
        self._initialized = False

    @property
    def next_episode_id(self) -> int:
        """Return the next deterministic episode id for checkpoint metadata."""

        return self._next_episode_id

    def _start_lane(self, lane: Lane) -> None:
        episode_id = self._next_episode_id
        self._next_episode_id += 1
        self.episodes_started += 1
        lane.episode_id = episode_id
        lane.ppo_seat = episode_id % 4
        lane.env.reset(seed=self.config.seed + 1_000_003 * episode_id)
        _advance_opponents(lane)

    def collect(self, steps: int | None = None) -> tuple[RolloutBuffer, dict[str, Any]]:
        """Collect a bounded number of PPO decisions in every lane.

        A shorter final collection lets the training script land exactly on
        Stage C milestones without changing the fixed action or observation
        contracts.
        """

        t = require_torch()
        device = t.device(self.config.device)
        steps_to_collect = self.config.rollout_steps if steps is None else steps
        if not 0 < steps_to_collect <= self.config.rollout_steps:
            raise ValueError("steps must be between 1 and rollout_steps")
        buffer = RolloutBuffer(
            steps_to_collect,
            self.config.num_envs,
            policy_input_size(),
            self.lanes[0].env.codec.action_space_size,
        )
        semantic_commits = (
            np.zeros((steps_to_collect, self.config.num_envs), dtype=np.bool_)
            if self.semantic_gae
            else None
        )
        if not self._initialized:
            for lane in self.lanes:
                self._start_lane(lane)
            self._initialized = True
        completed_before = self.episodes_completed
        returns_before = len(self.episode_returns)
        lengths_before = len(self.episode_lengths)
        start = time.perf_counter()
        for step_index in range(steps_to_collect):
            for _env_index, lane in enumerate(self.lanes):
                if lane.env.done or lane.env.agent_selection != lane.ppo_seat:
                    if lane.env.done:
                        self._start_lane(lane)
                    _advance_opponents(lane)
            policy_rows = _policy_steps(
                self.model,
                tuple(lane.env for lane in self.lanes),
                tuple(lane.ppo_seat for lane in self.lanes),
                device,
                deterministic=False,
            )
            for env_index, (lane, policy_row) in enumerate(
                zip(self.lanes, policy_rows, strict=True)
            ):
                action, log_prob, value, encoded, mask = policy_row
                _, _, _, truncated, action_info = lane.env.step(action)
                if semantic_commits is not None:
                    if truncated:
                        raise RuntimeError("semantic GAE requires complete game termination")
                    semantic_commits[step_index, env_index] = not action_info["micro_step"]
                _advance_opponents(lane)
                done = lane.env.done
                reward = (
                    terminal_reward(lane.env, lane.ppo_seat, self.config.reward_type)
                    if done
                    else 0.0
                )
                buffer.add(
                    env_index,
                    encoded,
                    mask,
                    action,
                    log_prob,
                    value,
                    reward,
                    done,
                    lane.episode_id,
                    lane.ppo_seat,
                )
                if done:
                    self.episodes_completed += 1
                    self.episode_returns.append(reward)
                    if lane.env.state is not None:
                        self.episode_lengths.append(len(lane.env.state.semantic_actions))
                    self._start_lane(lane)
            if buffer.index != step_index + 1:
                raise RuntimeError("vector rollout did not populate every lane")
        last_values = np.zeros(self.config.num_envs, dtype=np.float32)
        active_indices = [index for index, lane in enumerate(self.lanes) if not lane.env.done]
        if active_indices:
            rows = _policy_steps(
                self.model,
                tuple(self.lanes[index].env for index in active_indices),
                tuple(self.lanes[index].ppo_seat for index in active_indices),
                device,
                deterministic=False,
            )
            for index, row in zip(active_indices, rows, strict=True):
                last_values[index] = row[2]
        if semantic_commits is None:
            buffer.finish(last_values, self.config.gamma, self.config.gae_lambda)
        else:
            from puerto_rico.rl.expert_pool_credit_gae import compute_gae

            buffer.advantages, buffer.returns = compute_gae(
                buffer.rewards,
                buffer.values,
                buffer.dones,
                last_values,
                gamma=np.where(semantic_commits, self.config.gamma, 1.0),
                gae_lambda=np.where(semantic_commits, self.config.gae_lambda, 1.0),
            )
        elapsed = max(time.perf_counter() - start, 1e-9)
        return buffer, {
            "episodes_completed": self.episodes_completed - completed_before,
            "mean_episode_return": float(np.mean(self.episode_returns[returns_before:]))
            if len(self.episode_returns) > returns_before
            else 0.0,
            "mean_episode_length": float(np.mean(self.episode_lengths[lengths_before:]))
            if len(self.episode_lengths) > lengths_before
            else 0.0,
            "rollout_seconds": elapsed,
            "env_steps_per_second": steps_to_collect * self.config.num_envs / elapsed,
            **(
                {"learner_semantic_commits": int(semantic_commits.sum())}
                if semantic_commits is not None
                else {}
            ),
        }


def _competition_rank(groups: list[list[int]], player_id: int) -> int:
    rank = 1
    for group in groups:
        if player_id in group:
            return rank
        rank += len(group)
    return len(groups) + 1


def evaluate_policy(
    model: Any,
    seeds: tuple[int, ...],
    config: PPOConfig,
    game_config: GameConfig | None = None,
    deterministic: bool = True,
    opponent: OpponentKind = "random",
) -> dict[str, Any]:
    """Evaluate one policy versus a fixed opponent with exact seat rotation."""

    game_config = game_config or GameConfig()
    t = require_torch()
    device = t.device(config.device)
    model.eval()
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        for ppo_seat in range(4):
            lane = Lane(
                env=PuertoRicoEnv(game_config),
                opponent=_make_opponent(opponent, config.seed + seed * 101 + ppo_seat * 17),
                episode_id=seed,
                ppo_seat=ppo_seat,
            )
            lane.env.reset(seed=seed)
            _advance_opponents(lane)
            while not lane.env.done:
                if lane.env.agent_selection == ppo_seat:
                    action, _, _, _, _ = _policy_step(
                        model, lane.env, ppo_seat, device, deterministic
                    )
                else:
                    actor = lane.env.agent_selection
                    decision = lane.env.state.pending_decision  # type: ignore[union-attr]
                    if decision is None:
                        raise RuntimeError("evaluation environment has no decision")
                    action = lane.opponent.act(
                        lane.env.observe(actor), decision, lane.env.action_mask(actor)
                    )
                lane.env.step(action)
            score = lane.env.final_scores[ppo_seat]
            rank = _competition_rank(lane.env.ranking_groups, ppo_seat)
            joint_first = ppo_seat in lane.env.ranking_groups[0]
            rows.append(
                {
                    "seed": seed,
                    "ppo_seat": ppo_seat,
                    "score": score,
                    "rank": rank,
                    "first_place": rank == 1,
                    "joint_first": joint_first,
                    "score_margin": score - max(lane.env.final_scores.values()),
                    "episode_length": len(lane.env.state.semantic_actions),  # type: ignore[union-attr]
                }
            )
    if not rows:
        raise ValueError("evaluation requires at least one seed")
    result: dict[str, Any] = {
        "opponent": opponent,
        "deterministic_policy": deterministic,
        "games": len(rows),
        "first_place_rate": float(np.mean([row["first_place"] for row in rows])),
        "joint_first_rate": float(np.mean([row["joint_first"] for row in rows])),
        "average_rank": float(np.mean([row["rank"] for row in rows])),
        "average_vp": float(np.mean([row["score"] for row in rows])),
        "average_score_margin": float(np.mean([row["score_margin"] for row in rows])),
        "episode_length": float(np.mean([row["episode_length"] for row in rows])),
        "per_seat": {
            str(seat): {
                "games": sum(row["ppo_seat"] == seat for row in rows),
                "first_place_rate": float(
                    np.mean([row["first_place"] for row in rows if row["ppo_seat"] == seat])
                ),
                "joint_first_rate": float(
                    np.mean([row["joint_first"] for row in rows if row["ppo_seat"] == seat])
                ),
                "average_rank": float(
                    np.mean([row["rank"] for row in rows if row["ppo_seat"] == seat])
                ),
                "average_vp": float(
                    np.mean([row["score"] for row in rows if row["ppo_seat"] == seat])
                ),
                "average_score_margin": float(
                    np.mean([row["score_margin"] for row in rows if row["ppo_seat"] == seat])
                ),
            }
            for seat in range(4)
        },
        "rows": rows,
    }
    return result
