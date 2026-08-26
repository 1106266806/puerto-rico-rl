"""Stage D opponent-curriculum rollout and promotion-gate primitives.

This module keeps curriculum mechanics outside the core game engine.  A lane
contains one PPO-controlled seat and three independently constructed frozen
opponents.  The scheduler rotates the learner seat and the relative opponent
assignment deterministically, so a resumed run only needs the checkpoint's
episode cursor to continue the same curriculum namespace.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Any, Literal

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.model import GameConfig
from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, policy_input_size, require_torch
from puerto_rico.rl.ppo_runner import _policy_steps, terminal_reward
from puerto_rico.rl.vector_env import VectorPuertoRicoEnv

StageDToken = Literal["R", "S", "A", "B", "C"]
_TOKENS: frozenset[str] = frozenset({"R", "S", "A", "B", "C"})


@dataclass(frozen=True, slots=True)
class OpponentComposition:
    """Three frozen opponent tokens used by one PPO training episode."""

    tokens: tuple[StageDToken, ...]

    def __post_init__(self) -> None:
        if len(self.tokens) != 3:
            raise ValueError("a four-player curriculum composition needs three opponents")
        if any(token not in _TOKENS for token in self.tokens):
            raise ValueError(f"unknown Stage D opponent token in {self.tokens!r}")

    @property
    def name(self) -> str:
        """Return a stable human-readable composition key."""

        return "+".join(self.tokens)


def unique_permutations(tokens: Sequence[StageDToken]) -> tuple[tuple[StageDToken, ...], ...]:
    """Return deterministic unique permutations for duplicate opponent types."""

    return tuple(sorted({tuple(item) for item in permutations(tokens)}))


@dataclass(frozen=True, slots=True)
class EpisodeAssignment:
    """Canonical seat assignment for one training episode."""

    episode_id: int
    ppo_seat: int
    composition: OpponentComposition
    opponents_by_seat: tuple[StageDToken | None, ...]

    def __post_init__(self) -> None:
        if len(self.opponents_by_seat) != 4:
            raise ValueError("an episode assignment must contain four seats")
        if self.opponents_by_seat[self.ppo_seat] is not None:
            raise ValueError("the PPO seat cannot also have a frozen opponent")
        fixed = tuple(token for token in self.opponents_by_seat if token is not None)
        if sorted(fixed) != sorted(self.composition.tokens):
            raise ValueError("episode assignment does not preserve its composition")


class CurriculumScheduler:
    """Deterministically rotate learner seats and opponent assignments."""

    def __init__(self, compositions: Sequence[OpponentComposition]) -> None:
        if not compositions:
            raise ValueError("at least one curriculum composition is required")
        self.compositions = tuple(compositions)
        self._permutations = tuple(unique_permutations(item.tokens) for item in self.compositions)

    def assignment(self, episode_id: int) -> EpisodeAssignment:
        """Return the reproducible assignment for an episode cursor."""

        if episode_id < 0:
            raise ValueError("episode_id must be non-negative")
        composition_index = episode_id % len(self.compositions)
        composition = self.compositions[composition_index]
        ppo_seat = episode_id % 4
        permutation_index = (episode_id // len(self.compositions)) % len(
            self._permutations[composition_index]
        )
        opponents: list[StageDToken | None] = [None, None, None, None]
        remaining_seats = tuple(seat for seat in range(4) if seat != ppo_seat)
        for seat, token in zip(
            remaining_seats,
            self._permutations[composition_index][permutation_index],
            strict=True,
        ):
            opponents[seat] = token
        return EpisodeAssignment(
            episode_id=episode_id,
            ppo_seat=ppo_seat,
            composition=composition,
            opponents_by_seat=tuple(opponents),
        )


@dataclass(slots=True)
class CurriculumLane:
    """One vector lane with a policy for each non-PPO seat."""

    env: Any
    opponents: dict[int, Policy]
    episode_id: int = 0
    ppo_seat: int = 0
    composition: str = ""


def _advance_fixed_opponents(lane: CurriculumLane) -> None:
    """Advance fixed policies until the PPO seat acts or the game ends."""

    while not lane.env.done and lane.env.agent_selection != lane.ppo_seat:
        actor = lane.env.agent_selection
        decision = lane.env.state.pending_decision
        if decision is None:
            raise RuntimeError("curriculum lane has no pending opponent decision")
        opponent = lane.opponents.get(actor)
        if opponent is None:
            raise RuntimeError(f"curriculum lane has no policy for opponent seat {actor}")
        mask = lane.env.action_mask(actor)
        if not any(mask):
            raise RuntimeError("curriculum opponent encountered an empty action mask")
        action = opponent.act(lane.env.observe(actor), decision, mask)
        if not 0 <= action < len(mask) or not mask[action]:
            raise RuntimeError("curriculum opponent returned an illegal action")
        lane.env.step(action)


def _empty_distribution_record() -> dict[str, Any]:
    return {
        "episode_count": 0,
        "sample_count": 0,
        "learner_seats": {str(seat): 0 for seat in range(4)},
        "opponent_seats": {
            token: {str(seat): 0 for seat in range(4)} for token in sorted(_TOKENS)
        },
    }


class CurriculumPPORollout:
    """Collect PPO rollouts against a deterministic opponent curriculum."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        compositions: Sequence[OpponentComposition],
        frozen_policies: Mapping[str, Policy],
        *,
        game_config: GameConfig | None = None,
        episode_start: int = 0,
        training_seed_base: int = 700_000,
        training_seed_stride: int = 1_000_003,
    ) -> None:
        if episode_start < 0:
            raise ValueError("episode_start must be non-negative")
        if training_seed_base < 0 or training_seed_stride <= 0:
            raise ValueError("training seed base/stride are invalid")
        required = {
            token
            for item in compositions
            for token in item.tokens
            if token in {"A", "B", "C"}
        }
        missing = sorted(required - set(frozen_policies))
        if missing:
            raise ValueError(f"missing frozen policies for curriculum tokens: {missing}")
        self.model = model
        self.config = config
        self.scheduler = CurriculumScheduler(compositions)
        self.frozen_policies = dict(frozen_policies)
        self.training_seed_base = training_seed_base
        self.training_seed_stride = training_seed_stride
        self.vector_env = VectorPuertoRicoEnv(config.num_envs, game_config or GameConfig())
        self.lanes = [
            CurriculumLane(env=env, opponents={}) for env in self.vector_env.envs
        ]
        self._next_episode_id = episode_start
        self.episodes_started = 0
        self.episodes_completed = 0
        self.episode_returns: list[float] = []
        self.episode_lengths: list[int] = []
        self._episode_assignments: dict[int, EpisodeAssignment] = {}
        self._distribution: dict[str, dict[str, Any]] = defaultdict(_empty_distribution_record)
        self._total_samples = 0
        self._initialized = False
        self.health = {
            "nan_count": 0,
            "inf_count": 0,
            "illegal_actions": 0,
            "empty_mask_failures": 0,
        }

    @property
    def next_episode_id(self) -> int:
        """Return the next episode cursor for checkpoint persistence."""

        return self._next_episode_id

    def _make_opponent(self, token: StageDToken, episode_id: int, seat: int) -> Policy:
        if token == "R":
            seed = (
                self.training_seed_base
                + self.training_seed_stride * episode_id
                + 1_009 * seat
            )
            return RandomBot(seed=seed)
        if token == "S":
            return StrategicHeuristicBot()
        return self.frozen_policies[token]

    def _start_lane(self, lane: CurriculumLane) -> None:
        episode_id = self._next_episode_id
        self._next_episode_id += 1
        assignment = self.scheduler.assignment(episode_id)
        lane.episode_id = episode_id
        lane.ppo_seat = assignment.ppo_seat
        lane.composition = assignment.composition.name
        lane.opponents = {
            seat: self._make_opponent(token, episode_id, seat)
            for seat, token in enumerate(assignment.opponents_by_seat)
            if token is not None
        }
        self._episode_assignments[episode_id] = assignment
        record = self._distribution[assignment.composition.name]
        record["episode_count"] += 1
        record["learner_seats"][str(assignment.ppo_seat)] += 1
        for seat, token in enumerate(assignment.opponents_by_seat):
            if token is not None:
                record["opponent_seats"][token][str(seat)] += 1
        self.episodes_started += 1
        seed = self.training_seed_base + self.training_seed_stride * episode_id
        lane.env.reset(seed=seed)
        _advance_fixed_opponents(lane)

    def _validate_policy_inputs(self) -> None:
        for lane in self.lanes:
            mask = lane.env.action_mask(lane.ppo_seat)
            if not any(mask):
                self.health["empty_mask_failures"] += 1
                raise RuntimeError("PPO encountered an empty action mask")

    def _record_samples(self, buffer: RolloutBuffer) -> None:
        batch = buffer.flattened()
        for episode_id in batch["episode_ids"].tolist():
            assignment = self._episode_assignments.get(int(episode_id))
            if assignment is None:
                raise RuntimeError(f"missing curriculum assignment for episode {episode_id}")
            self._distribution[assignment.composition.name]["sample_count"] += 1
            self._total_samples += 1

    def distribution_snapshot(self) -> dict[str, Any]:
        """Return JSON-safe opponent distribution accounting."""

        result: dict[str, Any] = {}
        for name, raw in sorted(self._distribution.items()):
            record: dict[str, Any] = {
                "episode_count": int(raw["episode_count"]),
                "sample_count": int(raw["sample_count"]),
                "learner_seats": dict(raw["learner_seats"]),
                "opponent_seats": {
                    token: dict(seats) for token, seats in raw["opponent_seats"].items()
                },
            }
            sample_count = int(record["sample_count"])
            record["percentage_training"] = (
                sample_count / self._total_samples if self._total_samples else 0.0
            )
            result[name] = record
        return {
            "total_samples": self._total_samples,
            "compositions": result,
        }

    def collect(self, steps: int | None = None) -> tuple[RolloutBuffer, dict[str, Any]]:
        """Collect one bounded rollout and return health/distribution statistics."""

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
        if not self._initialized:
            for lane in self.lanes:
                self._start_lane(lane)
            self._initialized = True
        completed_before = self.episodes_completed
        returns_before = len(self.episode_returns)
        lengths_before = len(self.episode_lengths)
        start = __import__("time").perf_counter()
        for step_index in range(steps_to_collect):
            for lane in self.lanes:
                if lane.env.done:
                    self._start_lane(lane)
                _advance_fixed_opponents(lane)
            self._validate_policy_inputs()
            try:
                policy_rows = _policy_steps(
                    self.model,
                    tuple(lane.env for lane in self.lanes),
                    tuple(lane.ppo_seat for lane in self.lanes),
                    device,
                    deterministic=False,
                )
            except ValueError as error:
                message = str(error)
                if "NaN" in message or "Inf" in message:
                    self.health["nan_count"] += 1
                raise
            for env_index, (lane, policy_row) in enumerate(
                zip(self.lanes, policy_rows, strict=True)
            ):
                action, log_prob, value, encoded, mask = policy_row
                if not 0 <= action < len(mask) or not mask[action]:
                    self.health["illegal_actions"] += 1
                    raise RuntimeError("PPO sampled an illegal action")
                lane.env.step(action)
                _advance_fixed_opponents(lane)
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
                raise RuntimeError("curriculum rollout did not populate every lane")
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
        if not np.isfinite(last_values).all():
            self.health["nan_count"] += 1
            raise FloatingPointError("curriculum last values contain NaN or Inf")
        buffer.finish(last_values, self.config.gamma, self.config.gae_lambda)
        self._record_samples(buffer)
        elapsed = max(__import__("time").perf_counter() - start, 1e-9)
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
            "opponent_distribution": self.distribution_snapshot(),
            "health": dict(self.health),
        }


