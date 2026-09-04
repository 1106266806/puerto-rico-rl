"""Stage F.11 compact-relational PPO execution contract.

This module owns the execution envelope and checkpoint metadata for the
authorized A/B/C ablation.  The F.10 candidate transforms remain the only
representation change; game rules and the F.4 rollout adapter stay outside
this module.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    candidate_input_width,
)
from puerto_rico.rl.ppo import PPOConfig, require_torch, save_checkpoint
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f4 import validate_seed_namespaces
from puerto_rico.rl.stage_f10 import (
    F10_ADDITIONAL_ENV_STEPS,
    F10_BUCKET_COMPOSITIONS,
    F10_BUCKET_FLOORS,
    F10_BUCKETS,
    F10_FORMAL_GAMES_PER_MODEL,
    F10_HIDDEN_DIMS,
    F10_MILESTONE_PROTOCOLS,
    F10_MILESTONES,
    F10_PARENT_CHECKPOINT,
    F10_PARENT_GLOBAL_STEP,
    F10_PARENT_SHA256,
    F10_REWARD_TYPE,
    F10_SEED_NAMESPACES,
    F10_SEED_STRIDE,
    F10_SMOKE_STEPS,
    F10_TARGET_MIX,
    F10_TRAINING_ORDER,
    make_f10_contract,
    validate_f10_contract,
)

STAGE_F11_PROTOCOL: Final[str] = "stage_f11_compact_relational_controlled_ppo_ablation_execution_v1"
STAGE_F11_STATE_PROTOCOL: Final[str] = "stage_f11_checkpoint_state_v1"
F11_PHASE: Final[str] = "stage_f11_compact_relational_controlled_ppo_ablation"
F11_AUTHORIZATION: Final[str] = "prompt_32"
F11_PARENT_SHA256: Final[str] = F10_PARENT_SHA256
F11_PARENT_GLOBAL_STEP: Final[int] = F10_PARENT_GLOBAL_STEP
F11_V2_REFERENCE_CHECKPOINT: Final[str] = (
    "runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt"
)
F11_V2_REFERENCE_SHA256: Final[str] = (
    "353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475"
)
F11_V3_REFERENCE_CHECKPOINT: Final[str] = (
    "runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt"
)
F11_V3_REFERENCE_SHA256: Final[str] = (
    "A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6"
)
F11_ADDITIONAL_ENV_STEPS: Final[int] = F10_ADDITIONAL_ENV_STEPS
F11_MILESTONES: Final[tuple[int, ...]] = F10_MILESTONES
F11_SMOKE_STEPS: Final[int] = F10_SMOKE_STEPS
F11_ABSOLUTE_CAP: Final[int] = 1_400_000
F11_HIDDEN_DIMS: Final[tuple[int, int]] = F10_HIDDEN_DIMS
F11_REWARD_TYPE: Final[str] = F10_REWARD_TYPE
F11_TRAINING_ORDER: Final[tuple[str, ...]] = F10_TRAINING_ORDER
F11_ARMS: Final[tuple[str, ...]] = F11_TRAINING_ORDER
F11_FORMAL_GAMES_PER_MODEL: Final[int] = F10_FORMAL_GAMES_PER_MODEL
F11_BOOTSTRAP_REPLICATES: Final[int] = 500
F11_SEED_NAMESPACES: Final[Mapping[str, Mapping[str, int]]] = F10_SEED_NAMESPACES
F11_SEED_STRIDE: Final[int] = F10_SEED_STRIDE


def f11_arm_manifest() -> dict[str, dict[str, Any]]:
    """Return the exact three execution arms and their input contracts."""

    return {
        "A_V2": {
            "representation": "formal-v2",
            "candidate_id": None,
            "input_width": 447,
            "added_dimensions": 0,
        },
        "B_C11": {
            "representation": "compact-c11",
            "candidate_id": C11_CANDIDATE_ID,
            "input_width": candidate_input_width(C11_CANDIDATE_ID),
            "added_dimensions": 15,
        },
        "C_C9": {
            "representation": "compact-c9",
            "candidate_id": C9_CANDIDATE_ID,
            "input_width": candidate_input_width(C9_CANDIDATE_ID),
            "added_dimensions": 16,
        },
    }


def make_f11_contract() -> dict[str, Any]:
    """Build the immutable execution manifest from the locked F.10 design."""

    design = make_f10_contract()
    return {
        "protocol": STAGE_F11_PROTOCOL,
        "authorization": F11_AUTHORIZATION,
        "phase": F11_PHASE,
        "design_protocol": design["protocol"],
        "parent": {
            "id": "D0",
            "checkpoint": F10_PARENT_CHECKPOINT,
            "global_step": F11_PARENT_GLOBAL_STEP,
            "sha256": F11_PARENT_SHA256,
            "read_only": True,
        },
        "arms": f11_arm_manifest(),
        "training": {
            "order": list(F11_TRAINING_ORDER),
            "additional_env_steps_per_arm": F11_ADDITIONAL_ENV_STEPS,
            "milestones": list(F11_MILESTONES),
            "absolute_cap_global_step": F11_ABSOLUTE_CAP,
            "smoke_env_steps_per_arm": F11_SMOKE_STEPS,
            "discard_smoke_before_formal": True,
            "reward": F11_REWARD_TYPE,
            "hidden_dims": list(F11_HIDDEN_DIMS),
            "optimizer": "same_adam_as_d0_with_zero_padded_new_columns",
            "learner_seat": "episode_id_mod_4",
            "paired_training_seed_namespace": "F10_TRAIN_PAIRED",
            "seed_stride": F11_SEED_STRIDE,
        },
        "curriculum": {
            "scheduler": "deficit_based_sample_weighted",
            "buckets": list(F10_BUCKETS),
            "target_mix": dict(F10_TARGET_MIX),
            "floors": dict(F10_BUCKET_FLOORS),
            "compositions": {key: list(value) for key, value in F10_BUCKET_COMPOSITIONS.items()},
            "paired_between_arms": True,
            "unchanged_from_f10": True,
        },
        "seed_namespaces": {key: dict(value) for key, value in F11_SEED_NAMESPACES.items()},
        "evaluation": {
            "milestone_protocols": [item.name for item in F10_MILESTONE_PROTOCOLS],
            "formal_games_per_model": F11_FORMAL_GAMES_PER_MODEL,
            "bootstrap_replicates": F11_BOOTSTRAP_REPLICATES,
            "same_seeds_seats_opponents": True,
        },
        "gates": {
            "mixed_protocols": [
                "M7_S_OLD_SLD_QB",
                "M8_S_NEW_SLD_QB",
                "M9_S_OLD_QB_HHE",
                "M10_S_NEW_QB_HHE",
                "M11_S_OLD_SLD_HHE",
                "M12_S_NEW_SLD_HHE",
            ],
            "new_mixed_protocols": [
                "M8_S_NEW_SLD_QB",
                "M10_S_NEW_QB_HHE",
                "M12_S_NEW_SLD_HHE",
            ],
            "control_protocols": [
                "M1_RRR",
                "M2_SSS",
                "M3_D0_3",
                "M4_ABC",
                "M13_EXPERT_TRIPLE",
            ],
            "first_place_non_regression_delta": -0.03,
            "average_rank_non_regression_delta": -0.10,
            "score_margin_non_regression_delta": -1.5,
            "first_place_improvement_delta": 0.03,
            "average_rank_improvement_delta": 0.10,
            "score_margin_improvement_delta": 1.5,
            "mixed_min_improvement_cells": 4,
            "new_mixed_min_improvement_cells": 2,
        },
        "protected_inputs": {
            "d0": {"global_step": 1_300_000, "sha256": F11_PARENT_SHA256},
            "v2_ref": {
                "global_step": 1_400_000,
                "checkpoint": F11_V2_REFERENCE_CHECKPOINT,
                "sha256": F11_V2_REFERENCE_SHA256,
            },
            "rejected_v3_ref": {
                "global_step": 1_400_000,
                "checkpoint": F11_V3_REFERENCE_CHECKPOINT,
                "sha256": F11_V3_REFERENCE_SHA256,
            },
        },
        "no_new_variants": True,
        "no_reward_change": True,
        "no_network_change": True,
        "no_curriculum_change": True,
        "no_opponent_change": True,
        "design_contract": design,
    }


def validate_f11_contract(contract: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Validate all invariants that must hold before a PPO optimizer update."""

    value = make_f11_contract() if contract is None else dict(contract)
    errors: list[str] = []
    if value.get("protocol") != STAGE_F11_PROTOCOL:
        errors.append("unsupported F11 protocol")
    if value.get("authorization") != F11_AUTHORIZATION:
        errors.append("F11 authorization must be prompt_32")
    if value.get("design_protocol") != make_f10_contract()["protocol"]:
        errors.append("F11 is not bound to the F10 design contract")
    parent = value.get("parent", {})
    if not isinstance(parent, Mapping):
        parent = {}
    if parent.get("id") != "D0" or int(parent.get("global_step", -1)) != F11_PARENT_GLOBAL_STEP:
        errors.append("F11 parent must be D0 at 1,300,000")
    if str(parent.get("sha256", "")).upper() != F11_PARENT_SHA256:
        errors.append("F11 parent SHA-256 mismatch")
    if parent.get("read_only") is not True:
        errors.append("F11 parent must be read-only")
    arms = value.get("arms", {})
    if not isinstance(arms, Mapping) or tuple(arms) != F11_ARMS:
        errors.append("F11 arms must be A_V2, B_C11, C_C9 in order")
    else:
        expected = f11_arm_manifest()
        for arm in F11_ARMS:
            if dict(arms[arm]) != expected[arm]:
                errors.append(f"F11 arm contract mismatch: {arm}")
    training = value.get("training", {})
    if not isinstance(training, Mapping):
        training = {}
    if list(training.get("order", ())) != list(F11_TRAINING_ORDER):
        errors.append("F11 training order must be A -> B -> C")
    if int(training.get("additional_env_steps_per_arm", -1)) != F11_ADDITIONAL_ENV_STEPS:
        errors.append("F11 budget must be exactly 100,000 environment steps per arm")
    if list(training.get("milestones", ())) != list(F11_MILESTONES):
        errors.append("F11 milestones must be 1,325,000/1,350,000/1,375,000/1,400,000")
    if int(training.get("absolute_cap_global_step", -1)) != F11_ABSOLUTE_CAP:
        errors.append("F11 absolute cap mismatch")
    if int(training.get("smoke_env_steps_per_arm", -1)) != F11_SMOKE_STEPS:
        errors.append("F11 smoke budget mismatch")
    if training.get("discard_smoke_before_formal") is not True:
        errors.append("F11 formal training must discard smoke models")
    if training.get("reward") != F11_REWARD_TYPE or list(training.get("hidden_dims", ())) != list(
        F11_HIDDEN_DIMS
    ):
        errors.append("F11 reward/network contract changed")
    if training.get("paired_training_seed_namespace") != "F10_TRAIN_PAIRED":
        errors.append("F11 training seed namespace changed")
    if int(training.get("seed_stride", 0)) != F11_SEED_STRIDE:
        errors.append("F11 seed stride changed")
    namespaces = value.get("seed_namespaces", {})
    if not isinstance(namespaces, Mapping):
        errors.append("F11 seed namespaces are malformed")
    else:
        check = validate_seed_namespaces(namespaces, required=tuple(F11_SEED_NAMESPACES))
        errors.extend(str(item) for item in check["errors"])
        for key, expected_namespace in F11_SEED_NAMESPACES.items():
            if dict(namespaces.get(key, {})) != dict(expected_namespace):
                errors.append(f"F11 seed namespace changed: {key}")
    curriculum = value.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        curriculum = {}
    if curriculum.get("scheduler") != "deficit_based_sample_weighted":
        errors.append("F11 scheduler changed")
    if dict(curriculum.get("target_mix", {})) != dict(F10_TARGET_MIX):
        errors.append("F11 target mix changed")
    if dict(curriculum.get("floors", {})) != dict(F10_BUCKET_FLOORS):
        errors.append("F11 bucket floors changed")
    if dict(curriculum.get("compositions", {})) != {
        key: list(value) for key, value in F10_BUCKET_COMPOSITIONS.items()
    }:
        errors.append("F11 curriculum compositions changed")
    evaluation = value.get("evaluation", {})
    if not isinstance(evaluation, Mapping):
        evaluation = {}
    if int(evaluation.get("formal_games_per_model", -1)) != F11_FORMAL_GAMES_PER_MODEL:
        errors.append("F11 formal game budget changed")
    if int(evaluation.get("bootstrap_replicates", -1)) != F11_BOOTSTRAP_REPLICATES:
        errors.append("F11 bootstrap budget changed")
    design_check = validate_f10_contract()
    if design_check["status"] != "PASS":
        errors.append("F10 design contract no longer validates")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "protocol": STAGE_F11_PROTOCOL,
        "arms": f11_arm_manifest(),
        "parent": {"global_step": F11_PARENT_GLOBAL_STEP, "sha256": F11_PARENT_SHA256},
        "optimizer_updates_authorized": True,
    }


