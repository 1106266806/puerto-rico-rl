"""Execute the authorized Stage F.11 A/B/C compact PPO ablation.

The script intentionally reuses the Stage F.4 rollout adapter and the frozen
F.10 candidate transforms.  It does not modify the rules engine, add an
opponent, refit PCA, or silently resume smoke artifacts as formal training.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    build_compact_policy,
    encode_compact_observation,
    encode_compact_observations,
    initialize_compact_from_v2,
    transfer_v2_optimizer_state,
    validate_compact_observation_vector,
)
from puerto_rico.rl.crossplay import load_model_policies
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
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f4 import (
    F4PPORollout,
    f4_compositions_from_config,
    f4_registry_manifest,
    restore_f4_rng_state,
    validate_f4_config,
    validate_scheduler_resume_and_determinism,
    verify_frozen_opponents,
)
from puerto_rico.rl.stage_f10 import validate_f10_contract
from puerto_rico.rl.stage_f11 import (
    F11_ABSOLUTE_CAP,
    F11_ADDITIONAL_ENV_STEPS,
    F11_ARMS,
    F11_MILESTONES,
    F11_PARENT_GLOBAL_STEP,
    F11_PARENT_SHA256,
    F11_PHASE,
    F11_REWARD_TYPE,
    F11_SEED_NAMESPACES,
    F11_SEED_STRIDE,
    F11_SMOKE_STEPS,
    STAGE_F11_PROTOCOL,
    STAGE_F11_STATE_PROTOCOL,
    checkpoint_identity_f11,
    f11_arm_manifest,
    load_stage_f11_state,
    make_f11_contract,
    save_stage_f11_checkpoint,
    validate_f11_contract,
)

RUN_ROOT = Path("runs/ppo_baseline/stage_f11_compact_ablation")
BASE_CONFIG = Path("configs/ppo_stage_f4_targeted_mixed_table.json")
F9_BASE_COMMIT = "6834172"


def _absolute_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _load_ppo_config(path: Path) -> PPOConfig:
    payload = _load_json(path)
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _absolute_stage_config(root: Path, stage_config: Mapping[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(stage_config))
    result["base_config"] = str(_absolute_path(root, str(stage_config["base_config"])))
    result["starting_champion"]["checkpoint"] = str(
        _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    )
    for candidate in result.get("frozen_candidates", []):
        candidate["checkpoint"] = str(_absolute_path(root, str(candidate["checkpoint"])))
        candidate["config"] = str(_absolute_path(root, str(candidate["config"])))
    return result


def _pool_payloads(root: Path, pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    return [
        {
            "id": item.snapshot_id,
            "checkpoint": str(_absolute_path(root, item.checkpoint)),
            "config": str(_absolute_path(root, item.config)),
        }
        for item in pool.snapshots
    ]


def _append_csv(path: Path, row: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(dict(row))


def _assert_writable(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / ".write_probe"
    try:
        probe.write_text("stage_f11", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise RuntimeError(f"F11 run directory is not writable: {directory}") from error


def _assert_no_external_python() -> None:
    """Refuse to start PPO while another Python/torchrun worker is active."""

    current = os.getpid()
    pids: list[int] = []
    if os.name == "nt":
        for image in ("python.exe", "torchrun.exe"):
            output = subprocess.check_output(
                ["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.STDOUT,
            )
            for line in output.splitlines():
                fields = [item.strip('"') for item in line.split('","')]
                if len(fields) >= 2 and fields[0].lower() == image:
                    try:
                        pids.append(int(fields[1]))
                    except ValueError:
                        continue
    else:
        output = subprocess.check_output(["ps", "-eo", "pid=,comm="], text=True)
        pids = [
            int(fields[0])
            for line in output.splitlines()
            if (fields := line.split())
            and len(fields) >= 2
            and fields[1] in {"python", "python3", "torchrun"}
        ]
    external = sorted(pid for pid in set(pids) if pid != current)
    if external:
        raise RuntimeError(
            "F11 STOP: external Python/torchrun process is active; inspect it before PPO: "
            f"{external}"
        )


def _write_lock(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            previous = _load_json(path)
            pid = int(previous.get("pid", -1))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            pid = -1
        if pid > 0 and pid != os.getpid():
            try:
                os.kill(pid, 0)
            except OSError:
                pass
            else:
                raise RuntimeError(f"F11 training is already running with PID {pid}")
        path.unlink()
    write_json(path, {"pid": os.getpid(), "started_at": time.time(), "phase": F11_PHASE})


def _remove_lock(path: Path) -> None:
    try:
        payload = _load_json(path)
        if int(payload.get("pid", -1)) == os.getpid():
            path.unlink()
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return


def _git_core_diff(root: Path) -> list[str]:
    try:
        output = subprocess.check_output(
            ["git", "diff", "--name-only", f"{F9_BASE_COMMIT}..HEAD", "--", "src/puerto_rico/core"],
            cwd=root,
            text=True,
            stderr=subprocess.STDOUT,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError("F11 could not inspect the F9-to-HEAD core diff") from error
    return [line.strip() for line in output.splitlines() if line.strip()]


def _reference_hashes(root: Path) -> dict[str, Any]:
    refs = {
        "D0": (
            "runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/"
            "checkpoints/step_001300000.pt",
            F11_PARENT_SHA256,
        ),
        "V2": (
            "runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt",
            "353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475",
        ),
        "V3_REJECTED": (
            "runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt",
            "A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6",
        ),
    }
    result: dict[str, Any] = {}
    for label, (raw_path, expected) in refs.items():
        path = _absolute_path(root, raw_path)
        actual = sha256_file(path) if path.is_file() else None
        result[label] = {
            "path": str(path),
            "expected_sha256": expected,
            "actual_sha256": actual,
            "status": "PASS" if actual == expected else "FAIL",
        }
    return result


def _preflight(root: Path, f4_config: Mapping[str, Any]) -> dict[str, Any]:
    f11_contract = make_f11_contract()
    f11_check = validate_f11_contract(f11_contract)
    f10_check = validate_f10_contract()
    f4_check = validate_f4_config(f4_config)
    f9_path = root / "reports" / "33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md"
    f10_path = (
        root
        / "reports"
        / "34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md"
    )
    f9_text = f9_path.read_text(encoding="utf-8") if f9_path.is_file() else ""
    f10_text = f10_path.read_text(encoding="utf-8") if f10_path.is_file() else ""
    carry_forward = {
        "RULES_INTEGRITY_PASS": "RULES_INTEGRITY_PASS" in f9_text,
        "NO_RULE_DEFECT_FOUND": "NO_RULE_DEFECT_FOUND" in f9_text,
        "TRAINING_IMPACT_NONE": "TRAINING_IMPACT_NONE" in f9_text,
        "PPO_RULE_GATE = CLEARED": "PPO_RULE_GATE = CLEARED" in f9_text,
        "replay_compatibility_pass": "replay" in f9_text.lower() and "pass" in f9_text.lower(),
        "F10_DESIGN_READY": "F10_DESIGN_READY" in f10_text,
    }
    registry = f4_registry_manifest()
    expert = registry.get("expert", {})
    registry_ok = isinstance(expert, Mapping) and expert.get("registry_hash") == (
        "86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118"
    )
    core_diff = _git_core_diff(root)
    refs = _reference_hashes(root)
    frozen_check = verify_frozen_opponents(f4_config, root)
    action_observation_ok = ActionCodec.schema_version == 3 and OBSERVATION_SCHEMA_VERSION == 2
    result = {
        "protocol": STAGE_F11_PROTOCOL,
        "f11_contract": f11_check,
        "f10_design": f10_check,
        "f4_source_config": f4_check,
        "rule_gate_carry_forward": carry_forward,
        "core_diff_since_f9": core_diff,
        "protected_references": refs,
        "frozen_opponents": frozen_check,
        "expert_registry_hash_pass": registry_ok,
        "action_observation_schema_pass": action_observation_ok,
        "status": "PASS",
    }
    failures: list[str] = []
    if f11_check["status"] != "PASS":
        failures.append("F11 contract")
    if f10_check["status"] != "PASS":
        failures.append("F10 design contract")
    if f4_check["status"] != "PASS":
        failures.append("F4 source contract")
    if not all(carry_forward.values()):
        failures.append("F9/F10 carry-forward")
    if core_diff:
        failures.append("core code drift")
    if any(item["status"] != "PASS" for item in refs.values()):
        failures.append("protected checkpoint hash")
    if frozen_check.get("status") != "PASS":
        failures.append("frozen opponent registry")
    if not registry_ok:
        failures.append("expert registry hash")
    if not action_observation_ok:
        failures.append("action/observation schema")
    if failures:
        result["status"] = "FAIL"
        result["failures"] = failures
        raise RuntimeError(f"F11 preflight failed: {json.dumps(result, sort_keys=True)}")
    result["failures"] = []
    return result


def _load_frozen_policies(
    root: Path, stage_config: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str], HistoricalPolicyPool]:
    absolute = _absolute_stage_config(root, stage_config)
    pool = HistoricalPolicyPool.from_stage_config(absolute)
    pool.assert_integrity()
    policies = load_model_policies(_pool_payloads(root, pool))
    registry = f4_registry_manifest()
    opponent_hashes = {item.snapshot_id: item.sha256 for item in pool.snapshots}
    for group_name in ("strategic", "expert"):
        group = registry.get(group_name, {})
        if not isinstance(group, Mapping):
            continue
        for item in group.get("bots", []):
            if isinstance(item, Mapping):
                key = "source_sha256" if group_name == "strategic" else "config_hash"
                opponent_hashes[str(item["label"])] = str(item[key])
    return policies, registry, opponent_hashes, pool


def _load_parent_arm(arm: str, parent: Path, config: PPOConfig) -> tuple[Any, Any, dict[str, Any]]:
    """Create a fresh arm from D0, transferring Adam state for compact arms."""

    torch = __import__("torch")
    v2_model = build_policy(config).to(config.device)
    v2_optimizer = torch.optim.Adam(v2_model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(parent, v2_model, v2_optimizer, config)
    if arm == "A_V2":
        return v2_model, v2_optimizer, payload
    candidate_id = {"B_C11": C11_CANDIDATE_ID, "C_C9": C9_CANDIDATE_ID}.get(arm)
    if candidate_id is None:
        raise ValueError(f"unknown F11 arm {arm!r}")
    model = build_compact_policy(config, candidate_id).to(config.device)
    initialize_compact_from_v2(v2_model, model, candidate_id)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    transfer_v2_optimizer_state(v2_optimizer, optimizer, candidate_id)
    return model, optimizer, payload


def _build_model_for_arm(arm: str, config: PPOConfig) -> Any:
    if arm == "A_V2":
        return build_policy(config).to(config.device)
    candidate_id = {"B_C11": C11_CANDIDATE_ID, "C_C9": C9_CANDIDATE_ID}.get(arm)
    if candidate_id is None:
        raise ValueError(f"unknown F11 arm {arm!r}")
    return build_compact_policy(config, candidate_id).to(config.device)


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
    candidate_id = {"B_C11": C11_CANDIDATE_ID, "C_C9": C9_CANDIDATE_ID}.get(arm)
    if candidate_id is None:
        raise ValueError(f"unknown F11 arm {arm!r}")

    def batch_encoder(items: Sequence[Mapping[str, Any]]) -> Any:
        return encode_compact_observations(items, candidate_id, validate=False)

    def validator(observation: Mapping[str, Any]) -> None:
        validate_policy_observation(observation)
        validate_compact_observation_vector(
            encode_compact_observation(observation, candidate_id), candidate_id
        )

    return (
        lambda observation: encode_compact_observation(observation, candidate_id),
        batch_encoder,
        validator,
        f11_arm_manifest()[arm]["input_width"],
        candidate_id,
        "compact-c11" if arm == "B_C11" else "compact-c9",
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
) -> F4PPORollout:
    saved_collector = saved_state.get("collector_state") if saved_state else None
    if saved_collector is not None and not isinstance(saved_collector, Mapping):
        raise RuntimeError("F11 collector recovery state is malformed")
    collector_state = saved_collector if isinstance(saved_collector, Mapping) else None
    scheduler_state = collector_state.get("sample_weighted_scheduler") if collector_state else None
    distribution = collector_state.get("distribution") if collector_state else None
    health = collector_state.get("health") if collector_state else None
    episode_cursor = int(collector_state.get("episode_cursor", 0)) if collector_state else 0
    encoder, batch_encoder, validator, input_width, _candidate_id, _representation = _arm_encoder(
        arm
    )
    compositions = f4_compositions_from_config(stage_config)
    train_namespace = F11_SEED_NAMESPACES["F10_TRAIN_PAIRED"]
    collector = F4PPORollout(
        model,
        config,
        compositions,
        frozen_policies,
        phase=F11_PHASE,
        episode_start=episode_cursor,
        distribution_state=distribution if isinstance(distribution, Mapping) else None,
        health_state=health if isinstance(health, Mapping) else None,
        training_seed_base=int(train_namespace["start"]),
        training_seed_stride=F11_SEED_STRIDE,
        scheduler_state=scheduler_state if isinstance(scheduler_state, Mapping) else None,
        stage_state=collector_state,
        opponent_registry=registry,
        opponent_hashes=dict(opponent_hashes),
        observation_encoder=encoder,
        batch_observation_encoder=batch_encoder,
        observation_validator=validator,
        policy_input_dimension=input_width,
    )
    if collector_state and isinstance(collector_state.get("rng_state"), Mapping):
        restore_f4_rng_state(collector_state["rng_state"], collector.lanes)
    return collector


def _load_checkpoint_runtime(
    path: Path,
    arm: str,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    frozen_policies: Mapping[str, Any],
    registry: Mapping[str, Any],
    opponent_hashes: Mapping[str, str],
) -> tuple[Any, Any, dict[str, Any], dict[str, Any]]:
    torch = __import__("torch")
    model = _build_model_for_arm(arm, config)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(path, model, optimizer, config)
    state = load_stage_f11_state(path, config)
    if state is None:
        raise RuntimeError(f"F11 checkpoint has no recovery state: {path}")
    if state.get("arm") != arm:
        raise RuntimeError(f"F11 checkpoint arm mismatch: {state.get('arm')!r} != {arm!r}")
    collector = _build_collector(
        arm,
        model,
        config,
        stage_config,
        frozen_policies,
        registry,
        opponent_hashes,
        state,
    )
    return model, optimizer, payload, {"state": state, "collector": collector}


def _collector_state(
    collector: F4PPORollout,
    *,
    arm: str,
    global_steps: int,
    update_count: int,
    target: int,
    parent: Path,
    registry: Mapping[str, Any],
) -> dict[str, Any]:
    candidate_id = f11_arm_manifest()[arm]["candidate_id"]
    representation = f11_arm_manifest()[arm]["representation"]
    return {
        "protocol": STAGE_F11_STATE_PROTOCOL,
        "arm": arm,
        "candidate_id": candidate_id,
        "representation": representation,
        "global_env_steps": global_steps,
        "update_count": update_count,
        "target_global_env_steps": target,
        "parent_checkpoint": str(parent),
        "parent_checkpoint_sha256": sha256_file(parent),
        "opponent_registry_hash": registry.get("registry_hash"),
        "train_seed_namespace": "F10_TRAIN_PAIRED",
        "train_seed_stride": F11_SEED_STRIDE,
        "collector_state": collector.state_snapshot(),
    }


def _health_pass(collector: F4PPORollout, update_stats: Mapping[str, float]) -> bool:
    counters = collector.health
    if any(
        int(counters.get(key, 0))
        for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
    ):
        return False
    return all(math.isfinite(float(value)) for value in update_stats.values())


def _nested_tensor_equal(left: Any, right: Any) -> bool:
    torch = __import__("torch")
    if isinstance(left, torch.Tensor) and isinstance(right, torch.Tensor):
        return bool(torch.equal(left.cpu(), right.cpu()))
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return set(left) == set(right) and all(
            _nested_tensor_equal(left[key], right[key]) for key in left
        )
    if (
        isinstance(left, Sequence)
        and isinstance(right, Sequence)
        and not isinstance(left, (str, bytes))
    ):
        return len(left) == len(right) and all(
            _nested_tensor_equal(a, b) for a, b in zip(left, right, strict=True)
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
    """Reload a checkpoint twice and require identical PPO continuation."""

    if segment_steps <= 0 or segment_steps > config.rollout_steps:
        raise ValueError("invalid F11 recovery segment length")

    def continue_once() -> tuple[Any, Any, dict[str, Any], dict[str, Any]]:
        seed_everything(17)
        model, optimizer, _payload, runtime = _load_checkpoint_runtime(
            checkpoint,
            arm,
            config,
            stage_config,
            frozen_policies,
            registry,
            opponent_hashes,
        )
        collector = runtime["collector"]
        updater = PPOUpdater(model, config)
        updater.optimizer = optimizer
        buffer, rollout_stats = collector.collect(steps=segment_steps)
        update_stats = updater.update(buffer)
        return model, optimizer, rollout_stats, update_stats

    first_model, first_optimizer, first_rollout, first_update = continue_once()
    second_model, second_optimizer, second_rollout, second_update = continue_once()
    torch = __import__("torch")
    model_equal = all(
        torch.equal(first_model.state_dict()[key].cpu(), second_model.state_dict()[key].cpu())
        for key in first_model.state_dict()
    )
    optimizer_equal = _nested_tensor_equal(
        first_optimizer.state_dict(), second_optimizer.state_dict()
    )
    metric_keys = ("episodes_completed", "mean_episode_return", "mean_episode_length")
    rollout_equal = all(
        math.isclose(float(first_rollout[key]), float(second_rollout[key]), abs_tol=1e-10)
        for key in metric_keys
    )
    update_equal = all(
        math.isclose(float(first_update[key]), float(second_update[key]), abs_tol=1e-9)
        for key in first_update
    )
    result = {
        "status": "PASS"
        if model_equal and optimizer_equal and rollout_equal and update_equal
        else "FAIL",
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "arm": arm,
        "segment_steps_per_lane": segment_steps,
        "recovery_seed_namespace": "F10_RECOVERY",
        "model_equal": model_equal,
        "optimizer_equal": optimizer_equal,
        "rollout_metrics_equal": rollout_equal,
        "update_metrics_equal": update_equal,
        "first_update": first_update,
        "second_update": second_update,
    }
    if result["status"] != "PASS":
        raise RuntimeError(f"F11 recovery check failed: {result}")
    return result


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
    run_dir = (
        run_root
        / {
            "A_V2": "arm_a_v2",
            "B_C11": "arm_b_c11",
            "C_C9": "arm_c_c9",
        }[arm]
    )
    _assert_writable(run_dir)
    for name in ("checkpoints", "train", "sample_accounting", "recovery", "determinism"):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    stage_config = _absolute_stage_config(root, source_config)
    frozen_policies, registry, opponent_hashes, pool = _load_frozen_policies(root, source_config)
    parent = _absolute_path(root, str(source_config["starting_champion"]["checkpoint"]))
    if resume_path is None:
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
    )
    updater = PPOUpdater(model, config)
    updater.optimizer = optimizer
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    target = global_steps + requested_steps
    if global_steps != F11_PARENT_GLOBAL_STEP and resume_path is None:
        raise RuntimeError("F11 fresh arm did not start from D0 at 1,300,000")
    if target > F11_ABSOLUTE_CAP:
        raise RuntimeError("F11 target exceeds the 1,400,000 absolute cap")
    if target <= global_steps:
        raise RuntimeError("F11 requested training interval is empty")
    if (target - global_steps) % config.num_envs != 0:
        raise RuntimeError("F11 target must be divisible by num_envs")

    write_json(run_dir / "stage_f11_contract.json", dict(contract))
    write_json(
        run_dir / "preflight.json",
        dict(preflight),
    )
    write_json(
        run_dir / "manifest.json",
        {
            "protocol": STAGE_F11_PROTOCOL,
            "phase": F11_PHASE,
            "arm": arm,
            **f11_arm_manifest()[arm],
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
            "official_parent": {"step": F11_PARENT_GLOBAL_STEP, "sha256": F11_PARENT_SHA256},
            "opponent_registry": registry,
            "historical_pool": pool.to_dict(),
            "opponent_hashes": dict(opponent_hashes),
            "curriculum": collector.sample_scheduler.sequence_manifest(),
            "reward": F11_REWARD_TYPE,
            "hidden_dims": [128, 128],
            "training_seed": {
                "namespace": "F10_TRAIN_PAIRED",
                "base": F11_SEED_NAMESPACES["F10_TRAIN_PAIRED"]["start"],
                "stride": F11_SEED_STRIDE,
            },
            "paired_schedule": True,
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
        },
    )
    write_json(
        run_dir / "seed_manifest.json",
        {
            "protocol": "stage_f11_seed_manifest_v1",
            "arm": arm,
            "seed_namespaces": {key: dict(value) for key, value in F11_SEED_NAMESPACES.items()},
            "training_seed_namespace": "F10_TRAIN_PAIRED",
            "training_seed_base": F11_SEED_NAMESPACES["F10_TRAIN_PAIRED"]["start"],
            "training_seed_stride": F11_SEED_STRIDE,
            "learner_seat_formula": "episode_id_mod_4",
        },
    )

    prefix = {"A_V2": "A", "B_C11": "B_C11", "C_C9": "C_C9"}[arm]
    checkpoint_targets = sorted(
        {step for step in F11_MILESTONES if global_steps < step <= target} | {target}
    )
    next_target = checkpoint_targets[0]
    latest_path = run_dir / "checkpoints" / "latest.pt"
    recovery_result: dict[str, Any] | None = None
    print(
        f"F11 {arm} {'SMOKE' if smoke else 'FORMAL'} run={run_dir} "
        f"start={global_steps} target={target}",
        flush=True,
    )
    while global_steps < target:
        boundary = min(target, next_target)
        remaining = boundary - global_steps
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        if rollout_steps <= 0:
            raise RuntimeError("F11 could not form an exact rollout at a checkpoint boundary")
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        update_stats = updater.update(buffer)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        if not _health_pass(collector, update_stats):
            raise RuntimeError("F11 immediate health STOP")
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
                "env_steps": global_steps - F11_PARENT_GLOBAL_STEP,
                "episodes_started": collector.episodes_started,
                "episodes_completed": collector.episodes_completed,
                "scheduler": collector.sample_scheduler.state_snapshot(),
                "distribution": collector.distribution_snapshot(),
                "sample_shares": shares,
                "health": dict(collector.health),
                "learner_seat_formula": "episode_id_mod_4",
                "role_and_end_reason": "not separately exposed by the locked F4 rollout adapter",
            },
        )
        print(json.dumps(row, sort_keys=True), flush=True)

        state = _collector_state(
            collector,
            arm=arm,
            global_steps=global_steps,
            update_count=update_count,
            target=target,
            parent=parent,
            registry=registry,
        )
        save_stage_f11_checkpoint(
            latest_path,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f11_state=state,
        )
        if recovery_result is None and smoke and arm in {"B_C11", "C_C9"}:
            recovery_probe = run_dir / "recovery" / "smoke_probe.pt"
            save_stage_f11_checkpoint(
                recovery_probe,
                model,
                updater.optimizer,
                config,
                global_env_steps=global_steps,
                update_count=update_count,
                seed=config.seed,
                episode_cursor=collector.next_episode_id,
                stage_f11_state=state,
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
            save_stage_f11_checkpoint(
                fixed_path,
                model,
                updater.optimizer,
                config,
                global_env_steps=global_steps,
                update_count=update_count,
                seed=config.seed,
                episode_cursor=collector.next_episode_id,
                stage_f11_state=state,
            )
            write_json(
                run_dir / "sample_accounting" / f"{prefix}_step_{global_steps:09d}.json",
                {
                    "global_step": global_steps,
                    "ppo_updates": update_count,
                    "scheduler": collector.sample_scheduler.state_snapshot(),
                    "distribution": collector.distribution_snapshot(),
                    "sample_shares": shares,
                    "health": dict(collector.health),
                },
            )
            remaining_targets = [step for step in checkpoint_targets if step > global_steps]
            if remaining_targets:
                next_target = remaining_targets[0]

    final_state = _collector_state(
        collector,
        arm=arm,
        global_steps=global_steps,
        update_count=update_count,
        target=target,
        parent=parent,
        registry=registry,
    )
    final_checkpoint = run_dir / "checkpoints" / f"{prefix}_step_{global_steps:09d}.pt"
    if not final_checkpoint.is_file():
        save_stage_f11_checkpoint(
            final_checkpoint,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f11_state=final_state,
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
        "protocol": "stage_f11_training_summary_v1",
        "arm": arm,
        **f11_arm_manifest()[arm],
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": global_steps - int(payload["global_env_steps"]),
        "ppo_updates": update_count - int(payload["update_count"]),
        "total_update_count": update_count,
        "final_checkpoint": checkpoint_identity_f11(final_checkpoint, config),
        "latest_checkpoint": checkpoint_identity_f11(latest_path, config),
        "milestone_checkpoints": [
            checkpoint_identity_f11(
                run_dir / "checkpoints" / f"{prefix}_step_{step:09d}.pt", config
            )
            for step in F11_MILESTONES
            if (run_dir / "checkpoints" / f"{prefix}_step_{step:09d}.pt").is_file()
        ],
        "health": dict(collector.health),
        "sample_shares": collector.sample_scheduler.sample_shares(),
        "sample_accounting": collector.distribution_snapshot(),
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
    parser.add_argument("--arm", choices=("all", "A_V2", "B_C11", "C_C9"), default="all")
    parser.add_argument("--mode", choices=("smoke", "formal"), default="smoke")
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source_config = _load_json(_absolute_path(root, args.config))
    contract = make_f11_contract()
    preflight = _preflight(root, source_config)
    _assert_no_external_python()
    config = _load_ppo_config(_absolute_path(root, str(source_config["base_config"])))
    configure_torch_threads(config.torch_num_threads)
    if config.reward_type != F11_REWARD_TYPE or config.hidden_dims != (128, 128):
        raise RuntimeError("F11 reward/network contract mismatch")
    seed_everything(config.seed)
    run_root = _absolute_path(root, args.run_dir)
    _assert_writable(run_root)
    lock_path = run_root / "active_training.lock"
    _write_lock(lock_path)
    try:
        write_json(
            run_root / "manifest.json",
            {
                "protocol": STAGE_F11_PROTOCOL,
                "contract": contract,
                "preflight": preflight,
                "mode": args.mode,
                "run_root": str(run_root),
            },
        )
        arms = F11_ARMS if args.arm == "all" else (args.arm,)
        if args.resume is not None and len(arms) != 1:
            raise RuntimeError("F11 --resume requires exactly one --arm")
        requested_steps = (
            int(args.additional_steps)
            if args.additional_steps is not None
            else F11_SMOKE_STEPS
            if args.mode == "smoke"
            else F11_ADDITIONAL_ENV_STEPS
        )
        if requested_steps <= 0:
            raise ValueError("F11 requested steps must be positive")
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
