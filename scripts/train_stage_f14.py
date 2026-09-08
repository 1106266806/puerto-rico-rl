# ruff: noqa: E402

"""Execute the authorized Stage F.14 three-arm PPO experiment.

Arm order is A/V2 rerun, B/C11 vanilla, C/C11+G1.  The script reuses the
locked F.4 collector and F.10 curriculum.  It records scheduler-time
provenance and uses :class:`F14PPOUpdater` only for the C11 arms; the two C11
arms differ solely by the shared-trunk projection flag.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_ROOT / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.compact_observation_contract import (
    C11_CANDIDATE_ID,
    build_compact_policy,
    encode_compact_observation,
    encode_compact_observations,
    initialize_compact_from_v2,
    transfer_v2_optimizer_state,
    validate_compact_observation_vector,
)
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION, validate_policy_observation
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    current_git_commit,
    encode_policy_observation,
    git_worktree_dirty,
    load_checkpoint,
    seed_everything,
    write_json,
)
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f3 import public_observation_digest
from puerto_rico.rl.stage_f4 import (
    F4PPORollout,
    f4_compositions_from_config,
    restore_f4_rng_state,
    validate_scheduler_resume_and_determinism,
)
from puerto_rico.rl.stage_f13 import provenance_payload
from puerto_rico.rl.stage_f14 import (
    F14_ABSOLUTE_CAP,
    F14_ADDITIONAL_ENV_STEPS,
    F14_ARMS,
    F14_HIDDEN_DIMS,
    F14_MILESTONES,
    F14_PARENT_CHECKPOINT,
    F14_PARENT_GLOBAL_STEP,
    F14_PARENT_SHA256,
    F14_PHASE,
    F14_REWARD_TYPE,
    F14_SEED_NAMESPACES,
    F14_SEED_STRIDE,
    F14_SMOKE_STEPS,
    STAGE_F14_PROTOCOL,
    STAGE_F14_STATE_PROTOCOL,
    F14PPOUpdater,
    checkpoint_identity_f14,
    f14_arm_manifest,
    f14_seed_for,
    load_stage_f14_state,
    make_f14_contract,
    save_stage_f14_checkpoint,
    validate_f14_contract,
)
from scripts.train_stage_f11 import (
    _absolute_path,
    _absolute_stage_config,
    _assert_no_external_python,
    _assert_writable,
    _load_frozen_policies,
    _load_json,
    _load_ppo_config,
    _remove_lock,
    _write_lock,
)
from scripts.train_stage_f11 import (
    _preflight as f11_preflight,
)

RUN_ROOT = Path("runs/ppo_baseline/stage_f14_gradient_mitigation")
BASE_CONFIG = Path("configs/ppo_stage_f4_targeted_mixed_table.json")


def _array_digest(value: np.ndarray[Any, Any]) -> str:
    array = np.asarray(value)
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(repr(tuple(array.shape)).encode("ascii"))
    digest.update(np.ascontiguousarray(array).tobytes())
    return digest.hexdigest().upper()


def _append_csv(path: Path, row: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(dict(row))


def _append_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(dict(row), ensure_ascii=False, sort_keys=True) + "\n")


def _preflight(root: Path, source_config: Mapping[str, Any]) -> dict[str, Any]:
    """Run the F9/F10/reference preflight plus the locked F14 contract."""

    f14_contract = make_f14_contract()
    f14_check = validate_f14_contract(f14_contract)
    f11_check = f11_preflight(root, source_config)
    f13_report = (
        root / "reports" / "38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md"
    )
    f13_text = f13_report.read_text(encoding="utf-8") if f13_report.is_file() else ""
    authorization = "READY_FOR_F14_EXECUTION" in f13_text
    action_schema = ActionCodec.schema_version == 3 and OBSERVATION_SCHEMA_VERSION == 2
    result = {
        "protocol": STAGE_F14_PROTOCOL,
        "f14_contract": f14_check,
        "f11_carry_forward": f11_check,
        "f13_authorization": authorization,
        "action_observation_schema_pass": action_schema,
        "protected_parent": {
            "path": str(_absolute_path(root, F14_PARENT_CHECKPOINT)),
            "expected_sha256": F14_PARENT_SHA256,
            "actual_sha256": sha256_file(_absolute_path(root, F14_PARENT_CHECKPOINT)),
        },
        "status": "PASS",
    }
    failures: list[str] = []
    if f14_check["status"] != "PASS":
        failures.append("F14 contract")
    if f11_check["status"] != "PASS":
        failures.append("F9/F10 carry-forward")
    if not authorization:
        failures.append("F13 authorization")
    if not action_schema:
        failures.append("public action/observation schema")
    parent = result["protected_parent"]
    if parent["actual_sha256"] != F14_PARENT_SHA256:
        failures.append("protected D0 hash")
    if failures:
        result["status"] = "FAIL"
        result["failures"] = failures
        raise RuntimeError(f"F14 preflight failed: {json.dumps(result, sort_keys=True)}")
    result["failures"] = []
    return result


def _load_parent_arm(arm: str, parent: Path, config: PPOConfig) -> tuple[Any, Any, dict[str, Any]]:
    """Load D0 and expand only the C11 arms with the locked Adam transfer."""

    torch = __import__("torch")
    v2_model = build_policy(config).to(config.device)
    v2_optimizer = torch.optim.Adam(v2_model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(parent, v2_model, v2_optimizer, config)
    if arm == "A_V2":
        return v2_model, v2_optimizer, payload
    if arm not in {"B_C11_VANILLA", "C_C11_G1"}:
        raise ValueError(f"unknown F14 arm {arm!r}")
    model = build_compact_policy(config, C11_CANDIDATE_ID).to(config.device)
    initialize_compact_from_v2(v2_model, model, C11_CANDIDATE_ID)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    transfer_v2_optimizer_state(v2_optimizer, optimizer, C11_CANDIDATE_ID)
    return model, optimizer, payload


def _build_model_for_arm(arm: str, config: PPOConfig) -> Any:
    if arm == "A_V2":
        return build_policy(config).to(config.device)
    if arm in {"B_C11_VANILLA", "C_C11_G1"}:
        return build_compact_policy(config, C11_CANDIDATE_ID).to(config.device)
    raise ValueError(f"unknown F14 arm {arm!r}")


def _arm_encoder(arm: str) -> tuple[Any, Any, Any, int, str | None, str]:
    if arm == "A_V2":
        return (
            encode_policy_observation,
            None,
            validate_policy_observation,
            447,
            None,
            "formal-v2",
        )

    def batch_encoder(items: Sequence[Mapping[str, Any]]) -> Any:
        return encode_compact_observations(items, C11_CANDIDATE_ID, validate=False)

    def validator(observation: Mapping[str, Any]) -> None:
        validate_policy_observation(observation)
        validate_compact_observation_vector(
            encode_compact_observation(observation, C11_CANDIDATE_ID), C11_CANDIDATE_ID
        )

    return (
        lambda observation: encode_compact_observation(observation, C11_CANDIDATE_ID),
        batch_encoder,
        validator,
        462,
        C11_CANDIDATE_ID,
        "compact-c11",
    )


def _build_collector(
    arm: str,
    model: Any,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, Any],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    saved_state: Mapping[str, Any] | None,
    provenance_records: list[dict[str, Any]],
) -> F4PPORollout:
    saved_collector = saved_state.get("collector_state") if saved_state else None
    if saved_collector is not None and not isinstance(saved_collector, Mapping):
        raise RuntimeError("F14 collector recovery state is malformed")
    collector_state = saved_collector if isinstance(saved_collector, Mapping) else None
    scheduler_state = collector_state.get("sample_weighted_scheduler") if collector_state else None
    distribution = collector_state.get("distribution") if collector_state else None
    health = collector_state.get("health") if collector_state else None
    episode_cursor = int(collector_state.get("episode_cursor", 0)) if collector_state else 0
    encoder, batch_encoder, validator, input_width, _candidate_id, _representation = _arm_encoder(
        arm
    )
    compositions = f4_compositions_from_config(stage_config)
    holder: dict[str, F4PPORollout] = {}

    def sample_hook(
        step_index: int,
        env_index: int,
        lane: Any,
        observation: Mapping[str, Any],
        row: Any,
        reward: float,
        done: bool,
    ) -> None:
        collector = holder["collector"]
        episode_id = int(lane.episode_id)
        bucket = str(collector.sample_scheduler._episode_buckets[str(episode_id)])
        assignment = collector._episode_assignments[episode_id]
        encoded = np.asarray(row[3], dtype=np.float32)
        mask = np.asarray(row[4], dtype=np.bool_)
        provenance_records.append(
            {
                **provenance_payload(
                    episode_id=episode_id,
                    learner_seat=int(lane.ppo_seat),
                    source_bucket_id=bucket,
                    source_composition_id=assignment.composition.name,
                    sample_index=int(step_index * config.num_envs + env_index),
                ),
                "observation_digest": public_observation_digest(observation),
                "input_digest": _array_digest(encoded),
                "mask_digest": _array_digest(mask),
                "action": int(row[0]),
                "old_logprob": float(row[1]),
                "old_value": float(row[2]),
                "reward": float(reward),
                "done": bool(done),
            }
        )

    collector = F4PPORollout(
        model,
        config,
        compositions,
        frozen_policies,
        phase=F14_PHASE,
        episode_start=episode_cursor,
        distribution_state=distribution if isinstance(distribution, Mapping) else None,
        health_state=health if isinstance(health, Mapping) else None,
        training_seed_base=F14_SEED_NAMESPACES["F14_TRAIN"]["start"],
        training_seed_stride=F14_SEED_STRIDE,
        scheduler_state=scheduler_state if isinstance(scheduler_state, Mapping) else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=dict(opponent_hashes),
        learner_seat_formula="episode_id_mod_4",
        observation_encoder=encoder,
        batch_observation_encoder=batch_encoder,
        observation_validator=validator,
        policy_input_dimension=input_width,
        sample_hook=sample_hook,
    )
    holder["collector"] = collector
    if collector_state and isinstance(collector_state.get("rng_state"), Mapping):
        restore_f4_rng_state(collector_state["rng_state"], collector.lanes)
    return collector


def _make_updater(
    arm: str,
    model: Any,
    optimizer: Any,
    config: PPOConfig,
    saved_state: Mapping[str, Any] | None,
) -> Any:
    if arm == "A_V2":
        updater = PPOUpdater(model, config)
        updater.optimizer = optimizer
        return updater
    runtime_state = saved_state.get("g1_runtime") if saved_state else None
    updater = F14PPOUpdater(
        model,
        config,
        mitigation=arm == "C_C11_G1",
        runtime_state=runtime_state if isinstance(runtime_state, Mapping) else None,
    )
    updater.optimizer = optimizer
    return updater


def _load_checkpoint_runtime(
    path: Path,
    arm: str,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, Any],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    provenance_records: list[dict[str, Any]],
) -> tuple[Any, Any, dict[str, Any], dict[str, Any]]:
    torch = __import__("torch")
    model = _build_model_for_arm(arm, config)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(path, model, optimizer, config)
    state = load_stage_f14_state(path, config)
    if state is None:
        raise RuntimeError(f"F14 checkpoint has no recovery state: {path}")
    if state.get("arm") != arm:
        raise RuntimeError(f"F14 checkpoint arm mismatch: {state.get('arm')!r} != {arm!r}")
    collector = _build_collector(
        arm,
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        state,
        provenance_records,
    )
    updater = _make_updater(arm, model, optimizer, config, state)
    return model, optimizer, payload, {"state": state, "collector": collector, "updater": updater}


def _updater_state(updater: Any) -> dict[str, Any]:
    if isinstance(updater, F14PPOUpdater):
        return updater.runtime_state()
    return {"protocol": "stage_f14_vanilla_runtime_v1", "mitigation": False}


def _health_pass(collector: F4PPORollout, update_stats: Mapping[str, float]) -> bool:
    if any(
        int(collector.health.get(key, 0))
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    ):
        return False
    return all(math.isfinite(float(value)) for value in update_stats.values())


def _nested_equal(left: Any, right: Any) -> bool:
    torch = __import__("torch")
    if isinstance(left, torch.Tensor) and isinstance(right, torch.Tensor):
        return bool(torch.equal(left.cpu(), right.cpu()))
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return set(left) == set(right) and all(_nested_equal(left[key], right[key]) for key in left)
    if (
        isinstance(left, Sequence)
        and isinstance(right, Sequence)
        and not isinstance(left, (str, bytes))
    ):
        return len(left) == len(right) and all(
            _nested_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def _run_recovery_check(
    checkpoint: Path,
    *,
    arm: str,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, Any],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
    segment_steps: int = 64,
) -> dict[str, Any]:
    """Reload twice and require identical model/optimizer/collector continuation."""

    if segment_steps <= 0 or segment_steps > config.rollout_steps:
        raise ValueError("invalid F14 recovery segment length")

    def continue_once() -> tuple[Any, Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
        seed_everything(f14_seed_for("F14_RECOVERY", 0))
        records: list[dict[str, Any]] = []
        model, optimizer, _payload, runtime = _load_checkpoint_runtime(
            checkpoint,
            arm,
            config,
            stage_config,
            frozen_policies,
            registry,
            opponent_hashes,
            records,
        )
        collector = runtime["collector"]
        updater = runtime["updater"]
        buffer, rollout_stats = collector.collect(steps=segment_steps)
        update_stats = (
            updater.update(buffer, records)
            if isinstance(updater, F14PPOUpdater)
            else updater.update(buffer)
        )
        return model, optimizer, rollout_stats, update_stats, _updater_state(updater)

    first_model, first_optimizer, first_rollout, first_update, first_runtime = continue_once()
    second_model, second_optimizer, second_rollout, second_update, second_runtime = continue_once()
    model_equal = all(
        __import__("torch").equal(
            first_model.state_dict()[key].cpu(), second_model.state_dict()[key].cpu()
        )
        for key in first_model.state_dict()
    )
    optimizer_equal = _nested_equal(first_optimizer.state_dict(), second_optimizer.state_dict())
    metric_keys = ("episodes_completed", "mean_episode_return", "mean_episode_length")
    rollout_equal = all(
        math.isclose(float(first_rollout[key]), float(second_rollout[key]), abs_tol=1e-10)
        for key in metric_keys
    )
    update_equal = first_update.keys() == second_update.keys() and all(
        math.isclose(float(first_update[key]), float(second_update[key]), abs_tol=1e-9)
        for key in first_update
    )
    runtime_equal = first_runtime == second_runtime
    result = {
        "status": "PASS"
        if model_equal and optimizer_equal and rollout_equal and update_equal and runtime_equal
        else "FAIL",
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "arm": arm,
        "segment_steps_per_lane": segment_steps,
        "recovery_seed_namespace": "F14_RECOVERY",
        "model_equal": model_equal,
        "optimizer_equal": optimizer_equal,
        "rollout_metrics_equal": rollout_equal,
        "update_metrics_equal": update_equal,
        "runtime_equal": runtime_equal,
        "first_update": first_update,
        "second_update": second_update,
    }
    if result["status"] != "PASS":
        raise RuntimeError(f"F14 recovery check failed: {result}")
    return result


def _provenance_accounting(
    current: Sequence[Mapping[str, Any]],
    cumulative: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    counts = {
        name: int((cumulative or {}).get(name, 0))
        for name in ("CONTROL_RETENTION_SET", "MIXED_SET", "OTHER_SET")
    }
    bucket_counts = {
        name: 0
        for name in (
            "ANCHOR_HISTORICAL",
            "STRATEGIC_DUAL",
            "MIXED_STRATEGIC_EXPERT",
            "EXPERT_CONTROL",
            "CONVERSION_CHALLENGE",
        )
    }
    for row in current:
        source_set = str(row["source_set_id"])
        source_bucket = str(row["source_bucket_id"])
        counts[source_set] = counts.get(source_set, 0) + 1
        bucket_counts[source_bucket] = bucket_counts.get(source_bucket, 0) + 1
    total = sum(counts.values())
    return {
        "set_counts": counts,
        "bucket_counts_this_update": bucket_counts,
        "total_rows": total,
        "set_shares": {name: value / total if total else 0.0 for name, value in counts.items()},
        "source_of_truth": "scheduler_sampling_time",
    }


def _collector_state(
    collector: F4PPORollout,
    updater: Any,
    *,
    arm: str,
    global_steps: int,
    update_count: int,
    target: int,
    parent: Path,
    registry: Mapping[str, Any],
    provenance: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "protocol": STAGE_F14_STATE_PROTOCOL,
        "arm": arm,
        "mitigation": arm == "C_C11_G1",
        "representation": f14_arm_manifest()[arm]["representation"],
        "global_env_steps": global_steps,
        "update_count": update_count,
        "target_global_env_steps": target,
        "parent_checkpoint": str(parent),
        "parent_checkpoint_sha256": sha256_file(parent),
        "opponent_registry_hash": registry.get("registry_hash"),
        "train_seed_namespace": "F14_TRAIN",
        "train_seed_stride": F14_SEED_STRIDE,
        "learner_seat_formula": "episode_id_mod_4",
        "collector_state": collector.state_snapshot(),
        "g1_runtime": _updater_state(updater),
        "provenance_accounting": dict(provenance),
    }


def _verify_buffer_provenance(
    buffer: Any, records: Sequence[Mapping[str, Any]], expected_samples: int
) -> None:
    flat = buffer.flattened()
    if len(records) != expected_samples or len(records) != len(flat["actions"]):
        raise RuntimeError("F14 provenance count does not match rollout buffer")
    ordered = sorted(records, key=lambda row: int(row["sample_index"]))
    for index, row in enumerate(ordered):
        if int(row["sample_index"]) != index:
            raise RuntimeError("F14 provenance sample indices are not contiguous")
        if int(row["action"]) != int(flat["actions"][index]):
            raise RuntimeError("F14 provenance action does not match rollout buffer")
        if int(row["episode_id"]) != int(flat["episode_ids"][index]):
            raise RuntimeError("F14 provenance episode does not match rollout buffer")
        if int(row["learner_seat"]) != int(flat["ppo_seats"][index]):
            raise RuntimeError("F14 provenance seat does not match rollout buffer")


def _train_arm(
    arm: str,
    *,
    root: Path,
    source_config: Mapping[str, Any],
    contract: Mapping[str, Any],
    preflight: Mapping[str, Any],
    config: PPOConfig,
    run_root: Path,
    resume_path: Path | None,
    requested_steps: int,
    smoke: bool,
) -> dict[str, Any]:
    directory = {
        "A_V2": "arm_a_v2",
        "B_C11_VANILLA": "arm_b_c11_vanilla",
        "C_C11_G1": "arm_c_c11_g1",
    }[arm]
    run_dir = run_root / directory
    _assert_writable(run_dir)
    for name in (
        "checkpoints",
        "train",
        "sample_accounting",
        "recovery",
        "determinism",
        "diagnostics",
    ):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    stage_config = _absolute_stage_config(root, source_config)
    frozen_policies, registry, opponent_hashes, pool = _load_frozen_policies(root, source_config)
    parent = _absolute_path(root, str(source_config["starting_champion"]["checkpoint"]))
    provenance_records: list[dict[str, Any]] = []
    if resume_path is None:
        seed_everything(f14_seed_for("F14_TRAIN", 0))
        model, optimizer, payload = _load_parent_arm(arm, parent, config)
        saved_state = None
    else:
        model, optimizer, payload, runtime = _load_checkpoint_runtime(
            resume_path,
            arm,
            config,
            stage_config,
            frozen_policies,
            registry,
            opponent_hashes,
            provenance_records,
        )
        saved_state = runtime["state"]
    collector = _build_collector(
        arm,
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        saved_state,
        provenance_records,
    )
    updater = _make_updater(arm, model, optimizer, config, saved_state)
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    target = global_steps + requested_steps
    if resume_path is None and global_steps != F14_PARENT_GLOBAL_STEP:
        raise RuntimeError("F14 fresh arm did not start from D0 at 1,300,000")
    if target > F14_ABSOLUTE_CAP:
        raise RuntimeError("F14 target exceeds the 1,400,000 absolute cap")
    if target <= global_steps or (target - global_steps) % config.num_envs != 0:
        raise RuntimeError("F14 requested interval is empty or not divisible by num_envs")

    provenance = (
        dict(saved_state.get("provenance_accounting", {}))
        if isinstance(saved_state, Mapping)
        else {"set_counts": {}}
    )
    cumulative_counts = provenance.get("set_counts", {})
    if not isinstance(cumulative_counts, Mapping):
        cumulative_counts = {}
    write_json(run_dir / "stage_f14_contract.json", dict(contract))
    write_json(run_dir / "preflight.json", dict(preflight))
    write_json(
        run_dir / "manifest.json",
        {
            "protocol": STAGE_F14_PROTOCOL,
            "phase": F14_PHASE,
            "arm": arm,
            **f14_arm_manifest()[arm],
            "python": platform.python_version(),
            "pytorch": __import__("torch").__version__,
            "device": str(config.device),
            "starting_checkpoint": str(parent if resume_path is None else resume_path),
            "starting_checkpoint_sha256": sha256_file(
                parent if resume_path is None else resume_path
            ),
            "starting_global_env_steps": int(payload["global_env_steps"]),
            "starting_update_count": int(payload["update_count"]),
            "target_global_env_steps": target,
            "official_parent": {"step": F14_PARENT_GLOBAL_STEP, "sha256": F14_PARENT_SHA256},
            "opponent_registry": registry,
            "historical_pool": pool.to_dict(),
            "opponent_hashes": dict(opponent_hashes),
            "curriculum": collector.sample_scheduler.sequence_manifest(),
            "reward": F14_REWARD_TYPE,
            "hidden_dims": list(F14_HIDDEN_DIMS),
            "training_seed": {
                "namespace": "F14_TRAIN",
                "base": F14_SEED_NAMESPACES["F14_TRAIN"]["start"],
                "stride": F14_SEED_STRIDE,
            },
            "learner_seat_formula": "episode_id_mod_4",
            "paired_schedule": True,
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
        },
    )
    write_json(
        run_dir / "seed_manifest.json",
        {
            "protocol": "stage_f14_seed_manifest_v1",
            "arm": arm,
            "seed_namespaces": {key: dict(value) for key, value in F14_SEED_NAMESPACES.items()},
            "training_seed_namespace": "F14_TRAIN",
            "training_seed_base": F14_SEED_NAMESPACES["F14_TRAIN"]["start"],
            "training_seed_stride": F14_SEED_STRIDE,
            "learner_seat_formula": "episode_id_mod_4",
        },
    )

    prefix = {"A_V2": "A", "B_C11_VANILLA": "B_C11_VANILLA", "C_C11_G1": "C_C11_G1"}[arm]
    checkpoint_targets = sorted(
        {step for step in F14_MILESTONES if global_steps < step <= target} | {target}
    )
    next_target = checkpoint_targets[0]
    latest_path = run_dir / "checkpoints" / "latest.pt"
    recovery_result: dict[str, Any] | None = None
    print(
        f"F14 {arm} {'SMOKE' if smoke else 'FORMAL'} run={run_dir} "
        f"start={global_steps} target={target}",
        flush=True,
    )
    while global_steps < target:
        boundary = min(target, next_target)
        remaining = boundary - global_steps
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        if rollout_steps <= 0:
            raise RuntimeError("F14 could not form an exact rollout at a checkpoint boundary")
        provenance_records.clear()
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        _verify_buffer_provenance(buffer, provenance_records, rollout_steps * config.num_envs)
        current_provenance = sorted(provenance_records, key=lambda row: int(row["sample_index"]))
        if isinstance(updater, F14PPOUpdater):
            update_stats = updater.update(buffer, current_provenance)
            runtime_rows = [
                {"global_env_steps": global_steps, "ppo_update": update_count, **row}
                for row in updater.last_diagnostics
            ]
            _append_jsonl(run_dir / "diagnostics" / "g1_runtime.jsonl", runtime_rows)
        else:
            update_stats = updater.update(buffer)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        if not _health_pass(collector, update_stats):
            raise RuntimeError("F14 immediate training health STOP")
        accounting = _provenance_accounting(current_provenance, cumulative_counts)
        cumulative_counts = accounting["set_counts"]
        provenance = accounting
        _append_jsonl(
            run_dir / "diagnostics" / "provenance.jsonl",
            [
                {"global_env_steps": global_steps, "ppo_update": update_count, **row}
                for row in current_provenance
            ],
        )
        shares = collector.sample_scheduler.sample_shares()
        row = {
            "global_env_steps": global_steps,
            "ppo_update": update_count,
            "rollout_steps_per_lane": rollout_steps,
            "env_steps_this_update": rollout_steps * config.num_envs,
            "episodes_completed": rollout_stats["episodes_completed"],
            "mean_episode_return": rollout_stats["mean_episode_return"],
            "mean_episode_length": rollout_stats["mean_episode_length"],
            **update_stats,
            "env_steps_per_second": rollout_stats["env_steps_per_second"],
            "training_samples": sum(collector.sample_scheduler.bucket_sample_counts.values()),
            "ppo_updates": update_count,
            **{f"{bucket}_share": shares[bucket] for bucket in shares},
            **{f"health_{key}": value for key, value in collector.health.items()},
            "provenance_control_rows": sum(
                1 for item in current_provenance if item["source_set_id"] == "CONTROL_RETENTION_SET"
            ),
            "provenance_mixed_rows": sum(
                1 for item in current_provenance if item["source_set_id"] == "MIXED_SET"
            ),
            "provenance_other_rows": sum(
                1 for item in current_provenance if item["source_set_id"] == "OTHER_SET"
            ),
        }
        _append_csv(run_dir / "train" / "metrics.csv", row)
        write_json(run_dir / "train" / "health.json", dict(collector.health))
        write_json(
            run_dir / "train" / "sample_weighted_scheduler.json",
            collector.sample_scheduler.state_snapshot(),
        )
        write_json(
            run_dir / "sample_accounting" / "latest.json",
            {
                "global_env_steps": global_steps,
                "ppo_updates": update_count,
                "env_steps": global_steps - F14_PARENT_GLOBAL_STEP,
                "episodes_started": collector.episodes_started,
                "episodes_completed": collector.episodes_completed,
                "scheduler": collector.sample_scheduler.state_snapshot(),
                "distribution": collector.distribution_snapshot(),
                "provenance": provenance,
                "sample_shares": shares,
                "health": dict(collector.health),
                "learner_seat_formula": "episode_id_mod_4",
            },
        )
        print(json.dumps(row, sort_keys=True), flush=True)
        state = _collector_state(
            collector,
            updater,
            arm=arm,
            global_steps=global_steps,
            update_count=update_count,
            target=target,
            parent=parent,
            registry=registry,
            provenance=provenance,
        )
        save_stage_f14_checkpoint(
            latest_path,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f14_state=state,
        )
        if smoke and recovery_result is None and arm in {"B_C11_VANILLA", "C_C11_G1"}:
            recovery_probe = run_dir / "recovery" / "smoke_probe.pt"
            save_stage_f14_checkpoint(
                recovery_probe,
                model,
                updater.optimizer,
                config,
                global_env_steps=global_steps,
                update_count=update_count,
                seed=config.seed,
                episode_cursor=collector.next_episode_id,
                stage_f14_state=state,
            )
            recovery_result = _run_recovery_check(
                recovery_probe,
                arm=arm,
                config=config,
                stage_config=stage_config,
                frozen_policies=frozen_policies,
                registry=registry,
                opponent_hashes=opponent_hashes,
            )
            write_json(run_dir / "recovery" / "smoke_summary.json", recovery_result)
        if global_steps >= next_target:
            fixed_path = run_dir / "checkpoints" / f"{prefix}_step_{global_steps:09d}.pt"
            save_stage_f14_checkpoint(
                fixed_path,
                model,
                updater.optimizer,
                config,
                global_env_steps=global_steps,
                update_count=update_count,
                seed=config.seed,
                episode_cursor=collector.next_episode_id,
                stage_f14_state=state,
            )
            write_json(
                run_dir / "sample_accounting" / f"{prefix}_step_{global_steps:09d}.json",
                {
                    "global_step": global_steps,
                    "ppo_updates": update_count,
                    "scheduler": collector.sample_scheduler.state_snapshot(),
                    "distribution": collector.distribution_snapshot(),
                    "provenance": provenance,
                    "sample_shares": shares,
                    "health": dict(collector.health),
                },
            )
            remaining_targets = [step for step in checkpoint_targets if step > global_steps]
            if remaining_targets:
                next_target = remaining_targets[0]

    final_state = _collector_state(
        collector,
        updater,
        arm=arm,
        global_steps=global_steps,
        update_count=update_count,
        target=target,
        parent=parent,
        registry=registry,
        provenance=provenance,
    )
    final_checkpoint = run_dir / "checkpoints" / f"{prefix}_step_{global_steps:09d}.pt"
    if not final_checkpoint.is_file():
        save_stage_f14_checkpoint(
            final_checkpoint,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f14_state=final_state,
        )
    if not smoke and recovery_result is None:
        recovery_result = _run_recovery_check(
            final_checkpoint,
            arm=arm,
            config=config,
            stage_config=stage_config,
            frozen_policies=frozen_policies,
            registry=registry,
            opponent_hashes=opponent_hashes,
        )
        write_json(run_dir / "recovery" / "formal_summary.json", recovery_result)
    summary = {
        "protocol": "stage_f14_training_summary_v1",
        "arm": arm,
        **f14_arm_manifest()[arm],
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": global_steps - int(payload["global_env_steps"]),
        "ppo_updates": update_count - int(payload["update_count"]),
        "total_update_count": update_count,
        "final_checkpoint": checkpoint_identity_f14(final_checkpoint, config),
        "latest_checkpoint": checkpoint_identity_f14(latest_path, config),
        "milestone_checkpoints": [
            checkpoint_identity_f14(
                run_dir / "checkpoints" / f"{prefix}_step_{step:09d}.pt", config
            )
            for step in F14_MILESTONES
            if (run_dir / "checkpoints" / f"{prefix}_step_{step:09d}.pt").is_file()
        ],
        "health": dict(collector.health),
        "sample_shares": collector.sample_scheduler.sample_shares(),
        "sample_accounting": collector.distribution_snapshot(),
        "provenance": provenance,
        "g1_runtime": _updater_state(updater),
        "scheduler": collector.sample_scheduler.state_snapshot(),
        "recovery": recovery_result,
        "training_status": "SMOKE" if smoke else "COMPLETE",
        "git_commit": current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    write_json(run_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=BASE_CONFIG)
    parser.add_argument("--run-dir", type=Path, default=RUN_ROOT)
    parser.add_argument("--arm", choices=("all", *F14_ARMS), default="all")
    parser.add_argument("--mode", choices=("smoke", "formal"), default="smoke")
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    args = parser.parse_args()

    root = _ROOT
    source_config = _load_json(_absolute_path(root, args.config))
    contract = make_f14_contract()
    preflight = _preflight(root, source_config)
    _assert_no_external_python()
    config = _load_ppo_config(_absolute_path(root, str(source_config["base_config"])))
    configure_torch_threads(config.torch_num_threads)
    if config.reward_type != F14_REWARD_TYPE or config.hidden_dims != F14_HIDDEN_DIMS:
        raise RuntimeError("F14 reward/network contract mismatch")
    run_root = _absolute_path(root, args.run_dir)
    _assert_writable(run_root)
    lock_path = run_root / "active_training.lock"
    _write_lock(lock_path)
    try:
        write_json(
            run_root / "manifest.json",
            {
                "protocol": STAGE_F14_PROTOCOL,
                "contract": contract,
                "preflight": preflight,
                "mode": args.mode,
                "run_root": str(run_root),
            },
        )
        arms = F14_ARMS if args.arm == "all" else (args.arm,)
        if args.resume is not None and len(arms) != 1:
            raise RuntimeError("F14 --resume requires exactly one --arm")
        requested_steps = (
            int(args.additional_steps)
            if args.additional_steps is not None
            else F14_SMOKE_STEPS
            if args.mode == "smoke"
            else F14_ADDITIONAL_ENV_STEPS
        )
        if requested_steps <= 0:
            raise ValueError("F14 requested steps must be positive")
        summaries: list[dict[str, Any]] = []
        for arm in arms:
            resume = None if args.resume is None else _absolute_path(root, args.resume)
            summaries.append(
                _train_arm(
                    arm,
                    root=root,
                    source_config=source_config,
                    contract=contract,
                    preflight=preflight,
                    config=config,
                    run_root=run_root / "smoke" if args.mode == "smoke" else run_root,
                    resume_path=resume,
                    requested_steps=requested_steps,
                    smoke=args.mode == "smoke",
                )
            )
        write_json(run_root / f"{args.mode}_summary.json", {"arms": summaries})
        write_json(
            run_root / f"{args.mode}_determinism.json",
            validate_scheduler_resume_and_determinism(),
        )
    finally:
        _remove_lock(lock_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