def _agent(summary: Mapping[str, Any], group: str = "D") -> Mapping[str, Any]:
    agents = summary.get("agents")
    if not isinstance(agents, Mapping) or group not in agents:
        raise ValueError(f"evaluation summary has no group {group!r}")
    value = agents[group]
    if not isinstance(value, Mapping):
        raise ValueError(f"evaluation summary group {group!r} is malformed")
    return value


def _summary(value: Mapping[str, Any]) -> Mapping[str, Any]:
    """Accept either a raw summary or an evaluator result wrapper."""

    nested = value.get("summary")
    return nested if isinstance(nested, Mapping) else value


def _seat_range(summary: Mapping[str, Any], field: str) -> float:
    per_seat = summary.get("per_seat")
    if not isinstance(per_seat, Mapping) or "D" not in per_seat:
        raise ValueError("evaluation summary has no learner seat metrics")
    learner = per_seat["D"]
    if not isinstance(learner, Mapping):
        raise ValueError("learner seat metrics are malformed")
    values = [float(item[field]) for item in learner.values() if isinstance(item, Mapping)]
    if len(values) != 4:
        raise ValueError("promotion gate requires four learner seats")
    return max(values) - min(values)


def evaluate_promotion_gate(
    phase: str,
    protocol_results: Mapping[str, Mapping[str, Any]],
    *,
    health: Mapping[str, int],
    deterministic_pass: bool,
    recovery_pass: bool,
    strategic_first_delta: float = 0.002,
    strategic_rank_improvement: float = 0.03,
    strategic_margin_delta: float = 0.5,
    required_strategic_metrics: int = 2,
    random_retention_drop: float = 0.15,
    max_seat_rank_range: float = 1.0,
) -> dict[str, Any]:
    """Apply an explicit, reproducible phase promotion gate."""

    strategic_protocols: tuple[str, ...]
    if phase == "phase1":
        strategic_protocols = ("D+SRR",)
    elif phase == "phase2":
        strategic_protocols = ("D+SSR", "D+SSS")
    else:
        strategic_protocols = ("D+SAB", "D+SAC", "D+SBC")
    random_result = protocol_results.get("D+RRR")
    if random_result is None:
        raise ValueError("promotion gate requires D+RRR")
    strategic_results = [protocol_results.get(key) for key in strategic_protocols]
    if any(result is None for result in strategic_results):
        raise ValueError(f"promotion gate requires protocols {strategic_protocols}")
    random_result = random_result
    random_learner = _agent(_summary(random_result["learner"]))
    random_baseline = _agent(_summary(random_result["baseline"]))
    random_delta = {
        "first_place_rate": float(random_learner["first_place_rate"])
        - float(random_baseline["first_place_rate"]),
        "average_rank": float(random_learner["average_rank"])
        - float(random_baseline["average_rank"]),
        "average_score_margin": float(random_learner["average_score_margin"])
        - float(random_baseline["average_score_margin"]),
    }
    strategic_details: dict[str, Any] = {}
    strategic_passes: list[bool] = []
    for key, result in zip(strategic_protocols, strategic_results, strict=True):
        assert result is not None
        learner = _agent(_summary(result["learner"]))
        baseline = _agent(_summary(result["baseline"]))
        delta = {
            "first_place_rate": float(learner["first_place_rate"])
            - float(baseline["first_place_rate"]),
            "average_rank_improvement": float(baseline["average_rank"])
            - float(learner["average_rank"]),
            "average_score_margin_delta": float(learner["average_score_margin"])
            - float(baseline["average_score_margin"]),
        }
        metric_passes = {
            "first_place": delta["first_place_rate"] >= strategic_first_delta,
            "average_rank": delta["average_rank_improvement"] >= strategic_rank_improvement,
            "score_margin": delta["average_score_margin_delta"] >= strategic_margin_delta,
        }
        strategic_details[key] = {"delta": delta, "metric_passes": metric_passes}
        strategic_passes.append(sum(metric_passes.values()) >= required_strategic_metrics)
    random_retention_pass = (
        float(random_learner["first_place_rate"])
        >= float(random_baseline["first_place_rate"]) - random_retention_drop
    )
    seat_rank_ranges = {
        key: _seat_range(_summary(result["learner"]), "average_rank")
        for key, result in [("D+RRR", random_result)]
        + list(zip(strategic_protocols, strategic_results, strict=True))
        if result is not None
    }
    seat_stability_pass = all(
        value <= max_seat_rank_range for value in seat_rank_ranges.values()
    )
    health_pass = all(int(health.get(field, 0)) == 0 for field in (
        "nan_count",
        "inf_count",
        "illegal_actions",
        "empty_mask_failures",
    ))
    checks = {
        "strategic_improvement": all(strategic_passes),
        "random_retention": random_retention_pass,
        "seat_stability": seat_stability_pass,
        "health": health_pass,
        "deterministic_evaluation": deterministic_pass,
        "checkpoint_recovery": recovery_pass,
    }
    passed = all(checks.values())
    return {
        "phase": phase,
        "status": "PASS" if passed else "DO NOT PROMOTE",
        "checks": checks,
        "random_delta": random_delta,
        "strategic": strategic_details,
        "seat_rank_ranges": seat_rank_ranges,
        "health": dict(health),
        "thresholds": {
            "strategic_first_delta": strategic_first_delta,
            "strategic_rank_improvement": strategic_rank_improvement,
            "strategic_margin_delta": strategic_margin_delta,
            "required_strategic_metrics": required_strategic_metrics,
            "random_retention_drop": random_retention_drop,
            "max_seat_rank_range": max_seat_rank_range,
        },
    }


__all__ = [
    "CurriculumPPORollout",
    "CurriculumScheduler",
    "EpisodeAssignment",
    "OpponentComposition",
    "evaluate_promotion_gate",
    "unique_permutations",
]
