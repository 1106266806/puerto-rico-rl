"""Retention-aware PPO repair protocol for Stage E.3.

The protocol is executable as a validator and sampler, but this stage does not
train or promote a checkpoint.  Expert Bots are represented in the future
opponent registry for design validation only; the Track A training flag stays
disabled until a later, explicitly authorized prompt.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from puerto_rico.rl.expert_v3 import (
    EXPERT_BOT_LABELS,
    expert_pool_v3_manifest,
    validate_expert_pool_v3_registry,
)

PROTOCOL_NAME = "ppo_stage_e3_retention_aware_repair_protocol"
PROTOCOL_VERSION = "v1"
OFFICIAL_CHAMPION = {
    "id": "D0",
    "global_step": 1_300_000,
    "checkpoint": (
        "runs/ppo_baseline/stage_d_curriculum/phase3/"
        "resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt"
    ),
    "sha256": "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90",
}


@dataclass(frozen=True, slots=True)
class FutureOpponent:
    """Identity for a future opponent pool entry."""

    label: str
    category: str
    source: str
    allowed_in_track_a_training: bool = True
    requires_expert_pool_ready: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "category": self.category,
            "source": self.source,
            "allowed_in_track_a_training": self.allowed_in_track_a_training,
            "requires_expert_pool_ready": self.requires_expert_pool_ready,
        }


FUTURE_OPPONENT_REGISTRY: tuple[FutureOpponent, ...] = (
    FutureOpponent("R", "historical", "RandomBot baseline"),
    FutureOpponent("S", "historical", "StrategicHeuristicBot"),
    FutureOpponent("D0", "historical", "official D0 checkpoint"),
    FutureOpponent("A", "historical", "Stage C terminal-rank checkpoint"),
    FutureOpponent("B", "historical", "Stage C winner-only checkpoint"),
    FutureOpponent("C", "historical", "Stage C score-margin checkpoint"),
    FutureOpponent(
        "SLD_v2",
        "human_expert_style",
        "Expert Bot Pool v3 isolated calibration",
        allowed_in_track_a_training=False,
        requires_expert_pool_ready=True,
    ),
    FutureOpponent(
        "QB_v2",
        "human_expert_style",
        "Expert Bot Pool v3 isolated calibration",
        allowed_in_track_a_training=False,
        requires_expert_pool_ready=True,
    ),
    FutureOpponent(
        "HHE_v2",
        "human_expert_style",
        "Expert Bot Pool v3 isolated calibration",
        allowed_in_track_a_training=False,
        requires_expert_pool_ready=True,
    ),
)

CURRICULUM_BUCKETS: dict[str, tuple[str, ...]] = {
    "HISTORICAL": ("R", "D0", "A", "B"),
    "STRATEGIC_HEAVY": ("S", "S", "D0", "A"),
    "HUMAN_EXPERT_STYLES": ("SLD_v2", "QB_v2", "HHE_v2", "S"),
    "MIXED_ANCHORS": ("S", "D0", "A", "C"),
}

CURRICULUM_COMPOSITIONS: dict[str, tuple[tuple[str, ...], ...]] = {
    "HISTORICAL": (
        ("D0", "A", "B"),
        ("D0", "A", "C"),
        ("D0", "B", "C"),
        ("A", "B", "C"),
        ("D0", "D0", "A"),
        ("D0", "D0", "B"),
        ("D0", "D0", "C"),
    ),
    "STRATEGIC_HEAVY": (
        ("S", "S", "S"),
        ("S", "S", "D0"),
        ("S", "S", "A"),
        ("S", "S", "B"),
        ("S", "S", "C"),
    ),
    "HUMAN_EXPERT_STYLES": (
        ("SLD_v2", "QB_v2", "HHE_v2"),
        ("SLD_v2", "QB_v2", "S"),
        ("SLD_v2", "HHE_v2", "S"),
        ("QB_v2", "HHE_v2", "S"),
        ("SLD_v2", "QB_v2", "D0"),
        ("SLD_v2", "HHE_v2", "D0"),
        ("QB_v2", "HHE_v2", "D0"),
    ),
    "MIXED_ANCHORS": (
        ("S", "D0", "SLD_v2"),
        ("R", "S", "SLD_v2"),
        ("D0", "A", "SLD_v2"),
        ("D0", "B", "QB_v2"),
        ("D0", "C", "HHE_v2"),
    ),
}

# All Stage E.3 ranges start after every range used by the archived C--E.2
# experiments.  Keeping the reservation explicit prevents accidental seed
# reuse if a future caller changes one of the active ranges.
LEGACY_RESERVED_RANGES: tuple[tuple[int, int], ...] = ((0, 50_000),)
SEED_MANIFEST: dict[str, dict[str, int]] = {
    "TRAIN_SEEDS": {"start": 70_000, "count": 256},
    "MILESTONE_EVAL_SEEDS": {"start": 71_000, "count": 32},
    "STRATEGIC_GUARD_SEEDS": {"start": 72_000, "count": 32},
    "EXPERT_GUARD_SEEDS": {"start": 73_000, "count": 32},
    "FINAL_HOLDOUT_SEEDS": {"start": 74_000, "count": 64},
    "DETERMINISM_SEEDS": {"start": 75_000, "count": 8},
    "RECOVERY_SEEDS": {"start": 76_000, "count": 8},
    "DRY_RUN_SEEDS": {"start": 77_000, "count": 4},
}


def expand_seed_range(spec: Mapping[str, Any]) -> tuple[int, ...]:
    """Expand and validate a named seed range."""

    start = int(spec["start"])
    count = int(spec["count"])
    if start < 0 or count <= 0:
        raise ValueError("seed ranges require a non-negative start and positive count")
    return tuple(range(start, start + count))


def validate_seed_manifests(
    manifest: Mapping[str, Mapping[str, Any]] = SEED_MANIFEST,
    legacy_ranges: Sequence[tuple[int, int]] = LEGACY_RESERVED_RANGES,
) -> dict[str, Any]:
    """Verify active ranges are pairwise disjoint and avoid archived ranges."""

    ranges: dict[str, tuple[int, int]] = {}
    errors: list[str] = []
    for name, raw in manifest.items():
        seeds = expand_seed_range(raw)
        ranges[name] = (seeds[0], seeds[-1] + 1)
    names = tuple(ranges)
    for index, left in enumerate(names):
        left_start, left_end = ranges[left]
        for right in names[index + 1 :]:
            right_start, right_end = ranges[right]
            if max(left_start, right_start) < min(left_end, right_end):
                errors.append(f"active overlap: {left} vs {right}")
        for legacy_start, legacy_end in legacy_ranges:
            if max(left_start, legacy_start) < min(left_end, legacy_end):
                errors.append(f"legacy overlap: {left} vs {legacy_start}:{legacy_end}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "ranges": {
            name: {"start": start, "end_exclusive": end} for name, (start, end) in ranges.items()
        },
        "seeds": {name: list(expand_seed_range(raw)) for name, raw in manifest.items()},
    }


def _permutations_with_duplicates(items: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return unique permutations in deterministic lexicographic order."""

    import itertools

    return tuple(dict.fromkeys(itertools.permutations(tuple(items))))


