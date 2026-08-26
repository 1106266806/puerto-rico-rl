"""Train PPO with the frozen Stage D opponent curriculum."""

from __future__ import annotations

import argparse
import csv
import hashlib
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
    save_checkpoint,
    seed_everything,
    write_json,
)
from puerto_rico.rl.stage_d import CurriculumPPORollout, OpponentComposition, StageDToken


def _load_ppo_config(path: Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_d_opponent_curriculum_v1":
        raise ValueError("unsupported Stage D configuration protocol")
    return payload


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _composition(value: str) -> OpponentComposition:
    tokens = tuple(cast(StageDToken, item) for item in value.split("+") if item)
    return OpponentComposition(tokens)


def _candidate_payloads(stage_config: dict[str, Any]) -> list[dict[str, str]]:
    candidates = stage_config.get("frozen_candidates")
    if not isinstance(candidates, list):
        raise ValueError("Stage D configuration has no frozen candidate list")
    payloads: list[dict[str, str]] = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            raise ValueError("malformed frozen candidate")
        payloads.append(
            {
                "id": str(candidate["id"]),
                "checkpoint": str(candidate["checkpoint"]),
                "config": str(candidate["config"]),
            }
        )
    return payloads


def _append_csv(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def _finite_health(update_stats: dict[str, float]) -> tuple[int, int]:
    nan_count = sum(math.isnan(value) for value in update_stats.values())
    inf_count = sum(math.isinf(value) for value in update_stats.values())
    return int(nan_count), int(inf_count)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_d.json"))
    parser.add_argument("--phase", choices=("phase1", "phase2", "phase3"), required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument(
        "--resume",
        type=Path,
        default=None,
        help="checkpoint to resume; phase1 defaults to the frozen Stage C champion",
    )
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    stage_config = _load_stage_config(args.stage_config)
    base_config_path = Path(str(stage_config["base_config"]))
    config = _load_ppo_config(base_config_path)
    if config.reward_type != "terminal_rank" or config.hidden_dims != (128, 128):
        raise ValueError("Stage D requires the frozen terminal-rank 128-128 PPO config")
    if args.seed is not None and args.seed != config.seed:
        raise ValueError("Stage D cannot change the frozen PPO training seed")
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)

    phase_payload = stage_config["phases"][args.phase]
    compositions = tuple(_composition(str(item)) for item in phase_payload["opponent_compositions"])
    additional_steps = int(
        phase_payload["additional_steps"]
        if args.additional_steps is None
        else args.additional_steps
    )
    if additional_steps <= 0 or additional_steps % config.num_envs != 0:
        raise ValueError("additional Stage D steps must be positive and divisible by num_envs")
    configured_milestones = tuple(int(item) for item in phase_payload["milestones"])
    milestone_offsets = tuple(
        item
        for item in configured_milestones
        if args.additional_steps is None or item <= additional_steps
    )
    if any(
        item <= 0 or item > additional_steps or item % config.num_envs
        for item in milestone_offsets
    ):
        raise ValueError("phase milestones must be positive, bounded, and lane-divisible")
    if tuple(sorted(set(milestone_offsets))) != milestone_offsets:
        raise ValueError("phase milestones must be strictly increasing")

    starting = stage_config["starting_champion"]
    resume_path = args.resume or Path(str(starting["checkpoint"]))
    if not resume_path.exists():
        raise FileNotFoundError(f"Stage D resume checkpoint does not exist: {resume_path}")
    if args.phase == "phase1" and args.resume is None:
        actual_sha = _sha256(resume_path)
        if actual_sha != str(starting["sha256"]).upper():
            raise ValueError(f"Stage D starting checkpoint SHA-256 mismatch: {actual_sha}")

    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(resume_path, model, updater.optimizer, config)
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    episode_cursor = int(payload.get("episode_cursor", 0))
    target_steps = global_steps + additional_steps
    run_dir = args.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    write_json(run_dir / "config.json", config.to_dict())
    write_json(run_dir / "stage_d_config.json", stage_config)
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
            "starting_checkpoint_sha256": _sha256(resume_path),
            "starting_global_env_steps": global_steps,
            "starting_update_count": update_count,
            "target_global_env_steps": target_steps,
            "episode_cursor": episode_cursor,
            "action_schema_version": 3,
            "observation_schema_version": 2,
            "ruleset_version": "basic-4p-v1",
            "reward_type": config.reward_type,
            "opponent_compositions": [item.name for item in compositions],
            "training_seed_namespace": stage_config["training_seeds"],
        },
    )

    frozen_policies = load_model_policies(_candidate_payloads(stage_config))
    collector = CurriculumPPORollout(
        model,
        config,
        compositions,
        frozen_policies,
        episode_start=episode_cursor,
        training_seed_base=int(stage_config["training_seeds"]["base"]),
        training_seed_stride=int(stage_config["training_seeds"]["stride"]),
    )
    checkpoint_steps = {global_steps + offset for offset in milestone_offsets}
    checkpoint_steps.add(target_steps)
    next_checkpoint = min(step for step in checkpoint_steps if step > global_steps)
    print(
        f"Stage D phase={args.phase} run={run_dir} start={global_steps} "
        f"target={target_steps} compositions={[item.name for item in compositions]}"
    )
    while global_steps < target_steps:
        boundary = min(target_steps, next_checkpoint)
        remaining = boundary - global_steps
        if remaining <= 0 or remaining % config.num_envs != 0:
            raise RuntimeError("Stage D checkpoint boundary is not lane-divisible")
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        started = time.perf_counter()
        _buffer, rollout_stats = collector.collect(steps=rollout_steps)
        update_stats = updater.update(_buffer)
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
        write_json(run_dir / "opponent_distribution.json", rollout_stats["opponent_distribution"])
        write_json(run_dir / "health.json", health)
        print(json.dumps(row, sort_keys=True))
        if global_steps >= next_checkpoint:
            checkpoint = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
            save_checkpoint(
                checkpoint,
                model,
                updater.optimizer,
                config,
                global_steps,
                update_count,
                config.seed,
                collector.next_episode_id,
            )
            save_checkpoint(
                run_dir / "checkpoints" / "latest.pt",
                model,
                updater.optimizer,
                config,
                global_steps,
                update_count,
                config.seed,
                collector.next_episode_id,
            )
            write_json(
                run_dir / "checkpoints" / f"step_{global_steps:09d}.json",
                {
                    "phase": args.phase,
                    "global_env_steps": global_steps,
                    "update_count": update_count,
                    "episode_cursor": collector.next_episode_id,
                    "checkpoint": str(checkpoint),
                    "checkpoint_sha256": _sha256(checkpoint),
                    "health": health,
                    "opponent_distribution": rollout_stats["opponent_distribution"],
                },
            )
            remaining_steps = sorted(step for step in checkpoint_steps if step > global_steps)
            if remaining_steps:
                next_checkpoint = remaining_steps[0]
    summary = {
        "phase": args.phase,
        "starting_checkpoint": str(resume_path),
        "starting_checkpoint_sha256": _sha256(resume_path),
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": additional_steps,
        "update_count": update_count,
        "episode_cursor": collector.next_episode_id,
        "checkpoints": [
            {
                "step": step,
                "path": str(run_dir / "checkpoints" / f"step_{step:09d}.pt"),
                "sha256": _sha256(run_dir / "checkpoints" / f"step_{step:09d}.pt"),
            }
            for step in sorted(checkpoint_steps)
            if (run_dir / "checkpoints" / f"step_{step:09d}.pt").exists()
        ],
        "health": dict(collector.health),
        "opponent_distribution": collector.distribution_snapshot(),
        "git_commit": current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    write_json(run_dir / "summary.json", summary)
    print(f"Stage D training complete: phase={args.phase} env_steps={global_steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
