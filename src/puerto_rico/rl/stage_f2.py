"""Stage F.2 controlled PPO training and recovery primitives.

Stage F.2 is the first stage that is allowed to update the PPO policy after
the F.1 curriculum repair.  The learner still uses the ordinary PPO reward
and network contract; this module only changes opponent assignment,
sample-weighted accounting, and the amount of state persisted for recovery.
"""

from __future__ import annotations

import base64
import os
import pickle
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.core.model import GameConfig
from puerto_rico.rl.expert_v4 import (
    EXPERT_BOT_LABELS,
    expert_bot_for_label,
    expert_pool_v4_manifest,
    validate_expert_pool_v4_registry,
)
from puerto_rico.rl.ppo import PPOConfig, RolloutBuffer, require_torch, save_checkpoint
from puerto_rico.rl.stage_e import (
    EpisodeAssignment,
    HistoricalPolicyPool,
    LimitedSelfPlayPPORollout,
    OpponentComposition,
    SelfPlayLane,
    sha256_file,
)
from puerto_rico.rl.stage_f import (
    BUCKET_FLOORS,
    BUCKETS,
    TARGET_MIX,
    capture_rng_state,
    restore_rng_state,
)
from puerto_rico.rl.stage_f1 import (
    DEFAULT_EXPECTED_EPISODE_SAMPLES,
    STAGE_F1_PROTOCOL,
    SampleWeightedCurriculumScheduler,
    f1_composition_bucket,
)

STAGE_F2_PROTOCOL = "ppo_stage_f2_controlled_sample_weighted_ppo_v1"
STAGE_F2_CURRICULUM_PROTOCOL = STAGE_F1_PROTOCOL
OFFICIAL_D0_STEP = 1_300_000
OFFICIAL_D0_SHA256 = "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90"
EXPECTED_EXPERT_POOL = "expert_pool_v4"
EXPECTED_EXPERT_REGISTRY_HASH = "86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118"
F2_PHASE = "stage_f2_sample_weighted_cross_round"
F2_REQUIRED_SEED_NAMESPACES: tuple[str, ...] = (
    "TRAIN_SEEDS",
    "MILESTONE_EVAL_SEEDS",
    "STRATEGIC_GUARD_SEEDS",
    "EXPERT_GUARD_SEEDS",
    "FINAL_HOLDOUT_SEEDS",
    "DETERMINISM_SEEDS",
    "RECOVERY_SEEDS",
    "CROSS_ROUND_DIAGNOSTIC_SEEDS",
)


def _parse_composition(value: str) -> OpponentComposition:
    tokens = tuple(cast(Any, item) for item in str(value).split("+") if item)
    return OpponentComposition(tokens)


def compositions_from_config(stage_config: Mapping[str, Any]) -> tuple[OpponentComposition, ...]:
    """Build the ordered F.1 composition list declared by the F.2 config."""

    curriculum = stage_config.get("curriculum")
    if not isinstance(curriculum, Mapping):
        raise ValueError("Stage F.2 config has no curriculum object")
    raw = curriculum.get("compositions")
    if not isinstance(raw, Mapping):
        raise ValueError("Stage F.2 curriculum compositions must be an object")
    result: list[OpponentComposition] = []
    for bucket in BUCKETS:
        values = raw.get(bucket)
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            raise ValueError(f"Stage F.2 curriculum bucket {bucket} is not a list")
        for value in values:
            composition = _parse_composition(str(value))
            if f1_composition_bucket(composition) != bucket:
                raise ValueError(f"composition {composition.name} is in the wrong bucket")
            result.append(composition)
    if not result:
        raise ValueError("Stage F.2 curriculum has no compositions")
    return tuple(result)


def validate_seed_namespaces(
    namespaces: Mapping[str, Any],
    *,
    required: Sequence[str] = F2_REQUIRED_SEED_NAMESPACES,
) -> dict[str, Any]:
    """Check that every declared seed interval is positive and disjoint."""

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
            errors.append(f"seed namespace {name} must have non-negative start and positive count")
            continue
        intervals.append((name, start, start + count))
    for index, (left_name, left_start, left_end) in enumerate(intervals):
        for right_name, right_start, right_end in intervals[index + 1 :]:
            if max(left_start, right_start) < min(left_end, right_end):
                errors.append(f"seed namespaces overlap: {left_name} and {right_name}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "required": list(required),
        "intervals": [
            {"name": name, "start": start, "end_exclusive": end} for name, start, end in intervals
        ],
        "pairwise_disjoint": not any("overlap" in error for error in errors),
    }