def curriculum_bucket_assignments(
    bucket: str,
    *,
    pool_ready: bool = False,
) -> tuple[tuple[str, ...], ...]:
    """Return the balanced seat assignments for one future curriculum bucket."""

    key = bucket.upper()
    if key not in CURRICULUM_BUCKETS:
        raise ValueError(f"unknown curriculum bucket {bucket!r}")
    labels = CURRICULUM_BUCKETS[key]
    unknown = set(labels) - {item.label for item in FUTURE_OPPONENT_REGISTRY}
    if unknown:
        raise ValueError(f"bucket has unregistered opponents: {sorted(unknown)}")
    if any(label in EXPERT_BOT_LABELS for label in labels) and not pool_ready:
        raise ValueError("HUMAN_EXPERT_STYLES requires an explicitly READY v3 pool")
    return _permutations_with_duplicates(labels)


def curriculum_compositions(
    bucket: str, *, pool_ready: bool = False
) -> tuple[tuple[str, ...], ...]:
    """Return the three-opponent compositions specified for a future bucket."""

    key = bucket.upper()
    if key not in CURRICULUM_COMPOSITIONS:
        raise ValueError(f"unknown curriculum composition bucket {bucket!r}")
    compositions = CURRICULUM_COMPOSITIONS[key]
    if (
        any(label in EXPERT_BOT_LABELS for item in compositions for label in item)
        and not pool_ready
    ):
        raise ValueError("human expert compositions require an explicitly READY v3 pool")
    return compositions


