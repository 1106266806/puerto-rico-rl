"""Controlled Observation v2 versus v3 PPO ablation helpers.

Stage F.7 keeps the existing Stage F.4 sample-weighted curriculum and frozen
opponent registry.  This module owns only the ablation contract, the wider
candidate model initialization, and checkpoint metadata; game rules remain
in ``core`` and the F.4 rollout adapter remains the curriculum authority.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final, cast

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
from puerto_rico.rl.observation_v3_candidate import (
    V2_INPUT_DIMENSION,
    V3_CANDIDATE_ID,
    V3_CANDIDATE_INPUT_DIMENSION,
)
from puerto_rico.rl.ppo import (
    PPOConfig,
    SharedActorCritic,
    build_policy,
    load_checkpoint,
    require_torch,
    save_checkpoint,
)
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f4 import (
    EXPECTED_EXPERT_REGISTRY_HASH,
    F4_BUCKET_COMPOSITIONS,
    F4_BUCKET_FLOORS,
    F4_BUCKETS,
    F4_EXPECTED_EPISODE_SAMPLES,
    F4_TARGET_MIX,
    f4_compositions_from_config,
    f4_registry_manifest,
    validate_seed_namespaces,
    verify_frozen_opponents,
)

STAGE_F7_PROTOCOL: Final[str] = "ppo_stage_f7_controlled_v2_v3_ablation_v1"
STAGE_F7_STATE_PROTOCOL: Final[str] = "stage_f7_checkpoint_state_v1"
F7_PHASE: Final[str] = "stage_f7_controlled_v2_v3_ablation"
F7_ARM_V2: Final[str] = "V2_CONTROL"
F7_ARM_V3: Final[str] = "V3_CANDIDATE"
F7_ARMS: Final[tuple[str, ...]] = (F7_ARM_V2, F7_ARM_V3)
F7_REWARD_TYPE: Final[str] = "terminal_rank"
F7_HIDDEN_DIMS: Final[tuple[int, int]] = (128, 128)
F7_REQUIRED_SEED_NAMESPACES: Final[tuple[str, ...]] = (
    "F7_TRAIN_V2",
    "F7_TRAIN_V3",
    "F7_MILESTONE",
    "F7_FORMAL_HOLDOUT",
    "F7_RECOVERY",
    "F7_DETERMINISM",
    "F7_BATTLE_REPORT",
)
F7_MILESTONE_STEPS: Final[tuple[int, ...]] = (1_325_000, 1_350_000, 1_375_000, 1_400_000)
F7_ADDITIONAL_STEPS: Final[int] = 100_000
F7_ABSOLUTE_CAP: Final[int] = 1_400_000
F7_RELATIONAL_DIMENSIONS: Final[int] = 17
F7_PARENT_SHA256: Final[str] = (
    "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90"
)


def f7_seed_contract() -> dict[str, dict[str, int]]:
    """Return disjoint F7 namespaces outside all historical evaluations."""

    return {
        "F7_TRAIN_V2": {"start": 120_000_000, "count": 1_000_000},
        "F7_TRAIN_V3": {"start": 121_000_000, "count": 1_000_000},
        "F7_MILESTONE": {"start": 122_000_000, "count": 100_000},
        "F7_FORMAL_HOLDOUT": {"start": 123_000_000, "count": 100_000},
        "F7_RECOVERY": {"start": 124_000_000, "count": 100_000},
        "F7_DETERMINISM": {"start": 125_000_000, "count": 100_000},
        "F7_BATTLE_REPORT": {"start": 126_000_000, "count": 100_000},
    }


def make_f7_contract(f4_config: Mapping[str, Any]) -> dict[str, Any]:
    """Build the immutable F7 envelope from the verified F4 curriculum."""

    contract = cast(dict[str, Any], json.loads(json.dumps(f4_config)))
    contract["protocol"] = STAGE_F7_PROTOCOL
    contract["training_authorization"] = "prompt_22"
    contract["phase"] = F7_PHASE
    contract["arms"] = {
        F7_ARM_V2: {
            "observation": "formal-v2",
            "input_dimensions": V2_INPUT_DIMENSION,
            "candidate_id": None,
        },
        F7_ARM_V3: {
            "observation": "formal-v2-plus-r2-r3-r4",
            "input_dimensions": V3_CANDIDATE_INPUT_DIMENSION,
            "added_dimensions": F7_RELATIONAL_DIMENSIONS,
            "candidate_id": V3_CANDIDATE_ID,
        },
    }
    contract["network_contract"] = {
        "reward_type": F7_REWARD_TYPE,
        "hidden_dims": list(F7_HIDDEN_DIMS),
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "v2_input_dimensions": V2_INPUT_DIMENSION,
        "v3_candidate_input_dimensions": V3_CANDIDATE_INPUT_DIMENSION,
        "relational_groups": ["R2_NEXT_ROUND_CONTROL", "R3_ROLE_BENEFICIARY", "R4_PUBLIC_THREAT"],
        "no_formal_observation_schema_promotion": True,
    }
    contract["curriculum"] = {
        "source": "configs/ppo_stage_f4_targeted_mixed_table.json",
        "protocol": str(f4_config.get("curriculum", {}).get("protocol", "")),
        "target_mix": dict(F4_TARGET_MIX),
        "bucket_floors": dict(F4_BUCKET_FLOORS),
        "expected_episode_samples": dict(F4_EXPECTED_EPISODE_SAMPLES),
        "compositions": {bucket: list(values) for bucket, values in F4_BUCKET_COMPOSITIONS.items()},
        "unchanged_between_arms": True,
    }
    contract["seed_namespaces"] = f7_seed_contract()
    contract["training_seed_v2"] = {
        "namespace": "F7_TRAIN_V2",
        "base": f7_seed_contract()["F7_TRAIN_V2"]["start"],
        "stride": 1_000_003,
        "formula": "base + stride * episode_id",
    }
    contract["training_seed_v3"] = {
        "namespace": "F7_TRAIN_V3",
        "base": f7_seed_contract()["F7_TRAIN_V3"]["start"],
        "stride": 1_000_003,
        "formula": "base + stride * episode_id",
    }
    contract["budget"] = {
        "additional_steps_per_arm": F7_ADDITIONAL_STEPS,
        "milestones": list(F7_MILESTONE_STEPS),
        "absolute_cap_global_step": F7_ABSOLUTE_CAP,
        "recovery_steps": 4_096,
    }
    contract["formal_holdout"] = {
        "protocols": [
            "H1_RRR",
            "H2_SSS",
            "H3_D0_3",
            "H4_ABC",
            "H5_S_OLD_D0_A",
            "H6_S_NEW_D0_A",
            "H7_S_OLD_SLD_QB",
            "H8_S_NEW_SLD_QB",
            "H9_S_OLD_QB_HHE",
            "H10_S_NEW_QB_HHE",
            "H11_S_OLD_SLD_HHE",
            "H12_S_NEW_SLD_HHE",
            "H13_EXPERT_TRIPLE",
        ],
        "minimum_candidate_games_per_arm": 3_000,
        "minimum_fresh_d0_games": 3_000,
        "minimum_total_games": 9_000,
        "bootstrap_replicates": 500,
        "same_seeds_seats_opponents": True,
    }
    contract["reward_contract"] = {
        "type": F7_REWARD_TYPE,
        "shaping": False,
        "auxiliary_loss": False,
        "imitation_loss": False,
    }
    contract["optimizer_contract"] = {
        "same_between_arms": True,
        "new_v3_input_state": "zero_moment_state_with_d0_step_counter",
    }
    contract["no_new_curriculum"] = True
    contract["no_new_opponents"] = True
    return contract


def _check_seed_namespaces(namespaces: Mapping[str, Any]) -> dict[str, Any]:
    return validate_seed_namespaces(namespaces, required=F7_REQUIRED_SEED_NAMESPACES)


def validate_f7_contract(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate F7's one-variable ablation boundary before PPO."""

    errors: list[str] = []
    if config.get("protocol") != STAGE_F7_PROTOCOL:
        errors.append("unsupported F7 protocol")
    if config.get("training_authorization") != "prompt_22":
        errors.append("F7 training authorization must be prompt_22")
    starting = config.get("starting_champion", {})
    if not isinstance(starting, Mapping):
        starting = {}
    if starting.get("id") != "D0":
        errors.append("F7 starting champion must be D0")
    if int(starting.get("global_step", -1)) != 1_300_000:
        errors.append("F7 starting champion must be step 1,300,000")
    if str(starting.get("sha256", "")).upper() != F7_PARENT_SHA256:
        errors.append("F7 parent checkpoint hash declaration mismatch")
    network = config.get("network_contract", {})
    if not isinstance(network, Mapping):
        network = {}
    expected = {
        "reward_type": F7_REWARD_TYPE,
        "hidden_dims": list(F7_HIDDEN_DIMS),
        "action_schema_version": ActionCodec.schema_version,
        "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "v2_input_dimensions": V2_INPUT_DIMENSION,
        "v3_candidate_input_dimensions": V3_CANDIDATE_INPUT_DIMENSION,
    }
    for key, value in expected.items():
        actual = network.get(key)
        if key == "hidden_dims" and isinstance(actual, Sequence):
            actual = list(actual)
        if actual != value:
            errors.append(f"network contract mismatch for {key}")
    arms = config.get("arms", {})
    if not isinstance(arms, Mapping) or set(arms) != set(F7_ARMS):
        errors.append("F7 must declare exactly V2_CONTROL and V3_CANDIDATE arms")
    curriculum = config.get("curriculum", {})
    if not isinstance(curriculum, Mapping):
        curriculum = {}
    if curriculum.get("target_mix") != F4_TARGET_MIX:
        errors.append("F7 target mix changed from Stage F.4")
    if curriculum.get("bucket_floors") != F4_BUCKET_FLOORS:
        errors.append("F7 bucket floors changed from Stage F.4")
    if curriculum.get("unchanged_between_arms") is not True:
        errors.append("F7 curriculum is not explicitly shared")
    try:
        compositions = tuple(
            value.name for value in f4_compositions_from_config(
                {"curriculum": {"compositions": curriculum.get("compositions", {})}}
            )
        )
        expected_compositions = tuple(
            name for bucket in F4_BUCKETS for name in F4_BUCKET_COMPOSITIONS[bucket]
        )
        if compositions != expected_compositions:
            errors.append("F7 curriculum compositions changed from Stage F.4")
    except (TypeError, ValueError):
        errors.append("F7 curriculum compositions are malformed")
    seed_check = _check_seed_namespaces(config.get("seed_namespaces", {}))
    errors.extend(str(error) for error in seed_check["errors"])
    budget = config.get("budget", {})
    if not isinstance(budget, Mapping):
        budget = {}
    if int(budget.get("additional_steps_per_arm", -1)) != F7_ADDITIONAL_STEPS:
        errors.append("F7 budget must be +100,000 steps per arm")
    if int(budget.get("absolute_cap_global_step", -1)) != F7_ABSOLUTE_CAP:
        errors.append("F7 absolute cap must be 1,400,000")
    if list(budget.get("milestones", [])) != list(F7_MILESTONE_STEPS):
        errors.append("F7 milestones are not 1.325/1.350/1.375/1.400M")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "seed_namespaces": seed_check,
        "arms": list(F7_ARMS),
        "parent": {"global_step": 1_300_000, "sha256": F7_PARENT_SHA256},
    }


