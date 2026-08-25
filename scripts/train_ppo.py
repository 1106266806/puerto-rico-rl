"""Train the constrained Shared PPO baseline without Web/API dependencies."""

from __future__ import annotations

import argparse
import csv
import json
import platform
import time
from pathlib import Path
from typing import Any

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
from puerto_rico.rl.ppo_runner import SharedPPORollout, evaluate_policy


def _load_config(path: Path) -> PPOConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _append_csv(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, default=None)
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument(
        "--skip-initial-eval",
        action="store_true",
        help="skip the untrained-policy evaluation before the first PPO update",
    )
    args = parser.parse_args()
    config = _load_config(args.config)
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)

    run_dir = args.run_dir or Path("runs/ppo_baseline") / time.strftime("run_%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    write_json(run_dir / "config.json", config.to_dict())
    write_json(
        run_dir / "metadata.json",
        {
            "python": platform.python_version(),
            "pytorch": __import__("torch").__version__,
            "device": str(config.device),
            "torch_num_threads": config.torch_num_threads,
            "cuda_available": bool(__import__("torch").cuda.is_available()),
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
            "action_schema_version": 3,
            "observation_schema_version": 2,
            "ruleset_version": "basic-4p-v1",
            "training_seed": config.seed,
            "evaluation_seeds": list(config.eval_seeds),
        },
    )

    global_steps = 0
    update_count = 0
    episode_cursor = 0
    if args.resume is not None:
        payload = load_checkpoint(args.resume, model, updater.optimizer, config)
        global_steps = int(payload["global_env_steps"])
        update_count = int(payload["update_count"])
        episode_cursor = int(payload.get("episode_cursor", 0))

    collector = SharedPPORollout(model, config, episode_start=episode_cursor)

    evaluation_dir = run_dir / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)
    if args.resume is None and not args.skip_initial_eval:
        untrained = evaluate_policy(model, config.eval_seeds, config)
        write_json(evaluation_dir / "untrained.json", untrained)

    next_checkpoint_steps = (
        (global_steps // config.checkpoint_interval) + 1
    ) * config.checkpoint_interval
    next_evaluation_steps = (
        (global_steps // config.evaluation_interval) + 1
    ) * config.evaluation_interval

    print(
        f"PPO run={run_dir} device={config.device} steps={config.total_env_steps} "
        f"schema=action3/observation2"
    )
    while global_steps < config.total_env_steps:
        next_boundary = min(
            config.total_env_steps,
            next_checkpoint_steps,
            next_evaluation_steps,
        )
        remaining_steps = next_boundary - global_steps
        if remaining_steps <= 0 or remaining_steps % config.num_envs != 0:
            raise RuntimeError(
                "PPO scheduling boundary must be ahead of the cursor and divisible by num_envs"
            )
        rollout_steps = min(config.rollout_steps, remaining_steps // config.num_envs)
        started = time.perf_counter()
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        episode_cursor = collector.next_episode_id
        update_stats = updater.update(buffer)
        update_seconds = max(time.perf_counter() - started, 1e-9)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        row = {
            "global_env_steps": global_steps,
            "ppo_update": update_count,
            "rollout_steps_per_lane": rollout_steps,
            "episodes_completed": rollout_stats["episodes_completed"],
            "mean_episode_return": rollout_stats["mean_episode_return"],
            "mean_episode_length": rollout_stats["mean_episode_length"],
            **update_stats,
            "learning_rate": config.learning_rate,
            "samples_per_second": rollout_steps * config.num_envs / update_seconds,
            "env_steps_per_second": rollout_stats["env_steps_per_second"],
        }
        _append_csv(run_dir / "metrics.csv", row)
        print(json.dumps(row, sort_keys=True))
        if global_steps >= next_checkpoint_steps or global_steps >= config.total_env_steps:
            checkpoint = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
            save_checkpoint(
                checkpoint,
                model,
                updater.optimizer,
                config,
                global_steps,
                update_count,
                config.seed,
                episode_cursor,
            )
            save_checkpoint(
                run_dir / "checkpoints" / "latest.pt",
                model,
                updater.optimizer,
                config,
                global_steps,
                update_count,
                config.seed,
                episode_cursor,
            )
            while next_checkpoint_steps <= global_steps:
                next_checkpoint_steps += config.checkpoint_interval
        if global_steps >= next_evaluation_steps or global_steps >= config.total_env_steps:
            evaluation = evaluate_policy(model, config.eval_seeds, config)
            write_json(evaluation_dir / f"step_{global_steps:09d}.json", evaluation)
            while next_evaluation_steps <= global_steps:
                next_evaluation_steps += config.evaluation_interval
    print(f"PPO training complete: env_steps={global_steps}, updates={update_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
