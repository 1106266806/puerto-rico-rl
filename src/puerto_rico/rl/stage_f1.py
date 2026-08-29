"""Stage F.1 cross-round protocol and sample-weighted curriculum repair.

This module contains no PPO update loop.  The scheduler is a future-training
adapter that chooses the next episode from accumulated environment-sample
debt, while the dry-run helpers exercise it with the episode-length evidence
observed in Prompt 15.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Any, cast

from puerto_rico.rl.stage_e import EpisodeAssignment, OpponentComposition
from puerto_rico.rl.stage_f import BUCKET_FLOORS, BUCKETS, TARGET_MIX

STAGE_F1_PROTOCOL = "ppo_stage_f1_sample_weighted_curriculum_v1"
OFFICIAL_D0_STEP = 1_300_000
OFFICIAL_D0_SHA256 = "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90"
PRESERVED_STAGE_F_GUARDS: tuple[str, ...] = (
    "sss_retention",
    "conversion_guard",
    "role_guard",
    "colonist_capacity_guard",
    "game_pace_guard",
    "rrr_retention",
    "abc_retention",
    "expert_style_guard",
    "mixed_strategic_guard",
    "latest_not_best",
)

F1_BUCKET_COMPOSITIONS: dict[str, tuple[str, ...]] = {
    "HISTORICAL": (
        "D0+A+B",
        "D0+A+C",
        "D0+B+C",
        "A+B+C",
        "D0+D0+A",
        "D0+D0+B",
        "D0+D0+C",
    ),
    "STRATEGIC_HEAVY": ("S+S+S", "S+S+D0", "S+S+A", "S+S+B", "S+S+C"),
    "HUMAN_EXPERT_STYLES": (
        "SLD_v3+QB_v3+HHE_v3",
        "SLD_v3+QB_v3+S",
        "SLD_v3+HHE_v3+S",
        "QB_v3+HHE_v3+S",
        "SLD_v3+QB_v3+D0",
        "SLD_v3+HHE_v3+D0",
        "QB_v3+HHE_v3+D0",
    ),
    "MIXED_ANCHORS": (
        "S+D0+SLD_v3",
        "S+D0+QB_v3",
        "S+D0+HHE_v3",
        "R+S+SLD_v3",
        "R+S+QB_v3",
        "R+S+HHE_v3",
        "D0+A+SLD_v3",
        "D0+B+QB_v3",
        "D0+C+HHE_v3",
    ),
}

F1_SLOT_SCHEDULE: tuple[str, ...] = (
    "HISTORICAL",
    "STRATEGIC_HEAVY",
    "HUMAN_EXPERT_STYLES",
    "MIXED_ANCHORS",
    "STRATEGIC_HEAVY",
    "HISTORICAL",
    "HUMAN_EXPERT_STYLES",
    "MIXED_ANCHORS",
    "HISTORICAL",
    "STRATEGIC_HEAVY",
    "HUMAN_EXPERT_STYLES",
    "MIXED_ANCHORS",
    "STRATEGIC_HEAVY",
    "HISTORICAL",
    "HUMAN_EXPERT_STYLES",
    "MIXED_ANCHORS",
    "HISTORICAL",
    "STRATEGIC_HEAVY",
    "HUMAN_EXPERT_STYLES",
    "STRATEGIC_HEAVY",
)

# Prompt 15's distribution gives the following approximate learner env-step
# lengths.  They are estimates for scheduling, not fabricated game results.
DEFAULT_EXPECTED_EPISODE_SAMPLES: dict[str, float] = {
    "HISTORICAL": 125.8412,
    "STRATEGIC_HEAVY": 181.2056,
    "HUMAN_EXPERT_STYLES": 181.8581,
    "MIXED_ANCHORS": 188.9534,
}

DEFAULT_DRY_RUN_LENGTHS: dict[str, tuple[int, ...]] = {
    bucket: (max(1, round(length)),) for bucket, length in DEFAULT_EXPECTED_EPISODE_SAMPLES.items()
}


def _parse_composition(value: str) -> OpponentComposition:
    tokens = tuple(cast(Any, item) for item in value.split("+") if item)
    return OpponentComposition(tokens)


def default_f1_compositions() -> tuple[OpponentComposition, ...]:
    """Return the deterministic 20-slot composition order for future F.2."""

    cursors = {bucket: 0 for bucket in BUCKETS}
    result: list[OpponentComposition] = []
    for bucket in F1_SLOT_SCHEDULE:
        options = F1_BUCKET_COMPOSITIONS[bucket]
        result.append(_parse_composition(options[cursors[bucket] % len(options)]))
        cursors[bucket] += 1
    return tuple(result)


def f1_composition_bucket(value: str | OpponentComposition) -> str:
    """Resolve a v3 composition to one of the four repaired buckets."""

    name = value if isinstance(value, str) else value.name
    for bucket, compositions in F1_BUCKET_COMPOSITIONS.items():
        if name in compositions:
            return bucket
    # Historical Prompt 15 compositions are accepted for regression tests and
    # are mapped by replacing only the frozen expert label suffix.
    legacy_name = (
        name.replace("SLD_v3", "SLD_v2").replace("QB_v3", "QB_v2").replace("HHE_v3", "HHE_v2")
    )
    legacy_groups = {
        "HISTORICAL": {
            "D0+A+B",
            "D0+A+C",
            "D0+B+C",
            "A+B+C",
            "D0+D0+A",
            "D0+D0+B",
            "D0+D0+C",
        },
        "STRATEGIC_HEAVY": {"S+S+S", "S+S+D0", "S+S+A", "S+S+B", "S+S+C"},
        "HUMAN_EXPERT_STYLES": {
            "SLD_v2+QB_v2+HHE_v2",
            "SLD_v2+QB_v2+S",
            "SLD_v2+HHE_v2+S",
            "QB_v2+HHE_v2+S",
            "SLD_v2+QB_v2+D0",
            "SLD_v2+HHE_v2+D0",
            "QB_v2+HHE_v2+D0",
        },
        "MIXED_ANCHORS": {
            "S+D0+SLD_v2",
            "S+D0+QB_v2",
            "S+D0+HHE_v2",
            "R+S+SLD_v2",
            "R+S+QB_v2",
            "R+S+HHE_v2",
            "D0+A+SLD_v2",
            "D0+B+QB_v2",
            "D0+C+HHE_v2",
        },
    }
    for bucket, names in legacy_groups.items():
        if legacy_name in names:
            return bucket
    raise ValueError(f"composition is not part of the Stage F.1 curriculum: {name!r}")


def validate_f1_curriculum_contract(
    target_mix: Mapping[str, float] = TARGET_MIX,
    floors: Mapping[str, float] = BUCKET_FLOORS,
) -> dict[str, Any]:
    """Validate targets, floors, and v3 expert composition coverage."""

    errors: list[str] = []
    targets = {bucket: float(target_mix.get(bucket, -1.0)) for bucket in BUCKETS}
    floor_values = {bucket: float(floors.get(bucket, -1.0)) for bucket in BUCKETS}
    slot_counts = {bucket: F1_SLOT_SCHEDULE.count(bucket) for bucket in BUCKETS}
    if any(value < 0 for value in targets.values()) or abs(sum(targets.values()) - 1.0) > 1e-9:
        errors.append("target mix must contain all buckets and sum to one")
    if any(value < 0 or value > 1 for value in floor_values.values()):
        errors.append("bucket floors must be between zero and one")
    if any(
        slot_counts[bucket] / len(F1_SLOT_SCHEDULE) < floor_values[bucket] for bucket in BUCKETS
    ):
        errors.append("slot schedule violates a sample floor declaration")
    if any("_v3" in name for name in F1_BUCKET_COMPOSITIONS["HISTORICAL"]):
        errors.append("v3 expert labels leaked into historical compositions")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "target_mix": targets,
        "bucket_floors": floor_values,
        "slot_counts": slot_counts,
        "slot_shares": {bucket: slot_counts[bucket] / len(F1_SLOT_SCHEDULE) for bucket in BUCKETS},
        "expert_labels": ["SLD_v3", "QB_v3", "HHE_v3"],
    }


def validate_stage_f1_guard_contract(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate preserved Stage F guards and the future-only F.2 boundary."""

    errors: list[str] = []
    guards = config.get("guards", {})
    if not isinstance(guards, Mapping):
        guards = {}
    missing_or_disabled = [
        name for name in PRESERVED_STAGE_F_GUARDS if not bool(guards.get(name, False))
    ]
    if missing_or_disabled:
        errors.append(
            "disabled or missing preserved Stage F guards: " + ", ".join(missing_or_disabled)
        )
    starting = config.get("starting_champion", {})
    if not isinstance(starting, Mapping):
        starting = {}
    if str(starting.get("id")) != "D0":
        errors.append("future training must start from official D0")
    if int(starting.get("global_step", -1)) != OFFICIAL_D0_STEP:
        errors.append("future training start step is not D0 1.3M")
    if str(starting.get("sha256", "")).upper() != OFFICIAL_D0_SHA256:
        errors.append("future training start hash is not the official D0 hash")
    if bool(config.get("training_enabled", True)):
        errors.append("Stage F.2 config must remain training-disabled during F.1")
    curriculum = config.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        curriculum = {}
    mix = validate_f1_curriculum_contract(
        curriculum.get("target_mix", TARGET_MIX),
        curriculum.get("bucket_floors", BUCKET_FLOORS),
    )
    return {
        "status": "PASS" if not errors and mix["status"] == "PASS" else "FAIL",
        "errors": errors,
        "guard_names": list(PRESERVED_STAGE_F_GUARDS),
        "guards": {name: bool(guards.get(name, False)) for name in PRESERVED_STAGE_F_GUARDS},
        "curriculum": mix,
        "official_champion": {
            "id": starting.get("id"),
            "global_step": starting.get("global_step"),
            "sha256": starting.get("sha256"),
        },
        "training_enabled": bool(config.get("training_enabled", True)),
        "latest_not_best_preserved": bool(guards.get("latest_not_best", False)),
    }


