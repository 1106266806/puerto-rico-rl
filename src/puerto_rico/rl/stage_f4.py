"""Stage F.4 targeted mixed-table PPO repair.

The F.4 adapter is deliberately small and explicit.  It keeps the immutable
D0/A/B/C historical pool, two frozen Strategic variants, and the frozen v3
expert pool outside the PPO update.  Only the sample-weighted scheduler and
the learner parameters are mutable.
"""

from __future__ import annotations

import base64
import hashlib
import inspect
import json
import os
import pickle
import random
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import (
    LegacyStrategicHeuristicBot,
    StrategicHeuristicBot,
)
from puerto_rico.core.model import GameConfig
from puerto_rico.rl.expert_v4 import (
    EXPERT_BOT_LABELS,
    expert_bot_for_label,
    expert_pool_v4_manifest,
    validate_expert_pool_v4_registry,
)
from puerto_rico.rl.ppo import (
    PPOConfig,
    RolloutBuffer,
    encode_policy_observation,
    policy_input_size,
    require_torch,
    save_checkpoint,
)
from puerto_rico.rl.ppo_runner import _policy_steps, terminal_reward
from puerto_rico.rl.stage_e import HistoricalPolicyPool, SelfPlayLane, sha256_file
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state
from puerto_rico.rl.vector_env import VectorPuertoRicoEnv

STAGE_F4_PROTOCOL = "ppo_stage_f4_targeted_mixed_table_repair_v1"
F4_PHASE = "stage_f4_targeted_mixed_table_repair"
OFFICIAL_D0_STEP = 1_300_000
OFFICIAL_D0_SHA256 = "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90"
EXPECTED_EXPERT_POOL = "expert_pool_v4"
EXPECTED_EXPERT_REGISTRY_HASH = "86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118"

F4_BUCKETS: tuple[str, ...] = (
    "ANCHOR_HISTORICAL",
    "STRATEGIC_DUAL",
    "MIXED_STRATEGIC_EXPERT",
    "EXPERT_CONTROL",
    "CONVERSION_CHALLENGE",
)
F4_TARGET_MIX: dict[str, float] = {
    "ANCHOR_HISTORICAL": 0.25,
    "STRATEGIC_DUAL": 0.20,
    "MIXED_STRATEGIC_EXPERT": 0.35,
    "EXPERT_CONTROL": 0.10,
    "CONVERSION_CHALLENGE": 0.10,
}
F4_BUCKET_FLOORS: dict[str, float] = {
    "ANCHOR_HISTORICAL": 0.20,
    "STRATEGIC_DUAL": 0.15,
    "MIXED_STRATEGIC_EXPERT": 0.30,
    "EXPERT_CONTROL": 0.05,
    "CONVERSION_CHALLENGE": 0.05,
}
F4_EXPECTED_EPISODE_SAMPLES: dict[str, float] = {
    "ANCHOR_HISTORICAL": 126.0,
    "STRATEGIC_DUAL": 181.0,
    "MIXED_STRATEGIC_EXPERT": 190.0,
    "EXPERT_CONTROL": 182.0,
    "CONVERSION_CHALLENGE": 190.0,
}

F4_BUCKET_COMPOSITIONS: dict[str, tuple[str, ...]] = {
    "ANCHOR_HISTORICAL": (
        "D0+A+B",
        "D0+A+C",
        "D0+B+C",
        "A+B+C",
        "D0+D0+A",
        "D0+D0+B",
        "D0+D0+C",
    ),
    "STRATEGIC_DUAL": (
        "S_OLD+S_OLD+S_OLD",
        "S_NEW+S_NEW+S_NEW",
        "S_OLD+S_NEW+D0",
        "S_OLD+S_NEW+A",
        "S_OLD+S_NEW+B",
        "S_OLD+S_NEW+C",
    ),
    "MIXED_STRATEGIC_EXPERT": (
        "S_OLD+SLD_v3+QB_v3",
        "S_NEW+SLD_v3+QB_v3",
        "S_OLD+QB_v3+HHE_v3",
        "S_NEW+QB_v3+HHE_v3",
        "S_OLD+SLD_v3+HHE_v3",
        "S_NEW+SLD_v3+HHE_v3",
    ),
    "EXPERT_CONTROL": (
        "SLD_v3+QB_v3+HHE_v3",
        "SLD_v3+QB_v3+D0",
        "SLD_v3+HHE_v3+D0",
        "QB_v3+HHE_v3+D0",
    ),
    "CONVERSION_CHALLENGE": (
        "S_NEW+QB_v3+HHE_v3",
        "S_OLD+SLD_v3+HHE_v3",
        "S_NEW+D0+A",
        "S_OLD+D0+B",
        "S_NEW+D0+C",
        "S_OLD+SLD_v3+QB_v3",
    ),
}

F4_REQUIRED_COMPOSITIONS: tuple[str, ...] = (
    "D0+A+B",
    "D0+A+C",
    "D0+B+C",
    "A+B+C",
    "D0+D0+A",
    "D0+D0+B",
    "D0+D0+C",
    "S_OLD+S_OLD+S_OLD",
    "S_NEW+S_NEW+S_NEW",
    "S_OLD+S_NEW+D0",
    "S_OLD+S_NEW+A",
    "S_OLD+S_NEW+B",
    "S_OLD+S_NEW+C",
    "S_OLD+SLD_v3+QB_v3",
    "S_NEW+SLD_v3+QB_v3",
    "S_OLD+QB_v3+HHE_v3",
    "S_NEW+QB_v3+HHE_v3",
    "S_OLD+SLD_v3+HHE_v3",
    "S_NEW+SLD_v3+HHE_v3",
    "SLD_v3+QB_v3+HHE_v3",
    "SLD_v3+QB_v3+D0",
    "SLD_v3+HHE_v3+D0",
    "QB_v3+HHE_v3+D0",
)
F4_ALLOWED_TOKENS = frozenset({"R", "S_OLD", "S_NEW", "A", "B", "C", "D0", *EXPERT_BOT_LABELS})

F4_REQUIRED_SEED_NAMESPACES: tuple[str, ...] = (
    "TRAIN_SEEDS",
    "MILESTONE_EVAL_SEEDS",
    "FORMAL_HOLDOUT_SEEDS",
    "FIXED_PREFIX_SEEDS",
    "RECOVERY_SEEDS",
    "DETERMINISM_SEEDS",
    "COFFEE_CHALLENGE_SEEDS",
)

F4_MILESTONE_OFFSETS: tuple[int, ...] = (25_000, 50_000, 75_000, 100_000)
F4_MAX_ADDITIONAL_STEPS = 100_000
F4_ABSOLUTE_CAP = 1_400_000
F4_WARMUP_STEPS = 10_000
F4_RECOVERY_STEPS = 15_000


def _parse_composition(value: str) -> F4Composition:
    return F4Composition(tuple(item for item in str(value).split("+") if item))


@dataclass(frozen=True, slots=True)
class F4Composition:
    """Three immutable opponent tokens assigned to one training episode."""

    tokens: tuple[str, ...]

    def __post_init__(self) -> None:
        if len(self.tokens) != 3:
            raise ValueError("a Stage F.4 composition needs three opponents")
        if any(token not in F4_ALLOWED_TOKENS for token in self.tokens):
            raise ValueError(f"unknown Stage F.4 token in {self.tokens!r}")

    @property
    def name(self) -> str:
        return "+".join(self.tokens)


@dataclass(frozen=True, slots=True)
class F4EpisodeAssignment:
    """A deterministic learner seat plus the three frozen opponent seats."""

    episode_id: int
    ppo_seat: int
    composition: F4Composition
    opponents_by_seat: tuple[str | None, ...]

    def __post_init__(self) -> None:
        if not 0 <= self.ppo_seat < 4 or len(self.opponents_by_seat) != 4:
            raise ValueError("invalid Stage F.4 seat assignment")
        if self.opponents_by_seat[self.ppo_seat] is not None:
            raise ValueError("learner seat cannot have a frozen opponent")
        fixed = tuple(item for item in self.opponents_by_seat if item is not None)
        if sorted(fixed) != sorted(self.composition.tokens):
            raise ValueError("Stage F.4 assignment changed its composition")