def f7_registry_manifest() -> dict[str, Any]:
    """Return a frozen-opponent manifest bound to the F7 protocol."""

    base = f4_registry_manifest()
    payload: dict[str, Any] = {
        "protocol": STAGE_F7_PROTOCOL,
        "source_registry_protocol": base.get("protocol"),
        "historical_ids": ["D0", "A", "B", "C"],
        "strategic": base.get("strategic", {}),
        "expert": base.get("expert", {}),
        "no_new_snapshots": True,
    }
    payload["registry_hash"] = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest().upper()
    return payload


def verify_f7_frozen_opponents(config: Mapping[str, Any], root: str | Path) -> dict[str, Any]:
    """Verify the parent, historical candidates, and expert/strategic hashes."""

    parent = Path(root).resolve() / str(config["starting_champion"]["checkpoint"])
    parent = parent.resolve()
    errors: list[str] = []
    if not parent.is_file():
        errors.append(f"missing F7 parent checkpoint: {parent}")
    else:
        actual = sha256_file(parent)
        if actual != F7_PARENT_SHA256:
            errors.append(f"F7 parent SHA-256 mismatch: {actual}")
    f4_check = verify_frozen_opponents(config, root)
    errors.extend(str(value) for value in f4_check.get("errors", []))
    registry = f7_registry_manifest()
    if registry["expert"].get("registry_hash") != EXPECTED_EXPERT_REGISTRY_HASH:
        errors.append("F7 expert registry hash drift")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "parent": {
            "path": str(parent),
            "sha256": sha256_file(parent) if parent.is_file() else None,
        },
        "registry": registry,
        "historical": f4_check.get("entries", []),
    }


