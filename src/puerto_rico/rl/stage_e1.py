"""Stage E.1 retention-repair curriculum and checkpoint-selection helpers.

The module deliberately contains no expert-bot imports.  Stage E.1 is a
controlled continuation from the frozen Stage D champion and its opponent
distribution is limited to the historical policies plus RandomBot and
StrategicHeuristicBot.  Expert bots live in a separate calibration track.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from puerto_rico.rl.stage_e import (
    EpisodeAssignment,
    OpponentComposition,
    SelfPlayScheduler,
)

BUCKET_A = "historical_self_play"
BUCKET_B = "mixed_strategic"
BUCKET_C = "strategic_heavy"
CURRICULUM_BUCKETS: tuple[str, ...] = (BUCKET_A, BUCKET_B, BUCKET_C)

BUCKET_COMPOSITIONS: dict[str, tuple[str, ...]] = {
    BUCKET_A: (
        "D0+A+B",
        "D0+A+C",
        "D0+B+C",
        "A+B+C",
        "D0+D0+A",
        "D0+D0+B",
        "D0+D0+C",
    ),
    BUCKET_B: (
        "D0+S+R",
        "D0+S+A",
        "D0+S+B",
        "D0+S+C",
        "S+A+B",
        "S+A+C",
        "S+B+C",
    ),
    BUCKET_C: (
        "S+S+S",
        "S+S+D0",
        "S+S+A",
        "S+S+B",
        "S+S+C",
        "S+S+R",
    ),
}

# Twenty scheduler slots produce the requested 35/35/30 composition mix while
# interleaving buckets.  Interleaving prevents a long strategic-heavy block
# from being an accidental phase boundary when a run is paused.
_BUCKET_SEQUENCE: tuple[str, ...] = (
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
    BUCKET_C,
    BUCKET_A,
    BUCKET_B,
)


def _parse_composition(value: str) -> OpponentComposition:
    """Parse one three-opponent composition using the Stage E token type."""

    tokens = tuple(item for item in value.split("+") if item)
    return OpponentComposition(tuple(tokens))  # type: ignore[arg-type]


def default_e1_compositions() -> tuple[OpponentComposition, ...]:
    """Return the fixed, interleaved 20-slot E1 composition sequence."""

    cursors = {bucket: 0 for bucket in CURRICULUM_BUCKETS}
    result: list[OpponentComposition] = []
    for bucket in _BUCKET_SEQUENCE:
        options = BUCKET_COMPOSITIONS[bucket]
        index = cursors[bucket] % len(options)
        result.append(_parse_composition(options[index]))
        cursors[bucket] += 1
    return tuple(result)


def composition_bucket(composition: str | OpponentComposition) -> str:
    """Return the E1 bucket for a composition or fail on an unlisted table."""

    name = composition if isinstance(composition, str) else composition.name
    for bucket, values in BUCKET_COMPOSITIONS.items():
        if name in values:
            return bucket
    raise ValueError(f"composition is not part of the E1 curriculum: {name!r}")


@dataclass(frozen=True, slots=True)
class E1EpisodeAssignment:
    """An assignment enriched with its curriculum bucket."""

    assignment: EpisodeAssignment
    bucket: str

    @property
    def episode_id(self) -> int:
        return self.assignment.episode_id


class E1CurriculumScheduler:
    """Persistable scheduler for the fixed E1 bucket distribution."""

    def __init__(self, compositions: Sequence[OpponentComposition] | None = None) -> None:
        selected = tuple(compositions or default_e1_compositions())
        if not selected:
            raise ValueError("E1 curriculum requires at least one composition")
        for composition in selected:
            composition_bucket(composition)
        self.compositions = selected
        self._scheduler = SelfPlayScheduler(selected)

    def assignment(self, episode_id: int) -> E1EpisodeAssignment:
        """Return a deterministic seat/opponent assignment and its bucket."""

        assignment = self._scheduler.assignment(episode_id)
        return E1EpisodeAssignment(assignment, composition_bucket(assignment.composition))

    def sequence_manifest(self) -> dict[str, Any]:
        """Return the immutable sequence and target slot shares."""

        counts = {bucket: 0 for bucket in CURRICULUM_BUCKETS}
        for composition in self.compositions:
            counts[composition_bucket(composition)] += 1
        total = len(self.compositions)
        return {
            "compositions": [item.name for item in self.compositions],
            "buckets": counts,
            "slot_shares": {
                bucket: counts[bucket] / total for bucket in CURRICULUM_BUCKETS
            },
        }


def bucket_sample_shares(distribution: Mapping[str, Any]) -> dict[str, float]:
    """Aggregate collector composition samples into E1 bucket shares."""

    compositions = distribution.get("compositions", {})
    if not isinstance(compositions, Mapping):
        raise ValueError("E1 distribution compositions must be an object")
    samples = {bucket: 0 for bucket in CURRICULUM_BUCKETS}
    for name, raw in compositions.items():
        bucket = composition_bucket(str(name))
        if not isinstance(raw, Mapping):
            raise ValueError("E1 distribution records must be objects")
        samples[bucket] += int(raw.get("sample_count", 0))
    total = int(distribution.get("total_samples", sum(samples.values())))
    if total < 0:
        raise ValueError("E1 total sample count cannot be negative")
    return {
        bucket: samples[bucket] / total if total else 0.0
        for bucket in CURRICULUM_BUCKETS
    }


def validate_bucket_minimums(
    shares: Mapping[str, float],
    *,
    minimum: float = 0.25,
) -> dict[str, Any]:
    """Check that historical and strategic-heavy buckets meet the guardrail."""

    if not 0 <= minimum <= 1:
        raise ValueError("bucket minimum must be between zero and one")
    values = {bucket: float(shares.get(bucket, 0.0)) for bucket in CURRICULUM_BUCKETS}
    checks = {
        "historical_self_play_minimum": values[BUCKET_A] >= minimum,
        "strategic_heavy_minimum": values[BUCKET_C] >= minimum,
        "shares_sum_to_one": abs(sum(values.values()) - 1.0) <= 1.0e-9,
    }
    return {
        "shares": values,
        "minimum": minimum,
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "FAIL",
    }


def validate_seed_namespaces(seed_sets: Mapping[str, Any]) -> dict[str, Any]:
    """Validate named ``start``/``count`` ranges and return disjointness data."""

    ranges: dict[str, set[int]] = {}
    for name, raw in seed_sets.items():
        if name.startswith("excluded"):
            continue
        if not isinstance(raw, Mapping):
            raise ValueError(f"seed set {name!r} must be an object")
        start = int(raw["start"])
        count = int(raw["count"])
        if start < 0 or count <= 0:
            raise ValueError(f"seed set {name!r} has an invalid range")
        ranges[name] = set(range(start, start + count))
    excluded: set[int] = set()
    for name, raw in seed_sets.items():
        if not name.startswith("excluded"):
            continue
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
            raise ValueError(f"excluded seed set {name!r} must be a list")
        for item in raw:
            if not isinstance(item, Mapping):
                raise ValueError("excluded seed ranges must be objects")
            start = int(item["start"])
            count = int(item["count"])
            excluded.update(range(start, start + count))
    overlap: dict[str, list[int]] = {}
    names = tuple(ranges)
    for index, left in enumerate(names):
        prior = ranges[left] & excluded
        if prior:
            overlap[f"excluded::{left}"] = sorted(prior)
        for right in names[index + 1 :]:
            shared = ranges[left] & ranges[right]
            if shared:
                overlap[f"{left}::{right}"] = sorted(shared)
    return {
        "ranges": {name: sorted(values) for name, values in ranges.items()},
        "excluded_count": len(excluded),
        "overlap": overlap,
        "status": "PASS" if not overlap else "FAIL",
    }


def early_stop_guard(
    milestones: Sequence[Mapping[str, Any]],
    *,
    first_drop: float = 0.05,
    rank_regression: float = 0.25,
) -> dict[str, Any]:
    """Detect two consecutive SSS retention failures at milestone boundaries."""

    failures: list[bool] = []
    for row in milestones:
        delta = row.get("strategic_delta", row)
        if not isinstance(delta, Mapping):
            raise ValueError("milestone strategic delta must be an object")
        failures.append(
            float(delta.get("first_place_delta", 0.0)) < -first_drop
            and float(delta.get("average_rank_improvement", 0.0)) < -rank_regression
        )
    triggered_at: int | None = None
    for index in range(1, len(failures)):
        if failures[index - 1] and failures[index]:
            triggered_at = index
            break
    return {
        "triggered": triggered_at is not None,
        "triggered_milestone_index": triggered_at,
        "failure_flags": failures,
        "thresholds": {
            "strategic_first_drop": first_drop,
            "strategic_rank_regression": rank_regression,
        },
    }


def _delta(result: Mapping[str, Any]) -> dict[str, float]:
    learner = result.get("learner")
    baseline = result.get("baseline")
    if not isinstance(learner, Mapping) or not isinstance(baseline, Mapping):
        raise ValueError("E1 result needs learner and baseline branches")
    learner_summary = learner.get("summary")
    baseline_summary = baseline.get("summary")
    if not isinstance(learner_summary, Mapping) or not isinstance(baseline_summary, Mapping):
        raise ValueError("E1 result branches need summaries")
    learner_agents = learner_summary.get("agents")
    baseline_agents = baseline_summary.get("agents")
    if not isinstance(learner_agents, Mapping) or not isinstance(baseline_agents, Mapping):
        raise ValueError("E1 result summaries need agent metrics")
    active = learner_agents.get("E")
    reference = baseline_agents.get("BASELINE")
    if not isinstance(active, Mapping) or not isinstance(reference, Mapping):
        raise ValueError("E1 result summaries need E and BASELINE metrics")
    return {
        "first_place_delta": float(active["first_place_rate"])
        - float(reference["first_place_rate"]),
        "average_rank_improvement": float(reference["average_rank"])
        - float(active["average_rank"]),
        "average_score_margin_delta": float(active["average_score_margin"])
        - float(reference["average_score_margin"]),
    }


def checkpoint_selection_score(record: Mapping[str, Any]) -> float:
    """Score a retention-safe milestone for multi-metric selection."""

    deltas = record.get("deltas", {})
    if not isinstance(deltas, Mapping):
        raise ValueError("checkpoint record deltas must be an object")
    d0 = deltas.get("d0_anchored", {})
    sss = deltas.get("sss", {})
    rrr = deltas.get("rrr", {})
    abc = deltas.get("abc", {})
    if not all(isinstance(item, Mapping) for item in (d0, sss, rrr, abc)):
        raise ValueError("checkpoint record has malformed metric deltas")
    return (
        4.0 * float(d0.get("average_rank_improvement", 0.0))
        + 2.0 * float(d0.get("first_place_delta", 0.0))
        + 1.5 * float(d0.get("average_score_margin_delta", 0.0))
        + 2.0 * float(sss.get("first_place_delta", 0.0))
        + 1.5 * float(sss.get("average_rank_improvement", 0.0))
        + 0.5 * float(rrr.get("first_place_delta", 0.0))
        + 0.5 * float(abc.get("first_place_delta", 0.0))
        - 0.1 * float(record.get("seat_rank_range", 0.0))
    )


def select_best_checkpoint(
    records: Sequence[Mapping[str, Any]],
    *,
    latest_step: int,
) -> Mapping[str, Any] | None:
    """Select a non-latest checkpoint after excluding strategic failures."""

    eligible = [
        record
        for record in records
        if int(record.get("global_step", -1)) != latest_step
        and bool(record.get("strategic_retention_pass", False))
    ]
    if not eligible:
        return None
    return max(
        eligible,
        key=lambda record: (
            checkpoint_selection_score(record),
            int(record.get("global_step", -1)),
        ),
    )


__all__ = [
    "BUCKET_A",
    "BUCKET_B",
    "BUCKET_C",
    "BUCKET_COMPOSITIONS",
    "CURRICULUM_BUCKETS",
    "E1CurriculumScheduler",
    "E1EpisodeAssignment",
    "bucket_sample_shares",
    "checkpoint_selection_score",
    "composition_bucket",
    "default_e1_compositions",
    "early_stop_guard",
    "select_best_checkpoint",
    "validate_bucket_minimums",
    "validate_seed_namespaces",
]
