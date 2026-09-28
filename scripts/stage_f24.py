"""F24 frozen-opponent curriculum and experiment invariants.

This module does not change the F4 scheduler or PPO implementation.  The
six-bucket adapter is used only by the F24 pool arm.
"""

from __future__ import annotations

import dataclasses
import math
import os
import shutil
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import permutations
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

from puerto_rico.rl import stage_f4 as f4

PROTOCOL = "stage_f24_frozen_pool_curriculum_v3"
SAFE_OFF_AT = datetime(2026, 9, 29, 12, 30, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
FINALIZATION_SECONDS = 3600
SAMPLES_PER_UPDATE = 2048
TARGET_OPTIONS = (131_072, 262_144)
PILOT_SAMPLES = 16_384
PARENT_GLOBAL_STEPS = 2_348_576
PARENT_SHA256 = "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349"

POOL_BUCKET = "FROZEN_POOL"
POOL_TOKENS = frozenset(("P0", "P1", "P2"))
BUCKET_ORDER = (*f4.F4_BUCKETS, POOL_BUCKET)
POOL_COMPOSITIONS = (
    ("P0", "P0", "P0"),
    ("P1", "P1", "P1"),
    ("P2", "P2", "P2"),
    ("P0", "P1", "P2"),
)
B_TARGET_MIX = {
    **{name: value * 0.8 for name, value in f4.F4_TARGET_MIX.items()},
    POOL_BUCKET: 0.20,
}
B_FLOORS = {**{name: value * 0.8 for name, value in f4.F4_BUCKET_FLOORS.items()}, POOL_BUCKET: 0.15}
B_EXPECTED_SAMPLES = {**f4.F4_EXPECTED_EPISODE_SAMPLES, POOL_BUCKET: 190.0}


def initial_clock(started_at: float) -> dict[str, float]:
    if not math.isfinite(started_at):
        raise ValueError("nonfinite start")
    deadline = SAFE_OFF_AT
    if started_at >= deadline - FINALIZATION_SECONDS:
        raise ValueError("insufficient execution window")
    return {
        "started_at": started_at,
        "deadline_at": deadline,
        "evaluation_finish_at": deadline - FINALIZATION_SECONDS,
        "validation_finish_at": deadline - 300,
        "watchdog_reap_at": deadline - 60,
        "safe_off_at": SAFE_OFF_AT,
    }


def next_barrier(
    target: int, cursors: Mapping[str, int], committed_barriers: Sequence[int]
) -> int | None:
    """Return the only unfinished fairness segment after a validated barrier prefix."""
    run_ids = {"s0A", "s0B", "s1A", "s1B", "s2A", "s2B"}
    step = 65_536
    if set(cursors) != run_ids or target not in (131_072, 262_144):
        raise ValueError("F24 run set or target differs")
    if any(value < 0 or value > target or value % 2048 for value in cursors.values()):
        raise ValueError("F24 committed cursor invalid")
    levels = sorted(committed_barriers)
    if levels != list(range(step, (len(levels) + 1) * step, step)) or any(
        value > target for value in levels
    ):
        raise ValueError("F24 barrier history is not a contiguous prefix")
    floor = levels[-1] if levels else 0
    ceiling = min(target, floor + step)
    if any(not floor <= value <= ceiling for value in cursors.values()):
        raise ValueError("F24 run crossed incomplete fairness barrier")
    return None if floor == target else ceiling


def choose_budget(
    manifest: Mapping[str, Any],
    now: float,
    pilot_cycle_seconds: float,
    eval_estimates: Sequence[float],
) -> dict[str, float | int] | None:
    values = (now, pilot_cycle_seconds, *eval_estimates)
    if len(eval_estimates) != 3 or not all(math.isfinite(x) for x in values):
        raise ValueError("invalid timing evidence")
    if pilot_cycle_seconds <= 0 or any(x <= 0 for x in eval_estimates):
        raise ValueError("nonpositive timing evidence")
    if now < float(manifest["started_at"]):
        raise ValueError("clock precedes manifest")
    eval_estimate = max(eval_estimates)
    eval_finish = float(manifest["evaluation_finish_at"])
    train_finish = eval_finish - 900 - 1.25 * eval_estimate
    feasible: list[tuple[int, float]] = []
    for target in TARGET_OPTIONS:
        estimate = max(
            pilot_cycle_seconds * target / PILOT_SAMPLES,
            23_497.130078 * target / 1_048_576,
        )
        if now + 1.25 * estimate + 900 <= train_finish:
            feasible.append((target, estimate))
    if not feasible:
        return None
    target, estimate = feasible[-1]
    return {
        "target_samples": target,
        "train_finish_at": train_finish,
        "evaluation_finish_at": eval_finish,
        "estimated_train_seconds": estimate,
        "estimated_evaluation_seconds": eval_estimate,
    }


def choose_bucket(
    order: Sequence[str],
    samples: Mapping[str, int],
    targets: Mapping[str, float],
    floors: Mapping[str, float],
    expected_samples: Mapping[str, float],
) -> str:
    if not order or len(set(order)) != len(order):
        raise ValueError("invalid bucket order")
    if any(samples[b] < 0 or expected_samples[b] <= 0 for b in order):
        raise ValueError("invalid bucket accounting")
    total = sum(samples[b] for b in order)
    under_floor = [b for b in order if total == 0 or samples[b] / total < floors[b]]
    candidates = under_floor or list(order)

    def debt(bucket: str) -> tuple[float, float, int]:
        projected_total = total + expected_samples[bucket]
        floor_debt = floors[bucket] * projected_total - samples[bucket]
        target_debt = targets[bucket] * projected_total - samples[bucket]
        tie = -order.index(bucket)
        return (floor_debt, target_debt, tie) if under_floor else (target_debt, floor_debt, tie)

    return max(candidates, key=debt)


@dataclass(frozen=True, slots=True)
class F24Composition(f4.F4Composition):
    def __post_init__(self) -> None:
        if len(self.tokens) != 3 or any(
            token not in f4.F4_ALLOWED_TOKENS | POOL_TOKENS for token in self.tokens
        ):
            raise ValueError("invalid F24 opponent composition")

    @property
    def name(self) -> str:
        return "+".join(self.tokens)


class F24SampleWeightedScheduler(f4.F4SampleWeightedScheduler):
    """F4 debt scheduling with an explicit sixth frozen-model bucket."""

    def __init__(
        self,
        original: Sequence[f4.F4Composition],
        *,
        state: Mapping[str, Any] | None = None,
        order: Sequence[str] = BUCKET_ORDER,
        targets: Mapping[str, float] = B_TARGET_MIX,
        floors: Mapping[str, float] = B_FLOORS,
        expected_samples: Mapping[str, float] = B_EXPECTED_SAMPLES,
    ) -> None:
        self.order = tuple(order)
        self.compositions = tuple(original) + tuple(
            F24Composition(tokens) for tokens in POOL_COMPOSITIONS
        )
        self.targets = {b: float(targets[b]) for b in self.order}
        self.floors = {b: float(floors[b]) for b in self.order}
        self.expected_samples = {b: float(expected_samples[b]) for b in self.order}
        if not self.order or len(set(self.order)) != len(self.order):
            raise ValueError("invalid F24 bucket order")
        if any(not 0 <= self.floors[b] <= self.targets[b] <= 1 for b in self.order):
            raise ValueError("invalid F24 bucket floor or target")
        if any(
            not math.isfinite(self.expected_samples[b]) or self.expected_samples[b] <= 0
            for b in self.order
        ):
            raise ValueError("invalid F24 expected episode samples")
        if abs(sum(self.targets.values()) - 1) > 1e-9:
            raise ValueError("curriculum mix must sum to one")
        self._by_bucket = {
            b: tuple(
                c
                for c in self.compositions
                if (
                    POOL_BUCKET
                    if isinstance(c, F24Composition)
                    else f4.F4SampleWeightedScheduler.bucket_for(c)
                )
                == b
            )
            for b in self.order
        }
        if any(not value for value in self._by_bucket.values()):
            raise ValueError("empty curriculum bucket")
        self._next_episode_id = 0
        self._composition_cursors = {b: 0 for b in self.order}
        self._bucket_samples = {b: 0 for b in self.order}
        self._bucket_decisions = {b: 0 for b in self.order}
        self._bucket_episodes = {b: 0 for b in self.order}
        self._learner_seats = {b: {str(seat): 0 for seat in range(4)} for b in self.order}
        self._rolling_sample_history: list[tuple[str, int]] = []
        self.rolling_window_episodes = 20
        self.learner_seat_formula = "episode_id_mod_4"
        self._episode_buckets: dict[str, str] = {}
        self._episode_sample_counters: dict[str, int] = {}
        self._pending: set[str] = set()
        if state is not None:
            self._restore(state)

    @property
    def next_episode_id(self) -> int:
        return self._next_episode_id

    @property
    def seed_cursor(self) -> int:
        return self._next_episode_id

    def next_assignment(self, episode_id: int | None = None) -> f4.F4ScheduledAssignment:
        episode_id = self._next_episode_id if episode_id is None else int(episode_id)
        if episode_id != self._next_episode_id:
            raise ValueError("episode cursor mismatch")
        bucket = choose_bucket(
            self.order, self._bucket_samples, self.targets, self.floors, self.expected_samples
        )
        options = self._by_bucket[bucket]
        cursor = self._composition_cursors[bucket]
        composition = options[cursor % len(options)]
        self._composition_cursors[bucket] = cursor + 1
        seat = episode_id % 4
        orders = tuple(sorted({tuple(row) for row in permutations(composition.tokens)}))
        permutation_index = (self._bucket_episodes[bucket] // 4) % len(orders)
        opponent_order = orders[permutation_index]
        opponents: list[str | None] = [None] * 4
        for index, token in zip((s for s in range(4) if s != seat), opponent_order, strict=True):
            opponents[index] = token
        assignment = f4.F4EpisodeAssignment(episode_id, seat, composition, tuple(opponents))
        self._next_episode_id += 1
        self._bucket_episodes[bucket] += 1
        self._learner_seats[bucket][str(seat)] += 1
        key = str(episode_id)
        self._episode_buckets[key] = bucket
        self._episode_sample_counters[key] = 0
        self._pending.add(key)
        return f4.F4ScheduledAssignment(
            assignment, bucket, max(1, round(self.expected_samples[bucket]))
        )

    def record_samples(
        self, episode_id: int, count: int, decision_count: int | None = None
    ) -> None:
        key = str(episode_id)
        if key not in self._pending or count < 0:
            raise ValueError("unknown episode or invalid sample count")
        bucket = self._episode_buckets[key]
        decisions = count if decision_count is None else decision_count
        if decisions < 0:
            raise ValueError("negative decision count")
        self._bucket_samples[bucket] += count
        self._bucket_decisions[bucket] += decisions
        self._episode_sample_counters[key] += count

    def complete_episode(self, episode_id: int) -> None:
        key = str(episode_id)
        if key not in self._pending:
            raise ValueError("unknown episode")
        if self._episode_sample_counters[key] <= 0:
            raise ValueError("zero learner sample episode")
        self._pending.remove(key)
        count = self._episode_sample_counters.pop(key)
        self._rolling_sample_history.append((self._episode_buckets[key], count))
        if len(self._rolling_sample_history) > self.rolling_window_episodes:
            del self._rolling_sample_history[: -self.rolling_window_episodes]

    def sample_shares(self) -> dict[str, float]:
        total = sum(self._bucket_samples.values())
        return {b: self._bucket_samples[b] / total if total else 0.0 for b in self.order}

    def decision_shares(self) -> dict[str, float]:
        total = sum(self._bucket_decisions.values())
        return {b: self._bucket_decisions[b] / total if total else 0.0 for b in self.order}

    def sample_deficit(self) -> dict[str, float]:
        total = sum(self._bucket_samples.values())
        return {b: self.targets[b] * total - self._bucket_samples[b] for b in self.order}

    def rolling_sample_shares(self) -> dict[str, float]:
        counts = {b: 0 for b in self.order}
        for bucket, count in self._rolling_sample_history:
            counts[bucket] += count
        total = sum(counts.values())
        return {b: counts[b] / total if total else 0.0 for b in self.order}

    def state_snapshot(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "order": list(self.order),
            "compositions": [c.name for c in self.compositions],
            "targets": dict(self.targets),
            "floors": dict(self.floors),
            "expected_samples": dict(self.expected_samples),
            "next_episode_id": self._next_episode_id,
            "composition_cursors": dict(self._composition_cursors),
            "bucket_samples": dict(self._bucket_samples),
            "bucket_decisions": dict(self._bucket_decisions),
            "bucket_episodes": dict(self._bucket_episodes),
            "learner_seats": {b: dict(v) for b, v in self._learner_seats.items()},
            "rolling_sample_history": [list(item) for item in self._rolling_sample_history],
            "episode_buckets": dict(self._episode_buckets),
            "episode_sample_counters": dict(self._episode_sample_counters),
            "pending": sorted(self._pending, key=int),
        }

    def _restore(self, state: Mapping[str, Any]) -> None:
        identity = self.state_snapshot()
        for field in ("protocol", "order", "compositions", "targets", "floors", "expected_samples"):
            if state.get(field) != identity[field]:
                raise ValueError(f"scheduler identity mismatch: {field}")
        self._next_episode_id = int(state["next_episode_id"])
        if self._next_episode_id < 0:
            raise ValueError("negative episode cursor")
        for field, target in (
            ("composition_cursors", self._composition_cursors),
            ("bucket_samples", self._bucket_samples),
            ("bucket_decisions", self._bucket_decisions),
            ("bucket_episodes", self._bucket_episodes),
        ):
            saved = state[field]
            if set(saved) != set(self.order) or any(
                type(x) is not int or x < 0 for x in saved.values()
            ):
                raise ValueError(f"invalid scheduler {field}")
            target.update(saved)
        raw_buckets = state["episode_buckets"]
        raw_counts = state["episode_sample_counters"]
        pending = {str(x) for x in state["pending"]}
        if set(raw_counts) != pending or any(
            value not in self.order for value in raw_buckets.values()
        ):
            raise ValueError("invalid active scheduler episodes")
        if any(type(x) is not int or x < 0 for x in raw_counts.values()):
            raise ValueError("invalid active sample counts")
        if any(int(key) >= self._next_episode_id or int(key) < 0 for key in raw_buckets):
            raise ValueError("episode cursor exceeds scheduler")
        if not pending.issubset(raw_buckets) or len(pending) != len(state["pending"]):
            raise ValueError("scheduler pending episode identity differs")
        seats = state["learner_seats"]
        if set(seats) != set(self.order):
            raise ValueError("scheduler seat identity differs")
        for bucket, counts in seats.items():
            if (
                set(counts) != {"0", "1", "2", "3"}
                or any(type(x) is not int or x < 0 for x in counts.values())
                or sum(counts.values()) != self._bucket_episodes[bucket]
            ):
                raise ValueError("scheduler seat counts differ")
        self._learner_seats = {b: dict(counts) for b, counts in seats.items()}
        history = state["rolling_sample_history"]
        if len(history) > self.rolling_window_episodes or any(
            len(row) != 2 or row[0] not in self.order or type(row[1]) is not int or row[1] <= 0
            for row in history
        ):
            raise ValueError("scheduler rolling history differs")
        self._rolling_sample_history = [(str(row[0]), int(row[1])) for row in history]
        if sum(self._bucket_episodes.values()) != self._next_episode_id:
            raise ValueError("scheduler episode total differs")
        if sum(self._bucket_samples.values()) < sum(raw_counts.values()):
            raise ValueError("scheduler active samples exceed total")
        self._episode_buckets = dict(raw_buckets)
        self._episode_sample_counters = dict(raw_counts)
        self._pending = pending


class F24PPORollout(f4.F4PPORollout):
    """Use the F4 rollout loop with F24-local curriculum and recovery state."""

    def __init__(
        self,
        *args: Any,
        scheduler_state: Mapping[str, Any] | None = None,
        stage_state: Mapping[str, Any] | None = None,
        seed_namespace_count: int | None = None,
        scheduler_order: Sequence[str] = BUCKET_ORDER,
        scheduler_targets: Mapping[str, float] = B_TARGET_MIX,
        scheduler_floors: Mapping[str, float] = B_FLOORS,
        scheduler_expected: Mapping[str, float] = B_EXPECTED_SAMPLES,
        **kwargs: Any,
    ) -> None:
        self.seed_namespace_count = seed_namespace_count
        requested_episode_start = int(kwargs.pop("episode_start", 0))
        # The parent constructor creates the original five-bucket scheduler and
        # checks its initial cursor.  Install the F24 scheduler before restoring
        # the F24 episode cursor; never feed an F24 snapshot to the F4 parser.
        super().__init__(*args, episode_start=0, scheduler_state=None, stage_state=None, **kwargs)
        self.sample_scheduler = F24SampleWeightedScheduler(
            self.compositions,
            state=scheduler_state,
            order=scheduler_order,
            targets=scheduler_targets,
            floors=scheduler_floors,
            expected_samples=scheduler_expected,
        )
        self._next_episode_id = requested_episode_start
        if self.sample_scheduler.next_episode_id != self._next_episode_id:
            raise ValueError("collector and scheduler cursor mismatch")
        if stage_state is not None:
            self._restore_stage_state(stage_state)

    def _start_lane(self, lane: Any) -> None:
        if (
            self.seed_namespace_count is not None
            and self._next_episode_id >= self.seed_namespace_count
        ):
            raise ValueError("F24 training episode seed namespace exhausted")
        super()._start_lane(lane)

    def distribution_snapshot(self) -> dict[str, Any]:
        buckets: dict[str, Any] = {}
        for bucket in BUCKET_ORDER:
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
        result = super().state_snapshot()
        result["protocol"] = PROTOCOL
        return result

    def _restore_stage_state(self, state: Mapping[str, Any]) -> None:
        if state.get("protocol") != PROTOCOL:
            raise ValueError("wrong F24 collector protocol")
        if int(state.get("episode_cursor", -1)) != self.sample_scheduler.next_episode_id:
            raise ValueError("collector episode cursor mismatch")
        if (
            int(state.get("curriculum_cursor", -1)) != self.sample_scheduler.next_episode_id
            or int(state.get("seed_cursor", -1)) != self.sample_scheduler.next_episode_id
        ):
            raise ValueError("collector curriculum/seed cursor mismatch")
        if (
            state.get("opponent_registry") != self.opponent_registry
            or state.get("opponent_hashes") != self.opponent_hashes
        ):
            raise ValueError("collector opponent identity mismatch")
        self.episodes_started = int(state["episodes_started"])
        self.episodes_completed = int(state["episodes_completed"])
        self.episode_returns = [float(x) for x in state["episode_returns"]]
        self.episode_lengths = [int(x) for x in state["episode_lengths"]]
        rows = state["active_assignments"]
        lanes = state["lanes"]
        if len(rows) != len(self.lanes) or len(lanes) != len(self.lanes):
            raise ValueError("wrong active lane count")
        for index, (raw, saved_lane) in enumerate(zip(rows, lanes, strict=True)):
            tokens = tuple(str(raw["composition"]).split("+"))
            composition = F24Composition(tokens)
            opponents = tuple(raw["opponents_by_seat"])
            assignment = f4.F4EpisodeAssignment(
                int(raw["episode_id"]), int(raw["ppo_seat"]), composition, opponents
            )
            episode_id = assignment.episode_id
            bucket = self.sample_scheduler._episode_buckets.get(str(episode_id))
            if (
                episode_id < 0
                or episode_id >= self._next_episode_id
                or assignment.ppo_seat != episode_id % 4
                or len(opponents) != 4
                or opponents[assignment.ppo_seat] is not None
                or bucket is None
                or (bucket == POOL_BUCKET) != bool(set(tokens) & POOL_TOKENS)
                or int(saved_lane["episode_id"]) != episode_id
                or int(saved_lane["ppo_seat"]) != assignment.ppo_seat
                or saved_lane["composition"] != f"{bucket}:{composition.name}"
            ):
                raise ValueError("F24 active lane identity differs")
            if sorted(token for token in opponents if token is not None) != sorted(tokens):
                raise ValueError("F24 active lane opponents differ")
            if episode_id in self._episode_assignments:
                raise ValueError("F24 duplicate active episode")
            restored_env = f4._decode(str(saved_lane["environment"]))
            if restored_env.ruleset_version != self.lanes[index].env.ruleset_version:
                raise ValueError("ruleset changed on recovery")
            self.lanes[index].env = restored_env
            self.vector_env.envs[index] = restored_env
            lane = self.lanes[index]
            lane.episode_id = assignment.episode_id
            lane.ppo_seat = assignment.ppo_seat
            lane.composition = str(saved_lane["composition"])
            lane.opponents = {
                seat: self._make_opponent(token, assignment.episode_id, seat)
                for seat, token in enumerate(assignment.opponents_by_seat)
                if token is not None
            }
            self._episode_assignments[assignment.episode_id] = assignment
        self._initialized = True


def validate_b_curriculum(distribution: Mapping[str, Any], target_samples: int) -> dict[str, Any]:
    buckets = distribution["buckets"]
    samples = {b: int(buckets[b]["sample_count"]) for b in BUCKET_ORDER}
    if sum(samples.values()) != target_samples:
        raise ValueError("curriculum sample total mismatch")
    pool = samples[POOL_BUCKET] / target_samples
    old_total = target_samples - samples[POOL_BUCKET]
    if old_total <= 0:
        raise ValueError("no original curriculum samples")
    old_shares = {b: samples[b] / old_total for b in f4.F4_BUCKETS}
    floors = {b: old_shares[b] >= f4.F4_BUCKET_FLOORS[b] for b in f4.F4_BUCKETS}
    return {
        "status": "PASS" if 0.15 <= pool <= 0.25 and all(floors.values()) else "FAIL",
        "pool_share": pool,
        "old_conditional_shares": old_shares,
        "old_floors": floors,
        "samples": samples,
    }


def crossed_ci(
    gain: np.ndarray[Any, Any],
    group: Sequence[int],
    rep_draws: np.ndarray[Any, Any],
    seed_draws: np.ndarray[Any, Any],
) -> tuple[float, tuple[float, float]]:
    if gain.shape != (3, 28, 24) or not np.isfinite(gain).all():
        raise ValueError("invalid paired gain")
    if not group or len(set(group)) != len(group) or any(not 0 <= i < 28 for i in group):
        raise ValueError("invalid protocol group")
    if rep_draws.shape != (10_000, 3) or seed_draws.shape != (10_000, 24):
        raise ValueError("invalid bootstrap schedule")
    if any(not np.issubdtype(a.dtype, np.integer) for a in (rep_draws, seed_draws)):
        raise ValueError("bootstrap indices are not integer")
    if np.any((rep_draws < 0) | (rep_draws >= 3)) or np.any((seed_draws < 0) | (seed_draws >= 24)):
        raise ValueError("bootstrap index out of range")
    by_rep_seed = gain[:, group, :].mean(axis=1)
    values = np.array(
        [
            by_rep_seed[reps][:, seeds].mean()
            for reps, seeds in zip(rep_draws, seed_draws, strict=True)
        ]
    )
    low, high = np.quantile(values, [0.025, 0.975])
    return float(by_rep_seed.mean()), (float(low), float(high))


@dataclass(frozen=True)
class RecoveryIdentity:
    protocol: str
    run_kind: str
    run_id: str
    arm: str
    replicate: int
    parent_checkpoint_sha256: str
    parent_global_steps: int
    parent_update_count: int
    target_samples: int
    training_seed: int
    curriculum_hash: str
    started_at: float
    deadline_at: float
    source_hash: str
    input_hash: str
    seed_hash: str
    plan_hash: str

    def validate(self) -> None:
        if (
            self.protocol != PROTOCOL
            or self.run_kind not in {"INSTRUMENT", "PILOT", "FORMAL"}
            or self.run_id not in {f"s{i}{arm}" for i in range(3) for arm in "AB"}
            or self.arm != self.run_id[-1]
            or self.replicate != int(self.run_id[1])
            or self.parent_checkpoint_sha256 != PARENT_SHA256
            or self.parent_global_steps != PARENT_GLOBAL_STEPS
            or self.parent_update_count < 0
            or self.target_samples <= 0
            or self.target_samples % SAMPLES_PER_UPDATE
            or self.training_seed < 0
            or self.deadline_at <= self.started_at
            or any(
                not value
                for value in (
                    self.curriculum_hash,
                    self.source_hash,
                    self.input_hash,
                    self.seed_hash,
                    self.plan_hash,
                )
            )
        ):
            raise ValueError("invalid F24 recovery identity")


class GenerationStore:
    """Commit and reconcile F24 checkpoints using a single latest.json pointer."""

    def __init__(self, run_dir: Path, identity: RecoveryIdentity) -> None:
        from scripts.stage_f21 import sha256_json

        identity.validate()
        self.run_dir = run_dir
        self.identity = identity
        self.identity_hash = sha256_json(dataclasses.asdict(identity))

    def _inside(self, relative: str) -> Path:
        path = (self.run_dir / relative).resolve()
        if not path.is_relative_to(self.run_dir.resolve()):
            raise ValueError("F24 checkpoint path escapes run directory")
        return path

    def generation_path(self, update: int) -> Path:
        if not 0 < update <= self.identity.target_samples // SAMPLES_PER_UPDATE:
            raise ValueError("F24 generation update outside target")
        return self._inside(f"checkpoints/update_{update:06d}.pt")

    def receipt_path(self, update: int) -> Path:
        return self._inside(f"receipts/update_{update:06d}.json")

    def pointer(self) -> dict[str, Any] | None:
        from scripts.stage_f20 import file_sha256
        from scripts.stage_f21 import read_json

        path = self.run_dir / "latest.json"
        if not path.exists():
            return None
        value = read_json(path)
        if value.get("identity_hash") != self.identity_hash:
            raise ValueError("F24 pointer identity differs")
        for name in ("current", "previous"):
            item = value.get(name)
            if item is None:
                continue
            file = self._inside(str(item["relative_path"]))
            if not file.is_file() or file_sha256(file) != item["sha256"]:
                raise ValueError(f"F24 committed {name} generation damaged")
        current = value.get("current")
        if not isinstance(current, dict):
            raise ValueError("F24 pointer has no current generation")
        previous = value.get("previous")
        if previous is not None and int(previous["update_count"]) + 1 != int(
            current["update_count"]
        ):
            raise ValueError("F24 pointer generations are not consecutive")
        return value

    def committed_samples(self) -> int:
        pointer = self.pointer()
        return 0 if pointer is None else int(pointer["current"]["added_samples"])

    def committed_checkpoint(self) -> Path | None:
        pointer = self.pointer()
        return None if pointer is None else self._inside(pointer["current"]["relative_path"])

    def _validate_payload(self, original: dict[str, Any], restored: dict[str, Any]) -> None:
        from puerto_rico.rl.ppo import require_torch
        from scripts.train_stage_f20 import _digest

        stage = restored.get("stage_f24_state")
        if not isinstance(stage, dict) or stage.get("recovery_identity") != dataclasses.asdict(
            self.identity
        ):
            raise ValueError("F24 checkpoint stage/identity differs")
        receipt = stage.get("commit_receipt")
        if not isinstance(receipt, dict):
            raise ValueError("F24 checkpoint commit receipt missing")
        update = int(receipt["update_count"])
        samples = int(receipt["added_samples"])
        if (
            samples != update * SAMPLES_PER_UPDATE
            or not 0 < samples <= self.identity.target_samples
            or int(stage.get("added_samples", -1)) != samples
            or int(stage.get("added_updates", -1)) != update
            or int(restored.get("global_env_steps", -1)) != PARENT_GLOBAL_STEPS + samples
            or int(restored.get("update_count", -1)) != self.identity.parent_update_count + update
        ):
            raise ValueError("F24 checkpoint counters differ")
        collector = stage.get("collector_state")
        if (
            not isinstance(collector, dict)
            or "rng_state" not in collector
            or len(collector.get("lanes", ())) != 4
            or len(stage.get("opponents", ())) != 4
            or collector.get("distribution", {}).get("total_samples") != samples
            or not isinstance(stage.get("telemetry"), dict)
        ):
            raise ValueError("F24 checkpoint collector/opponents/RNG differs")
        torch = require_torch()

        def finite(value: Any) -> None:
            if isinstance(value, torch.Tensor):
                if not torch.isfinite(value).all():
                    raise FloatingPointError("F24 checkpoint tensor nonfinite")
            elif isinstance(value, float):
                if not math.isfinite(value):
                    raise FloatingPointError("F24 checkpoint metric nonfinite")
            elif isinstance(value, Mapping):
                for child in value.values():
                    finite(child)
            elif isinstance(value, (tuple, list)):
                for child in value:
                    finite(child)

        for key in ("model_state", "optimizer_state"):
            if not isinstance(restored.get(key), Mapping):
                raise ValueError(f"F24 checkpoint missing {key}")
            finite(restored[key])
        finite(stage["telemetry"])
        finite(stage.get("last_update", {}))
        if _digest(original) != _digest(restored):
            raise ValueError("F24 checkpoint readback content differs")

    def _quarantine(self, generation: Path) -> None:
        from scripts.stage_f20 import atomic_json, file_sha256

        if not generation.exists():
            return
        pointer = self.pointer()
        relative = generation.relative_to(self.run_dir).as_posix()
        if pointer is not None and any(
            item is not None and item["relative_path"] == relative
            for item in (pointer["current"], pointer["previous"])
        ):
            raise ValueError("F24 generation already committed")
        quarantine = self.run_dir / "quarantine"
        quarantine.mkdir(parents=True, exist_ok=True)
        digest = file_sha256(generation)
        destination = quarantine / f"{generation.stem}_{digest[:16]}.pt"
        if destination.exists():
            if file_sha256(destination) != digest:
                raise ValueError("F24 quarantine collision")
            generation.unlink()
        else:
            os.replace(generation, destination)
        atomic_json(
            quarantine / f"{generation.stem}.json",
            {"source": relative, "path": str(destination), "sha256": digest},
        )

    def _ensure_milestone(self, pointer: dict[str, Any]) -> None:
        from scripts.stage_f20 import file_sha256

        current = pointer["current"]
        samples = int(current["added_samples"])
        if self.identity.run_kind != "FORMAL" or samples not in (
            self.identity.target_samples // 2,
            self.identity.target_samples,
        ):
            return
        target = self._inside(f"milestone_{samples:09d}.pt")
        if target.exists():
            if file_sha256(target) != current["sha256"]:
                raise ValueError("F24 immutable milestone differs")
            return
        source = self._inside(current["relative_path"])
        temporary = target.with_suffix(".pt.tmp")
        shutil.copyfile(source, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if file_sha256(temporary) != current["sha256"]:
            raise ValueError("F24 milestone copy hash differs")
        os.replace(temporary, target)

    def reconcile(self) -> dict[str, Any] | None:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import atomic_json
        from scripts.stage_f21 import read_json

        pointer = self.pointer()
        if pointer is None:
            return None
        current = pointer["current"]
        payload = require_torch().load(
            self._inside(current["relative_path"]), map_location="cpu", weights_only=False
        )
        self._validate_payload(payload, payload)
        receipt = payload["stage_f24_state"]["commit_receipt"]
        if any(
            receipt.get(key) != current.get(key)
            for key in ("task_id", "added_samples", "update_count")
        ):
            raise ValueError("F24 pointer and payload receipt differ")
        self._ensure_milestone(pointer)
        expected = {
            **receipt,
            "sha256": current["sha256"],
            "checkpoint_seconds": None,
            "reconstructed": True,
        }
        path = self.receipt_path(int(current["update_count"]))
        if path.exists():
            actual = read_json(path)
            if any(
                actual.get(key) != value
                for key, value in expected.items()
                if key not in {"checkpoint_seconds", "reconstructed"}
            ):
                raise ValueError("F24 receipt and committed checkpoint differ")
        else:
            atomic_json(path, expected)
        progress_path = self.run_dir / "progress.json"
        old = read_json(progress_path) if progress_path.exists() else None
        atomic_json(
            progress_path,
            {
                **current,
                "identity_hash": self.identity_hash,
                "corrected_old_progress_ahead": (
                    old is not None
                    and int(old.get("added_samples", -1)) > int(current["added_samples"])
                ),
            },
        )
        return read_json(path)

    def _prune(self) -> None:
        from scripts.stage_f20 import file_sha256
        from scripts.stage_f21 import read_json

        pointer = self.pointer()
        if pointer is None:
            return
        keep = {item["relative_path"] for item in (pointer["current"], pointer["previous"]) if item}
        for path in (self.run_dir / "checkpoints").glob("update_*.pt"):
            relative = path.relative_to(self.run_dir).as_posix()
            self._inside(relative)
            if relative in keep:
                continue
            update = int(path.stem.removeprefix("update_"))
            receipt_path = self.receipt_path(update)
            if not receipt_path.exists() or read_json(receipt_path).get("sha256") != file_sha256(
                path
            ):
                raise ValueError("F24 cannot prune generation without matching receipt")
            samples = update * SAMPLES_PER_UPDATE
            if self.identity.run_kind == "FORMAL" and samples in (
                self.identity.target_samples // 2,
                self.identity.target_samples,
            ):
                milestone = self._inside(f"milestone_{samples:09d}.pt")
                if not milestone.exists() or file_sha256(milestone) != file_sha256(path):
                    raise ValueError("F24 required milestone missing before prune")
            path.unlink()

    def commit(
        self, payload: dict[str, Any], receipt: dict[str, Any], deadline: float
    ) -> dict[str, Any]:
        from puerto_rico.rl.ppo import require_torch
        from scripts.stage_f20 import atomic_json, file_sha256
        from scripts.stage_f21 import check_deadline

        torch = require_torch()
        update = int(receipt["update_count"])
        payload["stage_f24_state"]["commit_receipt"] = dict(receipt)
        generation = self.generation_path(update)
        self._quarantine(generation)
        generation.parent.mkdir(parents=True, exist_ok=True)
        temporary = generation.with_suffix(".pt.tmp")
        self._quarantine(temporary)
        started = time.perf_counter()
        torch.save(payload, temporary)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        restored = torch.load(temporary, map_location="cpu", weights_only=False)
        self._validate_payload(payload, restored)
        digest = file_sha256(temporary)
        check_deadline(deadline)
        os.replace(temporary, generation)
        check_deadline(deadline)

        prior = self.pointer()
        current = {
            "relative_path": generation.relative_to(self.run_dir).as_posix(),
            "sha256": digest,
            "task_id": receipt["task_id"],
            "added_samples": receipt["added_samples"],
            "update_count": update,
        }
        if prior is not None:
            previous = prior["current"]
            if int(previous["update_count"]) + 1 != update:
                raise ValueError("F24 nonsequential checkpoint commit")
        else:
            if update != 1:
                raise ValueError("F24 first checkpoint is not update one")
            previous = None
        # This atomic pointer replacement is the sole commit point.
        atomic_json(
            self.run_dir / "latest.json",
            {
                "identity_hash": self.identity_hash,
                "current": current,
                "previous": previous,
            },
        )
        self.reconcile()
        completed = {
            **receipt,
            "sha256": digest,
            "checkpoint_seconds": time.perf_counter() - started,
            "reconstructed": False,
        }
        atomic_json(self.receipt_path(update), completed)
        self._prune()
        return completed