def validate_f2_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the immutable F.2 training, registry, and gate contract."""

    errors: list[str] = []
    if config.get("protocol") != "ppo_stage_f2_cross_round_sample_weighted_v1":
        errors.append("unsupported Stage F.2 configuration protocol")
    if config.get("training_enabled") is not True:
        errors.append("Stage F.2 training must be explicitly enabled")
    if config.get("training_authorization") != "prompt_17":
        errors.append("Stage F.2 training authorization must be prompt_17")
    if str(config.get("base_config")) != "configs/ppo_stage_c.json":
        errors.append("Stage F.2 must use configs/ppo_stage_c.json")

    starting = config.get("starting_champion", {})
    if not isinstance(starting, Mapping):
        starting = {}
    if str(starting.get("id")) != "D0":
        errors.append("starting champion must be D0")
    if int(starting.get("global_step", -1)) != OFFICIAL_D0_STEP:
        errors.append("starting champion must be at global step 1,300,000")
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
        if key == "hidden_dims":
            actual = list(actual) if isinstance(actual, Sequence) else actual
        if actual != expected:
            errors.append(f"network contract mismatch for {key}")

    expert = config.get("expert_pool", {})
    if not isinstance(expert, Mapping):
        expert = {}
    if expert.get("registry") != EXPECTED_EXPERT_POOL:
        errors.append("F.2 must use the frozen expert_pool_v4 registry")
    if list(expert.get("labels", [])) != list(EXPERT_BOT_LABELS):
        errors.append("F.2 expert labels do not match the frozen v4 registry")
    if expert.get("frozen_only") is not True:
        errors.append("F.2 expert pool must be frozen-only")
    if expert.get("registry_sha256") != EXPECTED_EXPERT_REGISTRY_HASH:
        errors.append("F.2 expert registry hash is not the frozen hash")

    historical = config.get("historical_pool", {})
    if not isinstance(historical, Mapping):
        historical = {}
    if list(historical.get("ids", [])) != ["D0", "A", "B", "C"]:
        errors.append("historical opponent pool must be exactly D0/A/B/C")
    if int(historical.get("max_new_snapshots", -1)) != 0:
        errors.append("F.2 cannot add historical snapshots")
    if historical.get("no_new_snapshots") is not True:
        errors.append("F.2 no-new-snapshot guard is disabled")

    curriculum = config.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        curriculum = {}
    if curriculum.get("protocol") != STAGE_F2_CURRICULUM_PROTOCOL:
        errors.append("F.2 curriculum protocol is not the F.1 sample-weighted scheduler")
    target = curriculum.get("target_mix", {})
    floors = curriculum.get("bucket_floors", {})
    for bucket in BUCKETS:
        if float(target.get(bucket, -1.0)) != TARGET_MIX[bucket]:
            errors.append(f"target mix mismatch for {bucket}")
        if float(floors.get(bucket, -1.0)) != BUCKET_FLOORS[bucket]:
            errors.append(f"sample floor mismatch for {bucket}")
    if curriculum.get("scheduler") != "deficit_based_sample_weighted":
        errors.append("F.2 scheduler is not deficit-based sample-weighted")
    try:
        compositions_from_config(config)
    except (TypeError, ValueError) as error:
        errors.append(str(error))
    expected_lengths = curriculum.get("expected_episode_samples", {})
    for bucket, value in DEFAULT_EXPECTED_EPISODE_SAMPLES.items():
        if abs(float(expected_lengths.get(bucket, -1.0)) - value) > 1.0e-9:
            errors.append(f"expected episode sample length mismatch for {bucket}")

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
    if str(training_seed.get("namespace")) != "TRAIN_SEEDS":
        errors.append("training seed namespace is not TRAIN_SEEDS")

    budget = config.get("budget", {})
    if not isinstance(budget, Mapping):
        budget = {}
    if int(budget.get("additional_steps", -1)) != 200_000:
        errors.append("F.2 budget must be exactly +200,000 env steps")
    if int(budget.get("absolute_cap_global_step", -1)) != 1_500_000:
        errors.append("F.2 absolute cap must be global step 1,500,000")
    if list(budget.get("milestones", [])) != [25_000, 50_000, 75_000, 100_000, 150_000, 200_000]:
        errors.append("F.2 milestones are not the fixed six-step schedule")

    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "official_d0": {"step": OFFICIAL_D0_STEP, "sha256": OFFICIAL_D0_SHA256},
        "expert_registry": {
            "pool": EXPECTED_EXPERT_POOL,
            "labels": list(EXPERT_BOT_LABELS),
            "sha256": EXPECTED_EXPERT_REGISTRY_HASH,
        },
        "seed_namespaces": seed_check,
        "training_enabled": config.get("training_enabled"),
        "budget": dict(budget),
    }


def verify_frozen_opponents(stage_config: Mapping[str, Any], root: str | Path) -> dict[str, Any]:
    """Verify the exact frozen D0/A/B/C bytes and v4 registry identity."""

    root_path = Path(root).resolve()
    registry = validate_expert_pool_v4_registry()
    manifest = expert_pool_v4_manifest()
    errors = list(registry.get("errors", []))
    if manifest.get("registry_hash") != EXPECTED_EXPERT_REGISTRY_HASH:
        errors.append("expert_pool_v4 registry hash drift")
    pool_config = pickle.loads(pickle.dumps(dict(stage_config)))
    pool_config["base_config"] = str(
        (root_path / str(stage_config["base_config"])).resolve()
        if not Path(str(stage_config["base_config"])).is_absolute()
        else str(stage_config["base_config"])
    )
    starting = dict(pool_config["starting_champion"])
    starting["checkpoint"] = str(
        (root_path / str(starting["checkpoint"])).resolve()
        if not Path(str(starting["checkpoint"])).is_absolute()
        else str(starting["checkpoint"])
    )
    pool_config["starting_champion"] = starting
    for raw_candidate in pool_config.get("frozen_candidates", []):
        candidate = dict(raw_candidate)
        for key in ("checkpoint", "config"):
            value = Path(str(candidate[key]))
            candidate[key] = str(
                value.resolve() if value.is_absolute() else (root_path / value).resolve()
            )
        raw_candidate.clear()
        raw_candidate.update(candidate)
    pool = HistoricalPolicyPool.from_stage_config(pool_config)
    try:
        pool.assert_integrity()
    except (FileNotFoundError, ValueError) as error:
        errors.append(str(error))
    entries = [
        {
            "id": snapshot.snapshot_id,
            "path": str(Path(snapshot.checkpoint).resolve()),
            "sha256": snapshot.sha256,
            "actual_sha256": sha256_file(snapshot.checkpoint)
            if Path(snapshot.checkpoint).is_file()
            else None,
        }
        for snapshot in pool.snapshots
    ]
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "pool": pool.to_dict(),
        "entries": entries,
        "expert_pool": manifest,
    }


def _encode(value: Any) -> str:
    return base64.b64encode(pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)).decode("ascii")


def _decode(value: str) -> Any:
    return pickle.loads(base64.b64decode(value.encode("ascii")))


def _assignment_payload(assignment: EpisodeAssignment) -> dict[str, Any]:
    return {
        "episode_id": assignment.episode_id,
        "ppo_seat": assignment.ppo_seat,
        "composition": assignment.composition.name,
        "opponents_by_seat": list(assignment.opponents_by_seat),
    }


def _assignment_from_payload(payload: Mapping[str, Any]) -> EpisodeAssignment:
    opponents = tuple(
        None if item is None else cast(Any, str(item))
        for item in payload.get("opponents_by_seat", [])
    )
    return EpisodeAssignment(
        episode_id=int(payload["episode_id"]),
        ppo_seat=int(payload["ppo_seat"]),
        composition=_parse_composition(str(payload["composition"])),
        opponents_by_seat=opponents,
    )


def capture_f2_rng_state(lanes: Sequence[SelfPlayLane]) -> dict[str, Any]:
    """Capture process RNGs plus each lane's authoritative game RNG."""

    state = capture_rng_state()
    state["environment_rng"] = [
        _encode(lane.env.state.rng.getstate())
        if getattr(lane.env, "state", None) is not None
        else None
        for lane in lanes
    ]
    return state


