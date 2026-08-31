"""Run Prompt 19's controlled Stage F.4 PPO repair training."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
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
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f4 import (
    EXPECTED_EXPERT_REGISTRY_HASH,
    F4_ABSOLUTE_CAP,
    F4_MILESTONE_OFFSETS,
    F4_PHASE,
    F4_RECOVERY_STEPS,
    F4_WARMUP_STEPS,
    F4PPORollout,
    checkpoint_identity_f4,
    f4_compositions_from_config,
    f4_registry_manifest,
    load_stage_f4_state,
    restore_f4_rng_state,
    save_stage_f4_checkpoint,
    simulate_f4_curriculum,
    validate_f4_config,
    validate_f4_sample_floors,
    validate_scheduler_resume_and_determinism,
    verify_frozen_opponents,
)


def _absolute_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _load_ppo_config(path: Path) -> PPOConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("base PPO config must contain an object")
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage F.4 config must contain an object")
    contract = validate_f4_config(payload)
    if contract["status"] != "PASS":
        raise ValueError(f"Stage F.4 configuration contract failed: {contract}")
    return payload


def _absolute_pool_config(root: Path, stage_config: Mapping[str, Any]) -> dict[str, Any]:
    result = cast(dict[str, Any], json.loads(json.dumps(stage_config)))
    result["base_config"] = str(_absolute_path(root, str(stage_config["base_config"])))
    result["starting_champion"]["checkpoint"] = str(
        _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    )
    for candidate in result["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute_path(root, str(candidate["checkpoint"])))
        candidate["config"] = str(_absolute_path(root, str(candidate["config"])))
    return result


def _absolute_payloads(root: Path, pool: HistoricalPolicyPool) -> list[dict[str, str]]:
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
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(dict(row))


def _write_lock(path: Path) -> None:
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            pid = int(previous.get("pid", -1)) if isinstance(previous, dict) else -1
        except (OSError, ValueError, json.JSONDecodeError):
            pid = -1
        if pid > 0:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                pass
            except PermissionError as error:
                raise RuntimeError(f"Stage F.4 training lock is held by PID {pid}") from error
            else:
                raise RuntimeError(f"Stage F.4 training is already running with PID {pid}")
        path.unlink()
    write_json(path, {"pid": os.getpid(), "started_at": time.time(), "phase": F4_PHASE})


def _remove_lock(path: Path) -> None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and int(payload.get("pid", -1)) == os.getpid():
            path.unlink()
    except (OSError, ValueError, json.JSONDecodeError):
        return


def _assert_writable(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / ".write_probe"
    try:
        probe.write_text("stage_f4", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise RuntimeError(f"Stage F.4 run directory is not writable: {directory}") from error


def _resolve_resume(
    root: Path, stage_config: Mapping[str, Any], run_dir: Path, requested: Path | None
) -> Path:
    official = _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
    if requested is not None:
        path = _absolute_path(root, requested)
    elif (run_dir / "pause_state.json").exists():
        payload = json.loads((run_dir / "pause_state.json").read_text(encoding="utf-8"))
        raw = payload.get("latest_safe_checkpoint") if isinstance(payload, dict) else None
        path = _absolute_path(root, str(raw)) if raw else official
    else:
        path = official
    if path != official and run_dir.resolve() not in path.parents:
        raise ValueError("Stage F.4 may resume only from official D0 or its own checkpoint")
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def _health(update_stats: Mapping[str, float], collector: F4PPORollout) -> dict[str, int]:
    collector.health["nan_count"] += sum(
        math.isnan(float(value)) for value in update_stats.values()
    )
    collector.health["inf_count"] += sum(
        math.isinf(float(value)) for value in update_stats.values()
    )
    return dict(collector.health)


def _stage_state(
    *,
    collector: F4PPORollout,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    parent_checkpoint: Path,
    last_quick_eval: str | None,
    milestones: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    state = collector.state_snapshot()
    state.update(
        {
            "phase_start_global_steps": phase_start,
            "target_global_steps": target,
            "global_env_steps": global_steps,
            "update_count": update_count,
            "parent_checkpoint": str(parent_checkpoint),
            "parent_checkpoint_sha256": sha256_file(parent_checkpoint),
            "last_completed_quick_eval": last_quick_eval,
            "milestones": [dict(item) for item in milestones],
            "opponent_registry_hash": state["opponent_registry"].get("registry_hash"),
            "no_new_snapshots": True,
        }
    )
    return state


def _save_bundle(
    *,
    checkpoint: Path,
    latest: Path,
    model: Any,
    updater: PPOUpdater,
    config: PPOConfig,
    collector: F4PPORollout,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    parent_checkpoint: Path,
    last_quick_eval: str | None,
    milestones: Sequence[Mapping[str, Any]],
    status: str,
    write_fixed: bool,
) -> dict[str, Any]:
    state = _stage_state(
        collector=collector,
        global_steps=global_steps,
        update_count=update_count,
        phase_start=phase_start,
        target=target,
        parent_checkpoint=parent_checkpoint,
        last_quick_eval=last_quick_eval,
        milestones=milestones,
    )
    if write_fixed:
        save_stage_f4_checkpoint(
            checkpoint,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f4_state=state,
        )
    save_stage_f4_checkpoint(
        latest,
        model,
        updater.optimizer,
        config,
        global_env_steps=global_steps,
        update_count=update_count,
        seed=config.seed,
        episode_cursor=collector.next_episode_id,
        stage_f4_state=state,
    )
    if write_fixed:
        write_json(
            checkpoint.with_suffix(".json"),
            {
                "protocol": "stage_f4_checkpoint_sidecar_v1",
                "status": status,
                "checkpoint": str(checkpoint),
                "checkpoint_sha256": sha256_file(checkpoint),
                "global_env_steps": global_steps,
                "update_count": update_count,
                "episode_cursor": collector.next_episode_id,
                "stage_f4_state": state,
            },
        )
    write_json(
        latest.with_suffix(".json"),
        {
            "protocol": "stage_f4_latest_checkpoint_sidecar_v1",
            "status": status,
            "checkpoint": str(latest),
            "checkpoint_sha256": sha256_file(latest),
            "global_env_steps": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "stage_f4_state": state,
        },
    )
    write_json(
        latest.parent.parent / "pause_state.json",
        {
            "protocol": "ppo_stage_f4_pause_state_v1",
            "status": status,
            "run_dir": str(latest.parent.parent),
            "latest_safe_checkpoint": str(latest),
            "checkpoint_sha256": sha256_file(latest),
            "global_step": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "target_global_step": target,
            "optimizer_state_entries": len(updater.optimizer.state_dict()["state"]),
            "sample_shares": collector.sample_scheduler.sample_shares(),
            "opponent_registry_hash": state["opponent_registry"].get("registry_hash"),
            "continue_command": (
                f"python scripts/train_stage_f4.py --run-dir {latest.parent.parent}"
            ),
        },
    )
    return state


def _dry_run(stage_config: Mapping[str, Any], output: Path) -> int:
    expected = int(stage_config["dry_run"]["equivalent_env_steps"])
    result = simulate_f4_curriculum(expected)
    result["config_contract"] = validate_f4_config(stage_config)
    result["scheduler_resume_determinism"] = validate_scheduler_resume_and_determinism()
    write_json(output / "summary.json", result)
    print(
        json.dumps(
            {
                "status": result["validation"]["status"],
                "env_steps": result["total_env_steps"],
                "no_ppo_update": True,
                "max_target_deviation": max(
                    abs(float(value)) for value in result["validation"]["target_deviation"].values()
                ),
            },
            sort_keys=True,
        )
    )
    if (
        result["validation"]["status"] != "PASS"
        or result["scheduler_resume_determinism"]["status"] != "PASS"
    ):
        raise RuntimeError("Stage F.4 dry-run or scheduler determinism failed")
    return 0


def _make_directories(run_dir: Path) -> None:
    for name in (
        "checkpoints",
        "milestone_eval",
        "guards",
        "sample_accounting",
        "recovery",
        "determinism",
        "seed_manifests",
        "train",
    ):
        (run_dir / name).mkdir(parents=True, exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f4_targeted_mixed_table.json")
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_f4_targeted_mixed_table"),
    )
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--skip-quick-eval", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    config_path = _absolute_path(root, args.config)
    stage_config = _load_stage_config(config_path)
    if args.dry_run:
        return _dry_run(stage_config, _absolute_path(root, args.run_dir) / "dry_run")

    formal_run_dir = _absolute_path(root, args.run_dir)
    run_dir = formal_run_dir / "smoke" if args.smoke else formal_run_dir
    _assert_writable(run_dir)
    lock_path = run_dir / "active_training.lock"
    _write_lock(lock_path)
    try:
        frozen_contract = verify_frozen_opponents(stage_config, root)
        if frozen_contract["status"] != "PASS":
            raise RuntimeError(f"F.4 frozen-opponent preflight failed: {frozen_contract}")
        d0 = _absolute_path(root, str(stage_config["starting_champion"]["checkpoint"]))
        if sha256_file(d0) != str(stage_config["starting_champion"]["sha256"]).upper():
            raise RuntimeError("official D0 SHA-256 mismatch; Stage F.4 STOP")

        base_config_path = _absolute_path(root, str(stage_config["base_config"]))
        config = _load_ppo_config(base_config_path)
        if config.reward_type != "terminal_rank" or config.hidden_dims != (128, 128):
            raise RuntimeError("Stage F.4 PPO network contract mismatch")
        if ActionCodec.schema_version != 3 or OBSERVATION_SCHEMA_VERSION != 2:
            raise RuntimeError("Stage F.4 action/observation schema mismatch")
        seed_everything(config.seed)
        configure_torch_threads(config.torch_num_threads)

        resume_path = _resolve_resume(root, stage_config, run_dir, args.resume)
        is_d0 = resume_path == d0
        if (
            is_d0
            and sha256_file(resume_path) != str(stage_config["starting_champion"]["sha256"]).upper()
        ):
            raise RuntimeError("D0 identity changed during preflight")
        model = build_policy(config).to(config.device)
        updater = PPOUpdater(model, config)
        payload = load_checkpoint(resume_path, model, updater.optimizer, config)
        if len(updater.optimizer.state_dict().get("state", {})) <= 0:
            raise RuntimeError("F.4 checkpoint optimizer state is empty")
        if is_d0 and int(payload["global_env_steps"]) != 1_300_000:
            raise RuntimeError("official D0 global step is not 1,300,000")
        saved_state = load_stage_f4_state(resume_path, config)
        if not is_d0 and saved_state is None:
            raise RuntimeError("F.4 resume checkpoint has no recovery state")

        pool_config = _absolute_pool_config(root, stage_config)
        pool = HistoricalPolicyPool.from_stage_config(pool_config)
        if saved_state and isinstance(
            saved_state.get("historical_frozen_opponent_registry"), Mapping
        ):
            # Future checkpoints may include this alias; the current state
            # persists the exact pool in the stage manifest instead.
            pool = HistoricalPolicyPool.from_dict(
                saved_state["historical_frozen_opponent_registry"]
            )
        pool.assert_integrity()
        pool_payloads = _absolute_payloads(root, pool)
        frozen_policies = load_model_policies(pool_payloads)
        registry = f4_registry_manifest()
        if registry["expert"].get("registry_hash") != EXPECTED_EXPERT_REGISTRY_HASH:
            raise RuntimeError("expert registry hash drift")
        if saved_state:
            old_registry = saved_state.get("opponent_registry", {})
            if (
                not isinstance(old_registry, Mapping)
                or old_registry.get("registry_hash") != registry["registry_hash"]
            ):
                raise RuntimeError("F.4 opponent registry hash drift on resume")

        scheduler_state = saved_state.get("sample_weighted_scheduler") if saved_state else None
        if scheduler_state is not None and not isinstance(scheduler_state, Mapping):
            raise RuntimeError("saved F.4 scheduler state is malformed")
        episode_cursor = int(saved_state["episode_cursor"]) if saved_state else 0
        distribution = saved_state.get("distribution") if saved_state else None
        health = saved_state.get("health") if saved_state else None
        compositions = f4_compositions_from_config(stage_config)
        opponent_hashes = {item.snapshot_id: item.sha256 for item in pool.snapshots}
        opponent_hashes.update(
            {str(item["label"]): str(item["config_hash"]) for item in registry["expert"]["bots"]}
        )
        opponent_hashes.update(
            {
                str(item["label"]): str(item["source_sha256"])
                for item in registry["strategic"]["bots"]
            }
        )
        collector = F4PPORollout(
            model,
            config,
            compositions,
            frozen_policies,
            episode_start=episode_cursor,
            distribution_state=distribution if isinstance(distribution, Mapping) else None,
            health_state=health if isinstance(health, Mapping) else None,
            training_seed_base=int(stage_config["training_seed"]["base"]),
            training_seed_stride=int(stage_config["training_seed"]["stride"]),
            scheduler_state=scheduler_state if isinstance(scheduler_state, Mapping) else None,
            stage_state=saved_state,
            opponent_registry=registry,
            opponent_hashes=opponent_hashes,
        )
        if saved_state and isinstance(saved_state.get("rng_state"), Mapping):
            restore_f4_rng_state(saved_state["rng_state"], collector.lanes)

        global_steps = int(payload["global_env_steps"])
        update_count = int(payload["update_count"])
        phase_start = 1_300_000
        budget = stage_config["budget"]
        default_target = min(phase_start + int(budget["additional_steps"]), F4_ABSOLUTE_CAP)
        if saved_state and args.additional_steps is None and not args.smoke:
            target = int(saved_state.get("target_global_steps", default_target))
        elif args.additional_steps is not None:
            if args.additional_steps <= 0:
                raise ValueError("additional-steps must be positive")
            target = global_steps + int(args.additional_steps)
        elif args.smoke:
            target = global_steps + int(stage_config["smoke"]["env_steps"])
        else:
            target = default_target
        if target > F4_ABSOLUTE_CAP:
            raise RuntimeError("Stage F.4 target exceeds 1,400,000")
        if target <= global_steps:
            print(
                json.dumps(
                    {"status": "ALREADY_COMPLETE", "global_step": global_steps}, sort_keys=True
                )
            )
            return 0
        if (target - global_steps) % config.num_envs != 0:
            raise RuntimeError("Stage F.4 target must be divisible by num_envs")

        _make_directories(run_dir)
        write_json(run_dir / "config.json", config.to_dict())
        write_json(run_dir / "stage_f4_config.json", stage_config)
        write_json(
            run_dir / "seed_manifests" / "namespaces.json",
            {
                "protocol": "stage_f4_seed_manifest_v1",
                "seed_namespaces": stage_config["seed_namespaces"],
                "training_seed": stage_config["training_seed"],
                "disjoint": validate_f4_config(stage_config)["seed_namespaces"],
            },
        )
        write_json(
            run_dir / "manifest.json",
            {
                "protocol": "stage_f4_training_manifest_v1",
                "phase": F4_PHASE,
                "python": platform.python_version(),
                "pytorch": __import__("torch").__version__,
                "device": str(config.device),
                "starting_checkpoint": str(resume_path),
                "starting_checkpoint_sha256": sha256_file(resume_path),
                "starting_global_env_steps": int(payload["global_env_steps"]),
                "starting_update_count": int(payload["update_count"]),
                "target_global_env_steps": target,
                "official_d0": {
                    "step": 1_300_000,
                    "sha256": stage_config["starting_champion"]["sha256"],
                },
                "protected_read_only_checkpoints": stage_config["protected_read_only_checkpoints"],
                "opponent_registry": registry,
                "historical_pool": pool.to_dict(),
                "opponent_hashes": opponent_hashes,
                "curriculum": collector.sample_scheduler.sequence_manifest(),
                "warmup_steps": int(stage_config["budget"]["warmup_steps"]),
                "recovery_window_steps": int(stage_config["budget"]["recovery_steps"]),
                "new_historical_snapshots": 0,
                "duplicate_training": False,
                "git_commit": current_git_commit(),
                "git_worktree_dirty": git_worktree_dirty(),
            },
        )

        milestones_path = run_dir / "milestones.json"
        milestones: list[dict[str, Any]] = []
        if milestones_path.exists():
            raw = json.loads(milestones_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                milestones = [dict(item) for item in raw if isinstance(item, dict)]
        checkpoint_steps = {
            phase_start + int(offset)
            for offset in F4_MILESTONE_OFFSETS
            if global_steps < phase_start + int(offset) <= target
        }
        checkpoint_steps.add(target)
        next_checkpoint = min(step for step in checkpoint_steps if step > global_steps)
        latest = run_dir / "checkpoints" / "latest.pt"
        parent_checkpoint = resume_path
        last_quick_eval = (
            str(saved_state.get("last_completed_quick_eval"))
            if saved_state and saved_state.get("last_completed_quick_eval")
            else None
        )
        early_stop = False
        print(f"Stage F.4 run={run_dir} start={global_steps} target={target}", flush=True)
        while global_steps < target:
            boundary = min(target, next_checkpoint)
            remaining = boundary - global_steps
            if remaining <= 0 or remaining % config.num_envs != 0:
                raise RuntimeError("Stage F.4 checkpoint boundary is not lane-divisible")
            rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
            started = time.perf_counter()
            buffer, rollout_stats = collector.collect(steps=rollout_steps)
            update_stats = updater.update(buffer)
            elapsed = max(time.perf_counter() - started, 1e-9)
            global_steps += rollout_steps * config.num_envs
            update_count += 1
            health_now = _health(update_stats, collector)
            if any(
                health_now[key]
                for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
            ):
                raise RuntimeError("Stage F.4 immediate health STOP")
            shares = collector.sample_scheduler.sample_shares()
            row: dict[str, Any] = {
                "global_env_steps": global_steps,
                "ppo_update": update_count,
                "rollout_steps_per_lane": rollout_steps,
                "episodes_completed": rollout_stats["episodes_completed"],
                "mean_episode_return": rollout_stats["mean_episode_return"],
                "mean_episode_length": rollout_stats["mean_episode_length"],
                **update_stats,
                "samples_per_second": rollout_steps * config.num_envs / elapsed,
                "env_steps_per_second": rollout_stats["env_steps_per_second"],
                **health_now,
                "training_samples": sum(collector.sample_scheduler.bucket_sample_counts.values()),
                **{f"{bucket}_share": shares[bucket] for bucket in shares},
            }
            _append_csv(run_dir / "train" / "metrics.csv", row)
            write_json(
                run_dir / "train" / "opponent_distribution.json", collector.distribution_snapshot()
            )
            write_json(
                run_dir / "train" / "sample_weighted_scheduler.json",
                collector.sample_scheduler.state_snapshot(),
            )
            write_json(run_dir / "train" / "health.json", health_now)
            print(json.dumps(row, sort_keys=True), flush=True)

            fixed_path = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
            _save_bundle(
                checkpoint=fixed_path,
                latest=latest,
                model=model,
                updater=updater,
                config=config,
                collector=collector,
                global_steps=global_steps,
                update_count=update_count,
                phase_start=phase_start,
                target=target,
                parent_checkpoint=parent_checkpoint,
                last_quick_eval=last_quick_eval,
                milestones=milestones,
                status="SMOKE" if args.smoke else "TRAINING",
                write_fixed=global_steps >= next_checkpoint,
            )
            parent_checkpoint = latest
            if global_steps < next_checkpoint:
                continue

            if not args.smoke:
                floor = validate_f4_sample_floors(shares, require_target_deviation=False)
                write_json(
                    run_dir / "sample_accounting" / f"step_{global_steps:09d}.json",
                    {
                        "global_step": global_steps,
                        "scheduler": collector.sample_scheduler.state_snapshot(),
                        "sample_floor_check": floor,
                        "warmup_steps": F4_WARMUP_STEPS,
                        "recovery_window_steps": F4_RECOVERY_STEPS,
                    },
                )
                if (
                    global_steps - phase_start >= F4_WARMUP_STEPS + F4_RECOVERY_STEPS
                    and floor["status"] != "PASS"
                ):
                    raise RuntimeError("unrecoverable Stage F.4 sample-floor violation")
            remaining_steps = sorted(step for step in checkpoint_steps if step > global_steps)
            if remaining_steps:
                next_checkpoint = remaining_steps[0]

        final_distribution = collector.sample_scheduler.sample_shares()
        final_floor = validate_f4_sample_floors(final_distribution)
        summary = {
            "protocol": "stage_f4_training_summary_v1",
            "phase": F4_PHASE,
            "starting_checkpoint": str(resume_path),
            "starting_checkpoint_sha256": sha256_file(resume_path),
            "starting_global_env_steps": int(payload["global_env_steps"]),
            "final_global_env_steps": global_steps,
            "additional_steps": global_steps - int(payload["global_env_steps"]),
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "latest_checkpoint": checkpoint_identity_f4(latest, config),
            "milestone_checkpoints": [
                checkpoint_identity_f4(run_dir / "checkpoints" / f"step_{step:09d}.pt", config)
                for step in sorted(checkpoint_steps)
                if (run_dir / "checkpoints" / f"step_{step:09d}.pt").exists()
            ],
            "health": dict(collector.health),
            "sample_shares": final_distribution,
            "sample_floor_check": final_floor,
            "sample_weighted_scheduler": collector.sample_scheduler.state_snapshot(),
            "curriculum": collector.state_snapshot(),
            "milestones": milestones,
            "opponent_registry": registry,
            "historical_pool": pool.to_dict(),
            "duplicate_training": False,
            "long_training": not args.smoke,
            "smoke": args.smoke,
            "early_stop": early_stop,
            "training_status": "EARLY_STOP" if early_stop else "COMPLETE",
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
        }
        write_json(run_dir / "summary.json", summary)
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "global_step": global_steps,
                    "sample_shares": final_distribution,
                    "smoke": args.smoke,
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        _remove_lock(lock_path)


if __name__ == "__main__":
    raise SystemExit(main())