def _bucket_shares(counters: Mapping[str, int]) -> dict[str, float]:
    total = sum(int(counters.get(bucket, 0)) for bucket in BUCKETS)
    return {bucket: int(counters.get(bucket, 0)) / total if total else 0.0 for bucket in BUCKETS}


def validate_sample_floors(
    shares: Mapping[str, float],
    floors: Mapping[str, float] = BUCKET_FLOORS,
    target_mix: Mapping[str, float] = TARGET_MIX,
    max_target_deviation: float = 0.03,
) -> dict[str, Any]:
    """Validate floor and absolute target-deviation requirements."""

    values = {bucket: float(shares.get(bucket, 0.0)) for bucket in BUCKETS}
    floor_checks = {
        f"{bucket}_floor": values[bucket] >= float(floors[bucket]) for bucket in BUCKETS
    }
    deviations = {bucket: values[bucket] - float(target_mix[bucket]) for bucket in BUCKETS}
    target_checks = {
        f"{bucket}_target_deviation": abs(deviations[bucket]) <= max_target_deviation
        for bucket in BUCKETS
    }
    checks = {
        **floor_checks,
        **target_checks,
        "shares_sum_to_one": abs(sum(values.values()) - 1.0) <= 1e-9,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "shares": values,
        "floors": {bucket: float(floors[bucket]) for bucket in BUCKETS},
        "target_mix": {bucket: float(target_mix[bucket]) for bucket in BUCKETS},
        "target_deviation": deviations,
        "checks": checks,
        "max_target_deviation": max_target_deviation,
    }