def build_v3_policy(config: PPOConfig) -> Any:
    """Construct the candidate's 464-input, otherwise identical 128-128 MLP."""

    require_torch()
    config.validate()
    if config.hidden_dims != F7_HIDDEN_DIMS:
        raise ValueError("F7 requires the 128-128 hidden network")
    return SharedActorCritic(
        V3_CANDIDATE_INPUT_DIMENSION,
        ActionCodec.action_space_size,
        config.hidden_dims,
    )


def initialize_v3_from_v2(v2_model: Any, v3_model: Any) -> None:
    """Copy D0's policy exactly and zero only the 17 new input columns."""

    t = require_torch()
    with t.no_grad():
        source = v2_model.state_dict()
        target = v3_model.state_dict()
        for key, value in source.items():
            if key == "trunk.0.weight":
                if target[key].shape[1] != V3_CANDIDATE_INPUT_DIMENSION:
                    raise ValueError("unexpected V3 first-layer width")
                target[key].zero_()
                target[key][:, :V2_INPUT_DIMENSION].copy_(value)
            else:
                if target[key].shape != value.shape:
                    raise ValueError(f"V2/V3 parameter shape mismatch for {key}")
                target[key].copy_(value)
        v3_model.load_state_dict(target)


def transfer_v2_optimizer_state(v2_optimizer: Any, v3_optimizer: Any) -> None:
    """Transfer Adam moments, padding the first input layer with zero moments."""

    t = require_torch()
    old_parameters = list(v2_optimizer.param_groups[0]["params"])
    new_parameters = list(v3_optimizer.param_groups[0]["params"])
    if len(old_parameters) != len(new_parameters):
        raise ValueError("V2/V3 optimizer parameter counts differ")
    v3_optimizer.state.clear()
    for old_parameter, new_parameter in zip(old_parameters, new_parameters, strict=True):
        old_state = v2_optimizer.state.get(old_parameter)
        if old_state is None:
            continue
        new_state: dict[str, Any] = {}
        for name, value in old_state.items():
            if not isinstance(value, t.Tensor):
                new_state[name] = value
                continue
            if value.ndim == 0:
                new_state[name] = value.detach().clone()
                continue
            if tuple(value.shape) == tuple(new_parameter.shape):
                new_state[name] = value.detach().clone()
                continue
            if (
                old_parameter.ndim == 2
                and new_parameter.ndim == 2
                and old_parameter.shape[0] == new_parameter.shape[0]
                and old_parameter.shape[1] == V2_INPUT_DIMENSION
                and new_parameter.shape[1] == V3_CANDIDATE_INPUT_DIMENSION
            ):
                padded = t.zeros_like(new_parameter, memory_format=t.preserve_format)
                padded[:, :V2_INPUT_DIMENSION].copy_(value)
                new_state[name] = padded
                continue
            raise ValueError(f"cannot transfer optimizer state {name} with shape {value.shape}")
        v3_optimizer.state[new_parameter] = new_state


