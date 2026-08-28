"""Stage E limited self-play and frozen historical-policy primitives.

Stage E deliberately has one live PPO learner.  Every other seat is served by
an immutable bot or a checkpoint from :class:`HistoricalPolicyPool`.  The
pool and the deterministic episode cursor are persisted alongside PPO
checkpoints so a personal-computer restart cannot silently reset the
experiment's opponent history.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations, permutations
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.model import GameConfig
from puerto_rico.rl.ppo import (
    PPOConfig,
    RolloutBuffer,
    policy_input_size,
    require_torch,
    save_checkpoint,
)
from puerto_rico.rl.ppo_runner import _policy_steps, terminal_reward
from puerto_rico.rl.vector_env import VectorPuertoRicoEnv

StageEToken = Literal[
    "R",
    "S",
    "A",
    "B",
    "C",
    "D0",
    "E1",
    "E2",
    "E3",
    "SLD_v2",
    "QB_v2",
    "HHE_v2",
    "SLD_v3",
    "QB_v3",
    "HHE_v3",
]
_TOKENS: frozenset[str] = frozenset(
    {
        "R",
        "S",
        "A",
        "B",
        "C",
        "D0",
        "E1",
        "E2",
        "E3",
        "SLD_v2",
        "QB_v2",
        "HHE_v2",
        "SLD_v3",
        "QB_v3",
        "HHE_v3",
    }
)
_INITIAL_POOL_IDS: frozenset[str] = frozenset({"D0", "A", "B", "C"})


def _as_token(value: str) -> StageEToken:
    if value not in _TOKENS:
        raise ValueError(f"unknown Stage E opponent token {value!r}")
    return cast(StageEToken, value)


def sha256_file(path: str | Path) -> str:
    """Return an uppercase SHA-256 digest for a checkpoint or artifact."""

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


@dataclass(frozen=True, slots=True)
class HistoricalSnapshot:
    """One immutable policy entry in the Stage E historical pool."""

    snapshot_id: str
    checkpoint: str
    config: str
    sha256: str
    global_step: int
    source_commit: str | None
    promotion_metrics: dict[str, Any] = field(default_factory=dict)
    initial: bool = False

    def __post_init__(self) -> None:
        if not self.snapshot_id or not self.checkpoint or not self.config:
            raise ValueError("historical snapshot identity and paths are required")
        if len(self.sha256) != 64 or any(
            char not in "0123456789ABCDEF" for char in self.sha256.upper()
        ):
            raise ValueError("historical snapshot SHA-256 is malformed")
        if self.global_step < 0:
            raise ValueError("historical snapshot global_step must be non-negative")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe registry entry."""

        return {
            "id": self.snapshot_id,
            "checkpoint": self.checkpoint,
            "config": self.config,
            "sha256": self.sha256.upper(),
            "global_step": self.global_step,
            "source_commit": self.source_commit,
            "promotion_metrics": self.promotion_metrics,
            "initial": self.initial,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> HistoricalSnapshot:
        """Parse a validated or user-created registry entry."""

        metrics = payload.get("promotion_metrics", {})
        if not isinstance(metrics, Mapping):
            raise ValueError("historical snapshot promotion_metrics must be an object")
        return cls(
            snapshot_id=str(payload["id"]),
            checkpoint=str(payload["checkpoint"]),
            config=str(payload["config"]),
            sha256=str(payload["sha256"]).upper(),
            global_step=int(payload["global_step"]),
            source_commit=(
                None if payload.get("source_commit") is None else str(payload["source_commit"])
            ),
            promotion_metrics=dict(metrics),
            initial=bool(payload.get("initial", False)),
        )


class HistoricalPolicyPool:
    """Promotion-only registry for frozen PPO snapshots.

    Initial Stage C / Stage D policies are never counted against the Stage E
    promotion budget and are never deleted when a new snapshot is promoted.
    """

    protocol = "stage_e_historical_pool_v1"

    def __init__(
        self,
        snapshots: Sequence[HistoricalSnapshot],
        *,
        max_new_snapshots: int = 2,
        initial_ids: Sequence[str] = tuple(_INITIAL_POOL_IDS),
    ) -> None:
        if max_new_snapshots < 0:
            raise ValueError("max_new_snapshots must be non-negative")
        self.max_new_snapshots = max_new_snapshots
        self._snapshots = list(snapshots)
        self._initial_ids = frozenset(initial_ids)
        ids = [snapshot.snapshot_id for snapshot in self._snapshots]
        if len(ids) != len(set(ids)):
            raise ValueError("historical pool contains duplicate snapshot ids")
        if not self._initial_ids.issubset(set(ids)):
            missing = sorted(self._initial_ids - set(ids))
            raise ValueError(f"historical pool is missing initial snapshots: {missing}")

    @classmethod
    def from_stage_config(cls, stage_config: Mapping[str, Any]) -> HistoricalPolicyPool:
        """Build the immutable A/B/C/D0 registry from Stage E config."""

        candidates = stage_config.get("frozen_candidates")
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
            raise ValueError("Stage E config has no frozen candidate list")
        snapshots: list[HistoricalSnapshot] = []
        starting = stage_config.get("starting_champion")
        if not isinstance(starting, Mapping):
            raise ValueError("Stage E config has no starting champion")
        snapshots.append(
            HistoricalSnapshot(
                snapshot_id="D0",
                checkpoint=str(starting["checkpoint"]),
                config=str(stage_config["base_config"]),
                sha256=str(starting["sha256"]).upper(),
                global_step=int(starting["global_step"]),
                source_commit=None,
                initial=True,
            )
        )
        for candidate in candidates:
            if not isinstance(candidate, Mapping):
                raise ValueError("malformed frozen Stage E candidate")
            snapshot_id = str(candidate["id"])
            if snapshot_id not in {"A", "B", "C"}:
                continue
            snapshots.append(
                HistoricalSnapshot(
                    snapshot_id=snapshot_id,
                    checkpoint=str(candidate["checkpoint"]),
                    config=str(candidate["config"]),
                    sha256=str(candidate.get("sha256", "0" * 64)).upper(),
                    global_step=int(candidate.get("global_step", 0)),
                    source_commit=(
                        None
                        if candidate.get("source_commit") is None
                        else str(candidate["source_commit"])
                    ),
                    initial=True,
                )
            )
        return cls(
            snapshots,
            max_new_snapshots=int(
                stage_config.get("historical_pool", {}).get("max_new_snapshots", 2)
            ),
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> HistoricalPolicyPool:
        """Load a registry and reject an unknown protocol."""

        if payload.get("protocol") != cls.protocol:
            raise ValueError("unsupported Stage E historical-pool protocol")
        raw_snapshots = payload.get("snapshots")
        if not isinstance(raw_snapshots, Sequence) or isinstance(raw_snapshots, (str, bytes)):
            raise ValueError("historical pool snapshots must be a list")
        initial_ids = payload.get("initial_ids", sorted(_INITIAL_POOL_IDS))
        if not isinstance(initial_ids, Sequence) or isinstance(initial_ids, (str, bytes)):
            raise ValueError("historical pool initial_ids must be a list")
        if any(not isinstance(item, Mapping) for item in raw_snapshots):
            raise ValueError("historical pool snapshots must contain objects")
        return cls(
            tuple(HistoricalSnapshot.from_dict(item) for item in raw_snapshots),
            max_new_snapshots=int(payload.get("max_new_snapshots", 2)),
            initial_ids=tuple(str(item) for item in initial_ids),
        )

    @classmethod
    def load(cls, path: str | Path) -> HistoricalPolicyPool:
        """Load a JSON registry from a local run directory."""

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise ValueError("historical pool file must contain an object")
        return cls.from_dict(payload)

    @property
    def snapshots(self) -> tuple[HistoricalSnapshot, ...]:
        """Return snapshots in stable insertion order."""

        return tuple(self._snapshots)

    @property
    def promoted_snapshots(self) -> tuple[HistoricalSnapshot, ...]:
        """Return only Stage E snapshots admitted by an explicit gate."""

        return tuple(snapshot for snapshot in self._snapshots if not snapshot.initial)

    @property
    def snapshot_ids(self) -> tuple[str, ...]:
        return tuple(snapshot.snapshot_id for snapshot in self._snapshots)

    def get(self, snapshot_id: str) -> HistoricalSnapshot:
        """Return a snapshot or fail instead of silently falling back."""

        for snapshot in self._snapshots:
            if snapshot.snapshot_id == snapshot_id:
                return snapshot
        raise KeyError(f"historical pool has no snapshot {snapshot_id!r}")

    def candidate_payloads(self, snapshot_ids: Sequence[str] | None = None) -> list[dict[str, str]]:
        """Return strict checkpoint-loading payloads for the requested IDs."""

        selected = (
            self._snapshots if snapshot_ids is None else [self.get(item) for item in snapshot_ids]
        )
        return [
            {
                "id": snapshot.snapshot_id,
                "checkpoint": snapshot.checkpoint,
                "config": snapshot.config,
            }
            for snapshot in selected
        ]

    def assert_integrity(self, *, check_files: bool = True) -> None:
        """Verify that registry identity still binds to its checkpoint bytes."""

        for snapshot in self._snapshots:
            checkpoint = Path(snapshot.checkpoint)
            if not check_files:
                continue
            if not checkpoint.exists():
                raise FileNotFoundError(f"historical snapshot checkpoint is missing: {checkpoint}")
            actual = sha256_file(checkpoint)
            if actual != snapshot.sha256.upper():
                raise ValueError(
                    f"historical snapshot {snapshot.snapshot_id} SHA-256 mismatch: {actual}"
                )

    def promote(self, snapshot: HistoricalSnapshot) -> None:
        """Admit exactly one checkpoint after an explicit promotion gate."""

        if snapshot.snapshot_id in self.snapshot_ids:
            raise ValueError(f"historical snapshot {snapshot.snapshot_id!r} already exists")
        if len(self.promoted_snapshots) >= self.max_new_snapshots:
            raise ValueError("Stage E historical snapshot promotion limit reached")
        if snapshot.initial or snapshot.snapshot_id in _INITIAL_POOL_IDS:
            raise ValueError("Stage E cannot replace or re-promote an initial policy")
        checkpoint = Path(snapshot.checkpoint)
        if not checkpoint.exists():
            raise FileNotFoundError(f"promoted checkpoint is missing: {checkpoint}")
        actual = sha256_file(checkpoint)
        if actual != snapshot.sha256.upper():
            raise ValueError(f"promoted checkpoint SHA-256 mismatch: {actual}")
        self._snapshots.append(snapshot)

    def to_dict(self) -> dict[str, Any]:
        """Return the complete pool state for checkpoint and pause records."""

        return {
            "protocol": self.protocol,
            "max_new_snapshots": self.max_new_snapshots,
            "initial_ids": sorted(self._initial_ids),
            "snapshots": [snapshot.to_dict() for snapshot in self._snapshots],
            "promoted_ids": [snapshot.snapshot_id for snapshot in self.promoted_snapshots],
        }

    def save(self, path: str | Path) -> None:
        """Write a stable JSON registry without modifying checkpoint files."""

        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


@dataclass(frozen=True, slots=True)
class OpponentComposition:
    """Three frozen opponent tokens for one four-player training episode."""

    tokens: tuple[StageEToken, ...]

    def __post_init__(self) -> None:
        if len(self.tokens) != 3:
            raise ValueError("a four-player Stage E composition needs three opponents")
        if any(token not in _TOKENS for token in self.tokens):
            raise ValueError(f"unknown Stage E opponent token in {self.tokens!r}")

    @property
    def name(self) -> str:
        """Return a stable composition name."""

        return "+".join(self.tokens)


def unique_permutations(tokens: Sequence[StageEToken]) -> tuple[tuple[StageEToken, ...], ...]:
    """Return sorted unique opponent permutations."""

    return tuple(sorted({tuple(item) for item in permutations(tokens)}))


@dataclass(frozen=True, slots=True)
class EpisodeAssignment:
    """One deterministic learner-seat and opponent-seat assignment."""

    episode_id: int
    ppo_seat: int
    composition: OpponentComposition
    opponents_by_seat: tuple[StageEToken | None, ...]

    def __post_init__(self) -> None:
        if len(self.opponents_by_seat) != 4:
            raise ValueError("an episode assignment must contain four seats")
        if self.opponents_by_seat[self.ppo_seat] is not None:
            raise ValueError("the learner seat cannot also have a frozen opponent")
        fixed = tuple(token for token in self.opponents_by_seat if token is not None)
        if sorted(fixed) != sorted(self.composition.tokens):
            raise ValueError("episode assignment does not preserve its composition")


class SelfPlayScheduler:
    """Deterministically rotate learner seats and pool assignments."""

    def __init__(self, compositions: Sequence[OpponentComposition]) -> None:
        if not compositions:
            raise ValueError("at least one Stage E composition is required")
        self.compositions = tuple(compositions)
        self._permutations = tuple(unique_permutations(item.tokens) for item in self.compositions)

    def assignment(self, episode_id: int) -> EpisodeAssignment:
        """Return the assignment for a persisted episode cursor."""

        if episode_id < 0:
            raise ValueError("episode_id must be non-negative")
        composition_index = episode_id % len(self.compositions)
        composition = self.compositions[composition_index]
        ppo_seat = episode_id % 4
        permutation_index = (episode_id // len(self.compositions)) % len(
            self._permutations[composition_index]
        )
        opponents: list[StageEToken | None] = [None, None, None, None]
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
class SelfPlayLane:
    """One vector environment and its three frozen policy instances."""

    env: Any
    opponents: dict[int, Policy]
    episode_id: int = 0
    ppo_seat: int = 0
    composition: str = ""


def _advance_fixed_opponents(lane: SelfPlayLane) -> None:
    """Advance frozen seats until the learner acts or the game terminates."""

    while not lane.env.done and lane.env.agent_selection != lane.ppo_seat:
        actor = lane.env.agent_selection
        decision = lane.env.state.pending_decision
        if decision is None:
            raise RuntimeError("Stage E lane has no pending opponent decision")
        opponent = lane.opponents.get(actor)
        if opponent is None:
            raise RuntimeError(f"Stage E lane has no frozen policy for seat {actor}")
        mask = lane.env.action_mask(actor)
        if not any(mask):
            raise RuntimeError("Stage E opponent encountered an empty action mask")
        action = opponent.act(lane.env.observe(actor), decision, mask)
        if not 0 <= action < len(mask) or not mask[action]:
            raise RuntimeError("Stage E opponent returned an illegal action")
        lane.env.step(action)


def _empty_distribution_record() -> dict[str, Any]:
    return {
        "episode_count": 0,
        "sample_count": 0,
        "learner_seats": {str(seat): 0 for seat in range(4)},
        "opponent_seats": {token: {str(seat): 0 for seat in range(4)} for token in sorted(_TOKENS)},
    }


class LimitedSelfPlayPPORollout:
    """Collect PPO samples against one deterministic frozen-policy curriculum."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        phase: str,
        compositions: Sequence[OpponentComposition],
        frozen_policies: Mapping[str, Policy],
        *,
        game_config: GameConfig | None = None,
        episode_start: int = 0,
        distribution_state: Mapping[str, Any] | None = None,
        health_state: Mapping[str, int] | None = None,
        training_seed_base: int = 1_700_000,
        training_seed_stride: int = 1_000_003,
    ) -> None:
        if not phase:
            raise ValueError("Stage E phase is required")
        if episode_start < 0:
            raise ValueError("episode_start must be non-negative")
        if training_seed_base < 0 or training_seed_stride <= 0:
            raise ValueError("Stage E training seed namespace is invalid")
        required = {
            token for item in compositions for token in item.tokens if token not in {"R", "S"}
        }
        missing = sorted(required - set(frozen_policies))
        if missing:
            raise ValueError(f"missing frozen Stage E policies: {missing}")
        self.model = model
        self.config = config
        self.phase = phase
        self.scheduler = SelfPlayScheduler(compositions)
        self.frozen_policies = dict(frozen_policies)
        self.training_seed_base = training_seed_base
        self.training_seed_stride = training_seed_stride
        self.vector_env = VectorPuertoRicoEnv(config.num_envs, game_config or GameConfig())
        self.lanes = [SelfPlayLane(env=env, opponents={}) for env in self.vector_env.envs]
        self._next_episode_id = episode_start
        self.episodes_started = 0
        self.episodes_completed = 0
        self.episode_returns: list[float] = []
        self.episode_lengths: list[int] = []
        self._episode_assignments: dict[int, EpisodeAssignment] = {}
        self._distribution: dict[str, dict[str, Any]] = {}
        self._total_samples = 0
        self._initialized = False
        self.health = {
            "nan_count": 0,
            "inf_count": 0,
            "illegal_actions": 0,
            "empty_mask_failures": 0,
        }
        if distribution_state is not None:
            self._restore_distribution(distribution_state)
        if health_state is not None:
            self.health.update({key: int(value) for key, value in health_state.items()})

    @property
    def next_episode_id(self) -> int:
        """Return the deterministic cursor that must be persisted."""

        return self._next_episode_id

    def _restore_distribution(self, snapshot: Mapping[str, Any]) -> None:
        raw_compositions = snapshot.get("compositions", {})
        if not isinstance(raw_compositions, Mapping):
            raise ValueError("Stage E distribution compositions must be an object")
        self._total_samples = int(snapshot.get("total_samples", 0))
        if self._total_samples < 0:
            raise ValueError("Stage E distribution total_samples cannot be negative")
        for name, raw in raw_compositions.items():
            if not isinstance(raw, Mapping):
                raise ValueError("Stage E distribution record must be an object")
            record = _empty_distribution_record()
            record["episode_count"] = int(raw.get("episode_count", 0))
            record["sample_count"] = int(raw.get("sample_count", 0))
            learner_seats = raw.get("learner_seats", {})
            opponent_seats = raw.get("opponent_seats", {})
            if not isinstance(learner_seats, Mapping) or not isinstance(opponent_seats, Mapping):
                raise ValueError("Stage E distribution seat fields must be objects")
            for seat in range(4):
                record["learner_seats"][str(seat)] = int(learner_seats.get(str(seat), 0))
            for token in _TOKENS:
                raw_token_seats = opponent_seats.get(token, {})
                if not isinstance(raw_token_seats, Mapping):
                    raise ValueError("Stage E opponent seat fields must be objects")
                for seat in range(4):
                    record["opponent_seats"][token][str(seat)] = int(
                        raw_token_seats.get(str(seat), 0)
                    )
            self._distribution[str(name)] = record

    def _make_opponent(self, token: StageEToken, episode_id: int, seat: int) -> Policy:
        if token == "R":
            seed = self.training_seed_base + self.training_seed_stride * episode_id + 1_009 * seat
            return RandomBot(seed=seed)
        if token == "S":
            return StrategicHeuristicBot()
        return self.frozen_policies[token]

    def _start_lane(self, lane: SelfPlayLane) -> None:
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
        record = self._distribution.setdefault(
            assignment.composition.name, _empty_distribution_record()
        )
        record["episode_count"] += 1
        record["learner_seats"][str(assignment.ppo_seat)] += 1
        for seat, token in enumerate(assignment.opponents_by_seat):
            if token is not None:
                record["opponent_seats"][token][str(seat)] += 1
        self.episodes_started += 1
        lane.env.reset(seed=self.training_seed_base + self.training_seed_stride * episode_id)
        _advance_fixed_opponents(lane)

    def _validate_policy_inputs(self) -> None:
        for lane in self.lanes:
            mask = lane.env.action_mask(lane.ppo_seat)
            if not any(mask):
                self.health["empty_mask_failures"] += 1
                raise RuntimeError("Stage E learner encountered an empty action mask")

    def _record_samples(self, buffer: RolloutBuffer) -> None:
        batch = buffer.flattened()
        for episode_id in batch["episode_ids"].tolist():
            assignment = self._episode_assignments.get(int(episode_id))
            if assignment is None:
                raise RuntimeError(f"missing Stage E assignment for episode {episode_id}")
            self._distribution[assignment.composition.name]["sample_count"] += 1
            self._total_samples += 1

    def distribution_snapshot(self) -> dict[str, Any]:
        """Return cumulative composition, sample, and seat accounting."""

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
        return {"total_samples": self._total_samples, "compositions": result}

    def state_snapshot(self) -> dict[str, Any]:
        """Return curriculum state needed for exact schedule continuation."""

        return {
            "protocol": "stage_e_curriculum_state_v1",
            "phase": self.phase,
            "compositions": [item.name for item in self.scheduler.compositions],
            "next_episode_id": self.next_episode_id,
            "episodes_completed": self.episodes_completed,
            "distribution": self.distribution_snapshot(),
            "health": dict(self.health),
        }

    def collect(self, steps: int | None = None) -> tuple[RolloutBuffer, dict[str, Any]]:
        """Collect a bounded rollout with one live learner per lane."""

        t = require_torch()
        device = t.device(self.config.device)
        steps_to_collect = self.config.rollout_steps if steps is None else steps
        if not 0 < steps_to_collect <= self.config.rollout_steps:
            raise ValueError("Stage E steps must be between 1 and rollout_steps")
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
        started = time.perf_counter()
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
                    raise RuntimeError("Stage E learner sampled an illegal action")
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
                raise RuntimeError("Stage E rollout did not populate every lane")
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
            raise FloatingPointError("Stage E last values contain NaN or Inf")
        buffer.finish(last_values, self.config.gamma, self.config.gae_lambda)
        self._record_samples(buffer)
        elapsed = max(time.perf_counter() - started, 1e-9)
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


def _summary(value: Mapping[str, Any]) -> Mapping[str, Any]:
    nested = value.get("summary")
    return nested if isinstance(nested, Mapping) else value


def _agent(summary: Mapping[str, Any], group: str) -> Mapping[str, Any]:
    agents = summary.get("agents")
    if not isinstance(agents, Mapping) or group not in agents:
        raise ValueError(f"evaluation summary has no group {group!r}")
    value = agents[group]
    if not isinstance(value, Mapping):
        raise ValueError(f"evaluation group {group!r} is malformed")
    return value


def _seat_range(summary: Mapping[str, Any], group: str, field: str = "average_rank") -> float:
    per_seat = summary.get("per_seat")
    if not isinstance(per_seat, Mapping) or group not in per_seat:
        raise ValueError(f"evaluation summary has no seat metrics for {group!r}")
    seats = per_seat[group]
    if not isinstance(seats, Mapping):
        raise ValueError("evaluation seat metrics are malformed")
    values = [float(item[field]) for item in seats.values() if isinstance(item, Mapping)]
    if len(values) != 4:
        raise ValueError("Stage E gate requires four learner seats")
    return max(values) - min(values)


def _compare(
    result: Mapping[str, Any], active: str = "E", other: str = "BASELINE"
) -> dict[str, float]:
    active_agent = _agent(_summary(cast(Mapping[str, Any], result["learner"])), active)
    other_branch = result.get("baseline") if other == "BASELINE" else result.get("previous")
    if not isinstance(other_branch, Mapping):
        raise ValueError(f"evaluation result has no comparison branch for {other!r}")
    other_agent = _agent(_summary(other_branch), other)
    return {
        "first_place_delta": float(active_agent["first_place_rate"])
        - float(other_agent["first_place_rate"]),
        "average_rank_improvement": float(other_agent["average_rank"])
        - float(active_agent["average_rank"]),
        "average_score_margin_delta": float(active_agent["average_score_margin"])
        - float(other_agent["average_score_margin"]),
    }


def evaluate_promotion_gate(
    phase: str,
    protocol_results: Mapping[str, Mapping[str, Any]],
    *,
    health: Mapping[str, int],
    deterministic_pass: bool,
    recovery_pass: bool,
    anchored_first_delta: float = 0.002,
    anchored_rank_improvement: float = 0.03,
    anchored_margin_delta: float = 0.5,
    required_anchored_metrics: int = 2,
    random_retention_drop: float = 0.15,
    strategic_first_drop: float = 0.05,
    strategic_rank_regression: float = 0.25,
    historical_first_drop: float = 0.10,
    historical_rank_regression: float = 0.15,
    max_seat_rank_range: float = 1.0,
) -> dict[str, Any]:
    """Apply the Stage E anti-overfitting and promotion gate."""

    required = ("E+RRR", "E+SSS", "E+D0+D0+D0", "E+ABC")
    missing = [name for name in required if name not in protocol_results]
    if missing:
        raise ValueError(f"Stage E promotion gate is missing protocols: {missing}")
    random_delta = _compare(protocol_results["E+RRR"])
    strategic_delta = _compare(protocol_results["E+SSS"])
    anchored_delta = _compare(protocol_results["E+D0+D0+D0"])
    historical_delta = _compare(protocol_results["E+ABC"])
    anchored_passes = {
        "first_place": anchored_delta["first_place_delta"] >= anchored_first_delta,
        "average_rank": anchored_delta["average_rank_improvement"] >= anchored_rank_improvement,
        "score_margin": anchored_delta["average_score_margin_delta"] >= anchored_margin_delta,
    }
    checks: dict[str, bool] = {
        "anchored_improvement": sum(anchored_passes.values()) >= required_anchored_metrics,
        "random_retention": random_delta["first_place_delta"] >= -random_retention_drop,
        "strategic_retention": (
            strategic_delta["first_place_delta"] >= -strategic_first_drop
            and strategic_delta["average_rank_improvement"] >= -strategic_rank_regression
        ),
        "historical_ppo_retention": (
            historical_delta["first_place_delta"] >= -historical_first_drop
            and historical_delta["average_rank_improvement"] >= -historical_rank_regression
        ),
    }
    comparisons: dict[str, Any] = {}
    if phase in {"e2", "e3"}:
        previous_protocol = next(
            (
                name
                for name in ("E+D0+E1+S", "E+D0+E1+A", "E+D0+E2+S")
                if name in protocol_results
                and isinstance(protocol_results[name].get("previous"), Mapping)
            ),
            None,
        )
        if previous_protocol is None:
            checks["previous_snapshot_comparison"] = False
        else:
            previous_delta = _compare(protocol_results[previous_protocol], other="PREVIOUS")
            comparisons["previous_snapshot"] = {
                "protocol": previous_protocol,
                "delta": previous_delta,
            }
            checks["previous_snapshot_comparison"] = (
                previous_delta["first_place_delta"] >= -historical_first_drop
                and previous_delta["average_rank_improvement"] >= -historical_rank_regression
            )
    else:
        checks["previous_snapshot_comparison"] = True
    seat_ranges = {
        name: _seat_range(_summary(result["learner"]), "E")
        for name, result in protocol_results.items()
        if "learner" in result
    }
    checks["seat_stability"] = all(value <= max_seat_rank_range for value in seat_ranges.values())
    checks["health"] = all(
        int(health.get(field, 0)) == 0
        for field in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )
    checks["deterministic_evaluation"] = deterministic_pass
    checks["checkpoint_recovery"] = recovery_pass
    # A candidate may not pass solely by learning a narrow response to D0.
    checks["self_play_overfitting_guard"] = not (
        checks["anchored_improvement"]
        and not checks["strategic_retention"]
        and not checks["historical_ppo_retention"]
    )
    return {
        "protocol": "stage_e_promotion_gate_v1",
        "phase": phase,
        "status": "PASS" if all(checks.values()) else "DO NOT PROMOTE",
        "checks": checks,
        "random_delta": random_delta,
        "strategic_delta": strategic_delta,
        "anchored_delta": anchored_delta,
        "anchored_metric_passes": anchored_passes,
        "historical_ppo_delta": historical_delta,
        "comparisons": comparisons,
        "seat_rank_ranges": seat_ranges,
        "health": dict(health),
        "thresholds": {
            "anchored_first_delta": anchored_first_delta,
            "anchored_rank_improvement": anchored_rank_improvement,
            "anchored_margin_delta": anchored_margin_delta,
            "required_anchored_metrics": required_anchored_metrics,
            "random_retention_drop": random_retention_drop,
            "strategic_first_drop": strategic_first_drop,
            "strategic_rank_regression": strategic_rank_regression,
            "historical_first_drop": historical_first_drop,
            "historical_rank_regression": historical_rank_regression,
            "max_seat_rank_range": max_seat_rank_range,
        },
    }


def historical_nontransitivity_status(
    pairwise: Mapping[str, Any], candidates: Sequence[str]
) -> dict[str, Any]:
    """Classify strict cycles among any three or more historical policies."""

    wins: dict[tuple[str, str], bool | None] = {}
    for left, right in combinations(candidates, 2):
        record = pairwise.get(f"{left}_vs_{right}")
        if not isinstance(record, Mapping):
            wins[(left, right)] = None
            wins[(right, left)] = None
            continue
        left_ci = record.get("left_better_rate_ci95")
        right_ci = record.get("right_better_rate_ci95")
        if not isinstance(left_ci, Sequence) or not isinstance(right_ci, Sequence):
            wins[(left, right)] = None
            wins[(right, left)] = None
            continue
        if float(left_ci[0]) > 0.5:
            wins[(left, right)] = True
            wins[(right, left)] = False
        elif float(right_ci[0]) > 0.5:
            wins[(left, right)] = False
            wins[(right, left)] = True
        else:
            wins[(left, right)] = None
            wins[(right, left)] = None
    cycles: list[list[str]] = []
    for first, second, third in combinations(candidates, 3):
        for cycle in (
            (first, second, third),
            (first, third, second),
        ):
            if (
                wins.get((cycle[0], cycle[1])) is True
                and wins.get((cycle[1], cycle[2])) is True
                and wins.get((cycle[2], cycle[0])) is True
            ):
                cycles.append([*cycle, cycle[0]])
    if cycles:
        status = "FOUND"
    elif any(value is None for value in wins.values()):
        status = "INCONCLUSIVE"
    else:
        status = "NOT FOUND"
    return {
        "status": status,
        "cycles": cycles,
        "directed_edges": {
            f"{left}>{right}": value for (left, right), value in sorted(wins.items())
        },
    }


def save_stage_e_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_e_state: Mapping[str, Any],
) -> Path:
    """Save a normal PPO checkpoint plus immutable Stage E resume metadata."""

    output = save_checkpoint(
        path,
        model,
        optimizer,
        config,
        global_env_steps,
        update_count,
        seed,
        episode_cursor,
    )
    t = require_torch()
    payload = t.load(output, map_location=config.device, weights_only=False)
    payload["stage_e_state"] = dict(stage_e_state)
    t.save(payload, output)
    return output


def load_stage_e_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    """Read optional Stage E metadata without weakening PPO checkpoint checks."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_e_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("checkpoint stage_e_state is malformed")
    return dict(value)


__all__ = [
    "EpisodeAssignment",
    "HistoricalPolicyPool",
    "HistoricalSnapshot",
    "LimitedSelfPlayPPORollout",
    "OpponentComposition",
    "SelfPlayScheduler",
    "StageEToken",
    "evaluate_promotion_gate",
    "historical_nontransitivity_status",
    "load_stage_e_state",
    "save_stage_e_checkpoint",
    "sha256_file",
    "unique_permutations",
]
