"""Train one PPO learner with a bounded frozen-policy Stage E curriculum."""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import time
from pathlib import Path
from typing import Any, cast

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    current_git_commit,
    git_worktree_dirty,
    load_checkpoint,
    seed_everything,
    write_json,
)
from puerto_rico.rl.stage_e import (
    HistoricalPolicyPool,
    LimitedSelfPlayPPORollout,
    OpponentComposition,
    StageEToken,
    load_stage_e_state,
    save_stage_e_checkpoint,
    sha256_file,
)


def _load_ppo_config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_e_limited_self_play_v1":
        raise ValueError("unsupported Stage E configuration protocol")
    return payload


def _composition(value: str) -> OpponentComposition:
    tokens = tuple(cast(StageEToken, item) for item in value.split("+") if item)
    return OpponentComposition(tokens)


def _append_csv(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def _finite_health(update_stats: dict[str, float]) -> tuple[int, int]:
    return (
        int(sum(math.isnan(value) for value in update_stats.values())),
        int(sum(math.isinf(value) for value in update_stats.values())),
    )


def _stage_state(
    *,
    phase: str,
    phase_start_global_steps: int,
    target_global_steps: int,
    global_steps: int,
    update_count: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
) -> dict[str, Any]:
    return {
        "protocol": "stage_e_checkpoint_state_v1",
        "phase": phase,
        "phase_start_global_steps": phase_start_global_steps,
        "target_global_steps": target_global_steps,
        "global_env_steps": global_steps,
        "update_count": update_count,
        "historical_pool": pool.to_dict(),
        "curriculum": collector.state_snapshot(),
    }


def _write_pause_state(
    path: Path,
    *,
    phase: str,
    run_dir: Path,
    checkpoint: Path,
    global_steps: int,
    update_count: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
    target_global_steps: int,
) -> None:
    payload = {
        "protocol": "ppo_stage_e_pause_state_v1",
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "status": "TRAINING",
        "current_phase": phase,
        "run_dir": str(run_dir),
        "latest_safe_checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "global_step": global_steps,
        "update_count": update_count,
        "episode_cursor": collector.next_episode_id,
        "target_global_step": target_global_steps,
        "pool_state": str(run_dir / "historical_pool.json"),
        "historical_pool": pool.to_dict(),
        "next_curriculum_state": collector.state_snapshot(),
        "last_completed_evaluation": None,
        "continue_command": (
            f"python scripts/resume_stage_e.py --pause-state {path}"
        ),
    }
    write_json(path, payload)


def _save_checkpoint_bundle(
    *,
    checkpoint: Path,
    model: Any,
    updater: PPOUpdater,
    config: PPOConfig,
    global_steps: int,
    update_count: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
    phase: str,
    phase_start_global_steps: int,
    target_global_steps: int,
    run_dir: Path,
) -> None:
    state = _stage_state(
        phase=phase,
        phase_start_global_steps=phase_start_global_steps,
        target_global_steps=target_global_steps,
        global_steps=global_steps,
        update_count=update_count,
        pool=pool,
        collector=collector,
    )
    save_stage_e_checkpoint(
        checkpoint,
        model,
        updater.optimizer,
        config,
        global_steps,
        update_count,
        config.seed,
        collector.next_episode_id,
        state,
    )
    sidecar = checkpoint.with_suffix(".json")
    write_json(
        sidecar,
        {
            "phase": phase,
            "global_env_steps": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256_file(checkpoint),
            "health": dict(collector.health),
            "opponent_distribution": collector.distribution_snapshot(),
            "historical_pool": pool.to_dict(),
            "stage_e_state": state,
        },
    )
    _write_pause_state(
        run_dir.parent / "pause_state.json",
        phase=phase,
        run_dir=run_dir,
        checkpoint=checkpoint,
        global_steps=global_steps,
        update_count=update_count,
        pool=pool,
        collector=collector,
        target_global_steps=target_global_steps,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--phase", choices=("e1", "e2", "e3"), required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--pool-state", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    stage_config = _load_stage_config(args.stage_config)
    config = _load_ppo_config(Path(str(stage_config["base_config"])))
    if config.reward_type != "terminal_rank" or config.hidden_dims != (128, 128):
        raise ValueError("Stage E requires the frozen terminal-rank 128-128 PPO config")
    if args.seed is not None and args.seed != config.seed:
        raise ValueError("Stage E cannot change the frozen PPO training seed")
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)

    phase_payload = stage_config["phases"][args.phase]
    compositions = tuple(
        _composition(str(item)) for item in phase_payload["opponent_compositions"]
    )
    resume_path = args.resume or Path(str(stage_config["starting_champion"]["checkpoint"]))
    if not resume_path.exists():
        raise FileNotFoundError(f"Stage E resume checkpoint does not exist: {resume_path}")
    if args.phase == "e1" and args.resume is None:
        actual = sha256_file(resume_path)
        expected = str(stage_config["starting_champion"]["sha256"]).upper()
        if actual != expected:
            raise ValueError(f"Stage E starting checkpoint SHA-256 mismatch: {actual}")

    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(resume_path, model, updater.optimizer, config)
    saved_state = load_stage_e_state(resume_path, config)
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    saved_curriculum = (
        saved_state.get("curriculum") if isinstance(saved_state, dict) else None
    )
    episode_cursor = int(payload.get("episode_cursor", 0))
    if isinstance(saved_curriculum, dict):
        episode_cursor = int(saved_curriculum.get("next_episode_id", episode_cursor))

    if args.pool_state is not None:
        pool = HistoricalPolicyPool.load(args.pool_state)
    elif isinstance(saved_state, dict) and isinstance(saved_state.get("historical_pool"), dict):
        pool = HistoricalPolicyPool.from_dict(saved_state["historical_pool"])
    else:
        pool = HistoricalPolicyPool.from_stage_config(stage_config)
    pool.assert_integrity()
    required_ids = {
        token
        for composition in compositions
        for token in composition.tokens
        if token not in {"R", "S"}
    }
    missing = sorted(required_ids - set(pool.snapshot_ids))
    if missing:
        raise ValueError(f"Stage E pool is missing phase {args.phase} policies: {missing}")

    phase_start_global_steps = global_steps
    target_global_steps: int
    if isinstance(saved_state, dict) and saved_state.get("phase") == args.phase:
        phase_start_global_steps = int(
            saved_state.get("phase_start_global_steps", global_steps)
        )
        saved_target = int(saved_state.get("target_global_steps", global_steps))
        if args.additional_steps is None and saved_target > global_steps:
            target_global_steps = saved_target
        else:
            target_global_steps = global_steps + int(
                phase_payload["additional_steps"]
                if args.additional_steps is None
                else args.additional_steps
            )
    else:
        target_global_steps = global_steps + int(
            phase_payload["additional_steps"]
            if args.additional_steps is None
            else args.additional_steps
        )
    additional_steps = target_global_steps - global_steps
    if additional_steps <= 0 or additional_steps % config.num_envs != 0:
        raise ValueError("Stage E additional steps must be positive and divisible by num_envs")
    if additional_steps > int(phase_payload["additional_steps"]):
        raise ValueError("Stage E run exceeds the configured phase budget")

    configured_milestones = tuple(int(item) for item in phase_payload["milestones"])
    checkpoint_steps = {
        phase_start_global_steps + offset
        for offset in configured_milestones
        if global_steps < phase_start_global_steps + offset <= target_global_steps
    }
    checkpoint_steps.add(target_global_steps)
    checkpoint_steps = {item for item in checkpoint_steps if item > global_steps}
    if not checkpoint_steps:
        raise RuntimeError("Stage E produced no checkpoint boundary")

    distribution_state: dict[str, Any] | None = None
    health_state: dict[str, int] | None = None
    if isinstance(saved_state, dict) and saved_state.get("phase") == args.phase:
        if isinstance(saved_curriculum, dict):
            raw_distribution = saved_curriculum.get("distribution")
            raw_health = saved_curriculum.get("health")
            if isinstance(raw_distribution, dict):
                distribution_state = raw_distribution
            if isinstance(raw_health, dict):
                health_state = {key: int(value) for key, value in raw_health.items()}

    frozen_policies = load_model_policies(pool.candidate_payloads())
    collector = LimitedSelfPlayPPORollout(
        model,
        config,
        args.phase,
        compositions,
        frozen_policies,
        episode_start=episode_cursor,
        distribution_state=distribution_state,
        health_state=health_state,
        training_seed_base=int(stage_config["training_seeds"]["base"]),
        training_seed_stride=int(stage_config["training_seeds"]["stride"]),
    )
    run_dir = args.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    pool.save(run_dir / "historical_pool.json")
    write_json(run_dir / "config.json", config.to_dict())
    write_json(run_dir / "stage_e_config.json", stage_config)
    write_json(
        run_dir / "metadata.json",
        {
            "phase": args.phase,
            "python": platform.python_version(),
            "pytorch": __import__("torch").__version__,
            "device": str(config.device),
            "torch_num_threads": config.torch_num_threads,
            "cuda_available": bool(__import__("torch").cuda.is_available()),
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
            "starting_checkpoint": str(resume_path),
            "starting_checkpoint_sha256": sha256_file(resume_path),
            "starting_global_env_steps": global_steps,
            "starting_update_count": update_count,
            "target_global_env_steps": target_global_steps,
            "episode_cursor": episode_cursor,
            "action_schema_version": 3,
            "observation_schema_version": 2,
            "ruleset_version": "basic-4p-v1",
            "reward_type": config.reward_type,
            "opponent_compositions": [item.name for item in compositions],
            "training_seed_namespace": stage_config["training_seeds"],
            "historical_pool_ids": list(pool.snapshot_ids),
        },
    )

    next_checkpoint = min(checkpoint_steps)
    print(
        f"Stage E phase={args.phase} run={run_dir} start={global_steps} "
        f"target={target_global_steps} compositions={[item.name for item in compositions]} "
        f"pool={list(pool.snapshot_ids)}"
    )
    while global_steps < target_global_steps:
        boundary = min(target_global_steps, next_checkpoint)
        remaining = boundary - global_steps
        if remaining <= 0 or remaining % config.num_envs != 0:
            raise RuntimeError("Stage E checkpoint boundary is not lane-divisible")
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        started = time.perf_counter()
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        update_stats = updater.update(buffer)
        elapsed = max(time.perf_counter() - started, 1e-9)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        nan_count, inf_count = _finite_health(update_stats)
        collector.health["nan_count"] += nan_count
        collector.health["inf_count"] += inf_count
        health = dict(collector.health)
        row = {
            "phase": args.phase,
            "global_env_steps": global_steps,
            "ppo_update": update_count,
            "rollout_steps_per_lane": rollout_steps,
            "episodes_completed": rollout_stats["episodes_completed"],
            "mean_episode_return": rollout_stats["mean_episode_return"],
            "mean_episode_length": rollout_stats["mean_episode_length"],
            **update_stats,
            "samples_per_second": rollout_steps * config.num_envs / elapsed,
            "env_steps_per_second": rollout_stats["env_steps_per_second"],
            "nan_count": health["nan_count"],
            "inf_count": health["inf_count"],
            "illegal_actions": health["illegal_actions"],
            "empty_mask_failures": health["empty_mask_failures"],
            "training_samples": rollout_stats["opponent_distribution"]["total_samples"],
        }
        _append_csv(run_dir / "metrics.csv", row)
        write_json(run_dir / "opponent_distribution.json", collector.distribution_snapshot())
        write_json(run_dir / "health.json", health)
        print(json.dumps(row, sort_keys=True))
        if global_steps >= next_checkpoint:
            checkpoint = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
            _save_checkpoint_bundle(
                checkpoint=checkpoint,
                model=model,
                updater=updater,
                config=config,
                global_steps=global_steps,
                update_count=update_count,
                pool=pool,
                collector=collector,
                phase=args.phase,
                phase_start_global_steps=phase_start_global_steps,
                target_global_steps=target_global_steps,
                run_dir=run_dir,
            )
            _save_checkpoint_bundle(
                checkpoint=run_dir / "checkpoints" / "latest.pt",
                model=model,
                updater=updater,
                config=config,
                global_steps=global_steps,
                update_count=update_count,
                pool=pool,
                collector=collector,
                phase=args.phase,
                phase_start_global_steps=phase_start_global_steps,
                target_global_steps=target_global_steps,
                run_dir=run_dir,
            )
            remaining_checkpoints = sorted(
                item for item in checkpoint_steps if item > global_steps
            )
            if remaining_checkpoints:
                next_checkpoint = remaining_checkpoints[0]

    summary = {
        "protocol": "stage_e_training_summary_v1",
        "phase": args.phase,
        "starting_checkpoint": str(resume_path),
        "starting_checkpoint_sha256": sha256_file(resume_path),
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": additional_steps,
        "update_count": update_count,
        "episode_cursor": collector.next_episode_id,
        "checkpoints": [
            {
                "step": step,
                "path": str(run_dir / "checkpoints" / f"step_{step:09d}.pt"),
                "sha256": sha256_file(run_dir / "checkpoints" / f"step_{step:09d}.pt"),
            }
            for step in sorted(checkpoint_steps)
            if (run_dir / "checkpoints" / f"step_{step:09d}.pt").exists()
        ],
        "health": dict(collector.health),
        "opponent_distribution": collector.distribution_snapshot(),
        "historical_pool": pool.to_dict(),
        "git_commit": current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    write_json(run_dir / "summary.json", summary)
    pause_state = run_dir.parent / "pause_state.json"
    if pause_state.exists():
        state_payload = json.loads(pause_state.read_text(encoding="utf-8"))
        if isinstance(state_payload, dict):
            state_payload["status"] = "PHASE_COMPLETE_PENDING_EVALUATION"
            state_payload["last_completed_evaluation"] = None
            write_json(pause_state, state_payload)
    print(f"Stage E training complete: phase={args.phase} env_steps={global_steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