def restore_f2_rng_state(state: Mapping[str, Any], lanes: Sequence[SelfPlayLane]) -> None:
    """Restore process RNGs and any lane RNG states present in a checkpoint."""

    restore_rng_state(state)
    raw = state.get("environment_rng")
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return
    for lane, encoded in zip(lanes, raw, strict=False):
        if encoded is not None and getattr(lane.env, "state", None) is not None:
            lane.env.state.rng.setstate(_decode(str(encoded)))


class StageF2PPORollout(LimitedSelfPlayPPORollout):
    """PPO rollout collector backed by the sample-weighted F.1 scheduler."""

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
        training_seed_base: int = 100_000_000,
        training_seed_stride: int = 1_000_003,
        scheduler_state: Mapping[str, Any] | None = None,
        stage_state: Mapping[str, Any] | None = None,
        opponent_registry: Mapping[str, Any] | None = None,
        opponent_hashes: Mapping[str, str] | None = None,
    ) -> None:
        expanded = dict(frozen_policies)
        for label in EXPERT_BOT_LABELS:
            if any(label in item.tokens for item in compositions):
                expanded.setdefault(label, expert_bot_for_label(label))
        weighted = SampleWeightedCurriculumScheduler(
            compositions,
            state=scheduler_state,
        )
        if weighted.next_episode_id != episode_start:
            raise ValueError("F.2 scheduler cursor does not match the episode cursor")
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
        self.scheduler = cast(Any, weighted)
        self.sample_scheduler = weighted
        self.opponent_registry = dict(opponent_registry or expert_pool_v4_manifest())
        self.opponent_hashes = dict(opponent_hashes or {})
        if stage_state is not None:
            self._restore_stage_state(stage_state)

    def _make_opponent(self, token: Any, episode_id: int, seat: int) -> Policy:
        if str(token) in EXPERT_BOT_LABELS:
            return expert_bot_for_label(str(token))
        return super()._make_opponent(token, episode_id, seat)

    def _record_samples(self, buffer: RolloutBuffer) -> None:
        super()._record_samples(buffer)
        batch = buffer.flattened()
        episode_ids = batch["episode_ids"].astype(np.int64, copy=False)
        unique_ids, counts = np.unique(episode_ids, return_counts=True)
        for episode_id, count in zip(unique_ids.tolist(), counts.tolist(), strict=True):
            self.sample_scheduler.record_samples(int(episode_id), int(count))
        done_ids = np.unique(episode_ids[batch["dones"].astype(bool, copy=False)])
        for episode_id in done_ids.tolist():
            self.sample_scheduler.complete_episode(int(episode_id))

    def _restore_stage_state(self, state: Mapping[str, Any]) -> None:
        if state.get("protocol") != "stage_f2_checkpoint_state_v1":
            raise ValueError("unsupported Stage F.2 checkpoint state protocol")
        if int(state.get("episode_cursor", -1)) != self.sample_scheduler.next_episode_id:
            raise ValueError("Stage F.2 checkpoint episode cursor is not continuous")
        runtime_state = state
        nested = state.get("curriculum")
        if "lanes" not in state and isinstance(nested, Mapping):
            runtime_state = nested
        self.episodes_started = int(runtime_state.get("episodes_started", 0))
        self.episodes_completed = int(runtime_state.get("episodes_completed", 0))
        self.episode_returns = [float(value) for value in runtime_state.get("episode_returns", [])]
        self.episode_lengths = [int(value) for value in runtime_state.get("episode_lengths", [])]
        raw_assignments = runtime_state.get("active_assignments", [])
        raw_lanes = runtime_state.get("lanes", [])
        if not isinstance(raw_assignments, Sequence) or not isinstance(raw_lanes, Sequence):
            raise ValueError("Stage F.2 active lane state is malformed")
        if len(raw_lanes) != len(self.lanes) or len(raw_assignments) != len(self.lanes):
            raise ValueError("Stage F.2 active lane count does not match num_envs")
        for index, (raw_assignment, raw_lane) in enumerate(
            zip(raw_assignments, raw_lanes, strict=True)
        ):
            if not isinstance(raw_assignment, Mapping) or not isinstance(raw_lane, Mapping):
                raise ValueError("Stage F.2 active lane record is malformed")
            assignment = _assignment_from_payload(raw_assignment)
            restored_env = _decode(str(raw_lane["environment"]))
            if restored_env.ruleset_version != self.lanes[index].env.ruleset_version:
                raise ValueError("Stage F.2 restored environment ruleset mismatch")
            self.lanes[index].env = restored_env
            self.vector_env.envs[index] = restored_env
            lane = self.lanes[index]
            lane.episode_id = assignment.episode_id
            lane.ppo_seat = assignment.ppo_seat
            lane.composition = assignment.composition.name
            lane.opponents = {
                seat: self._make_opponent(token, assignment.episode_id, seat)
                for seat, token in enumerate(assignment.opponents_by_seat)
                if token is not None
            }
            self._episode_assignments[assignment.episode_id] = assignment
        self._initialized = True

    def state_snapshot(self) -> dict[str, Any]:
        """Return complete scheduler, lane, assignment, and RNG resume state."""

        base = super().state_snapshot()
        active_assignments: list[dict[str, Any]] = []
        lanes: list[dict[str, Any]] = []
        for lane in self.lanes:
            assignment = self._episode_assignments.get(lane.episode_id)
            if assignment is None:
                raise RuntimeError(f"missing active assignment for episode {lane.episode_id}")
            active_assignments.append(_assignment_payload(assignment))
            lanes.append(
                {
                    "episode_id": lane.episode_id,
                    "ppo_seat": lane.ppo_seat,
                    "composition": lane.composition,
                    "environment": _encode(lane.env),
                }
            )
        return {
            "protocol": "stage_f2_checkpoint_state_v1",
            "phase": F2_PHASE,
            "episodes_started": self.episodes_started,
            "episodes_completed": self.episodes_completed,
            "episode_returns": list(self.episode_returns),
            "episode_lengths": list(self.episode_lengths),
            "episode_cursor": self.next_episode_id,
            "curriculum_cursor": self.next_episode_id,
            "seed_cursor": self.sample_scheduler.seed_cursor,
            "curriculum": base,
            "distribution": self.distribution_snapshot(),
            "sample_weighted_scheduler": self.sample_scheduler.state_snapshot(),
            "pending_episode_state": {
                "episode_ids": self.sample_scheduler.state_snapshot()["pending_episode_ids"],
                "sample_counters": self.sample_scheduler.state_snapshot()[
                    "episode_sample_counters"
                ],
            },
            "active_assignments": active_assignments,
            "learner_seat_state": [
                {"episode_id": lane.episode_id, "ppo_seat": lane.ppo_seat} for lane in self.lanes
            ],
            "opponent_assignments": active_assignments,
            "lanes": lanes,
            "opponent_registry": dict(self.opponent_registry),
            "opponent_hashes": dict(self.opponent_hashes),
            "rng_state": capture_f2_rng_state(self.lanes),
            "health": dict(self.health),
        }