def load_d0_into_arms(
    parent_checkpoint: str | Path,
    config: PPOConfig,
) -> tuple[Any, Any, Any, Any, dict[str, Any]]:
    """Load D0 once and produce matched V2/V3 models and Adam states."""

    t = require_torch()
    v2_model = build_policy(config).to(config.device)
    v2_optimizer = t.optim.Adam(v2_model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(parent_checkpoint, v2_model, v2_optimizer, config)
    v3_model = build_v3_policy(config).to(config.device)
    initialize_v3_from_v2(v2_model, v3_model)
    v3_optimizer = t.optim.Adam(v3_model.parameters(), lr=config.learning_rate)
    transfer_v2_optimizer_state(v2_optimizer, v3_optimizer)
    return v2_model, v2_optimizer, v3_model, v3_optimizer, payload


def save_stage_f7_checkpoint(
    path: str | Path,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    *,
    global_env_steps: int,
    update_count: int,
    seed: int,
    episode_cursor: int,
    stage_f7_state: Mapping[str, Any],
) -> Path:
    """Atomically save a regular PPO checkpoint plus the F7 recovery envelope."""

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
        payload["stage_f7_state"] = dict(stage_f7_state)
        t.save(payload, temporary)
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return output


def load_stage_f7_state(path: str | Path, config: PPOConfig) -> dict[str, Any] | None:
    """Load and validate the optional F7 recovery envelope."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    value = payload.get("stage_f7_state")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("checkpoint stage_f7_state is malformed")
    if value.get("protocol") != STAGE_F7_STATE_PROTOCOL:
        raise ValueError("unsupported Stage F7 checkpoint state protocol")
    return dict(value)


def checkpoint_identity_f7(path: str | Path, config: PPOConfig) -> dict[str, Any]:
    """Return auditable identity and recovery metadata for one F7 checkpoint."""

    t = require_torch()
    payload = t.load(Path(path), map_location=config.device, weights_only=False)
    state = payload.get("stage_f7_state")
    return {
        "path": str(Path(path)),
        "sha256": sha256_file(path),
        "global_env_steps": int(payload["global_env_steps"]),
        "update_count": int(payload["update_count"]),
        "episode_cursor": int(payload.get("episode_cursor", 0)),
        "optimizer_state_entries": len(payload.get("optimizer_state", {}).get("state", {})),
        "has_stage_f7_state": isinstance(state, Mapping),
        "arm": state.get("arm") if isinstance(state, Mapping) else None,
        "candidate_id": state.get("candidate_id") if isinstance(state, Mapping) else None,
    }


__all__ = [
    "F7_ABSOLUTE_CAP",
    "F7_ADDITIONAL_STEPS",
    "F7_ARM_V2",
    "F7_ARM_V3",
    "F7_ARMS",
    "F7_MILESTONE_STEPS",
    "F7_PARENT_SHA256",
    "F7_PHASE",
    "F7_REQUIRED_SEED_NAMESPACES",
    "F7_RELATIONAL_DIMENSIONS",
    "STAGE_F7_STATE_PROTOCOL",
    "F7_HIDDEN_DIMS",
    "STAGE_F7_PROTOCOL",
    "V2_INPUT_DIMENSION",
    "V3_CANDIDATE_ID",
    "V3_CANDIDATE_INPUT_DIMENSION",
    "build_v3_policy",
    "checkpoint_identity_f7",
    "f7_registry_manifest",
    "f7_seed_contract",
    "initialize_v3_from_v2",
    "load_d0_into_arms",
    "load_stage_f7_state",
    "make_f7_contract",
    "save_stage_f7_checkpoint",
    "transfer_v2_optimizer_state",
    "validate_f7_contract",
    "verify_f7_frozen_opponents",
]