def future_bucket_assignments(
    bucket: str,
    *,
    learner: str = "CURRENT_POLICY",
    pool_ready: bool = False,
) -> tuple[tuple[str, ...], ...]:
    """Expand all three-opponent compositions into balanced four-seat tables."""

    return tuple(
        assignment
        for composition in curriculum_compositions(bucket, pool_ready=pool_ready)
        for assignment in _permutations_with_duplicates((learner, *composition))
    )


def sample_curriculum_bucket(
    bucket: str,
    *,
    count: int,
    seed: int,
    pool_ready: bool = False,
) -> tuple[tuple[str, ...], ...]:
    """Sample a deterministic, seat-balanced prefix of a bucket schedule."""

    if count <= 0:
        raise ValueError("curriculum sample count must be positive")
    assignments = curriculum_bucket_assignments(bucket, pool_ready=pool_ready)
    rng = random.Random(int(seed))
    offset = rng.randrange(len(assignments))
    rotated = assignments[offset:] + assignments[:offset]
    repeats = (count + len(rotated) - 1) // len(rotated)
    return tuple((rotated * repeats)[:count])


def validate_opponent_registry(*, pool_ready: bool = False) -> dict[str, Any]:
    """Validate future pool identity and enforce the Track A Expert Bot block."""

    errors: list[str] = []
    labels = [entry.label for entry in FUTURE_OPPONENT_REGISTRY]
    if len(labels) != len(set(labels)):
        errors.append("future opponent labels are not unique")
    for entry in FUTURE_OPPONENT_REGISTRY:
        if entry.label in EXPERT_BOT_LABELS:
            if entry.allowed_in_track_a_training:
                errors.append(f"Expert Bot {entry.label} is enabled for Track A")
            if entry.requires_expert_pool_ready and not pool_ready:
                continue
    if pool_ready and validate_expert_pool_v3_registry()["status"] != "PASS":
        errors.append("Expert Pool v3 registry is not valid")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "labels": labels,
        "expert_bots_in_track_a": False,
        "pool_ready": pool_ready,
    }