def save_stage_f11_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f11_state: Mapping[str, Any],
) -> Path:
    """Atomically save a PPO checkpoint with the complete F11 recovery state."""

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
        torch = require_torch()
        payload = torch.load(temporary, map_location=config.device, weights_only=False)
        payload["stage_f11_state"] = dict(stage_f11_state)
        torch.save(payload, temporary)
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return output


def load_stage_f11_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    """Load and validate the optional F11 recovery envelope."""

    torch = require_torch()
    payload = torch.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f11_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("checkpoint stage_f11_state is malformed")
    if value.get("protocol") != STAGE_F11_STATE_PROTOCOL:
        raise ValueError("unsupported Stage F11 checkpoint state protocol")
    return dict(value)


def checkpoint_identity_f11(path: str | Path, config: PPOConfig) -> dict[str, Any]:
    """Return stable identity data for report and resume validation."""

    torch = require_torch()
    payload = torch.load(Path(path), map_location=config.device, weights_only=False)
    state = payload.get("stage_f11_state")
    return {
        "path": str(Path(path)),
        "sha256": sha256_file(path),
        "global_env_steps": int(payload["global_env_steps"]),
        "update_count": int(payload["update_count"]),
        "episode_cursor": int(payload.get("episode_cursor", 0)),
        "optimizer_state_entries": len(payload.get("optimizer_state", {}).get("state", {})),
        "has_stage_f11_state": isinstance(state, Mapping),
        "arm": None if not isinstance(state, Mapping) else state.get("arm"),
        "representation": None if not isinstance(state, Mapping) else state.get("representation"),
    }


