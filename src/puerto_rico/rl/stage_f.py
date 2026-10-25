"""Stage F multi-ecology PPO curriculum, recovery, and gate primitives."""

from __future__ import annotations

import base64
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.rl.expert_v3 import EXPERT_BOT_LABELS, expert_bot_for_label
from puerto_rico.rl.ppo import PPOConfig, require_torch
from puerto_rico.rl.stage_e import (
    EpisodeAssignment,
    LimitedSelfPlayPPORollout,
    OpponentComposition,
    SelfPlayScheduler,
    save_stage_e_checkpoint,
    sha256_file,
)

STAGE_F_PROTOCOL = "ppo_stage_f_retention_aware_multiecology_v1"
BUCKETS: tuple[str, ...] = (
    "HISTORICAL",
    "STRATEGIC_HEAVY",
    "HUMAN_EXPERT_STYLES",
    "MIXED_ANCHORS",
)
TARGET_MIX: dict[str, float] = {
    "HISTORICAL": 0.25,
    "STRATEGIC_HEAVY": 0.30,
    "HUMAN_EXPERT_STYLES": 0.25,
    "MIXED_ANCHORS": 0.20,
}
BUCKET_FLOORS: dict[str, float] = {
    "HISTORICAL": 0.20,
    "STRATEGIC_HEAVY": 0.25,
    "HUMAN_EXPERT_STYLES": 0.20,
    "MIXED_ANCHORS": 0.15,
}
BUCKET_COMPOSITIONS: dict[str, tuple[str, ...]] = {
    "HISTORICAL": (
        "D0+A+B",
        "D0+A+C",
        "D0+B+C",
        "A+B+C",
        "D0+D0+A",
        "D0+D0+B",
        "D0+D0+C",
    ),
    "STRATEGIC_HEAVY": (
        "S+S+S",
        "S+S+D0",
        "S+S+A",
        "S+S+B",
        "S+S+C",
    ),
    "HUMAN_EXPERT_STYLES": (
        "SLD_v2+QB_v2+HHE_v2",
        "SLD_v2+QB_v2+S",
        "SLD_v2+HHE_v2+S",
        "QB_v2+HHE_v2+S",
        "SLD_v2+QB_v2+D0",
        "SLD_v2+HHE_v2+D0",
        "QB_v2+HHE_v2+D0",
    ),
    "MIXED_ANCHORS": (
        "S+D0+SLD_v2",
        "S+D0+QB_v2",
        "S+D0+HHE_v2",
        "R+S+SLD_v2",
        "R+S+QB_v2",
        "R+S+HHE_v2",
        "D0+A+SLD_v2",
        "D0+B+QB_v2",
        "D0+C+HHE_v2",
    ),
}
SLOT_SCHEDULE: tuple[str, ...] = (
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


def _parse_composition(value: str) -> OpponentComposition:
    tokens = tuple(cast(Any, item) for item in value.split("+") if item)
    return OpponentComposition(tokens)


def default_stage_f_compositions() -> tuple[OpponentComposition, ...]:
    """Build the fixed 20-slot schedule with 25/30/25/20 target shares."""

    cursors = {bucket: 0 for bucket in BUCKETS}
    result: list[OpponentComposition] = []
    for bucket in SLOT_SCHEDULE:
        options = BUCKET_COMPOSITIONS[bucket]
        result.append(_parse_composition(options[cursors[bucket] % len(options)]))
        cursors[bucket] += 1
    return tuple(result)


def composition_bucket(value: str | OpponentComposition) -> str:
    name = value if isinstance(value, str) else value.name
    for bucket, compositions in BUCKET_COMPOSITIONS.items():
        if name in compositions:
            return bucket
    raise ValueError(f"composition is not part of the Stage F curriculum: {name!r}")


def validate_curriculum_mix(
    target_mix: Mapping[str, float] = TARGET_MIX,
    floors: Mapping[str, float] = BUCKET_FLOORS,
    schedule: Sequence[str] = SLOT_SCHEDULE,
) -> dict[str, Any]:
    """Validate target/floor declarations and the immutable slot schedule."""

    errors: list[str] = []
    target = {bucket: float(target_mix.get(bucket, -1.0)) for bucket in BUCKETS}
    floor = {bucket: float(floors.get(bucket, -1.0)) for bucket in BUCKETS}
    counts = {bucket: sum(item == bucket for item in schedule) for bucket in BUCKETS}
    total = len(schedule)
    if any(value < 0 for value in target.values()) or abs(sum(target.values()) - 1.0) > 1e-9:
        errors.append("target mix must contain all buckets and sum to one")
    if any(value < 0 or value > 1 for value in floor.values()):
        errors.append("bucket floors must be between zero and one")
    if any(counts[bucket] / total < floor[bucket] for bucket in BUCKETS):
        errors.append("slot schedule violates a bucket floor")
    if any(bucket not in BUCKETS for bucket in schedule):
        errors.append("slot schedule contains an unknown bucket")
    slot_shares = {bucket: counts[bucket] / total for bucket in BUCKETS}
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "target_mix": target,
        "bucket_floors": floor,
        "slot_counts": counts,
        "slot_shares": slot_shares,
        "schedule_length": total,
    }