def save_stage_f2_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f2_state: Mapping[str, Any],
) -> Path:
    """Atomically save PPO tensors and the full F.2 recovery envelope."""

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
        payload["stage_f2_state"] = dict(stage_f2_state)
        t.save(payload, temporary)
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return output


def load_stage_f2_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    """Load F.2 metadata without relaxing generic PPO checkpoint checks."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f2_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("checkpoint stage_f2_state is malformed")
    return dict(value)


def checkpoint_identity(path: str | Path, config: PPOConfig) -> dict[str, Any]:
    """Return the auditable counters and hash of one F.2-compatible checkpoint."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    return {
        "path": str(Path(path)),
        "sha256": sha256_file(path),
        "global_env_steps": int(payload["global_env_steps"]),
        "update_count": int(payload["update_count"]),
        "episode_cursor": int(payload.get("episode_cursor", 0)),
        "optimizer_state_entries": len(payload.get("optimizer_state", {}).get("state", {})),
        "has_stage_f2_state": isinstance(payload.get("stage_f2_state"), Mapping),
    }


__all__ = [
    "EXPECTED_EXPERT_POOL",
    "EXPECTED_EXPERT_REGISTRY_HASH",
    "F2_PHASE",
    "F2_REQUIRED_SEED_NAMESPACES",
    "OFFICIAL_D0_SHA256",
    "OFFICIAL_D0_STEP",
    "STAGE_F2_PROTOCOL",
    "StageF2PPORollout",
    "checkpoint_identity",
    "compositions_from_config",
    "load_stage_f2_state",
    "restore_f2_rng_state",
    "save_stage_f2_checkpoint",
    "validate_f2_config",
    "validate_seed_namespaces",
    "verify_frozen_opponents",
]