def f11_seed_for(namespace: str, index: int) -> int:
    """Return a deterministic seed from the locked F10 namespace table."""

    try:
        bounds = F11_SEED_NAMESPACES[namespace]
    except KeyError as exc:
        raise ValueError(f"unknown F11 seed namespace: {namespace}") from exc
    if not 0 <= index < int(bounds["count"]):
        raise ValueError(f"seed index {index} is outside namespace {namespace}")
    return int(bounds["start"]) + index * F11_SEED_STRIDE


__all__ = [
    "F11_ABSOLUTE_CAP",
    "F11_ADDITIONAL_ENV_STEPS",
    "F11_ARMS",
    "F11_AUTHORIZATION",
    "F11_FORMAL_GAMES_PER_MODEL",
    "F11_MILESTONES",
    "F11_PHASE",
    "F11_REWARD_TYPE",
    "F11_SEED_NAMESPACES",
    "F11_SEED_STRIDE",
    "F11_SMOKE_STEPS",
    "F11_TRAINING_ORDER",
    "F11_PARENT_GLOBAL_STEP",
    "F11_PARENT_SHA256",
    "F11_V2_REFERENCE_CHECKPOINT",
    "F11_V2_REFERENCE_SHA256",
    "F11_V3_REFERENCE_CHECKPOINT",
    "F11_V3_REFERENCE_SHA256",
    "STAGE_F11_PROTOCOL",
    "STAGE_F11_STATE_PROTOCOL",
    "checkpoint_identity_f11",
    "f11_arm_manifest",
    "f11_seed_for",
    "load_stage_f11_state",
    "make_f11_contract",
    "save_stage_f11_checkpoint",
    "validate_f11_contract",
]