@dataclass(frozen=True, slots=True)
class StageFEpisodeAssignment:
    """A Stage E assignment annotated with its Stage F ecology bucket."""

    assignment: EpisodeAssignment
    bucket: str

    @property
    def episode_id(self) -> int:
        return self.assignment.episode_id


class StageFCurriculumScheduler:
    """Persistable deterministic scheduler for the four Stage F buckets."""

    def __init__(self, compositions: Sequence[OpponentComposition] | None = None) -> None:
        selected = tuple(compositions or default_stage_f_compositions())
        if not selected:
            raise ValueError("Stage F curriculum requires at least one composition")
        for item in selected:
            composition_bucket(item)
        self.compositions = selected
        self._scheduler = SelfPlayScheduler(selected)

    def assignment(self, episode_id: int) -> EpisodeAssignment:
        return self._scheduler.assignment(episode_id)

    def bucket(self, episode_id: int) -> str:
        return composition_bucket(self.assignment(episode_id).composition)

    def sequence_manifest(self) -> dict[str, Any]:
        counts = {bucket: 0 for bucket in BUCKETS}
        for composition in self.compositions:
            counts[composition_bucket(composition)] += 1
        total = len(self.compositions)
        return {
            "compositions": [item.name for item in self.compositions],
            "buckets": counts,
            "slot_shares": {bucket: counts[bucket] / total for bucket in BUCKETS},
            "target_mix": dict(TARGET_MIX),
            "bucket_floors": dict(BUCKET_FLOORS),
        }


def bucket_sample_shares(distribution: Mapping[str, Any]) -> dict[str, float]:
    """Aggregate collected samples by ecology bucket."""

    raw_compositions = distribution.get("compositions", {})
    if not isinstance(raw_compositions, Mapping):
        raise ValueError("Stage F distribution compositions must be an object")
    samples = {bucket: 0 for bucket in BUCKETS}
    for name, raw in raw_compositions.items():
        if not isinstance(raw, Mapping):
            raise ValueError("Stage F distribution record must be an object")
        samples[composition_bucket(str(name))] += int(raw.get("sample_count", 0))
    total = int(distribution.get("total_samples", sum(samples.values())))
    if total < 0:
        raise ValueError("Stage F total sample count cannot be negative")
    return {bucket: samples[bucket] / total if total else 0.0 for bucket in BUCKETS}


def validate_bucket_floors(
    shares: Mapping[str, float], floors: Mapping[str, float] = BUCKET_FLOORS
) -> dict[str, Any]:
    values = {bucket: float(shares.get(bucket, 0.0)) for bucket in BUCKETS}
    checks = {
        **{f"{bucket}_floor": values[bucket] >= float(floors[bucket]) for bucket in BUCKETS},
        "shares_sum_to_one": abs(sum(values.values()) - 1.0) <= 1.0e-9,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "shares": values,
        "floors": {bucket: float(floors[bucket]) for bucket in BUCKETS},
        "checks": checks,
    }


class StageFPPORollout(LimitedSelfPlayPPORollout):
    """Stage E collector extended only with frozen v3 Expert Bot factories."""

    def __init__(
        self,
        model: Any,
        config: PPOConfig,
        phase: str,
        compositions: Sequence[OpponentComposition],
        frozen_policies: Mapping[str, Policy],
        *,
        game_config: Any | None = None,
        episode_start: int = 0,
        distribution_state: Mapping[str, Any] | None = None,
        health_state: Mapping[str, int] | None = None,
        training_seed_base: int = 1_700_000,
        training_seed_stride: int = 1_000_003,
        expert_registry_hash: str = "",
    ) -> None:
        expanded = dict(frozen_policies)
        for label in EXPERT_BOT_LABELS:
            if any(label in item.tokens for item in compositions):
                expanded.setdefault(label, expert_bot_for_label(label))
        super().__init__(
            model,
            config,
            phase,
            compositions,
            expanded,
            game_config=game_config,
            episode_start=episode_start,
            distribution_state=distribution_state,
            health_state=health_state,
            training_seed_base=training_seed_base,
            training_seed_stride=training_seed_stride,
        )
        self.expert_registry_hash = expert_registry_hash

    def _make_opponent(self, token: Any, episode_id: int, seat: int) -> Policy:
        if token in EXPERT_BOT_LABELS:
            # A fresh stateless policy object makes the freeze explicit and
            # prevents accidental cross-episode mutable explanation state.
            return expert_bot_for_label(str(token))
        return super()._make_opponent(token, episode_id, seat)

    def state_snapshot(self) -> dict[str, Any]:
        state = super().state_snapshot()
        state.update(
            {
                "protocol": "stage_f_curriculum_state_v1",
                "bucket_sequence": list(SLOT_SCHEDULE),
                "bucket_cursor": self.next_episode_id % len(SLOT_SCHEDULE),
                "bucket_shares": bucket_sample_shares(self.distribution_snapshot()),
                "expert_registry_hash": self.expert_registry_hash,
                "expert_bots_in_training": True,
            }
        )
        return state


