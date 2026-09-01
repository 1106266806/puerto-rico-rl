"""Run the controlled Stage F.7 V2-versus-V3 PPO ablation."""

from __future__ import annotations

import argparse
import csv
import json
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
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION, validate_policy_observation
from puerto_rico.rl.observation_v3_candidate import (
    V3_CANDIDATE_ID,
    encode_candidate_observation,
    encode_candidate_observations,
    validate_candidate_input,
)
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
    restore_f4_rng_state,
)
from puerto_rico.rl.stage_f7 import (
    F7_ABSOLUTE_CAP,
    F7_ADDITIONAL_STEPS,
    F7_ARM_V2,
    F7_ARM_V3,
    F7_ARMS,
    F7_MILESTONE_STEPS,
    F7_PHASE,
    STAGE_F7_PROTOCOL,
    STAGE_F7_STATE_PROTOCOL,
    build_v3_policy,
    checkpoint_identity_f7,
    f7_registry_manifest,
    load_d0_into_arms,
    load_stage_f7_state,
    make_f7_contract,
    save_stage_f7_checkpoint,
    validate_f7_contract,
    verify_f7_frozen_opponents,
)

RUN_ROOT = Path("runs/ppo_baseline/stage_f7_v2_v3_ablation")
BASE_CONFIG = Path("configs/ppo_stage_f4_targeted_mixed_table.json")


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