@dataclass(frozen=True, slots=True)
class SampleWeightedEpisodeAssignment:
    """An assignment with the bucket selected by sample debt."""

    assignment: EpisodeAssignment
    bucket: str
    expected_samples: int

    @property
    def episode_id(self) -> int:
        return self.assignment.episode_id


class SampleWeightedCurriculumScheduler:
    """Deterministic debt scheduler whose objective is environment samples.

    A bucket is selected using its projected target/floor debt after adding an
    estimated episode.  Once the episode finishes, callers record the actual
    learner env steps; those actual counts, not episode counts, drive the next
    choice.  No random source is used, so the state snapshot is sufficient for
    exact continuation.
    """

    protocol = STAGE_F1_PROTOCOL

    def __init__(
        self,
        compositions: Sequence[OpponentComposition] | None = None,
        *,
        target_mix: Mapping[str, float] = TARGET_MIX,
        floors: Mapping[str, float] = BUCKET_FLOORS,
        expected_episode_samples: Mapping[str, float] = DEFAULT_EXPECTED_EPISODE_SAMPLES,
        rolling_window_episodes: int = 20,
        state: Mapping[str, Any] | None = None,
    ) -> None:
        self.compositions = tuple(compositions or default_f1_compositions())
        if not self.compositions:
            raise ValueError("sample-weighted curriculum requires compositions")
        for composition in self.compositions:
            f1_composition_bucket(composition)
        self.target_mix = {bucket: float(target_mix[bucket]) for bucket in BUCKETS}
        self.floors = {bucket: float(floors[bucket]) for bucket in BUCKETS}
        if abs(sum(self.target_mix.values()) - 1.0) > 1e-9:
            raise ValueError("sample-weighted target mix must sum to one")
        self.expected_episode_samples = {
            bucket: float(expected_episode_samples.get(bucket, 1.0)) for bucket in BUCKETS
        }
        if any(value <= 0 for value in self.expected_episode_samples.values()):
            raise ValueError("expected episode samples must be positive")
        if rolling_window_episodes <= 0:
            raise ValueError("rolling sample window must be positive")
        self._rolling_window_episodes = int(rolling_window_episodes)
        self._by_bucket = {
            bucket: tuple(
                item for item in self.compositions if f1_composition_bucket(item) == bucket
            )
            for bucket in BUCKETS
        }
        if any(not values for values in self._by_bucket.values()):
            raise ValueError("each sample-weighted bucket needs at least one composition")
        self._composition_cursors = {bucket: 0 for bucket in BUCKETS}
        self._bucket_samples = {bucket: 0 for bucket in BUCKETS}
        self._bucket_decisions = {bucket: 0 for bucket in BUCKETS}
        self._bucket_episodes = {bucket: 0 for bucket in BUCKETS}
        self._learner_seats = {bucket: {str(seat): 0 for seat in range(4)} for bucket in BUCKETS}
        self._episode_buckets: dict[str, str] = {}
        # A learner episode can cross several fixed-size PPO rollouts.  Keep
        # its partial sample count so a checkpoint resume cannot lose or
        # double-count the tail of an active episode.
        self._episode_sample_counters: dict[str, int] = {}
        self._pending: set[str] = set()
        self._rolling_sample_history: list[tuple[str, int]] = []
        self._next_episode_id = 0
        if state is not None:
            self._restore(state)

    @property
    def next_episode_id(self) -> int:
        return self._next_episode_id

    @property
    def seed_cursor(self) -> int:
        """The scheduler uses the episode cursor as its deterministic seed cursor."""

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
        current_total = sum(self._bucket_samples.values())
        projected_total = max(estimate, current_total + estimate)
        projected_share = (self._bucket_samples[bucket] + estimate) / projected_total
        floor_debt = self.floors[bucket] * projected_total - self._bucket_samples[bucket]
        target_debt = self.target_mix[bucket] * projected_total - self._bucket_samples[bucket]
        return projected_share, floor_debt, target_debt

    def _choose_bucket(self) -> str:
        total = sum(self._bucket_samples.values())
        under_floor = [
            bucket
            for bucket in BUCKETS
            if total == 0 or self._bucket_samples[bucket] / total < self.floors[bucket]
        ]
        candidates = under_floor or list(BUCKETS)
        if under_floor:

            def key(bucket: str) -> tuple[float, float, int]:
                return (
                    self._projected(bucket)[1],
                    self._projected(bucket)[2],
                    -BUCKETS.index(bucket),
                )
        else:

            def key(bucket: str) -> tuple[float, float, int]:
                return (
                    self._projected(bucket)[2],
                    self._projected(bucket)[1],
                    -BUCKETS.index(bucket),
                )

        return max(candidates, key=key)

    def _assignment_for(self, episode_id: int, bucket: str) -> EpisodeAssignment:
        options = self._by_bucket[bucket]
        cursor = self._composition_cursors[bucket]
        composition = options[cursor % len(options)]
        self._composition_cursors[bucket] = cursor + 1
        seats = self._learner_seats[bucket]
        minimum = min(seats.values())
        tie_order = [((episode_id + BUCKETS.index(bucket) + offset) % 4) for offset in range(4)]
        ppo_seat = next(seat for seat in tie_order if seats[str(seat)] == minimum)
        permutations_for_composition = tuple(
            sorted({tuple(item) for item in permutations(composition.tokens)})
        )
        permutation_index = (self._bucket_episodes[bucket] // 4) % len(permutations_for_composition)
        remaining_seats = tuple(seat for seat in range(4) if seat != ppo_seat)
        opponents: list[Any] = [None, None, None, None]
        for seat, token in zip(
            remaining_seats, permutations_for_composition[permutation_index], strict=True
        ):
            opponents[seat] = token
        return EpisodeAssignment(
            episode_id=episode_id,
            ppo_seat=ppo_seat,
            composition=composition,
            opponents_by_seat=tuple(opponents),
        )

    def next_assignment(self, episode_id: int | None = None) -> SampleWeightedEpisodeAssignment:
        """Select and register the next episode assignment."""

        requested = self._next_episode_id if episode_id is None else int(episode_id)
        if requested != self._next_episode_id:
            raise ValueError(
                "sample-weighted scheduler expected episode "
                f"{self._next_episode_id}, got {requested}"
            )
        bucket = self._choose_bucket()
        assignment = self._assignment_for(requested, bucket)
        self._next_episode_id += 1
        self._bucket_episodes[bucket] += 1
        self._learner_seats[bucket][str(assignment.ppo_seat)] += 1
        self._episode_buckets[str(requested)] = bucket
        self._episode_sample_counters[str(requested)] = 0
        self._pending.add(str(requested))
        return SampleWeightedEpisodeAssignment(
            assignment=assignment,
            bucket=bucket,
            expected_samples=max(1, round(self.expected_episode_samples[bucket])),
        )

    def assignment(self, episode_id: int | None = None) -> EpisodeAssignment:
        """Return only the core assignment for adapters using the Stage E API."""

        return self.next_assignment(episode_id).assignment

    def record_samples(
        self, episode_id: int, sample_count: int, decision_count: int | None = None
    ) -> None:
        """Add actual learner env steps and decision contributions.

        In the current PPO collector one learner env step corresponds to one
        decision, so the default is equal accounting.  The explicit argument
        leaves room for a future adapter that emits multiple semantic
        decisions per environment transition.
        """

        if sample_count < 0:
            raise ValueError("sample_count cannot be negative")
        decisions = sample_count if decision_count is None else int(decision_count)
        if decisions < 0:
            raise ValueError("decision_count cannot be negative")
        bucket = self._episode_buckets.get(str(episode_id))
        if bucket is None:
            raise KeyError(f"unknown sample-weighted episode {episode_id}")
        if str(episode_id) not in self._pending:
            raise ValueError(f"sample-weighted episode {episode_id} is not pending")
        self._bucket_samples[bucket] += int(sample_count)
        self._bucket_decisions[bucket] += decisions
        self._episode_sample_counters[str(episode_id)] += int(sample_count)

    def record_episode(
        self, episode_id: int, sample_count: int, decision_count: int | None = None
    ) -> None:
        """Record a completed episode and remove its active marker."""

        episode_key = str(episode_id)
        bucket = self._episode_buckets.get(episode_key)
        if bucket is None:
            raise KeyError(f"unknown sample-weighted episode {episode_id}")
        if episode_key not in self._pending:
            raise ValueError(f"sample-weighted episode {episode_id} was already completed")
        self.record_samples(episode_id, sample_count, decision_count)
        self._pending.discard(episode_key)
        self._rolling_sample_history.append((bucket, self._episode_sample_counters[episode_key]))
        self._episode_sample_counters.pop(episode_key, None)
        if len(self._rolling_sample_history) > self._rolling_window_episodes:
            del self._rolling_sample_history[: -self._rolling_window_episodes]

    def complete_episode(self, episode_id: int) -> None:
        """Close an episode after its samples were recorded incrementally."""

        episode_key = str(episode_id)
        bucket = self._episode_buckets.get(episode_key)
        if bucket is None:
            raise KeyError(f"unknown sample-weighted episode {episode_id}")
        if episode_key not in self._pending:
            raise ValueError(f"sample-weighted episode {episode_id} was already completed")
        self._pending.discard(episode_key)
        sample_count = self._episode_sample_counters.pop(episode_key, 0)
        self._rolling_sample_history.append((bucket, sample_count))
        if len(self._rolling_sample_history) > self._rolling_window_episodes:
            del self._rolling_sample_history[: -self._rolling_window_episodes]

    def sample_shares(self) -> dict[str, float]:
        return _bucket_shares(self._bucket_samples)

    def decision_shares(self) -> dict[str, float]:
        """Return the observed decision contribution share by bucket."""

        return _bucket_shares(self._bucket_decisions)

    def rolling_sample_shares(self) -> dict[str, float]:
        """Return sample shares over the latest bounded episode window."""

        counters = {bucket: 0 for bucket in BUCKETS}
        for bucket, sample_count in self._rolling_sample_history:
            counters[bucket] += int(sample_count)
        return _bucket_shares(counters)

    def sample_deficit(self) -> dict[str, float]:
        total = sum(self._bucket_samples.values())
        return {
            bucket: self.target_mix[bucket] * total - self._bucket_samples[bucket]
            for bucket in BUCKETS
        }

    def sequence_manifest(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "compositions": [item.name for item in self.compositions],
            "buckets": {bucket: len(self._by_bucket[bucket]) for bucket in BUCKETS},
            "target_mix": dict(self.target_mix),
            "bucket_floors": dict(self.floors),
            "expected_episode_samples": dict(self.expected_episode_samples),
            "rolling_window_episodes": self._rolling_window_episodes,
        }

    def state_snapshot(self) -> dict[str, Any]:
        """Return all counters/cursors needed for exact future resume."""

        return {
            "protocol": self.protocol,
            "compositions": [item.name for item in self.compositions],
            "target_mix": dict(self.target_mix),
            "bucket_floors": dict(self.floors),
            "expected_episode_samples": dict(self.expected_episode_samples),
            "rolling_window_episodes": self._rolling_window_episodes,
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
            raise ValueError("unsupported sample-weighted scheduler protocol")
        expected = int(state.get("next_episode_id", 0))
        if expected < 0:
            raise ValueError("sample-weighted episode cursor cannot be negative")
        self._next_episode_id = expected
        rolling_window = int(state.get("rolling_window_episodes", self._rolling_window_episodes))
        if rolling_window <= 0 or rolling_window != self._rolling_window_episodes:
            raise ValueError("scheduler rolling sample window is not continuous")
        self._load_counter_map(
            self._bucket_samples, state.get("bucket_sample_counters", {}), nonnegative=True
        )
        self._load_counter_map(
            self._bucket_decisions, state.get("bucket_decision_counters", {}), nonnegative=True
        )
        self._load_counter_map(
            self._bucket_episodes, state.get("bucket_episode_counters", {}), nonnegative=True
        )
        raw_cursors = state.get("composition_cursors", {})
        if isinstance(raw_cursors, Mapping):
            for bucket in BUCKETS:
                self._composition_cursors[bucket] = int(raw_cursors.get(bucket, 0))
        raw_seats = state.get("learner_seat_counters", {})
        if isinstance(raw_seats, Mapping):
            for bucket in BUCKETS:
                values = raw_seats.get(bucket, {})
                if isinstance(values, Mapping):
                    for seat in range(4):
                        self._learner_seats[bucket][str(seat)] = int(values.get(str(seat), 0))
        raw_episode_buckets = state.get("episode_buckets", {})
        if isinstance(raw_episode_buckets, Mapping):
            for episode_id, bucket in raw_episode_buckets.items():
                if str(bucket) not in BUCKETS:
                    raise ValueError("scheduler state contains an unknown bucket")
                self._episode_buckets[str(episode_id)] = str(bucket)
        raw_episode_samples = state.get("episode_sample_counters", {})
        if isinstance(raw_episode_samples, Mapping):
            for episode_id, count in raw_episode_samples.items():
                value = int(count)
                if value < 0:
                    raise ValueError("scheduler episode sample counters cannot be negative")
                self._episode_sample_counters[str(episode_id)] = value
        raw_pending = state.get("pending_episode_ids", [])
        if isinstance(raw_pending, Sequence) and not isinstance(raw_pending, (str, bytes)):
            self._pending = {str(item) for item in raw_pending}
        for episode_id in self._pending:
            self._episode_sample_counters.setdefault(episode_id, 0)
        if set(self._episode_sample_counters) - self._pending:
            raise ValueError("scheduler has partial samples for a completed episode")
        raw_history = state.get("rolling_sample_history", [])
        if isinstance(raw_history, Sequence) and not isinstance(raw_history, (str, bytes)):
            history: list[tuple[str, int]] = []
            for item in raw_history:
                if not isinstance(item, Sequence) or len(item) != 2:
                    raise ValueError("scheduler rolling sample history is malformed")
                bucket = str(item[0])
                count = int(item[1])
                if bucket not in BUCKETS or count < 0:
                    raise ValueError("scheduler rolling sample history contains invalid data")
                history.append((bucket, count))
            self._rolling_sample_history = history[-self._rolling_window_episodes :]
        if int(state.get("seed_cursor", self._next_episode_id)) != self._next_episode_id:
            raise ValueError("scheduler seed cursor is not continuous with episode cursor")

    @staticmethod
    def _load_counter_map(target: dict[str, int], raw: Any, *, nonnegative: bool) -> None:
        if not isinstance(raw, Mapping):
            raise ValueError("scheduler counters must be objects")
        for bucket in BUCKETS:
            value = int(raw.get(bucket, 0))
            if nonnegative and value < 0:
                raise ValueError("scheduler counters cannot be negative")
            target[bucket] = value


def scheduler_assignment_digest(assignments: Sequence[SampleWeightedEpisodeAssignment]) -> str:
    """Hash an assignment trace for deterministic and resume comparisons."""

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


def simulate_sample_weighted_curriculum(
    total_env_steps: int = 200_000,
    *,
    scheduler: SampleWeightedCurriculumScheduler | None = None,
    episode_lengths: Mapping[str, Sequence[int]] | None = None,
) -> dict[str, Any]:
    """Run a no-PPO scheduler simulation for the requested env-step budget."""

    if total_env_steps <= 0:
        raise ValueError("dry-run env-step budget must be positive")
    active = scheduler or SampleWeightedCurriculumScheduler()
    lengths = episode_lengths or DEFAULT_DRY_RUN_LENGTHS
    indexes = {bucket: 0 for bucket in BUCKETS}
    trace: list[SampleWeightedEpisodeAssignment] = []
    while sum(active.bucket_sample_counts.values()) < total_env_steps:
        assignment = active.next_assignment()
        trace.append(assignment)
        candidates = tuple(
            int(value) for value in lengths.get(assignment.bucket, (assignment.expected_samples,))
        )
        if not candidates or any(value <= 0 for value in candidates):
            raise ValueError("dry-run episode lengths must be positive")
        index = indexes[assignment.bucket] % len(candidates)
        indexes[assignment.bucket] += 1
        remaining = total_env_steps - sum(active.bucket_sample_counts.values())
        active.record_episode(assignment.episode_id, min(remaining, candidates[index]))
    shares = active.sample_shares()
    validation = validate_sample_floors(shares)
    return {
        "protocol": active.protocol,
        "total_env_steps": sum(active.bucket_sample_counts.values()),
        "episodes": active.next_episode_id,
        "bucket_sample_counts": active.bucket_sample_counts,
        "bucket_decision_counts": active.bucket_decision_counts,
        "bucket_episode_counts": active.bucket_episode_counts,
        "sample_shares": shares,
        "decision_shares": active.decision_shares(),
        "rolling_sample_shares": active.rolling_sample_shares(),
        "sample_deficit": active.sample_deficit(),
        "validation": validation,
        "assignment_digest": scheduler_assignment_digest(trace),
        "scheduler_state": active.state_snapshot(),
        "no_ppo_update": True,
    }


def validate_scheduler_resume_and_determinism(
    *,
    first_episodes: int = 37,
    continuation_episodes: int = 83,
) -> dict[str, Any]:
    """Compare uninterrupted, restored, and independently deterministic traces."""

    if first_episodes <= 0 or continuation_episodes <= 0:
        raise ValueError("resume validation episode counts must be positive")
    full = SampleWeightedCurriculumScheduler()
    full_trace: list[SampleWeightedEpisodeAssignment] = []
    for _ in range(first_episodes + continuation_episodes):
        item = full.next_assignment()
        full_trace.append(item)
        full.record_episode(item.episode_id, item.expected_samples)

    prefix = SampleWeightedCurriculumScheduler()
    for _ in range(first_episodes):
        item = prefix.next_assignment()
        prefix.record_episode(item.episode_id, item.expected_samples)
    restored = SampleWeightedCurriculumScheduler(state=prefix.state_snapshot())
    restored_trace: list[SampleWeightedEpisodeAssignment] = []
    for _ in range(continuation_episodes):
        item = restored.next_assignment()
        restored_trace.append(item)
        restored.record_episode(item.episode_id, item.expected_samples)

    independent = SampleWeightedCurriculumScheduler()
    independent_trace: list[SampleWeightedEpisodeAssignment] = []
    for _ in range(first_episodes + continuation_episodes):
        item = independent.next_assignment()
        independent_trace.append(item)
        independent.record_episode(item.episode_id, item.expected_samples)

    expected_continuation = full_trace[first_episodes:]
    return {
        "status": "PASS"
        if scheduler_assignment_digest(restored_trace)
        == scheduler_assignment_digest(expected_continuation)
        and scheduler_assignment_digest(full_trace)
        == scheduler_assignment_digest(independent_trace)
        else "FAIL",
        "resume_continuity": scheduler_assignment_digest(restored_trace)
        == scheduler_assignment_digest(expected_continuation),
        "determinism": scheduler_assignment_digest(full_trace)
        == scheduler_assignment_digest(independent_trace),
        "prefix_episodes": first_episodes,
        "continuation_episodes": continuation_episodes,
        "full_digest": scheduler_assignment_digest(full_trace),
        "restored_continuation_digest": scheduler_assignment_digest(restored_trace),
    }


def reproduce_prompt15_historical_failure(old_share: float = 0.186245) -> dict[str, Any]:
    """Record the observed fixed-slot failure as an immutable regression case."""

    return {
        "old_share": float(old_share),
        "floor": float(BUCKET_FLOORS["HISTORICAL"]),
        "reproduced": float(old_share) < float(BUCKET_FLOORS["HISTORICAL"]),
        "cause": "fixed episode/slot proportions interacted with unequal episode lengths",
    }


__all__ = [
    "DEFAULT_DRY_RUN_LENGTHS",
    "DEFAULT_EXPECTED_EPISODE_SAMPLES",
    "F1_BUCKET_COMPOSITIONS",
    "F1_SLOT_SCHEDULE",
    "STAGE_F1_PROTOCOL",
    "OFFICIAL_D0_SHA256",
    "OFFICIAL_D0_STEP",
    "PRESERVED_STAGE_F_GUARDS",
    "SampleWeightedCurriculumScheduler",
    "SampleWeightedEpisodeAssignment",
    "default_f1_compositions",
    "f1_composition_bucket",
    "reproduce_prompt15_historical_failure",
    "scheduler_assignment_digest",
    "simulate_sample_weighted_curriculum",
    "validate_f1_curriculum_contract",
    "validate_stage_f1_guard_contract",
    "validate_sample_floors",
    "validate_scheduler_resume_and_determinism",
]