def _tupleize(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_tupleize(item) for item in value)
    return value


def capture_rng_state() -> dict[str, Any]:
    """Capture all RNG streams used by the runner in JSON-safe form."""

    t = require_torch()
    numpy_state: Any = np.random.get_state()
    torch_state = bytes(t.get_rng_state().tolist())
    return {
        "python": list(random.getstate()),
        "numpy": [
            numpy_state[0],
            numpy_state[1].tolist(),
            int(numpy_state[2]),
            int(numpy_state[3]),
            float(numpy_state[4]),
        ],
        "torch_cpu_b64": base64.b64encode(torch_state).decode("ascii"),
    }


def restore_rng_state(payload: Mapping[str, Any]) -> None:
    """Restore every saved stream; validate all of them before changing live RNGs."""

    t = require_torch()
    python_state = payload.get("python")
    numpy_state = payload.get("numpy")
    encoded = payload.get("torch_cpu_b64")
    if (
        not isinstance(python_state, list)
        or not isinstance(numpy_state, list)
        or len(numpy_state) != 5
        or not isinstance(encoded, str)
    ):
        raise ValueError("complete Python/NumPy/Torch RNG state required")
    python_rng = random.Random()
    python_rng.setstate(_tupleize(python_state))
    numpy_rng = np.random.RandomState()
    numpy_rng.set_state(
        (
            str(numpy_state[0]),
            np.asarray(numpy_state[1], dtype=np.uint32),
            int(numpy_state[2]),
            int(numpy_state[3]),
            float(numpy_state[4]),
        )
    )
    torch_state = t.as_tensor(list(base64.b64decode(encoded, validate=True)), dtype=t.uint8)
    t.Generator(device="cpu").set_state(torch_state)
    random.setstate(python_rng.getstate())
    np.random.set_state(numpy_rng.get_state())
    t.set_rng_state(torch_state)


def save_stage_f_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f_state: Mapping[str, Any],
) -> Path:
    """Save model/optimizer plus the complete Stage F recovery contract."""

    output = save_stage_e_checkpoint(
        path,
        model,
        optimizer,
        config,
        global_env_steps,
        update_count,
        seed,
        episode_cursor,
        stage_f_state,
    )
    t = require_torch()
    payload = t.load(output, map_location=config.device, weights_only=False)
    payload["stage_f_state"] = dict(stage_f_state)
    t.save(payload, output)
    return output


def load_stage_f_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f_state") or payload.get("stage_e_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("Stage F checkpoint state is malformed")
    return dict(value)


def early_stop_guard(
    milestones: Sequence[Mapping[str, Any]],
    *,
    rank_regression: float = 0.25,
    margin_regression: float = 3.0,
) -> dict[str, Any]:
    """Stop only after two consecutive SSS rank+margin+conversion failures."""

    failures: list[bool] = []
    for record in milestones:
        sss = record.get("sss", {})
        if not isinstance(sss, Mapping):
            raise ValueError("Stage F milestone SSS guard is malformed")
        conversion = record.get("conversion_guard")
        conversion_pass = (
            bool(conversion.get("pass", True))
            if isinstance(conversion, Mapping)
            else bool(record.get("conversion_guard_pass", True))
        )
        failures.append(
            float(sss.get("average_rank_improvement", 0.0)) < -rank_regression
            and float(sss.get("average_score_margin_delta", 0.0)) < -margin_regression
            and not conversion_pass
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
            "sss_rank_regression": rank_regression,
            "sss_margin_regression": margin_regression,
            "requires_conversion_failure": True,
        },
    }


def _finite_health(health: Mapping[str, Any]) -> bool:
    return all(
        int(health.get(key, 0)) == 0
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    )


def checkpoint_hard_gate(record: Mapping[str, Any]) -> dict[str, Any]:
    """Apply Stage F layer-one filters before strength selection."""

    checks = record.get("hard_checks", {})
    if not isinstance(checks, Mapping):
        checks = {}
    normalized = {
        "health": bool(checks.get("health", False)),
        "determinism": bool(checks.get("determinism", False)),
        "recovery": bool(checks.get("recovery", False)),
        "sss_retention": bool(checks.get("sss_retention", False)),
        "rrr_retention": bool(checks.get("rrr_retention", False)),
        "abc_retention": bool(checks.get("abc_retention", False)),
        "conversion": bool(checks.get("conversion", False)),
        "role_selection": bool(checks.get("role_selection", False)),
        "colonist_capacity": bool(checks.get("colonist_capacity", False)),
        "pace": bool(checks.get("pace", False)),
    }
    return {"pass": all(normalized.values()), "checks": normalized}