@dataclass(frozen=True, slots=True)
class F4ScheduledAssignment:
    assignment: F4EpisodeAssignment
    bucket: str
    expected_samples: int

    @property
    def episode_id(self) -> int:
        return self.assignment.episode_id


def f4_compositions_from_config(stage_config: Mapping[str, Any]) -> tuple[F4Composition, ...]:
    curriculum = stage_config.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        raise ValueError("Stage F.4 config has no curriculum object")
    raw = curriculum.get("compositions", {})
    if not isinstance(raw, Mapping):
        raise ValueError("Stage F.4 curriculum compositions must be an object")
    result: list[F4Composition] = []
    for bucket in F4_BUCKETS:
        values = raw.get(bucket)
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            raise ValueError(f"Stage F.4 bucket {bucket} is not a list")
        for value in values:
            item = _parse_composition(str(value))
            result.append(item)
    if not result:
        raise ValueError("Stage F.4 curriculum is empty")
    return tuple(result)


def _configured_bucket_compositions(stage_config: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    curriculum = stage_config.get("curriculum", {})
    raw = curriculum.get("compositions", {}) if isinstance(curriculum, Mapping) else {}
    return {
        bucket: tuple(str(item) for item in raw.get(bucket, ()))
        if isinstance(raw, Mapping) and isinstance(raw.get(bucket), Sequence)
        else ()
        for bucket in F4_BUCKETS
    }


def validate_seed_namespaces(
    namespaces: Mapping[str, Any],
    *,
    required: Sequence[str] = F4_REQUIRED_SEED_NAMESPACES,
) -> dict[str, Any]:
    """Validate positive, pairwise-disjoint seed intervals."""

    errors: list[str] = []
    intervals: list[tuple[str, int, int]] = []
    for name in required:
        raw = namespaces.get(name)
        if not isinstance(raw, Mapping):
            errors.append(f"missing seed namespace {name}")
            continue
        try:
            start = int(raw["start"])
            count = int(raw["count"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"malformed seed namespace {name}")
            continue
        if start < 0 or count <= 0:
            errors.append(f"seed namespace {name} must be non-negative with positive count")
            continue
        intervals.append((name, start, start + count))
    for index, (left, left_start, left_end) in enumerate(intervals):
        for right, right_start, right_end in intervals[index + 1 :]:
            if max(left_start, right_start) < min(left_end, right_end):
                errors.append(f"seed namespaces overlap: {left} and {right}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "required": list(required),
        "intervals": [
            {"name": name, "start": start, "end_exclusive": end} for name, start, end in intervals
        ],
        "pairwise_disjoint": not any("overlap" in error for error in errors),
    }


def validate_f4_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate Prompt 19's immutable F.4 contract before any PPO update."""

    errors: list[str] = []
    if config.get("protocol") != STAGE_F4_PROTOCOL:
        errors.append("unsupported Stage F.4 protocol")
    if config.get("training_enabled") is not True:
        errors.append("Stage F.4 training must be explicitly enabled")
    if config.get("training_authorization") != "prompt_19":
        errors.append("Stage F.4 training authorization must be prompt_19")
    if config.get("base_config") != "configs/ppo_stage_c.json":
        errors.append("Stage F.4 must use configs/ppo_stage_c.json")

    starting = config.get("starting_champion", {})
    if not isinstance(starting, Mapping):
        starting = {}
    if starting.get("id") != "D0":
        errors.append("starting champion must be D0")
    if int(starting.get("global_step", -1)) != OFFICIAL_D0_STEP:
        errors.append("starting champion must be D0 at 1,300,000 steps")
    if str(starting.get("sha256", "")).upper() != OFFICIAL_D0_SHA256:
        errors.append("starting champion SHA-256 is not the official D0 hash")

    network = config.get("network_contract", {})
    if not isinstance(network, Mapping):
        network = {}
    expected_network = {
        "reward_type": "terminal_rank",
        "hidden_dims": [128, 128],
        "action_schema_version": 3,
        "observation_schema_version": 2,
        "ruleset_version": "basic-4p-v1",
    }
    for key, expected in expected_network.items():
        actual = network.get(key)
        if key == "hidden_dims" and isinstance(actual, Sequence):
            actual = list(actual)
        if actual != expected:
            errors.append(f"network contract mismatch for {key}")

    historical = config.get("historical_pool", {})
    if not isinstance(historical, Mapping):
        historical = {}
    if list(historical.get("ids", [])) != ["D0", "A", "B", "C"]:
        errors.append("historical pool must be exactly D0/A/B/C")
    if int(historical.get("max_new_snapshots", -1)) != 0:
        errors.append("F.4 cannot add historical snapshots")
    if historical.get("no_new_snapshots") is not True:
        errors.append("no-new-snapshots guard is disabled")

    expert = config.get("expert_pool", {})
    if not isinstance(expert, Mapping):
        expert = {}
    if expert.get("registry") != EXPECTED_EXPERT_POOL:
        errors.append("F.4 expert registry is not expert_pool_v4")
    if list(expert.get("labels", [])) != list(EXPERT_BOT_LABELS):
        errors.append("F.4 expert labels changed")
    if (
        expert.get("frozen_only") is not True
        or expert.get("registry_sha256") != EXPECTED_EXPERT_REGISTRY_HASH
    ):
        errors.append("F.4 expert registry is not frozen")

    curriculum = config.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        curriculum = {}
    if curriculum.get("protocol") != STAGE_F4_PROTOCOL:
        errors.append("F.4 curriculum protocol mismatch")
    target = curriculum.get("target_mix", {})
    floors = curriculum.get("bucket_floors", {})
    if not isinstance(target, Mapping) or not isinstance(floors, Mapping):
        errors.append("F.4 target mix and floors must be objects")
        target = floors = {}
    target_values = {bucket: float(target.get(bucket, -1.0)) for bucket in F4_BUCKETS}
    floor_values = {bucket: float(floors.get(bucket, -1.0)) for bucket in F4_BUCKETS}
    if abs(sum(target_values.values()) - 1.0) > 1e-9 or any(
        value < 0 for value in target_values.values()
    ):
        errors.append("F.4 target mix must sum to one")
    if any(value < 0 or value > 1 for value in floor_values.values()):
        errors.append("F.4 bucket floors are invalid")
    if curriculum.get("scheduler") != "deficit_based_sample_weighted":
        errors.append("F.4 scheduler is not sample-weighted deficit scheduling")
    expected_samples = curriculum.get("expected_episode_samples", {})
    if not isinstance(expected_samples, Mapping):
        expected_samples = {}
    for bucket in F4_BUCKETS:
        if (
            abs(float(expected_samples.get(bucket, -1.0)) - F4_EXPECTED_EPISODE_SAMPLES[bucket])
            > 1e-9
        ):
            errors.append(f"expected episode sample length mismatch for {bucket}")
    configured = _configured_bucket_compositions(config)
    for bucket in F4_BUCKETS:
        if not configured[bucket]:
            errors.append(f"missing compositions for {bucket}")
    all_names = {name for names in configured.values() for name in names}
    for required_name in F4_REQUIRED_COMPOSITIONS:
        if required_name not in all_names:
            errors.append(f"missing required composition {required_name}")
    try:
        f4_compositions_from_config(config)
    except (TypeError, ValueError) as error:
        errors.append(str(error))

    namespaces = config.get("seed_namespaces", {})
    seed_check = (
        validate_seed_namespaces(namespaces)
        if isinstance(namespaces, Mapping)
        else {"status": "FAIL", "errors": ["seed_namespaces must be an object"]}
    )
    errors.extend(str(error) for error in seed_check["errors"])

    training_seed = config.get("training_seed", {})
    if not isinstance(training_seed, Mapping):
        training_seed = {}
    if int(training_seed.get("base", -1)) < 0 or int(training_seed.get("stride", 0)) <= 0:
        errors.append("training seed formula is invalid")
    if training_seed.get("namespace") != "TRAIN_SEEDS":
        errors.append("training seed namespace is not TRAIN_SEEDS")

    budget = config.get("budget", {})
    if not isinstance(budget, Mapping):
        budget = {}
    if int(budget.get("additional_steps", -1)) != F4_MAX_ADDITIONAL_STEPS:
        errors.append("F.4 budget must be exactly +100,000 env steps")
    if int(budget.get("absolute_cap_global_step", -1)) != F4_ABSOLUTE_CAP:
        errors.append("F.4 absolute cap must be 1,400,000")
    if list(budget.get("milestones", [])) != list(F4_MILESTONE_OFFSETS):
        errors.append("F.4 milestones are not 25k/50k/75k/100k")
    dry_run = config.get("dry_run", {})
    if not isinstance(dry_run, Mapping) or int(dry_run.get("equivalent_env_steps", -1)) < 50_000:
        errors.append("F.4 dry-run must cover at least 50,000 samples")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "official_d0": {"step": OFFICIAL_D0_STEP, "sha256": OFFICIAL_D0_SHA256},
        "target_mix": target_values,
        "bucket_floors": floor_values,
        "seed_namespaces": seed_check,
        "expert_registry": {
            "pool": EXPECTED_EXPERT_POOL,
            "labels": list(EXPERT_BOT_LABELS),
            "sha256": EXPECTED_EXPERT_REGISTRY_HASH,
        },
    }


def _tupleize(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_tupleize(item) for item in value)
    return value


class F4SampleWeightedScheduler:
    """Deterministic debt scheduler whose accounting unit is learner samples."""

    protocol = STAGE_F4_PROTOCOL

    def __init__(
        self,
        compositions: Sequence[F4Composition] | None = None,
        *,
        target_mix: Mapping[str, float] = F4_TARGET_MIX,
        floors: Mapping[str, float] = F4_BUCKET_FLOORS,
        expected_episode_samples: Mapping[str, float] = F4_EXPECTED_EPISODE_SAMPLES,
        rolling_window_episodes: int = 20,
        learner_seat_formula: str = "balanced_per_bucket",
        state: Mapping[str, Any] | None = None,
    ) -> None:
        self.compositions = tuple(compositions or default_f4_compositions())
        if not self.compositions:
            raise ValueError("F.4 scheduler needs compositions")
        self.target_mix = {bucket: float(target_mix[bucket]) for bucket in F4_BUCKETS}
        self.floors = {bucket: float(floors[bucket]) for bucket in F4_BUCKETS}
        self.expected_episode_samples = {
            bucket: float(expected_episode_samples.get(bucket, 1.0)) for bucket in F4_BUCKETS
        }
        if abs(sum(self.target_mix.values()) - 1.0) > 1e-9:
            raise ValueError("F.4 target mix must sum to one")
        if any(value <= 0 for value in self.expected_episode_samples.values()):
            raise ValueError("F.4 expected episode samples must be positive")
        if rolling_window_episodes <= 0:
            raise ValueError("F.4 rolling window must be positive")
        self.rolling_window_episodes = int(rolling_window_episodes)
        if learner_seat_formula not in {"balanced_per_bucket", "episode_id_mod_4"}:
            raise ValueError("unsupported F.4 learner seat formula")
        self.learner_seat_formula = str(learner_seat_formula)
        self._by_bucket = {
            bucket: tuple(item for item in self.compositions if self.bucket_for(item) == bucket)
            for bucket in F4_BUCKETS
        }
        if any(not values for values in self._by_bucket.values()):
            raise ValueError("every F.4 bucket needs at least one composition")
        self._composition_cursors = {bucket: 0 for bucket in F4_BUCKETS}
        self._bucket_samples = {bucket: 0 for bucket in F4_BUCKETS}
        self._bucket_decisions = {bucket: 0 for bucket in F4_BUCKETS}
        self._bucket_episodes = {bucket: 0 for bucket in F4_BUCKETS}
        self._learner_seats = {bucket: {str(seat): 0 for seat in range(4)} for bucket in F4_BUCKETS}
        self._episode_buckets: dict[str, str] = {}
        self._episode_sample_counters: dict[str, int] = {}
        self._pending: set[str] = set()
        self._rolling_sample_history: list[tuple[str, int]] = []
        self._next_episode_id = 0
        if state is not None:
            self._restore(state)

    @staticmethod
    def bucket_for(composition: F4Composition) -> str:
        for bucket, values in F4_BUCKET_COMPOSITIONS.items():
            if composition.name in values:
                return bucket
        raise ValueError(f"composition is not part of the F.4 curriculum: {composition.name}")

    @property
    def next_episode_id(self) -> int:
        return self._next_episode_id

    @property
    def seed_cursor(self) -> int:
        return self._next_episode_id

    @property
    def bucket_sample_counts(self) -> dict[str, int]:
        return dict(self._bucket_samples)

    @property
    def bucket_episode_counts(self) -> dict[str, int]:
        return dict(self._bucket_episodes)

    @property
    def bucket_decision_counts(self) -> dict[str, int]:
        return dict(self._bucket_decisions)

    def _projected(self, bucket: str) -> tuple[float, float, float]:
        estimate = self.expected_episode_samples[bucket]
        total = sum(self._bucket_samples.values())
        projected_total = max(estimate, total + estimate)
        projected_share = (self._bucket_samples[bucket] + estimate) / projected_total
        floor_debt = self.floors[bucket] * projected_total - self._bucket_samples[bucket]
        target_debt = self.target_mix[bucket] * projected_total - self._bucket_samples[bucket]
        return projected_share, floor_debt, target_debt

    def _choose_bucket(self) -> str:
        total = sum(self._bucket_samples.values())
        under_floor = [
            bucket
            for bucket in F4_BUCKETS
            if total == 0 or self._bucket_samples[bucket] / total < self.floors[bucket]
        ]
        candidates = under_floor or list(F4_BUCKETS)
        if under_floor:
            return max(
                candidates,
                key=lambda bucket: (
                    self._projected(bucket)[1],
                    self._projected(bucket)[2],
                    -F4_BUCKETS.index(bucket),
                ),
            )
        return max(
            candidates,
            key=lambda bucket: (
                self._projected(bucket)[2],
                self._projected(bucket)[1],
                -F4_BUCKETS.index(bucket),
            ),
        )

    def _assignment_for(self, episode_id: int, bucket: str) -> F4EpisodeAssignment:
        options = self._by_bucket[bucket]
        cursor = self._composition_cursors[bucket]
        composition = options[cursor % len(options)]
        self._composition_cursors[bucket] = cursor + 1
        if self.learner_seat_formula == "episode_id_mod_4":
            ppo_seat = episode_id % 4
        else:
            seat_counts = self._learner_seats[bucket]
            minimum = min(seat_counts.values())
            tie_order = [
                (episode_id + F4_BUCKETS.index(bucket) + offset) % 4 for offset in range(4)
            ]
            ppo_seat = next(seat for seat in tie_order if seat_counts[str(seat)] == minimum)
        opponent_orders = tuple(sorted({tuple(item) for item in permutations(composition.tokens)}))
        permutation_index = (self._bucket_episodes[bucket] // 4) % len(opponent_orders)
        remaining = tuple(seat for seat in range(4) if seat != ppo_seat)
        opponents: list[str | None] = [None, None, None, None]
        for seat, token in zip(remaining, opponent_orders[permutation_index], strict=True):
            opponents[seat] = token
        return F4EpisodeAssignment(episode_id, ppo_seat, composition, tuple(opponents))

    def next_assignment(self, episode_id: int | None = None) -> F4ScheduledAssignment:
        requested = self._next_episode_id if episode_id is None else int(episode_id)
        if requested != self._next_episode_id:
            raise ValueError(
                f"F.4 scheduler expected episode {self._next_episode_id}, got {requested}"
            )
        bucket = self._choose_bucket()
        assignment = self._assignment_for(requested, bucket)
        self._next_episode_id += 1
        self._bucket_episodes[bucket] += 1
        self._learner_seats[bucket][str(assignment.ppo_seat)] += 1
        self._episode_buckets[str(requested)] = bucket
        self._episode_sample_counters[str(requested)] = 0
        self._pending.add(str(requested))
        return F4ScheduledAssignment(
            assignment, bucket, max(1, round(self.expected_episode_samples[bucket]))
        )

    def record_samples(
        self, episode_id: int, sample_count: int, decision_count: int | None = None
    ) -> None:
        if sample_count < 0:
            raise ValueError("F.4 sample_count cannot be negative")
        key = str(episode_id)
        bucket = self._episode_buckets.get(key)
        if bucket is None or key not in self._pending:
            raise ValueError(f"unknown or completed F.4 episode {episode_id}")
        decisions = sample_count if decision_count is None else int(decision_count)
        if decisions < 0:
            raise ValueError("F.4 decision_count cannot be negative")
        self._bucket_samples[bucket] += int(sample_count)
        self._bucket_decisions[bucket] += decisions
        self._episode_sample_counters[key] += int(sample_count)

    def complete_episode(self, episode_id: int) -> None:
        key = str(episode_id)
        bucket = self._episode_buckets.get(key)
        if bucket is None or key not in self._pending:
            raise ValueError(f"unknown or completed F.4 episode {episode_id}")
        self._pending.remove(key)
        count = self._episode_sample_counters.pop(key, 0)
        self._rolling_sample_history.append((bucket, count))
        if len(self._rolling_sample_history) > self.rolling_window_episodes:
            del self._rolling_sample_history[: -self.rolling_window_episodes]

    def record_episode(
        self, episode_id: int, sample_count: int, decision_count: int | None = None
    ) -> None:
        self.record_samples(episode_id, sample_count, decision_count)
        self.complete_episode(episode_id)

    def sample_shares(self) -> dict[str, float]:
        total = sum(self._bucket_samples.values())
        return {
            bucket: self._bucket_samples[bucket] / total if total else 0.0 for bucket in F4_BUCKETS
        }

    def decision_shares(self) -> dict[str, float]:
        total = sum(self._bucket_decisions.values())
        return {
            bucket: self._bucket_decisions[bucket] / total if total else 0.0
            for bucket in F4_BUCKETS
        }

    def sample_deficit(self) -> dict[str, float]:
        total = sum(self._bucket_samples.values())
        return {
            bucket: self.target_mix[bucket] * total - self._bucket_samples[bucket]
            for bucket in F4_BUCKETS
        }

    def rolling_sample_shares(self) -> dict[str, float]:
        counts = {bucket: 0 for bucket in F4_BUCKETS}
        for bucket, count in self._rolling_sample_history:
            counts[bucket] += count
        total = sum(counts.values())
        return {bucket: counts[bucket] / total if total else 0.0 for bucket in F4_BUCKETS}

    def sequence_manifest(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "buckets": {bucket: len(self._by_bucket[bucket]) for bucket in F4_BUCKETS},
            "compositions": [item.name for item in self.compositions],
            "target_mix": dict(self.target_mix),
            "bucket_floors": dict(self.floors),
            "expected_episode_samples": dict(self.expected_episode_samples),
            "rolling_window_episodes": self.rolling_window_episodes,
            "learner_seat_formula": self.learner_seat_formula,
        }

    def state_snapshot(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "compositions": [item.name for item in self.compositions],
            "target_mix": dict(self.target_mix),
            "bucket_floors": dict(self.floors),
            "expected_episode_samples": dict(self.expected_episode_samples),
            "rolling_window_episodes": self.rolling_window_episodes,
            "learner_seat_formula": self.learner_seat_formula,
            "next_episode_id": self._next_episode_id,
            "curriculum_cursor": self._next_episode_id,
            "seed_cursor": self.seed_cursor,
            "bucket_sample_counters": dict(self._bucket_samples),
            "bucket_decision_counters": dict(self._bucket_decisions),
            "bucket_episode_counters": dict(self._bucket_episodes),
            "sample_deficit": self.sample_deficit(),
            "composition_cursors": dict(self._composition_cursors),
            "learner_seat_counters": {
                bucket: dict(counts) for bucket, counts in self._learner_seats.items()
            },
            "episode_buckets": dict(self._episode_buckets),
            "episode_sample_counters": dict(self._episode_sample_counters),
            "pending_episode_ids": sorted(self._pending, key=int),
            "sample_shares": self.sample_shares(),
            "decision_shares": self.decision_shares(),
            "rolling_sample_history": [list(item) for item in self._rolling_sample_history],
            "rolling_sample_shares": self.rolling_sample_shares(),
        }

    def _restore(self, state: Mapping[str, Any]) -> None:
        if state.get("protocol") != self.protocol:
            raise ValueError("unsupported Stage F.4 scheduler protocol")
        saved_formula = str(state.get("learner_seat_formula", "balanced_per_bucket"))
        if saved_formula != self.learner_seat_formula:
            raise ValueError("F.4 scheduler learner seat formula changed during recovery")
        self._next_episode_id = int(state.get("next_episode_id", 0))
        if self._next_episode_id < 0:
            raise ValueError("F.4 episode cursor cannot be negative")
        if int(state.get("seed_cursor", self._next_episode_id)) != self._next_episode_id:
            raise ValueError("F.4 seed cursor is not continuous")
        for target, field in (
            (self._bucket_samples, "bucket_sample_counters"),
            (self._bucket_decisions, "bucket_decision_counters"),
            (self._bucket_episodes, "bucket_episode_counters"),
        ):
            raw = state.get(field, {})
            if not isinstance(raw, Mapping):
                raise ValueError(f"F.4 scheduler {field} is malformed")
            for bucket in F4_BUCKETS:
                value = int(raw.get(bucket, 0))
                if value < 0:
                    raise ValueError(f"F.4 scheduler {field} contains a negative value")
                target[bucket] = value
        raw_cursors = state.get("composition_cursors", {})
        if isinstance(raw_cursors, Mapping):
            for bucket in F4_BUCKETS:
                self._composition_cursors[bucket] = int(raw_cursors.get(bucket, 0))
        raw_seats = state.get("learner_seat_counters", {})
        if isinstance(raw_seats, Mapping):
            for bucket in F4_BUCKETS:
                values = raw_seats.get(bucket, {})
                if isinstance(values, Mapping):
                    for seat in range(4):
                        self._learner_seats[bucket][str(seat)] = int(values.get(str(seat), 0))
        raw_buckets = state.get("episode_buckets", {})
        if isinstance(raw_buckets, Mapping):
            for episode, bucket in raw_buckets.items():
                if str(bucket) not in F4_BUCKETS:
                    raise ValueError("F.4 scheduler contains an unknown bucket")
                self._episode_buckets[str(episode)] = str(bucket)
        raw_samples = state.get("episode_sample_counters", {})
        if isinstance(raw_samples, Mapping):
            for episode, count in raw_samples.items():
                if int(count) < 0:
                    raise ValueError("F.4 partial sample count cannot be negative")
                self._episode_sample_counters[str(episode)] = int(count)
        raw_pending = state.get("pending_episode_ids", [])
        if isinstance(raw_pending, Sequence) and not isinstance(raw_pending, (str, bytes)):
            self._pending = {str(item) for item in raw_pending}
        for episode in self._pending:
            self._episode_sample_counters.setdefault(episode, 0)
        if set(self._episode_sample_counters) - self._pending:
            raise ValueError("F.4 completed episode has partial sample state")
        raw_history = state.get("rolling_sample_history", [])
        if isinstance(raw_history, Sequence) and not isinstance(raw_history, (str, bytes)):
            self._rolling_sample_history = [
                (str(item[0]), int(item[1]))
                for item in raw_history
                if isinstance(item, Sequence) and len(item) == 2
            ][-self.rolling_window_episodes :]


def default_f4_compositions() -> tuple[F4Composition, ...]:
    """Return the stable composition order used by the default scheduler."""

    return tuple(
        _parse_composition(value)
        for bucket in F4_BUCKETS
        for value in F4_BUCKET_COMPOSITIONS[bucket]
    )


def scheduler_assignment_digest(assignments: Sequence[F4ScheduledAssignment]) -> str:
    payload = [
        {
            "episode_id": item.episode_id,
            "bucket": item.bucket,
            "composition": item.assignment.composition.name,
            "ppo_seat": item.assignment.ppo_seat,
            "opponents_by_seat": list(item.assignment.opponents_by_seat),
        }
        for item in assignments
    ]
    return (
        hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        .hexdigest()
        .upper()
    )


def validate_f4_sample_floors(
    shares: Mapping[str, float],
    *,
    floors: Mapping[str, float] = F4_BUCKET_FLOORS,
    target_mix: Mapping[str, float] = F4_TARGET_MIX,
    max_target_deviation: float = 0.03,
    require_target_deviation: bool = True,
) -> dict[str, Any]:
    values = {bucket: float(shares.get(bucket, 0.0)) for bucket in F4_BUCKETS}
    checks = {
        **{f"{bucket}_floor": values[bucket] >= float(floors[bucket]) for bucket in F4_BUCKETS},
        **(
            {
                f"{bucket}_target_deviation": abs(values[bucket] - float(target_mix[bucket]))
                <= max_target_deviation
                for bucket in F4_BUCKETS
            }
            if require_target_deviation
            else {}
        ),
        "shares_sum_to_one": abs(sum(values.values()) - 1.0) <= 1e-9,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "shares": values,
        "floors": {bucket: float(floors[bucket]) for bucket in F4_BUCKETS},
        "target_mix": {bucket: float(target_mix[bucket]) for bucket in F4_BUCKETS},
        "target_deviation": {
            bucket: values[bucket] - float(target_mix[bucket]) for bucket in F4_BUCKETS
        },
        "checks": checks,
        "max_target_deviation": max_target_deviation,
        "require_target_deviation": require_target_deviation,
    }


def simulate_f4_curriculum(
    total_env_steps: int = 50_000,
    *,
    scheduler: F4SampleWeightedScheduler | None = None,
    episode_lengths: Mapping[str, Sequence[int]] | None = None,
) -> dict[str, Any]:
    """Exercise the scheduler without constructing an environment or PPO update."""

    if total_env_steps <= 0:
        raise ValueError("F.4 dry-run env-step budget must be positive")
    active = scheduler or F4SampleWeightedScheduler()
    lengths = episode_lengths or {
        bucket: (max(1, round(value)),) for bucket, value in F4_EXPECTED_EPISODE_SAMPLES.items()
    }
    indexes = {bucket: 0 for bucket in F4_BUCKETS}
    trace: list[F4ScheduledAssignment] = []
    while sum(active.bucket_sample_counts.values()) < total_env_steps:
        item = active.next_assignment()
        trace.append(item)
        values = tuple(int(value) for value in lengths.get(item.bucket, (item.expected_samples,)))
        if not values or any(value <= 0 for value in values):
            raise ValueError("F.4 dry-run episode lengths must be positive")
        index = indexes[item.bucket] % len(values)
        indexes[item.bucket] += 1
        remaining = total_env_steps - sum(active.bucket_sample_counts.values())
        active.record_episode(item.episode_id, min(remaining, values[index]))
    return {
        "protocol": active.protocol,
        "total_env_steps": sum(active.bucket_sample_counts.values()),
        "episodes": active.next_episode_id,
        "bucket_sample_counts": active.bucket_sample_counts,
        "bucket_decision_counts": active.bucket_decision_counts,
        "bucket_episode_counts": active.bucket_episode_counts,
        "sample_shares": active.sample_shares(),
        "decision_shares": active.decision_shares(),
        "rolling_sample_shares": active.rolling_sample_shares(),
        "sample_deficit": active.sample_deficit(),
        "validation": validate_f4_sample_floors(active.sample_shares()),
        "assignment_digest": scheduler_assignment_digest(trace),
        "scheduler_state": active.state_snapshot(),
        "no_ppo_update": True,
    }


def validate_scheduler_resume_and_determinism(
    *, first_episodes: int = 37, continuation_episodes: int = 83
) -> dict[str, Any]:
    """Verify that a serialized scheduler resumes the identical assignment trace."""

    full = F4SampleWeightedScheduler()
    full_trace: list[F4ScheduledAssignment] = []
    for _ in range(first_episodes + continuation_episodes):
        item = full.next_assignment()
        full_trace.append(item)
        full.record_episode(item.episode_id, item.expected_samples)
    prefix = F4SampleWeightedScheduler()
    for _ in range(first_episodes):
        item = prefix.next_assignment()
        prefix.record_episode(item.episode_id, item.expected_samples)
    restored = F4SampleWeightedScheduler(state=prefix.state_snapshot())
    restored_trace: list[F4ScheduledAssignment] = []
    for _ in range(continuation_episodes):
        item = restored.next_assignment()
        restored_trace.append(item)
        restored.record_episode(item.episode_id, item.expected_samples)
    independent = F4SampleWeightedScheduler()
    independent_trace: list[F4ScheduledAssignment] = []
    for _ in range(first_episodes + continuation_episodes):
        item = independent.next_assignment()
        independent_trace.append(item)
        independent.record_episode(item.episode_id, item.expected_samples)
    expected = full_trace[first_episodes:]
    resume_pass = scheduler_assignment_digest(restored_trace) == scheduler_assignment_digest(
        expected
    )
    deterministic_pass = scheduler_assignment_digest(full_trace) == scheduler_assignment_digest(
        independent_trace
    )
    return {
        "status": "PASS" if resume_pass and deterministic_pass else "FAIL",
        "resume_continuity": resume_pass,
        "determinism": deterministic_pass,
        "prefix_episodes": first_episodes,
        "continuation_episodes": continuation_episodes,
        "full_digest": scheduler_assignment_digest(full_trace),
        "restored_continuation_digest": scheduler_assignment_digest(restored_trace),
    }


def strategic_pool_manifest() -> dict[str, Any]:
    """Hash both frozen Strategic implementations for resume-time drift checks."""

    entries: list[dict[str, str]] = []
    for label, cls in (
        ("S_OLD", LegacyStrategicHeuristicBot),
        ("S_NEW", StrategicHeuristicBot),
    ):
        source_file = inspect.getsourcefile(cls)
        source_hash = sha256_file(source_file) if source_file else ""
        entries.append(
            {
                "label": label,
                "class": cls.__name__,
                "module": cls.__module__,
                "source": str(source_file or ""),
                "source_sha256": source_hash,
            }
        )
    encoded = json.dumps(entries, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return {
        "labels": [item["label"] for item in entries],
        "bots": entries,
        "registry_hash": hashlib.sha256(encoded).hexdigest().upper(),
    }


def f4_registry_manifest() -> dict[str, Any]:
    expert = expert_pool_v4_manifest()
    strategic = strategic_pool_manifest()
    payload = {
        "protocol": STAGE_F4_PROTOCOL,
        "historical_ids": ["D0", "A", "B", "C"],
        "strategic": strategic,
        "expert": expert,
        "no_new_snapshots": True,
    }
    payload["registry_hash"] = (
        hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        .hexdigest()
        .upper()
    )
    return payload


def verify_frozen_opponents(stage_config: Mapping[str, Any], root: str | Path) -> dict[str, Any]:
    """Verify checkpoint bytes and immutable bot registries before training."""

    root_path = Path(root).resolve()
    config = json.loads(json.dumps(stage_config))
    config["base_config"] = str((root_path / str(stage_config["base_config"])).resolve())
    starting = dict(config["starting_champion"])
    starting["checkpoint"] = str((root_path / str(starting["checkpoint"])).resolve())
    config["starting_champion"] = starting
    for raw in config.get("frozen_candidates", []):
        candidate = dict(raw)
        for key in ("checkpoint", "config"):
            value = Path(str(candidate[key]))
            candidate[key] = str(
                value.resolve() if value.is_absolute() else (root_path / value).resolve()
            )
        raw.clear()
        raw.update(candidate)
    errors: list[str] = []
    registry_check = validate_expert_pool_v4_registry()
    errors.extend(str(item) for item in registry_check.get("errors", []))
    manifest = f4_registry_manifest()
    if manifest["expert"].get("registry_hash") != EXPECTED_EXPERT_REGISTRY_HASH:
        errors.append("expert_pool_v4 registry hash drift")
    try:
        pool = HistoricalPolicyPool.from_stage_config(config)
        pool.assert_integrity()
    except (FileNotFoundError, ValueError, KeyError) as error:
        pool = None
        errors.append(str(error))
    entries: list[dict[str, Any]] = []
    if pool is not None:
        for item in pool.snapshots:
            entries.append(
                {
                    "id": item.snapshot_id,
                    "path": str(Path(item.checkpoint).resolve()),
                    "declared_sha256": item.sha256,
                    "actual_sha256": sha256_file(item.checkpoint),
                    "global_step": item.global_step,
                }
            )
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "entries": entries,
        "registry": manifest,
        "pool": pool.to_dict() if pool is not None else None,
    }


def _encode(value: Any) -> str:
    return base64.b64encode(pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)).decode("ascii")


def _decode(value: str) -> Any:
    return pickle.loads(base64.b64decode(value.encode("ascii")))


def _assignment_payload(assignment: F4EpisodeAssignment) -> dict[str, Any]:
    return {
        "episode_id": assignment.episode_id,
        "ppo_seat": assignment.ppo_seat,
        "composition": assignment.composition.name,
        "opponents_by_seat": list(assignment.opponents_by_seat),
    }


def _assignment_from_payload(payload: Mapping[str, Any]) -> F4EpisodeAssignment:
    opponents = tuple(None if item is None else str(item) for item in payload["opponents_by_seat"])
    return F4EpisodeAssignment(
        int(payload["episode_id"]),
        int(payload["ppo_seat"]),
        _parse_composition(str(payload["composition"])),
        opponents,
    )


def capture_f4_rng_state(lanes: Sequence[SelfPlayLane]) -> dict[str, Any]:
    state = capture_rng_state()
    state["environment_rng"] = [
        _encode(lane.env.state.rng.getstate())
        if getattr(lane.env, "state", None) is not None
        else None
        for lane in lanes
    ]
    return state


def restore_f4_rng_state(state: Mapping[str, Any], lanes: Sequence[SelfPlayLane]) -> None:
    """Reject missing/truncated environment streams before changing global RNGs."""
    raw = state.get("environment_rng")
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or len(raw) != len(lanes):
        raise ValueError("complete environment RNG state required")
    decoded = []
    for lane, encoded in zip(lanes, raw, strict=True):
        active = getattr(lane.env, "state", None) is not None
        if active != (encoded is not None):
            raise ValueError("environment RNG activity differs")
        value = _decode(str(encoded)) if active else None
        if active:
            assert value is not None
            random.Random().setstate(value)
        decoded.append(value)
    restore_rng_state(state)
    for lane, value in zip(lanes, decoded, strict=True):
        if value is not None:
            lane.env.state.rng.setstate(value)


def _advance_fixed_opponents(lane: SelfPlayLane) -> None:
    while not lane.env.done and lane.env.agent_selection != lane.ppo_seat:
        actor = lane.env.agent_selection
        decision = lane.env.state.pending_decision
        if decision is None:
            raise RuntimeError("Stage F.4 opponent lane has no pending decision")
        opponent = lane.opponents.get(actor)
        if opponent is None:
            raise RuntimeError(f"Stage F.4 lane has no policy for seat {actor}")
        mask = lane.env.action_mask(actor)
        if not any(mask):
            raise RuntimeError("Stage F.4 opponent encountered an empty action mask")
        action = opponent.act(lane.env.observe(actor), decision, mask)
        if not 0 <= action < len(mask) or not mask[action]:
            raise RuntimeError("Stage F.4 opponent returned an illegal action")
        lane.env.step(action)


class F4PPORollout:
    """Collect fixed-length PPO rollouts with five sample-weighted buckets."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        compositions: Sequence[F4Composition],
        frozen_policies: Mapping[str, Policy],
        *,
        phase: str = F4_PHASE,
        game_config: GameConfig | None = None,
        episode_start: int = 0,
        distribution_state: Mapping[str, Any] | None = None,
        health_state: Mapping[str, int] | None = None,
        training_seed_base: int = 110_000_000,
        training_seed_stride: int = 1_000_003,
        scheduler_state: Mapping[str, Any] | None = None,
        stage_state: Mapping[str, Any] | None = None,
        opponent_registry: Mapping[str, Any] | None = None,
        opponent_hashes: Mapping[str, str] | None = None,
        learner_seat_formula: str = "balanced_per_bucket",
        observation_encoder: Callable[
            [Mapping[str, Any]], np.ndarray[Any, Any]
        ] = encode_policy_observation,
        batch_observation_encoder: Callable[[Sequence[Mapping[str, Any]]], np.ndarray[Any, Any]]
        | None = None,
        observation_validator: Callable[[Mapping[str, Any]], None] | None = None,
        policy_input_dimension: int | None = None,
        sample_hook: Callable[..., None] | None = None,
    ) -> None:
        if episode_start < 0 or training_seed_base < 0 or training_seed_stride <= 0:
            raise ValueError("invalid Stage F.4 episode or seed cursor")
        self.model = model
        self.config = config
        self.phase = phase
        self.compositions = tuple(compositions)
        self.frozen_policies = dict(frozen_policies)
        self.training_seed_base = training_seed_base
        self.training_seed_stride = training_seed_stride
        self.sample_scheduler = F4SampleWeightedScheduler(
            self.compositions,
            learner_seat_formula=learner_seat_formula,
            state=scheduler_state,
        )
        if self.sample_scheduler.next_episode_id != episode_start:
            raise ValueError("F.4 scheduler cursor does not match episode cursor")
        self.vector_env = VectorPuertoRicoEnv(config.num_envs, game_config or GameConfig())
        self.lanes = [SelfPlayLane(env=env, opponents={}) for env in self.vector_env.envs]
        self._next_episode_id = episode_start
        self.episodes_started = 0
        self.episodes_completed = 0
        self.episode_returns: list[float] = []
        self.episode_lengths: list[int] = []
        self._episode_assignments: dict[int, F4EpisodeAssignment] = {}
        self._distribution: dict[str, dict[str, Any]] = {}
        self._total_samples = 0
        self._initialized = False
        self.opponent_registry = dict(opponent_registry or f4_registry_manifest())
        self.opponent_hashes = dict(opponent_hashes or {})
        self.observation_encoder = observation_encoder
        self.batch_observation_encoder = batch_observation_encoder
        self.observation_validator = observation_validator
        # Optional diagnostics hook.  The default collector path does not
        # observe or call it, so ordinary F4 behavior remains unchanged.
        self.sample_hook = sample_hook
        self.policy_input_dimension = (
            policy_input_size() if policy_input_dimension is None else int(policy_input_dimension)
        )
        if self.policy_input_dimension <= 0:
            raise ValueError("policy input dimension must be positive")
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
        if stage_state is not None:
            self._restore_stage_state(stage_state)

    @property
    def next_episode_id(self) -> int:
        return self._next_episode_id

    @staticmethod
    def _record_template() -> dict[str, Any]:
        return {
            "episode_count": 0,
            "sample_count": 0,
            "learner_seats": {str(seat): 0 for seat in range(4)},
            "composition_counts": {},
        }

    def _restore_distribution(self, snapshot: Mapping[str, Any]) -> None:
        self._total_samples = int(snapshot.get("total_samples", 0))
        raw = snapshot.get("buckets", {})
        if not isinstance(raw, Mapping):
            raise ValueError("F.4 distribution buckets are malformed")
        for bucket, value in raw.items():
            if not isinstance(value, Mapping):
                raise ValueError("F.4 distribution bucket is malformed")
            item = self._record_template()
            item["episode_count"] = int(value.get("episode_count", 0))
            item["sample_count"] = int(value.get("sample_count", 0))
            seats = value.get("learner_seats", {})
            if isinstance(seats, Mapping):
                for seat in range(4):
                    item["learner_seats"][str(seat)] = int(seats.get(str(seat), 0))
            compositions = value.get("composition_counts", {})
            if isinstance(compositions, Mapping):
                item["composition_counts"] = {
                    str(key): int(count) for key, count in compositions.items()
                }
            self._distribution[str(bucket)] = item

    def _make_opponent(self, token: str, episode_id: int, seat: int) -> Policy:
        if token == "R":
            return RandomBot(
                seed=self.training_seed_base + self.training_seed_stride * episode_id + 1_009 * seat
            )
        if token == "S_OLD":
            return LegacyStrategicHeuristicBot()
        if token == "S_NEW":
            return StrategicHeuristicBot()
        if token in EXPERT_BOT_LABELS:
            return expert_bot_for_label(token)
        try:
            return self.frozen_policies[token]
        except KeyError as error:
            raise RuntimeError(f"Stage F.4 has no frozen policy for {token}") from error

    def _start_lane(self, lane: SelfPlayLane) -> None:
        episode_id = self._next_episode_id
        scheduled = self.sample_scheduler.next_assignment(episode_id)
        self._next_episode_id += 1
        assignment = scheduled.assignment
        lane.episode_id = episode_id
        lane.ppo_seat = assignment.ppo_seat
        lane.composition = f"{scheduled.bucket}:{assignment.composition.name}"
        lane.opponents = {
            seat: self._make_opponent(token, episode_id, seat)
            for seat, token in enumerate(assignment.opponents_by_seat)
            if token is not None
        }
        self._episode_assignments[episode_id] = assignment
        bucket_record = self._distribution.setdefault(scheduled.bucket, self._record_template())
        bucket_record["episode_count"] += 1
        bucket_record["learner_seats"][str(assignment.ppo_seat)] += 1
        name = assignment.composition.name
        bucket_record["composition_counts"][name] = (
            bucket_record["composition_counts"].get(name, 0) + 1
        )
        self.episodes_started += 1
        lane.env.reset(seed=self.training_seed_base + self.training_seed_stride * episode_id)
        _advance_fixed_opponents(lane)
        if self.observation_validator is not None and not lane.env.done:
            self.observation_validator(lane.env.observe(lane.ppo_seat))

    def _validate_policy_inputs(self) -> None:
        for lane in self.lanes:
            mask = lane.env.action_mask(lane.ppo_seat)
            if not any(mask):
                self.health["empty_mask_failures"] += 1
                raise RuntimeError("Stage F.4 learner encountered an empty action mask")

    def _record_samples(self, buffer: RolloutBuffer) -> None:
        batch = buffer.flattened()
        episode_ids = batch["episode_ids"].astype(np.int64, copy=False)
        unique_ids, counts = np.unique(episode_ids, return_counts=True)
        for episode_id, count in zip(unique_ids.tolist(), counts.tolist(), strict=True):
            bucket = self.sample_scheduler._episode_buckets[str(int(episode_id))]
            self._distribution[bucket]["sample_count"] += int(count)
            self._total_samples += int(count)
            self.sample_scheduler.record_samples(int(episode_id), int(count))
        done_ids = np.unique(episode_ids[batch["dones"].astype(bool, copy=False)])
        for episode_id in done_ids.tolist():
            self.sample_scheduler.complete_episode(int(episode_id))

    def distribution_snapshot(self) -> dict[str, Any]:
        buckets: dict[str, Any] = {}
        for bucket in F4_BUCKETS:
            raw = self._distribution.get(bucket, self._record_template())
            count = int(raw["sample_count"])
            buckets[bucket] = {
                "episode_count": int(raw["episode_count"]),
                "sample_count": count,
                "percentage_training": count / self._total_samples if self._total_samples else 0.0,
                "learner_seats": dict(raw["learner_seats"]),
                "composition_counts": dict(raw["composition_counts"]),
            }
        return {"total_samples": self._total_samples, "buckets": buckets}

    def state_snapshot(self) -> dict[str, Any]:
        assignments: list[dict[str, Any]] = []
        lanes: list[dict[str, Any]] = []
        for lane in self.lanes:
            assignment = self._episode_assignments.get(lane.episode_id)
            if assignment is None:
                raise RuntimeError(f"missing F.4 assignment for episode {lane.episode_id}")
            assignments.append(_assignment_payload(assignment))
            lanes.append(
                {
                    "episode_id": lane.episode_id,
                    "ppo_seat": lane.ppo_seat,
                    "composition": lane.composition,
                    "environment": _encode(lane.env),
                }
            )
        return {
            "protocol": "stage_f4_checkpoint_state_v1",
            "phase": self.phase,
            "episodes_started": self.episodes_started,
            "episodes_completed": self.episodes_completed,
            "episode_returns": list(self.episode_returns),
            "episode_lengths": list(self.episode_lengths),
            "episode_cursor": self.next_episode_id,
            "curriculum_cursor": self.next_episode_id,
            "seed_cursor": self.sample_scheduler.seed_cursor,
            "distribution": self.distribution_snapshot(),
            "sample_weighted_scheduler": self.sample_scheduler.state_snapshot(),
            "active_assignments": assignments,
            "learner_seat_state": [
                {"episode_id": lane.episode_id, "ppo_seat": lane.ppo_seat} for lane in self.lanes
            ],
            "lanes": lanes,
            "opponent_registry": dict(self.opponent_registry),
            "opponent_hashes": dict(self.opponent_hashes),
            "rng_state": capture_f4_rng_state(self.lanes),
            "health": dict(self.health),
            "no_new_snapshots": True,
        }

    def _restore_stage_state(self, state: Mapping[str, Any]) -> None:
        if state.get("protocol") != "stage_f4_checkpoint_state_v1":
            raise ValueError("unsupported Stage F.4 checkpoint state protocol")
        if int(state.get("episode_cursor", -1)) != self.sample_scheduler.next_episode_id:
            raise ValueError("F.4 checkpoint episode cursor is not continuous")
        self.episodes_started = int(state.get("episodes_started", 0))
        self.episodes_completed = int(state.get("episodes_completed", 0))
        self.episode_returns = [float(value) for value in state.get("episode_returns", [])]
        self.episode_lengths = [int(value) for value in state.get("episode_lengths", [])]
        raw_assignments = state.get("active_assignments", [])
        raw_lanes = state.get("lanes", [])
        if not isinstance(raw_assignments, Sequence) or not isinstance(raw_lanes, Sequence):
            raise ValueError("F.4 active lanes are malformed")
        if len(raw_lanes) != len(self.lanes) or len(raw_assignments) != len(self.lanes):
            raise ValueError("F.4 active lane count does not match num_envs")
        for index, (raw_assignment, raw_lane) in enumerate(
            zip(raw_assignments, raw_lanes, strict=True)
        ):
            if not isinstance(raw_assignment, Mapping) or not isinstance(raw_lane, Mapping):
                raise ValueError("F.4 active lane record is malformed")
            assignment = _assignment_from_payload(raw_assignment)
            restored_env = _decode(str(raw_lane["environment"]))
            if restored_env.ruleset_version != self.lanes[index].env.ruleset_version:
                raise ValueError("F.4 restored environment ruleset mismatch")
            self.lanes[index].env = restored_env
            self.vector_env.envs[index] = restored_env
            lane = self.lanes[index]
            lane.episode_id = assignment.episode_id
            lane.ppo_seat = assignment.ppo_seat
            lane.composition = str(raw_lane.get("composition", assignment.composition.name))
            lane.opponents = {
                seat: self._make_opponent(token, assignment.episode_id, seat)
                for seat, token in enumerate(assignment.opponents_by_seat)
                if token is not None
            }
            self._episode_assignments[assignment.episode_id] = assignment
        self._initialized = True

    def collect(self, steps: int | None = None) -> tuple[RolloutBuffer, dict[str, Any]]:
        t = require_torch()
        device = t.device(self.config.device)
        steps_to_collect = self.config.rollout_steps if steps is None else int(steps)
        if not 0 < steps_to_collect <= self.config.rollout_steps:
            raise ValueError("F.4 rollout steps must be within rollout_steps")
        buffer = RolloutBuffer(
            steps_to_collect,
            self.config.num_envs,
            self.policy_input_dimension,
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
            sample_observations = (
                tuple(lane.env.observe(lane.ppo_seat) for lane in self.lanes)
                if self.sample_hook is not None
                else None
            )
            try:
                rows = _policy_steps(
                    self.model,
                    tuple(lane.env for lane in self.lanes),
                    tuple(lane.ppo_seat for lane in self.lanes),
                    device,
                    deterministic=False,
                    observation_encoder=self.observation_encoder,
                    batch_observation_encoder=self.batch_observation_encoder,
                )
            except ValueError as error:
                if "NaN" in str(error) or "Inf" in str(error):
                    self.health["nan_count"] += 1
                raise
            for env_index, (lane, row) in enumerate(zip(self.lanes, rows, strict=True)):
                action, log_prob, value, encoded, mask = row
                if not 0 <= action < len(mask) or not mask[action]:
                    self.health["illegal_actions"] += 1
                    raise RuntimeError("Stage F.4 learner sampled an illegal action")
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
                if self.sample_hook is not None:
                    if sample_observations is None:
                        raise RuntimeError("F.4 sample hook observations were not captured")
                    self.sample_hook(
                        step_index,
                        env_index,
                        lane,
                        sample_observations[env_index],
                        row,
                        reward,
                        done,
                    )
                if done:
                    self.episodes_completed += 1
                    self.episode_returns.append(reward)
                    if lane.env.state is not None:
                        self.episode_lengths.append(len(lane.env.state.semantic_actions))
                    self._start_lane(lane)
            if buffer.index != step_index + 1:
                raise RuntimeError("Stage F.4 rollout did not populate every lane")
        last_values = np.zeros(self.config.num_envs, dtype=np.float32)
        active_indices = [index for index, lane in enumerate(self.lanes) if not lane.env.done]
        if active_indices:
            rows = _policy_steps(
                self.model,
                tuple(self.lanes[index].env for index in active_indices),
                tuple(self.lanes[index].ppo_seat for index in active_indices),
                device,
                deterministic=False,
                observation_encoder=self.observation_encoder,
                batch_observation_encoder=self.batch_observation_encoder,
            )
            for index, row in zip(active_indices, rows, strict=True):
                last_values[index] = row[2]
        if not np.isfinite(last_values).all():
            self.health["nan_count"] += 1
            raise FloatingPointError("Stage F.4 last values contain NaN or Inf")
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


def save_stage_f4_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f4_state: Mapping[str, Any],
) -> Path:
    """Atomically save PPO tensors and the complete F.4 recovery envelope."""

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    try:
        save_checkpoint(
            temporary,
            model,
            optimizer,
            config,
            global_env_steps,
            update_count,
            seed,
            episode_cursor,
        )
        t = require_torch()
        payload = t.load(temporary, map_location=config.device, weights_only=False)
        payload["stage_f4_state"] = dict(stage_f4_state)
        t.save(payload, temporary)
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return output


def load_stage_f4_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f4_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("checkpoint stage_f4_state is malformed")
    return dict(value)


def checkpoint_identity_f4(path: str | Path, config: PPOConfig) -> dict[str, Any]:
    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    return {
        "path": str(Path(path)),
        "sha256": sha256_file(path),
        "global_env_steps": int(payload["global_env_steps"]),
        "update_count": int(payload["update_count"]),
        "episode_cursor": int(payload.get("episode_cursor", 0)),
        "optimizer_state_entries": len(payload.get("optimizer_state", {}).get("state", {})),
        "has_stage_f4_state": isinstance(payload.get("stage_f4_state"), Mapping),
    }


def validate_f4_seed_namespaces(config: Mapping[str, Any]) -> dict[str, Any]:
    raw = config.get("seed_namespaces", {})
    if not isinstance(raw, Mapping):
        return {"status": "FAIL", "errors": ["seed_namespaces must be an object"]}
    return validate_seed_namespaces(raw)


def build_f4_frozen_policies(
    pool: HistoricalPolicyPool,
    model_policies: Mapping[str, Policy],
) -> dict[str, Policy]:
    """Merge historical PPO policies; strategic and experts are instantiated per lane."""

    required = {item.snapshot_id for item in pool.snapshots}
    missing = sorted(required - set(model_policies))
    if missing:
        raise ValueError(f"missing F.4 historical policies: {missing}")
    return dict(model_policies)


__all__ = [
    "EXPECTED_EXPERT_POOL",
    "EXPECTED_EXPERT_REGISTRY_HASH",
    "F4_ABSOLUTE_CAP",
    "F4_BUCKET_COMPOSITIONS",
    "F4_BUCKET_FLOORS",
    "F4_BUCKETS",
    "F4_EXPECTED_EPISODE_SAMPLES",
    "F4_MILESTONE_OFFSETS",
    "F4_PHASE",
    "F4_REQUIRED_SEED_NAMESPACES",
    "F4_TARGET_MIX",
    "F4Composition",
    "F4EpisodeAssignment",
    "F4PPORollout",
    "F4SampleWeightedScheduler",
    "F4ScheduledAssignment",
    "F4_MAX_ADDITIONAL_STEPS",
    "F4_RECOVERY_STEPS",
    "F4_WARMUP_STEPS",
    "OFFICIAL_D0_SHA256",
    "OFFICIAL_D0_STEP",
    "STAGE_F4_PROTOCOL",
    "build_f4_frozen_policies",
    "checkpoint_identity_f4",
    "default_f4_compositions",
    "f4_compositions_from_config",
    "f4_registry_manifest",
    "load_stage_f4_state",
    "restore_f4_rng_state",
    "save_stage_f4_checkpoint",
    "scheduler_assignment_digest",
    "simulate_f4_curriculum",
    "strategic_pool_manifest",
    "validate_f4_config",
    "validate_f4_sample_floors",
    "validate_f4_seed_namespaces",
    "validate_scheduler_resume_and_determinism",
    "verify_frozen_opponents",
]
