"""Train Stage F from D0 with retention-aware multi-ecology opponents."""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.expert_v3 import expert_pool_v3_manifest, validate_expert_pool_v3_registry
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
from puerto_rico.rl.stage_f import (
    BUCKET_COMPOSITIONS,
    BUCKET_FLOORS,
    BUCKETS,
    SLOT_SCHEDULE,
    StageFCurriculumScheduler,
    StageFPPORollout,
    bucket_sample_shares,
    capture_rng_state,
    early_stop_guard,
    load_stage_f_state,
    restore_rng_state,
    save_stage_f_checkpoint,
    validate_bucket_floors,
    validate_stage_f_contract,
)
from puerto_rico.rl.stage_f_eval import milestone_record


def _load_ppo_config(path: Path) -> PPOConfig:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("base PPO config must contain an object")
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _load_config(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(payload, dict)
        or payload.get("protocol") != "ppo_stage_f_retention_aware_multiecology_v1"
    ):
        raise ValueError("unsupported Stage F configuration protocol")
    contract = validate_stage_f_contract(payload)
    if contract["status"] != "PASS":
        raise ValueError(f"Stage F configuration contract failed: {contract}")
    return payload


def _append_csv(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def _finite_health(values: dict[str, float]) -> tuple[int, int]:
    return (
        int(sum(math.isnan(value) for value in values.values())),
        int(sum(math.isinf(value) for value in values.values())),
    )


def _absolute_payloads(root: Path, pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    payloads: list[dict[str, str]] = []
    for item in pool.candidate_payloads():
        payloads.append(
            {
                "id": str(item["id"]),
                "checkpoint": str((root / item["checkpoint"]).resolve())
                if not Path(item["checkpoint"]).is_absolute()
                else str(item["checkpoint"]),
                "config": str((root / item["config"]).resolve())
                if not Path(item["config"]).is_absolute()
                else str(item["config"]),
            }
        )
    return payloads


def _scheduler_from_config(stage_config: dict[str, Any]) -> StageFCurriculumScheduler:
    curriculum = stage_config["curriculum"]
    if tuple(curriculum["slot_schedule"]) != SLOT_SCHEDULE:
        raise ValueError("Stage F slot schedule differs from the frozen protocol")
    expected: dict[str, set[str]] = {bucket: set() for bucket in BUCKETS}
    for bucket, values in curriculum["compositions"].items():
        expected[str(bucket)] = {str(value) for value in values}
    scheduler = StageFCurriculumScheduler()
    actual: dict[str, set[str]] = {bucket: set() for bucket in BUCKETS}
    for item in scheduler.compositions:
        actual[next(bucket for bucket in BUCKETS if item.name in BUCKET_COMPOSITIONS[bucket])].add(
            item.name
        )
    for bucket in BUCKETS:
        if not expected[bucket].issuperset(actual[bucket]):
            raise ValueError(f"Stage F config is missing {bucket} curriculum composition")
    return scheduler


def _stage_state(
    *,
    stage_config: dict[str, Any],
    scheduler: StageFCurriculumScheduler,
    collector: StageFPPORollout,
    pool: HistoricalPolicyPool,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    last_quick_eval: str | None,
    best_checkpoint: str | None,
    milestones: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "protocol": "stage_f_checkpoint_state_v1",
        "phase": "stage_f_retention_multiecology",
        "phase_start_global_steps": phase_start,
        "target_global_steps": target,
        "global_env_steps": global_steps,
        "update_count": update_count,
        "episode_cursor": collector.next_episode_id,
        "curriculum_cursor": collector.next_episode_id,
        "seed_cursor": collector.next_episode_id,
        "curriculum": collector.state_snapshot(),
        "bucket_sampler": scheduler.sequence_manifest(),
        "historical_frozen_opponent_registry": pool.to_dict(),
        "expert_pool_registry": expert_pool_v3_manifest(),
        "expert_bots_in_track_a_training": True,
        "new_historical_snapshots": 0,
        "last_completed_quick_eval": last_quick_eval,
        "best_checkpoint": best_checkpoint,
        "milestone_steps": [int(item["global_step"]) for item in milestones],
        "rng_state": capture_rng_state(),
        "seed_contract": stage_config["training_seed"],
    }


def _write_pause_state(
    path: Path,
    *,
    run_dir: Path,
    checkpoint: Path,
    stage_state: dict[str, Any],
    updater: PPOUpdater,
    status: str,
) -> None:
    write_json(
        path,
        {
            "protocol": "ppo_stage_f_pause_state_v1",
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "status": status,
            "phase": "stage_f_retention_multiecology",
            "run_dir": str(run_dir),
            "latest_safe_checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256_file(checkpoint),
            "global_step": int(stage_state["global_env_steps"]),
            "update_count": int(stage_state["update_count"]),
            "episode_cursor": int(stage_state["episode_cursor"]),
            "curriculum_cursor": int(stage_state["curriculum_cursor"]),
            "seed_cursor": int(stage_state["seed_cursor"]),
            "target_global_step": int(stage_state["target_global_steps"]),
            "optimizer_continuity": {
                "state_entries": len(updater.optimizer.state_dict()["state"]),
                "loaded": len(updater.optimizer.state_dict()["state"]) > 0,
            },
            "historical_frozen_opponent_registry": stage_state[
                "historical_frozen_opponent_registry"
            ],
            "expert_pool_registry": stage_state["expert_pool_registry"],
            "bucket_sampler": stage_state["bucket_sampler"],
            "rng_state_present": bool(stage_state.get("rng_state")),
            "expert_bots_in_track_a_training": True,
            "new_historical_snapshots": 0,
            "continue_command": f"python scripts/resume_stage_f.py --pause-state {path}",
        },
    )


def _save_bundle(
    *,
    checkpoint: Path,
    latest: Path,
    model: Any,
    updater: PPOUpdater,
    config: PPOConfig,
    stage_config: dict[str, Any],
    scheduler: StageFCurriculumScheduler,
    collector: StageFPPORollout,
    pool: HistoricalPolicyPool,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    last_quick_eval: str | None,
    best_checkpoint: str | None,
    milestones: list[dict[str, Any]],
    run_dir: Path,
    status: str,
) -> dict[str, Any]:
    state = _stage_state(
        stage_config=stage_config,
        scheduler=scheduler,
        collector=collector,
        pool=pool,
        global_steps=global_steps,
        update_count=update_count,
        phase_start=phase_start,
        target=target,
        last_quick_eval=last_quick_eval,
        best_checkpoint=best_checkpoint,
        milestones=milestones,
    )
    save_stage_f_checkpoint(
        checkpoint,
        model,
        updater.optimizer,
        config,
        global_env_steps=global_steps,
        update_count=update_count,
        seed=config.seed,
        episode_cursor=collector.next_episode_id,
        stage_f_state=state,
    )
    save_stage_f_checkpoint(
        latest,
        model,
        updater.optimizer,
        config,
        global_env_steps=global_steps,
        update_count=update_count,
        seed=config.seed,
        episode_cursor=collector.next_episode_id,
        stage_f_state=state,
    )
    write_json(
        checkpoint.with_suffix(".json"),
        {
            "protocol": "stage_f_checkpoint_sidecar_v1",
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256_file(checkpoint),
            "global_env_steps": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "curriculum_cursor": collector.next_episode_id,
            "seed_cursor": collector.next_episode_id,
            "health": dict(collector.health),
            "opponent_distribution": collector.distribution_snapshot(),
            "bucket_sample_shares": bucket_sample_shares(collector.distribution_snapshot()),
            "stage_f_state": state,
        },
    )
    _write_pause_state(
        run_dir / "pause_state.json",
        run_dir=run_dir,
        checkpoint=checkpoint,
        stage_state=state,
        updater=updater,
        status=status,
    )
    return state


def _load_milestones(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("Stage F milestones must be a list of objects")
    return [dict(item) for item in payload]


def _resolve_resume(
    root: Path, stage_config: dict[str, Any], run_dir: Path, requested: Path | None
) -> Path:
    official = (root / str(stage_config["starting_champion"]["checkpoint"])).resolve()
    if requested is not None:
        path = requested if requested.is_absolute() else root / requested
    elif (run_dir / "pause_state.json").exists():
        pause = json.loads((run_dir / "pause_state.json").read_text(encoding="utf-8"))
        raw = pause.get("latest_safe_checkpoint")
        path = Path(str(raw)) if raw else official
        if not path.is_absolute():
            path = root / path
    else:
        path = official
    path = path.resolve()
    allowed_dir = run_dir.resolve()
    if path != official and allowed_dir not in path.parents:
        raise ValueError("Stage F may resume only from official D0 or its own Stage F checkpoint")
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def _quick_eval(
    *,
    config_path: Path,
    checkpoint: Path,
    output: Path,
    stage_config: dict[str, Any],
) -> dict[str, Any]:
    seed_spec = stage_config["seed_sets"][stage_config["milestone_quick_eval"]["seed_set"]]
    command = [
        sys.executable,
        "scripts/evaluate_stage_f.py",
        "--config",
        str(config_path),
        "--checkpoint",
        str(checkpoint),
        "--baseline-checkpoint",
        str((Path(stage_config["starting_champion"]["checkpoint"])).resolve()),
        "--output",
        str(output),
        "--seed-start",
        str(int(seed_spec["start"])),
        "--seed-count",
        str(int(seed_spec["count"])),
        "--workers",
        "4",
        "--bootstrap-replicates",
        str(int(stage_config["milestone_quick_eval"]["bootstrap_replicates"])),
    ]
    command.extend(
        [
            item
            for protocol in stage_config["milestone_quick_eval"]["protocols"]
            for item in ("--protocol", str(protocol))
        ]
    )
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"Stage F quick evaluation failed with exit code {completed.returncode}")
    payload = json.loads((output / "results.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage F quick evaluation results must be an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f_retention_multiecology.json")
    )
    parser.add_argument(
        "--run-dir", type=Path, default=Path("runs/ppo_baseline/stage_f_retention_multiecology")
    )
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--skip-quick-eval", action="store_true")
    parser.add_argument("--recovery-only", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    config_path = root / args.config if not args.config.is_absolute() else args.config
    run_dir = root / args.run_dir if not args.run_dir.is_absolute() else args.run_dir
    stage_config = _load_config(config_path)
    base_config_path = root / str(stage_config["base_config"])
    config = _load_ppo_config(base_config_path)
    contract = stage_config["network_contract"]
    if config.reward_type != contract["reward_type"] or config.hidden_dims != tuple(
        contract["hidden_dims"]
    ):
        raise ValueError("Stage F base PPO config violates the frozen network contract")
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    registry = validate_expert_pool_v3_registry()
    if registry["status"] != "PASS":
        raise ValueError(f"Expert Pool v3 registry failed: {registry}")

    resume_path = _resolve_resume(root, stage_config, run_dir, args.resume)
    official = (root / str(stage_config["starting_champion"]["checkpoint"])).resolve()
    if resume_path == official:
        actual = sha256_file(resume_path)
        expected = str(stage_config["starting_champion"]["sha256"]).upper()
        if actual != expected:
            raise ValueError(f"official D0 SHA-256 mismatch: {actual} != {expected}")
    scheduler = _scheduler_from_config(stage_config)
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(resume_path, model, updater.optimizer, config)
    saved_state = load_stage_f_state(resume_path, config)
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    episode_cursor = int(payload.get("episode_cursor", 0))
    last_quick_eval: str | None = None
    best_checkpoint: str | None = None
    saved_distribution: dict[str, Any] | None = None
    saved_health: dict[str, int] | None = None
    if saved_state is not None:
        phase_start_saved = int(saved_state.get("phase_start_global_steps", global_steps))
        episode_cursor = int(saved_state.get("episode_cursor", episode_cursor))
        last_quick_eval = saved_state.get("last_completed_quick_eval")
        best_checkpoint = saved_state.get("best_checkpoint")
        curriculum = saved_state.get("curriculum", {})
        if isinstance(curriculum, dict):
            if isinstance(curriculum.get("distribution"), dict):
                saved_distribution = curriculum["distribution"]
            if isinstance(curriculum.get("health"), dict):
                saved_health = {key: int(value) for key, value in curriculum["health"].items()}
        if isinstance(saved_state.get("rng_state"), dict):
            # Restore after checkpoint tensors are loaded and before any new
            # rollout/update consumes a random number.
            restore_rng_state(saved_state["rng_state"])
    else:
        phase_start_saved = global_steps

    pool = HistoricalPolicyPool.from_stage_config(stage_config)
    if saved_state and isinstance(saved_state.get("historical_frozen_opponent_registry"), dict):
        pool = HistoricalPolicyPool.from_dict(saved_state["historical_frozen_opponent_registry"])
    pool.assert_integrity()
    frozen_payloads = _absolute_payloads(root, pool)
    frozen_policies = load_model_policies(frozen_payloads)
    expert_manifest = expert_pool_v3_manifest()
    collector = StageFPPORollout(
        model,
        config,
        "stage_f_retention_multiecology",
        scheduler.compositions,
        frozen_policies,
        episode_start=episode_cursor,
        distribution_state=saved_distribution,
        health_state=saved_health,
        training_seed_base=int(stage_config["training_seed"]["base"]),
        training_seed_stride=int(stage_config["training_seed"]["stride"]),
        expert_registry_hash=str(expert_manifest["registry_hash"]),
    )
    if saved_state and isinstance(saved_state.get("rng_state"), dict):
        restore_rng_state(saved_state["rng_state"])

    budget = stage_config["budget"]
    configured_target = phase_start_saved + int(budget["additional_steps"])
    configured_target = min(configured_target, int(budget["absolute_cap_global_step"]))
    if (
        saved_state
        and saved_state.get("phase") == "stage_f_retention_multiecology"
        and args.additional_steps is None
    ):
        target = int(saved_state.get("target_global_steps", configured_target))
    elif args.additional_steps is not None:
        if args.additional_steps <= 0:
            raise ValueError("additional-steps must be positive")
        target = global_steps + int(args.additional_steps)
    else:
        target = configured_target
    if target > int(budget["absolute_cap_global_step"]):
        raise ValueError("Stage F target exceeds the 1.5M global-step cap")
    additional_steps = target - global_steps
    if additional_steps <= 0:
        print("Stage F pause state has no remaining steps; nothing to resume.")
        return 0
    if additional_steps % config.num_envs != 0:
        raise ValueError("Stage F additional steps must be divisible by num_envs")
    if args.recovery_only and args.additional_steps is None:
        raise ValueError("recovery-only requires --additional-steps")

    run_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "train",
        "milestones",
        "quick_eval",
        "formal_gate",
        "final_holdout",
        "determinism",
        "recovery",
    ):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    pool.save(run_dir / "historical_pool.json")
    write_json(run_dir / "config.json", config.to_dict())
    write_json(run_dir / "stage_f_config.json", stage_config)
    write_json(
        run_dir / "metadata.json",
        {
            "protocol": "stage_f_training_metadata_v1",
            "phase": "stage_f_retention_multiecology",
            "python": platform.python_version(),
            "pytorch": __import__("torch").__version__,
            "device": str(config.device),
            "torch_num_threads": config.torch_num_threads,
            "git_commit": current_git_commit(),
            "git_worktree_dirty": git_worktree_dirty(),
            "starting_checkpoint": str(resume_path),
            "starting_checkpoint_sha256": sha256_file(resume_path),
            "starting_global_env_steps": int(payload["global_env_steps"]),
            "starting_update_count": int(payload["update_count"]),
            "target_global_env_steps": target,
            "episode_cursor": episode_cursor,
            "curriculum_sequence": scheduler.sequence_manifest(),
            "expert_pool_registry": expert_manifest,
            "expert_bots_in_track_a_training": True,
            "new_historical_snapshots": 0,
            "track_a": "Stage F retention-aware multi-ecology training",
            "track_b": "Human Expert Bot Pool v3 frozen source",
        },
    )

    milestone_path = run_dir / "milestones.json"
    milestones = _load_milestones(milestone_path)
    phase_start = phase_start_saved
    checkpoint_steps = {
        phase_start + int(offset)
        for offset in budget["milestones"]
        if global_steps < phase_start + int(offset) <= target
    }
    checkpoint_steps.add(target)
    checkpoint_steps = {step for step in checkpoint_steps if step > global_steps}
    next_checkpoint = min(checkpoint_steps)
    latest_checkpoint = run_dir / "checkpoints/latest.pt"
    pause_path = run_dir / "pause_state.json"
    print(
        f"Stage F run={run_dir} start={global_steps} target={target} "
        f"compositions={len(scheduler.compositions)} expert_bots_in_training=True",
        flush=True,
    )
    while global_steps < target:
        boundary = min(target, next_checkpoint)
        remaining = boundary - global_steps
        if remaining <= 0 or remaining % config.num_envs != 0:
            raise RuntimeError("Stage F checkpoint boundary is not lane-divisible")
        rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
        started = time.perf_counter()
        buffer, rollout_stats = collector.collect(steps=rollout_steps)
        update_stats = updater.update(buffer)
        elapsed = max(time.perf_counter() - started, 1.0e-9)
        global_steps += rollout_steps * config.num_envs
        update_count += 1
        nan_count, inf_count = _finite_health(update_stats)
        collector.health["nan_count"] += nan_count
        collector.health["inf_count"] += inf_count
        health = dict(collector.health)
        row = {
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
            "training_samples": collector.distribution_snapshot()["total_samples"],
        }
        _append_csv(run_dir / "train/metrics.csv", row)
        write_json(run_dir / "train/opponent_distribution.json", collector.distribution_snapshot())
        write_json(
            run_dir / "train/bucket_sample_shares.json",
            bucket_sample_shares(collector.distribution_snapshot()),
        )
        write_json(run_dir / "train/health.json", health)
        print(json.dumps(row, sort_keys=True), flush=True)
        if global_steps < next_checkpoint:
            continue

        checkpoint = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
        _save_bundle(
            checkpoint=checkpoint,
            latest=latest_checkpoint,
            model=model,
            updater=updater,
            config=config,
            stage_config=stage_config,
            scheduler=scheduler,
            collector=collector,
            pool=pool,
            global_steps=global_steps,
            update_count=update_count,
            phase_start=phase_start,
            target=target,
            last_quick_eval=last_quick_eval,
            best_checkpoint=best_checkpoint,
            milestones=milestones,
            run_dir=run_dir,
            status="RECOVERY_TRAINING" if args.recovery_only else "TRAINING",
        )

        if not args.skip_quick_eval:
            eval_dir = run_dir / "quick_eval" / f"step_{global_steps:09d}"
            evaluation = _quick_eval(
                config_path=config_path,
                checkpoint=checkpoint,
                output=eval_dir,
                stage_config=stage_config,
            )
            record = milestone_record(
                global_steps,
                evaluation,
                health=collector.health,
                determinism_pass=True,
                recovery_pass=True,
                guards={
                    "sss_rank": float(stage_config["guards"]["sss_max_average_rank_regression"]),
                    "sss_margin": float(stage_config["guards"]["sss_max_score_margin_regression"]),
                    "rrr_first": float(stage_config["guards"]["rrr_max_first_place_drop"]),
                    "rrr_rank": float(stage_config["guards"]["rrr_max_average_rank_regression"]),
                    "abc_first": float(stage_config["guards"]["abc_max_first_place_drop"]),
                    "abc_rank": float(stage_config["guards"]["abc_max_average_rank_regression"]),
                },
            )
            milestones = [
                item for item in milestones if int(item.get("global_step", -1)) != global_steps
            ]
            milestones.append(record)
            milestones.sort(key=lambda item: int(item["global_step"]))
            write_json(milestone_path, milestones)
            write_json(run_dir / "milestones" / f"step_{global_steps:09d}.json", record)
            last_quick_eval = str(eval_dir)
            guard = early_stop_guard(
                milestones,
                rank_regression=float(stage_config["guards"]["sss_max_average_rank_regression"]),
                margin_regression=float(stage_config["guards"]["sss_max_score_margin_regression"]),
            )
            write_json(run_dir / "early_stop_guard.json", guard)
            # A milestone is only a provisional candidate until the final
            # determinism/recovery checks; retain its path for later gating.
            if record["hard_pass"]:
                best_checkpoint = str(checkpoint)
            _save_bundle(
                checkpoint=checkpoint,
                latest=latest_checkpoint,
                model=model,
                updater=updater,
                config=config,
                stage_config=stage_config,
                scheduler=scheduler,
                collector=collector,
                pool=pool,
                global_steps=global_steps,
                update_count=update_count,
                phase_start=phase_start,
                target=target,
                last_quick_eval=last_quick_eval,
                best_checkpoint=best_checkpoint,
                milestones=milestones,
                run_dir=run_dir,
                status="TRAINING",
            )
            if guard["triggered"]:
                _write_pause_state(
                    pause_path,
                    run_dir=run_dir,
                    checkpoint=checkpoint,
                    stage_state=load_stage_f_state(checkpoint, config) or {},
                    updater=updater,
                    status="EARLY_STOPPED",
                )
                print(f"Stage F EARLY STOP at global step {global_steps}", flush=True)
                target = global_steps
                break
        remaining_checkpoints = sorted(step for step in checkpoint_steps if step > global_steps)
        if remaining_checkpoints:
            next_checkpoint = remaining_checkpoints[0]

    distribution = collector.distribution_snapshot()
    shares = bucket_sample_shares(distribution)
    floor_check = validate_bucket_floors(shares, BUCKET_FLOORS)
    summary: dict[str, Any] = {
        "protocol": "stage_f_training_summary_v1",
        "phase": "stage_f_retention_multiecology",
        "starting_checkpoint": str(resume_path),
        "starting_checkpoint_sha256": sha256_file(resume_path),
        "starting_global_env_steps": int(payload["global_env_steps"]),
        "final_global_env_steps": global_steps,
        "additional_steps": global_steps - int(payload["global_env_steps"]),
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
        "opponent_distribution": distribution,
        "bucket_sample_shares": shares,
        "bucket_floor_check": floor_check,
        "curriculum_sequence": scheduler.sequence_manifest(),
        "milestones": milestones,
        "early_stop": json.loads((run_dir / "early_stop_guard.json").read_text(encoding="utf-8"))
        if (run_dir / "early_stop_guard.json").exists()
        else {"triggered": False, "failure_flags": []},
        "expert_bots_in_track_a_training": True,
        "new_historical_snapshots": 0,
        "expert_pool_registry": expert_manifest,
        "git_commit": current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    write_json(run_dir / "summary.json", summary)
    final_status = "EARLY_STOPPED" if summary["early_stop"]["triggered"] else "TRAINING_COMPLETE"
    state = _save_bundle(
        checkpoint=run_dir / "checkpoints" / f"step_{global_steps:09d}.pt",
        latest=latest_checkpoint,
        model=model,
        updater=updater,
        config=config,
        stage_config=stage_config,
        scheduler=scheduler,
        collector=collector,
        pool=pool,
        global_steps=global_steps,
        update_count=update_count,
        phase_start=phase_start,
        target=target,
        last_quick_eval=last_quick_eval,
        best_checkpoint=best_checkpoint,
        milestones=milestones,
        run_dir=run_dir,
        status=final_status,
    )
    # Keep the final state visible even if no milestone evaluator was run.
    write_json(run_dir / "final_stage_state.json", state)
    print(f"Stage F training complete: global_env_steps={global_steps}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
