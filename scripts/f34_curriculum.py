"""Actual learner-sample accounting and complete recovery for the F34 B curriculum."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import permutations
from typing import Any, cast

import numpy as np

from puerto_rico.rl import stage_f4 as f4
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f33_f35 import (
    OLD_TABLES,
    OLD_TEMPLATES,
    curriculum_identity,
    validate_distribution,
)

SCHEDULER_PROTOCOL = "f34_actual_sample_minimum_v1"
COLLECTOR_PROTOCOL = "f34_balanced_collector_v1"


@dataclass(frozen=True)
class F34Composition:
    """Preserve evaluation table labels; the collector maps strategic aliases."""

    tokens: tuple[str, ...]

    def __post_init__(self) -> None:
        allowed = {token for table in OLD_TABLES for token in OLD_TEMPLATES[table] if token != "E"}
        if len(self.tokens) != 3 or any(t not in allowed for t in self.tokens):
            raise ProtocolViolation("invalid F34 table composition")

    @property
    def name(self) -> str:
        return "+".join(self.tokens)


class BalancedTableScheduler:
    """Count every stored learner sample before assigning the next episode."""

    def __init__(self, state: Mapping[str, Any] | None = None) -> None:
        self.samples = dict.fromkeys(OLD_TABLES, 0)
        self.starts = dict.fromkeys(OLD_TABLES, 0)
        self.active: dict[str, str] = {}
        self._episode_buckets: dict[str, str] = {}
        self.details: dict[str, dict[str, Any]] = {}
        self._next_episode_id = 0
        if state is not None:
            self.restore(state)

    @property
    def next_episode_id(self) -> int:
        return self._next_episode_id

    @property
    def seed_cursor(self) -> int:
        return self._next_episode_id

    def next_assignment(self, episode_id: int) -> Any:
        if episode_id != self._next_episode_id:
            raise ProtocolViolation("scheduler cursor differs")
        active_counts = dict.fromkeys(OLD_TABLES, 0)
        for table in self.active.values():
            active_counts[table] += 1
        table = min(
            OLD_TABLES, key=lambda t: (self.samples[t], active_counts[t], OLD_TABLES.index(t))
        )
        cursor = self.starts[table]
        tokens = tuple(t for t in OLD_TEMPLATES[table] if t != "E")
        if len(tokens) != 3:
            raise ProtocolViolation("training table template must contain three opponents")
        orders = sorted(set(permutations(tokens)))
        seat = cursor % 4
        order = orders[(cursor // 4) % len(orders)]
        opponents: list[str | None] = list(order)
        opponents.insert(seat, None)
        assignment = f4.F4EpisodeAssignment(
            episode_id, seat, cast(Any, F34Composition(tokens)), tuple(opponents)
        )
        key = str(episode_id)
        self.active[key] = self._episode_buckets[key] = table
        self.details[key] = {
            "table": table,
            "table_cursor": cursor,
            "seat": seat,
            "opponents": opponents,
        }
        self.starts[table] += 1
        self._next_episode_id += 1
        return f4.F4ScheduledAssignment(assignment, table, 1)

    def record_one_sample(self, episode_id: int) -> None:
        self.samples[self.active[str(episode_id)]] += 1

    def complete_episode(self, episode_id: int) -> None:
        del self.active[str(episode_id)]

    def state_snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(
            {
                "protocol": SCHEDULER_PROTOCOL,
                "identity": curriculum_identity("B"),
                "samples": self.samples,
                "starts": self.starts,
                "active": self.active,
                "episode_buckets": self._episode_buckets,
                "details": self.details,
                "next_episode_id": self._next_episode_id,
            }
        )

    def restore(self, state: Mapping[str, Any]) -> None:
        if state.get("protocol") != SCHEDULER_PROTOCOL or state.get(
            "identity"
        ) != curriculum_identity("B"):
            raise ProtocolViolation("scheduler identity differs")
        cursor = state.get("next_episode_id")
        if type(cursor) is not int or cursor < 0:
            raise ProtocolViolation("invalid scheduler cursor")
        for name in ("samples", "starts"):
            values = state[name]
            if set(values) != set(OLD_TABLES) or any(
                type(v) is not int or v < 0 for v in values.values()
            ):
                raise ProtocolViolation("invalid scheduler counts")
        expected_ids = {str(i) for i in range(cursor)}
        if set(state["episode_buckets"]) != expected_ids or set(state["details"]) != expected_ids:
            raise ProtocolViolation("scheduler episode history differs")
        if sum(state["starts"].values()) != cursor or not set(state["active"]) <= expected_ids:
            raise ProtocolViolation("scheduler active/start counts differ")
        seen = dict.fromkeys(OLD_TABLES, 0)
        for i in range(cursor):
            key = str(i)
            row = state["details"][key]
            table = state["episode_buckets"][key]
            if table not in seen or row["table"] != table or row["table_cursor"] != seen[table]:
                raise ProtocolViolation("table assignment cursor differs")
            tokens = tuple(t for t in OLD_TEMPLATES[table] if t != "E")
            orders = sorted(set(permutations(tokens)))
            opponents: list[str | None] = list(orders[(seen[table] // 4) % len(orders)])
            opponents.insert(seen[table] % 4, None)
            if row["seat"] != seen[table] % 4 or row["opponents"] != opponents:
                raise ProtocolViolation("restored table/seat/opponent order differs")
            seen[table] += 1
        if seen != state["starts"] or any(
            state["active"][k] != state["episode_buckets"][k] for k in state["active"]
        ):
            raise ProtocolViolation("scheduler active table differs")
        self.samples, self.starts = dict(state["samples"]), dict(state["starts"])
        self.active, self._episode_buckets = dict(state["active"]), dict(state["episode_buckets"])
        self.details = copy.deepcopy(state["details"])
        self._next_episode_id = cursor

    def check_endpoint(self, total: int) -> dict[str, Any]:
        return validate_distribution(self.samples, "B", total)


class BalancedPPORollout(f4.F4PPORollout):
    sample_scheduler: Any
    """Reuse the established rollout loop; only scheduling/count timing differ."""

    def __init__(
        self,
        *args: Any,
        scheduler_state: Mapping[str, Any] | None = None,
        stage_state: Mapping[str, Any] | None = None,
        seed_namespace_count: int | None = None,
        **kwargs: Any,
    ) -> None:
        cursor = int(kwargs.pop("episode_start", 0))
        distribution = kwargs.pop("distribution_state", None)
        kwargs.pop("scheduler_targets", None)
        kwargs.pop("scheduler_floors", None)
        super().__init__(*args, episode_start=0, scheduler_state=None, stage_state=None, **kwargs)
        # The temporary legacy scheduler is never used for a game.
        self.sample_scheduler = BalancedTableScheduler(scheduler_state)
        self.seed_namespace_count = seed_namespace_count
        self._next_episode_id = cursor
        if self.sample_scheduler.next_episode_id != cursor:
            raise ProtocolViolation("balanced collector cursor differs")
        if distribution is not None:
            self._distribution = {
                t: {k: copy.deepcopy(v) for k, v in row.items() if k != "percentage_training"}
                for t, row in distribution["buckets"].items()
            }
            self._total_samples = int(distribution["total_samples"])
        if stage_state is not None:
            self._restore_stage_state(stage_state)

    def _start_lane(self, lane: Any) -> None:
        if (
            self.seed_namespace_count is not None
            and self._next_episode_id >= self.seed_namespace_count
        ):
            raise ProtocolViolation("balanced episode namespace exhausted")
        super()._start_lane(lane)

    def _make_opponent(self, token: str, episode_id: int, seat: int) -> Any:
        aliases = {"StrategicHeuristicBot": "S_NEW", "StrategicHeuristicBotOld": "S_OLD"}
        return super()._make_opponent(aliases.get(token, token), episode_id, seat)

    def distribution_snapshot(self) -> dict[str, Any]:
        buckets = {}
        for t in OLD_TABLES:
            raw = copy.deepcopy(self._distribution.get(t, self._record_template()))
            raw["percentage_training"] = (
                raw["sample_count"] / self._total_samples if self._total_samples else 0.0
            )
            buckets[t] = raw
        return {"total_samples": self._total_samples, "buckets": buckets}

    def collect(self, steps: int | None = None) -> Any:
        outer = self.sample_hook
        before = dict(self.sample_scheduler.samples)

        def hook(*values: Any) -> None:
            lane, done = values[2], values[6]
            episode_id = lane.episode_id
            table = self.sample_scheduler._episode_buckets[str(episode_id)]
            self.sample_scheduler.record_one_sample(episode_id)
            self._distribution[table]["sample_count"] += 1
            self._total_samples += 1
            if outer is not None:
                outer(*values)
            if done:
                self.sample_scheduler.complete_episode(episode_id)

        self._batch_before = before
        self.sample_hook = hook
        try:
            return super().collect(steps)
        finally:
            self.sample_hook = outer

    def _record_samples(self, buffer: Any) -> None:
        counts = dict.fromkeys(OLD_TABLES, 0)
        for episode in buffer.flattened()["episode_ids"].astype(np.int64).tolist():
            counts[self.sample_scheduler._episode_buckets[str(episode)]] += 1
        for t in OLD_TABLES:
            if self.sample_scheduler.samples[t] - self._batch_before[t] != counts[t]:
                raise ProtocolViolation("sample hook/buffer counts differ")
        if sum(self.sample_scheduler.samples.values()) != self._total_samples:
            raise ProtocolViolation("scheduler/collector total differs")

    def state_snapshot(self) -> dict[str, Any]:
        value = super().state_snapshot()
        value["protocol"] = COLLECTOR_PROTOCOL
        return value

    def _restore_stage_state(self, state: Mapping[str, Any]) -> None:
        scheduler: Any = self.sample_scheduler
        if state.get("protocol") != COLLECTOR_PROTOCOL or any(
            state.get(k) != scheduler.next_episode_id
            for k in ("episode_cursor", "curriculum_cursor", "seed_cursor")
        ):
            raise ProtocolViolation("balanced recovery identity/cursor differs")
        if (
            state["opponent_registry"] != self.opponent_registry
            or state["opponent_hashes"] != self.opponent_hashes
        ):
            raise ProtocolViolation("balanced opponent identity differs")
        if (
            set(self._distribution) != set(OLD_TABLES)
            or any(
                self._distribution[t]["sample_count"] != scheduler.samples[t]
                or self._distribution[t]["episode_count"] != scheduler.starts[t]
                for t in OLD_TABLES
            )
            or self._total_samples != sum(scheduler.samples.values())
        ):
            raise ProtocolViolation("balanced distribution differs")
        self.episodes_started = int(state["episodes_started"])
        self.episodes_completed = int(state["episodes_completed"])
        self.episode_returns = list(state["episode_returns"])
        self.episode_lengths = list(state["episode_lengths"])
        rows, lanes = state["active_assignments"], state["lanes"]
        if len(rows) != len(self.lanes) or len(lanes) != len(self.lanes):
            raise ProtocolViolation("wrong balanced lane count")
        ids = [str(row["episode_id"]) for row in rows]
        if len(set(ids)) != len(ids) or set(ids) != set(scheduler.active):
            raise ProtocolViolation("balanced active episode set differs")
        if (
            self.episodes_started != scheduler.next_episode_id
            or self.episodes_completed + len(ids) != self.episodes_started
        ):
            raise ProtocolViolation("balanced completed/started counters differ")
        for index, (raw, saved) in enumerate(zip(rows, lanes, strict=True)):
            key = str(raw["episode_id"])
            detail = scheduler.details[key]
            table = detail["table"]
            tokens = tuple(t for t in OLD_TEMPLATES[table] if t != "E")
            composition = F34Composition(tokens)
            if (
                raw["composition"] != composition.name
                or raw["ppo_seat"] != detail["seat"]
                or list(raw["opponents_by_seat"]) != detail["opponents"]
                or saved["episode_id"] != raw["episode_id"]
                or saved["ppo_seat"] != raw["ppo_seat"]
                or saved["composition"] != f"{table}:{composition.name}"
            ):
                raise ProtocolViolation("balanced active assignment differs")
            assignment = f4.F4EpisodeAssignment(
                int(key), detail["seat"], cast(Any, composition), tuple(detail["opponents"])
            )
            env = f4._decode(saved["environment"])
            if env.ruleset_version != self.lanes[index].env.ruleset_version:
                raise ProtocolViolation("ruleset differs on recovery")
            lane = self.lanes[index]
            lane.env = self.vector_env.envs[index] = env
            lane.episode_id, lane.ppo_seat = assignment.episode_id, assignment.ppo_seat
            lane.composition = saved["composition"]
            lane.opponents = {
                seat: self._make_opponent(token, int(key), seat)
                for seat, token in enumerate(assignment.opponents_by_seat)
                if token is not None
            }
            self._episode_assignments[int(key)] = assignment
        self._initialized = True