def strength_score(record: Mapping[str, Any]) -> float:
    """Rank eligible candidates by anchored, strategic, expert and seat metrics."""

    anchored = record.get("d0_anchored", {})
    strategic = record.get("strategic", {})
    expert = record.get("expert", {})
    if not all(isinstance(item, Mapping) for item in (anchored, strategic, expert)):
        return -math.inf
    return (
        4.0 * float(anchored.get("average_rank_improvement", 0.0))
        + 2.0 * float(anchored.get("first_place_delta", 0.0))
        + 1.5 * float(anchored.get("average_score_margin_delta", 0.0))
        + 2.0 * float(strategic.get("average_rank_improvement", 0.0))
        + 1.0 * float(strategic.get("average_score_margin_delta", 0.0))
        + float(expert.get("improved_protocols", 0))
        - 0.25 * float(record.get("max_seat_rank_range", 0.0))
    )


def select_stage_f_best(
    records: Sequence[Mapping[str, Any]], *, latest_step: int
) -> dict[str, Any]:
    """Select the strongest non-latest candidate after layer-one filters."""

    eligible: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for item in records:
        candidate = dict(item)
        hard = checkpoint_hard_gate(candidate)
        candidate["hard_gate"] = hard
        candidate["strength_score"] = strength_score(candidate)
        if int(candidate.get("global_step", -1)) == int(latest_step):
            candidate["rejection_reason"] = "latest_checkpoint_not_privileged"
            rejected.append(candidate)
        elif hard["pass"]:
            eligible.append(candidate)
        else:
            candidate["rejection_reason"] = "hard_behavior_gate_failed"
            rejected.append(candidate)
    eligible.sort(
        key=lambda item: (
            float(item["strength_score"]),
            float(item.get("d0_anchored", {}).get("average_rank_improvement", 0.0)),
            int(item.get("global_step", 0)),
        ),
        reverse=True,
    )
    selected = eligible[0] if eligible else None
    return {
        "status": "PASS" if selected is not None else "NO_PROMOTION_CANDIDATE",
        "selected": selected,
        "eligible": eligible,
        "rejected": rejected,
        "latest_step": int(latest_step),
        "selection_layers": ["health_retention_behavior", "strength_metrics"],
    }


def validate_stage_f_contract(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate immutable Stage F declarations before training starts."""

    errors: list[str] = []
    network = config.get("network_contract", {})
    if network.get("reward_type") != "terminal_rank":
        errors.append("reward contract must remain terminal_rank")
    if tuple(network.get("hidden_dims", ())) != (128, 128):
        errors.append("network contract must remain 128-128")
    if int(config.get("budget", {}).get("absolute_cap_global_step", 0)) > 1_500_000:
        errors.append("Stage F cap exceeds 1.5M")
    if set(config.get("expert_pool", {}).get("labels", ())) != set(EXPERT_BOT_LABELS):
        errors.append("Stage F expert registry must contain exactly the frozen v3 pool")
    if not bool(config.get("historical_pool", {}).get("no_new_snapshots", False)):
        errors.append("new historical snapshots are not allowed")
    mix = validate_curriculum_mix(
        config.get("curriculum", {}).get("target_mix", TARGET_MIX),
        config.get("curriculum", {}).get("bucket_floors", BUCKET_FLOORS),
        config.get("curriculum", {}).get("slot_schedule", SLOT_SCHEDULE),
    )
    return {
        "status": "PASS" if not errors and mix["status"] == "PASS" else "FAIL",
        "errors": errors,
        "curriculum": mix,
    }


__all__ = [
    "BUCKETS",
    "BUCKET_COMPOSITIONS",
    "BUCKET_FLOORS",
    "BUCKET_FLOORS",
    "SLOT_SCHEDULE",
    "STAGE_F_PROTOCOL",
    "TARGET_MIX",
    "StageFCurriculumScheduler",
    "StageFEpisodeAssignment",
    "StageFPPORollout",
    "BUCKET_COMPOSITIONS",
    "bucket_sample_shares",
    "capture_rng_state",
    "checkpoint_hard_gate",
    "composition_bucket",
    "default_stage_f_compositions",
    "early_stop_guard",
    "load_stage_f_state",
    "restore_rng_state",
    "save_stage_f_checkpoint",
    "select_stage_f_best",
    "sha256_file",
    "strength_score",
    "validate_bucket_floors",
    "validate_curriculum_mix",
    "validate_stage_f_contract",
]