def _absolute_pool_config(root: Path, stage_config: Mapping[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(stage_config))
    result["base_config"] = str(_absolute_path(root, str(stage_config["base_config"])))
    result["starting_champion"]["checkpoint"] = str(
        _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    )
    for candidate in result["frozen_candidates"]:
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


def _write_lock(path: Path) -> None:
    if path.exists():
        try:
            previous = _load_json(path)
            pid = int(previous.get("pid", -1))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            pid = -1
        if pid > 0:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                pass
            except PermissionError as error:
                raise RuntimeError(f"F7 training lock is held by PID {pid}") from error
            else:
                raise RuntimeError(f"F7 training is already running with PID {pid}")
        path.unlink()
    write_json(path, {"pid": os.getpid(), "started_at": time.time(), "phase": F7_PHASE})


def _remove_lock(path: Path) -> None:
    try:
        payload = _load_json(path)
        if int(payload.get("pid", -1)) == os.getpid():
            path.unlink()
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return


def _assert_writable(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / ".write_probe"
    try:
        probe.write_text("stage_f7", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise RuntimeError(f"F7 run directory is not writable: {directory}") from error


def _assert_no_external_python() -> None:
    """Refuse to start PPO when an unclassified Python process is active."""

    current = os.getpid()
    if os.name == "nt":
        command = ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/NH"]
        output = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT)
        pids = []
        for line in output.splitlines():
            fields = [item.strip('"') for item in line.split('","')]
            if len(fields) >= 2 and fields[0].lower() == "python.exe":
                try:
                    pids.append(int(fields[1]))
                except ValueError:
                    continue
    else:
        output = subprocess.check_output(["ps", "-eo", "pid=,comm="], text=True)
        pids = [
            int(fields[0])
            for line in output.splitlines()
            if (fields := line.split()) and len(fields) >= 2 and fields[1] == "python"
        ]
    external = sorted(pid for pid in pids if pid != current)
    if external:
        raise RuntimeError(
            "F7 STOP: external Python process is active; inspect/stop it before PPO: "
            f"{external}"
        )


def _f7_batch_encoder(items: Sequence[Mapping[str, Any]]) -> Any:
    return encode_candidate_observations(items, validate=False)


def _load_frozen_policies(
    root: Path, stage_config: Mapping[str, Any]
) -> tuple[Any, dict[str, Any], dict[str, str]]:
    pool_config = _absolute_pool_config(root, stage_config)
    pool = HistoricalPolicyPool.from_stage_config(pool_config)
    pool.assert_integrity()
    frozen_policies = load_model_policies(_pool_payloads(root, pool))
    registry = f7_registry_manifest()
    opponent_hashes = {item.snapshot_id: item.sha256 for item in pool.snapshots}
    expert = registry.get("expert", {})
    if isinstance(expert, Mapping):
        for item in expert.get("bots", []):
            if isinstance(item, Mapping):
                opponent_hashes[str(item["label"])] = str(item["config_hash"])
    strategic = registry.get("strategic", {})
    if isinstance(strategic, Mapping):
        for item in strategic.get("bots", []):
            if isinstance(item, Mapping):
                opponent_hashes[str(item["label"])] = str(item["source_sha256"])
    return frozen_policies, registry, opponent_hashes


def _new_arm_state(
    arm: str,
    root: Path,
    stage_config: Mapping[str, Any],
    config: PPOConfig,
    resume_path: Path | None,
) -> tuple[Any, Any, dict[str, Any], dict[str, Any] | None]:
    parent = _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    import torch

    if resume_path is None:
        v2_model, v2_optimizer, v3_model, v3_optimizer, payload = load_d0_into_arms(
            parent, config
        )
        return (
            (v2_model, v2_optimizer) if arm == F7_ARM_V2 else (v3_model, v3_optimizer),
            payload,
            {
                "global_env_steps": int(payload["global_env_steps"]),
                "update_count": int(payload["update_count"]),
            },
            None,
        )

    model = build_policy(config) if arm == F7_ARM_V2 else build_v3_policy(config)
    model = model.to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(resume_path, model, optimizer, config)
    state = load_stage_f7_state(resume_path, config)
    if state is None:
        raise RuntimeError("F7 resume checkpoint has no recovery envelope")
    if state.get("arm") != arm:
        raise RuntimeError(f"F7 resume arm mismatch: {state.get('arm')!r} != {arm!r}")
    if arm == F7_ARM_V3 and state.get("candidate_id") != V3_CANDIDATE_ID:
        raise RuntimeError("F7 V3 resume candidate id mismatch")
    return (
        (model, optimizer),
        payload,
        {
            "global_env_steps": int(payload["global_env_steps"]),
            "update_count": int(payload["update_count"]),
        },
        state,
    )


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
    return {
        "protocol": STAGE_F7_STATE_PROTOCOL,
        "arm": arm,
        "candidate_id": V3_CANDIDATE_ID if arm == F7_ARM_V3 else None,
        "representation": "v3" if arm == F7_ARM_V3 else "v2",
        "global_env_steps": global_steps,
        "update_count": update_count,
        "target_global_env_steps": target,
        "parent_checkpoint": str(parent),
        "parent_checkpoint_sha256": sha256_file(parent),
        "opponent_registry_hash": registry.get("registry_hash"),
        "collector_state": collector.state_snapshot(),
    }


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
    collector_state = saved_state.get("collector_state") if saved_state else None
    if collector_state is not None and not isinstance(collector_state, Mapping):
        raise RuntimeError("F7 collector recovery state is malformed")
    saved_collector = collector_state if isinstance(collector_state, Mapping) else None
    scheduler_state = saved_collector.get("sample_weighted_scheduler") if saved_collector else None
    distribution = saved_collector.get("distribution") if saved_collector else None
    health = saved_collector.get("health") if saved_collector else None
    episode_cursor = int(saved_collector.get("episode_cursor", 0)) if saved_collector else 0
    compositions = f4_compositions_from_config(stage_config)
    if arm == F7_ARM_V3:
        encoder = encode_candidate_observation
        batch_encoder = _f7_batch_encoder
        validator = validate_candidate_input
        input_dimension = 464
    else:
        encoder = encode_policy_observation
        batch_encoder = None
        validator = validate_policy_observation
        input_dimension = 447
    collector = F4PPORollout(
        model,
        config,
        compositions,
        frozen_policies,
        phase=F7_PHASE,
        episode_start=episode_cursor,
        distribution_state=distribution if isinstance(distribution, Mapping) else None,
        health_state=health if isinstance(health, Mapping) else None,
        training_seed_base=int(
            stage_config["training_seed_v3" if arm == F7_ARM_V3 else "training_seed_v2"]["base"]
        ),
        training_seed_stride=int(
            stage_config["training_seed_v3" if arm == F7_ARM_V3 else "training_seed_v2"]["stride"]
        ),
        scheduler_state=scheduler_state if isinstance(scheduler_state, Mapping) else None,
        stage_state=saved_collector,
        opponent_registry=registry,
        opponent_hashes=dict(opponent_hashes),
        observation_encoder=encoder,
        batch_observation_encoder=batch_encoder,
        observation_validator=validator,
        policy_input_dimension=input_dimension,
    )
    if saved_collector and isinstance(saved_collector.get("rng_state"), Mapping):
        restore_f4_rng_state(saved_collector["rng_state"], collector.lanes)
    return collector


def _arm_prefix(arm: str) -> str:
    return "V2" if arm == F7_ARM_V2 else "V3"


def _train_arm(
    arm: str,
    *,
    root: Path,
    stage_config: Mapping[str, Any],
    contract: Mapping[str, Any],
    config: PPOConfig,
    run_root: Path,
    resume_path: Path | None,
    additional_steps: int | None,
    smoke: bool,
) -> dict[str, Any]:
    run_dir = run_root / ("v2" if arm == F7_ARM_V2 else "v3")
    _assert_writable(run_dir)
    model_and_optimizer, payload, counters, saved_state = _new_arm_state(
        arm, root, stage_config, config, resume_path
    )
    model, optimizer = model_and_optimizer
    frozen_policies, registry, opponent_hashes = _load_frozen_policies(root, stage_config)
    collector = _build_collector(
        arm,
        model,
        config,
        contract,
        frozen_policies,
        registry,
        opponent_hashes,
        saved_state,
    )
    updater = PPOUpdater(model, config)
    # The optimizer is loaded/transferred before this function; replacing the
    # PPO updater's freshly created Adam object is intentional and explicit.
    updater.optimizer = optimizer
    parent = _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    global_steps = int(counters["global_env_steps"])
    update_count = int(counters["update_count"])
    requested_steps = (
        int(additional_steps)
        if additional_steps is not None
        else 4_096
        if smoke
        else F7_ADDITIONAL_STEPS
    )
    target = global_steps + requested_steps
    if target > F7_ABSOLUTE_CAP:
        raise RuntimeError("F7 target exceeds the 1,400,000 absolute cap")
    if target <= global_steps:
        return {"status": "ALREADY_COMPLETE", "arm": arm, "global_step": global_steps}
    if (target - global_steps) % config.num_envs != 0:
        raise RuntimeError("F7 target must be divisible by num_envs")

    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    for name in ("train", "sample_accounting", "recovery", "determinism", "milestone_eval"):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    write_json(run_dir / "stage_f7_contract.json", contract)
    write_json(
        run_dir / "manifest.json",
        {
            "protocol": STAGE_F7_PROTOCOL,
            "phase": F7_PHASE,
            "arm": arm,
            "representation": "v3" if arm == F7_ARM_V3 else "v2",
            "candidate_id": V3_CANDIDATE_ID if arm == F7_ARM_V3 else None,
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
            "official_parent": {
                "step": 1_300_000,
                "sha256": contract["starting_champion"]["sha256"],
            },
            "opponent_registry": registry,
            "opponent_hashes": dict(opponent_hashes),
            "curriculum": collector.sample_scheduler.sequence_manifest(),
            "reward": "terminal_rank",
            "hidden_dims": [128, 128],
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
        },
    )
    write_json(
        run_dir / "seed_manifest.json",
        {
            "protocol": "stage_f7_seed_manifest_v1",
            "arm": arm,
            "seed_namespaces": contract["seed_namespaces"],
            "training_seed": contract[
                "training_seed_v3" if arm == F7_ARM_V3 else "training_seed_v2"
            ],
        },
    )

    prefix = _arm_prefix(arm)
    checkpoint_targets = sorted(
        {step for step in F7_MILESTONE_STEPS if global_steps < step <= target} | {target}
    )
    next_target = checkpoint_targets[0]
    latest_path = run_dir / "checkpoints" / "latest.pt"
    print(f"F7 {arm} run={run_dir} start={global_steps} target={target}", flush=True)
    while global_steps < target:
        boundary = min(target, next_target)
        remaining = boundary - global_steps
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        update_stats = updater.update(buffer)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        health = collector.health
        if any(
            int(health.get(key, 0))
            for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
        ):
            raise RuntimeError("F7 immediate health STOP")
        shares = collector.sample_scheduler.sample_shares()
        row = {
            "global_env_steps": global_steps,
            "ppo_update": update_count,
            "rollout_steps_per_lane": rollout_steps,
            "episodes_completed": rollout_stats["episodes_completed"],
            "mean_episode_return": rollout_stats["mean_episode_return"],
            "mean_episode_length": rollout_stats["mean_episode_length"],
            **update_stats,
            "env_steps_per_second": rollout_stats["env_steps_per_second"],
            "training_samples": sum(collector.sample_scheduler.bucket_sample_counts.values()),
            **{f"{bucket}_share": shares[bucket] for bucket in shares},
            **{f"health_{key}": value for key, value in health.items()},
        }
        _append_csv(run_dir / "train" / "metrics.csv", row)
        write_json(
            run_dir / "train" / "sample_weighted_scheduler.json",
            collector.sample_scheduler.state_snapshot(),
        )
        write_json(run_dir / "train" / "health.json", dict(health))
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
        fixed_path = run_dir / "checkpoints" / f"{prefix}_step_{global_steps:09d}.pt"
        save_stage_f7_checkpoint(
            fixed_path,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f7_state=state,
        )
        save_stage_f7_checkpoint(
            latest_path,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f7_state=state,
        )
        if global_steps >= next_target:
            write_json(
                run_dir / "sample_accounting" / f"{prefix}_step_{global_steps:09d}.json",
                {
                    "global_step": global_steps,
                    "scheduler": collector.sample_scheduler.state_snapshot(),
                    "sample_shares": shares,
                    "health": dict(health),
                },
            )
            remaining_targets = [step for step in checkpoint_targets if step > global_steps]
            if remaining_targets:
                next_target = remaining_targets[0]

    summary = {
        "protocol": "stage_f7_training_summary_v1",
        "arm": arm,
        "candidate_id": V3_CANDIDATE_ID if arm == F7_ARM_V3 else None,
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": global_steps - int(payload["global_env_steps"]),
        "latest_checkpoint": checkpoint_identity_f7(latest_path, config),
        "health": dict(collector.health),
        "sample_shares": collector.sample_scheduler.sample_shares(),
        "scheduler": collector.sample_scheduler.state_snapshot(),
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
    parser.add_argument("--arm", choices=("v2", "v3", "both"), default="both")
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    f4_config = _load_json(_absolute_path(root, args.config))
    contract = make_f7_contract(f4_config)
    validation = validate_f7_contract(contract)
    if validation["status"] != "PASS":
        raise RuntimeError(f"F7 contract failed: {validation}")
    if args.dry_run:
        output = _absolute_path(root, args.run_dir) / "dry_run"
        write_json(output / "contract_validation.json", validation)
        print(json.dumps(validation, sort_keys=True))
        return 0

    _assert_no_external_python()
    frozen_check = verify_f7_frozen_opponents(contract, root)
    if frozen_check["status"] != "PASS":
        raise RuntimeError(f"F7 frozen-opponent preflight failed: {frozen_check}")
    parent = _absolute_path(root, str(contract["starting_champion"]["checkpoint"]))
    if sha256_file(parent) != str(contract["starting_champion"]["sha256"]).upper():
        raise RuntimeError("F7 official parent checkpoint changed; STOP")
    if ActionCodec.schema_version != 3 or OBSERVATION_SCHEMA_VERSION != 2:
        raise RuntimeError("F7 formal action/observation schema changed")

    config = _load_ppo_config(_absolute_path(root, str(f4_config["base_config"])))
    if config.reward_type != "terminal_rank" or config.hidden_dims != (128, 128):
        raise RuntimeError("F7 reward/network contract mismatch")
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    run_root = _absolute_path(root, args.run_dir)
    lock_path = run_root / "active_training.lock"
    _write_lock(lock_path)
    try:
        write_json(
            run_root / "manifest.json",
            {"protocol": STAGE_F7_PROTOCOL, "contract": contract, "preflight": frozen_check},
        )
        arms = F7_ARMS if args.arm == "both" else (F7_ARM_V2 if args.arm == "v2" else F7_ARM_V3,)
        for arm in arms:
            _train_arm(
                arm,
                root=root,
                stage_config=contract,
                contract=contract,
                config=config,
                run_root=run_root,
                resume_path=args.resume if len(arms) == 1 else None,
                additional_steps=args.additional_steps,
                smoke=args.smoke,
            )
    finally:
        _remove_lock(lock_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