def _all_finite(value: Any) -> bool:
    if isinstance(value, Mapping):
        return all(_all_finite(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return all(_all_finite(item) for item in value)
    if isinstance(value, float):
        return math.isfinite(value)
    return True


def _metric_delta(metrics: Mapping[str, Any], key: str, baseline: Mapping[str, Any]) -> float:
    raw = metrics.get(key)
    if raw is None:
        return 0.0
    return float(raw) - float(baseline.get(key, 0.0))


def evaluate_behavior_guards(
    metrics: Mapping[str, Any],
    baseline: Mapping[str, Any] | None = None,
    *,
    thresholds: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Apply hard health filters, then retention-aware behavior filters.

    Missing optional metric deltas are treated as neutral for protocol dry-run;
    explicit violations always fail.  This lets the API validate a manifest
    before a future evaluator has produced every measurement.
    """

    baseline = baseline or {}
    thresholds = thresholds or {}
    role_threshold = float(thresholds.get("role_total_variation", 0.35))
    conversion_threshold = float(thresholds.get("conversion_delta", -0.20))
    capacity_threshold = float(thresholds.get("capacity_delta", -0.25))
    pace_threshold = float(thresholds.get("pace_delta", -0.25))
    role_deviation = float(metrics.get("role_distribution_deviation", 0.0))
    hard = {
        "sss_non_collapse": bool(metrics.get("sss_non_collapse", True)),
        "random_historical_retention": bool(metrics.get("random_historical_retention", True)),
        "illegal_actions_zero": int(metrics.get("illegal_actions", 0)) == 0,
        "nan_inf_zero": _all_finite(metrics),
        "determinism_pass": bool(metrics.get("determinism_pass", True)),
        "recovery_pass": bool(metrics.get("recovery_pass", True)),
    }
    behavior = {
        "role_selection": role_deviation <= role_threshold,
        "conversion": _metric_delta(metrics, "conversion_rate", baseline) >= conversion_threshold,
        "colonist_capacity": _metric_delta(metrics, "capacity_efficiency", baseline)
        >= capacity_threshold,
        "pace": _metric_delta(metrics, "pace_score", baseline) >= pace_threshold,
    }
    checks = {**hard, **behavior}
    failures = [name for name, passed in checks.items() if not passed]
    return {
        "status": "PASS" if not failures else "FAIL",
        "hard_filters": hard,
        "behavior_guards": behavior,
        "failures": failures,
        "thresholds": {
            "role_total_variation": role_threshold,
            "conversion_delta": conversion_threshold,
            "capacity_delta": capacity_threshold,
            "pace_delta": pace_threshold,
        },
    }


evaluate_retention_guards = evaluate_behavior_guards


@dataclass(frozen=True, slots=True)
class CheckpointCandidate:
    """Candidate metadata accepted by the two-layer checkpoint selector."""

    identifier: str
    global_step: int
    checkpoint: str = ""
    sha256: str = ""
    hard_gate: Mapping[str, Any] | None = None
    strength_score: float = 0.0
    is_latest: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.identifier,
            "global_step": self.global_step,
            "checkpoint": self.checkpoint,
            "sha256": self.sha256,
            "hard_gate": dict(self.hard_gate or {}),
            "strength_score": self.strength_score,
            "is_latest": self.is_latest,
        }


def checkpoint_gate_api(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the metadata contract before a candidate enters selection."""

    errors: list[str] = []
    if not str(candidate.get("id", "")):
        errors.append("candidate id missing")
    if int(candidate.get("global_step", -1)) < 0:
        errors.append("candidate global_step invalid")
    gate = candidate.get("hard_gate", {})
    if gate and not isinstance(gate, Mapping):
        errors.append("hard_gate must be a mapping")
    if "sha256" in candidate and candidate["sha256"] and len(str(candidate["sha256"])) != 64:
        errors.append("candidate SHA-256 must be 64 hex characters")
    return {"status": "PASS" if not errors else "FAIL", "errors": errors}


def select_checkpoint_two_layer(
    candidates: Sequence[Mapping[str, Any] | CheckpointCandidate],
    *,
    latest_id: str | None = None,
) -> dict[str, Any]:
    """Select by hard behavior gate first and strength second.

    The latest checkpoint is not privileged.  A candidate can be selected only
    after all hard filters pass; strength then compares first/rank/margin and
    mixed-opponent behavior supplied by the evaluator.
    """

    normalized: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in candidates:
        payload = item.to_dict() if isinstance(item, CheckpointCandidate) else dict(item)
        gate = checkpoint_gate_api(payload)
        if gate["status"] != "PASS":
            errors.extend(f"{payload.get('id', '<unknown>')}: {error}" for error in gate["errors"])
            continue
        hard_gate = payload.get("hard_gate", {})
        hard_pass = bool(payload.get("hard_pass", True))
        if isinstance(hard_gate, Mapping) and hard_gate:
            hard_pass = hard_pass and all(bool(value) for value in hard_gate.values())
        payload["hard_pass"] = hard_pass
        if hard_pass:
            normalized.append(payload)
    eligible = [item for item in normalized if item["hard_pass"]]
    eligible.sort(
        key=lambda item: (
            float(item.get("strength_score", item.get("strength", 0.0))),
            float(item.get("average_rank_improvement", 0.0)),
            float(item.get("average_margin", 0.0)),
            -int(item.get("global_step", 0)),
        ),
        reverse=True,
    )
    selected = eligible[0] if eligible else None
    if latest_id is None:
        latest_candidates = [item for item in normalized if item.get("is_latest")]
        latest_id = str(latest_candidates[0]["id"]) if latest_candidates else None
    return {
        "status": "PASS" if selected is not None and not errors else "FAIL",
        "selected": selected,
        "eligible": eligible,
        "rejected": [item for item in normalized if not item["hard_pass"]],
        "errors": errors,
        "latest_id": latest_id,
        "selected_is_latest": bool(selected and latest_id and selected.get("id") == latest_id),
        "selection_layers": ["hard_behavior_gate", "strength_selection"],
    }


select_best_checkpoint = select_checkpoint_two_layer


def protocol_manifest(*, pool_ready: bool = False) -> dict[str, Any]:
    """Return the complete future protocol manifest for archival reporting."""

    return {
        "protocol": PROTOCOL_NAME,
        "version": PROTOCOL_VERSION,
        "trained": False,
        "promotion_enabled": False,
        "official_champion": dict(OFFICIAL_CHAMPION),
        "expert_bots_in_track_a_training": False,
        "future_opponent_registry": [item.to_dict() for item in FUTURE_OPPONENT_REGISTRY],
        "curriculum_buckets": {key: list(value) for key, value in CURRICULUM_BUCKETS.items()},
        "curriculum_compositions": {
            key: [list(composition) for composition in value]
            for key, value in CURRICULUM_COMPOSITIONS.items()
        },
        "seed_manifest": {key: dict(value) for key, value in SEED_MANIFEST.items()},
        "seed_validation": validate_seed_manifests(),
        "expert_pool": expert_pool_v3_manifest() if pool_ready else None,
        "prompt_13_diagnosis_carry_forward": {
            "role_selection_shift": True,
            "delayed_conversion": True,
            "shipping_trading_colonist_capacity_and_pace": True,
            "guard_against_latest_checkpoint_selection": True,
        },
    }


def run_protocol_dry_run() -> dict[str, Any]:
    """Exercise every future protocol interface without training or writing a checkpoint."""

    registry = validate_opponent_registry(pool_ready=True)
    pool = validate_expert_pool_v3_registry()
    seeds = validate_seed_manifests()
    bucket_checks: dict[str, Any] = {}
    for bucket in CURRICULUM_BUCKETS:
        assignments = curriculum_bucket_assignments(bucket, pool_ready=True)
        labels = tuple(dict.fromkeys(CURRICULUM_BUCKETS[bucket]))
        counts: dict[str, Counter[int]] = {label: Counter() for label in labels}
        for assignment in assignments:
            for seat, label in enumerate(assignment):
                counts[label][seat] += 1
        bucket_checks[bucket] = {
            "assignments": len(assignments),
            "counts_by_seat": {label: dict(counts[label]) for label in labels},
            "balanced": all(len(set(count.values())) == 1 for count in counts.values()),
            "future_composition_assignments": len(
                future_bucket_assignments(bucket, pool_ready=True)
            ),
        }
    behavior = evaluate_behavior_guards(
        {
            "sss_non_collapse": True,
            "random_historical_retention": True,
            "illegal_actions": 0,
            "determinism_pass": True,
            "recovery_pass": True,
            "role_distribution_deviation": 0.0,
            "conversion_rate": 1.0,
            "capacity_efficiency": 1.0,
            "pace_score": 1.0,
        },
        {"conversion_rate": 1.0, "capacity_efficiency": 1.0, "pace_score": 1.0},
    )
    gate = select_checkpoint_two_layer(
        (
            {
                "id": "candidate_guarded",
                "global_step": 1_301_000,
                "hard_gate": {"behavior": True, "determinism": True, "recovery": True},
                "strength_score": 0.8,
                "is_latest": False,
            },
            {
                "id": "latest_unverified",
                "global_step": 1_302_000,
                "hard_gate": {"behavior": False},
                "strength_score": 0.99,
                "is_latest": True,
            },
        ),
        latest_id="latest_unverified",
    )
    checks = {
        "opponent_registry": registry["status"] == "PASS",
        "expert_registry": pool["status"] == "PASS",
        "seed_isolation": seeds["status"] == "PASS",
        "curriculum_buckets": all(item["balanced"] for item in bucket_checks.values()),
        "behavior_guards": behavior["status"] == "PASS",
        "checkpoint_gate": gate["status"] == "PASS",
        "latest_not_selected_when_unverified": gate["selected"]["id"] != "latest_unverified",
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "training_started": False,
        "checkpoint_written": False,
        "checks": checks,
        "registry": registry,
        "expert_pool": pool,
        "seeds": seeds,
        "buckets": bucket_checks,
        "behavior_guards": behavior,
        "checkpoint_selection": gate,
    }


__all__ = [
    "CURRICULUM_BUCKETS",
    "CURRICULUM_COMPOSITIONS",
    "CheckpointCandidate",
    "FUTURE_OPPONENT_REGISTRY",
    "LEGACY_RESERVED_RANGES",
    "OFFICIAL_CHAMPION",
    "PROTOCOL_NAME",
    "PROTOCOL_VERSION",
    "SEED_MANIFEST",
    "checkpoint_gate_api",
    "curriculum_bucket_assignments",
    "curriculum_compositions",
    "evaluate_behavior_guards",
    "evaluate_retention_guards",
    "expand_seed_range",
    "future_bucket_assignments",
    "protocol_manifest",
    "run_protocol_dry_run",
    "sample_curriculum_bucket",
    "select_best_checkpoint",
    "select_checkpoint_two_layer",
    "validate_opponent_registry",
    "validate_seed_manifests",
]
