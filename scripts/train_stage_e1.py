"""Train Stage E.1 from the frozen D0 champion with retention milestones.

This runner is intentionally separate from the Expert Bot calibration
scripts.  It imports only the existing R/S/historical Stage E policies and
never discovers or loads an Expert Bot.
"""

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
from puerto_rico.rl.stage_e1 import (
    BUCKET_A,
    BUCKET_C,
    E1CurriculumScheduler,
    bucket_sample_shares,
    default_e1_compositions,
    early_stop_guard,
    validate_bucket_minimums,
    validate_seed_namespaces,
)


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
    if not isinstance(payload, dict) or payload.get("protocol") != (
        "ppo_stage_e1_retention_repair_v1"
    ):
        raise ValueError("unsupported Stage E.1 configuration protocol")
    return payload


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


def _composition(value: str) -> OpponentComposition:
    return OpponentComposition(tuple(cast(StageEToken, item) for item in value.split("+") if item))


def _scheduler_from_config(config: dict[str, Any]) -> E1CurriculumScheduler:
    raw = config.get("curriculum", {}).get("compositions", {})
    if not isinstance(raw, dict):
        raise ValueError("E1 config curriculum compositions must be an object")
    configured = [
        str(item)
        for bucket in (BUCKET_A, "mixed_strategic", BUCKET_C)
        for item in raw.get(bucket, [])
    ]
    expected = [item.name for item in default_e1_compositions()]
    # The config records the authoritative bucket contents; the code supplies
    # the fixed interleaving.  Refuse a silent distribution change.
    if not configured or not all(name in configured for name in set(expected)):
        raise ValueError("E1 config does not contain all required bucket compositions")
    scheduler = E1CurriculumScheduler(default_e1_compositions())
    return scheduler


def _stage_state(
    *,
    run_dir: Path,
    phase_start: int,
    target: int,
    global_steps: int,
    update_count: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
    scheduler: E1CurriculumScheduler,
    seed_check: dict[str, Any],
    last_quick_eval: str | None,
    best_retention_safe: str | None,
) -> dict[str, Any]:
    return {
        "protocol": "stage_e1_checkpoint_state_v1",
        "phase": "e1_retention_repair",
        "phase_start_global_steps": phase_start,
        "target_global_steps": target,
        "global_env_steps": global_steps,
        "update_count": update_count,
        "historical_pool": pool.to_dict(),
        "curriculum": collector.state_snapshot(),
        "curriculum_sequence": scheduler.sequence_manifest(),
        "seed_namespaces": seed_check,
        "last_completed_quick_eval": last_quick_eval,
        "best_retention_safe_checkpoint": best_retention_safe,
        "expert_bots_in_training": False,
    }


def _write_pause_state(
    path: Path,
    *,
    phase: str,
    run_dir: Path,
    checkpoint: Path,
    global_steps: int,
    update_count: int,
    target: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
    last_quick_eval: str | None,
    best_retention_safe: str | None,
    optimizer_state_entries: int,
    status: str = "TRAINING",
) -> None:
    write_json(
        path,
        {
            "protocol": "ppo_stage_e1_pause_state_v1",
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "status": status,
            "phase": phase,
            "run_dir": str(run_dir),
            "latest_safe_checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256_file(checkpoint),
            "global_step": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "target_global_step": target,
            "optimizer_continuity": {
                "state_entries": optimizer_state_entries,
                "loaded": optimizer_state_entries > 0,
            },
            "curriculum_cursor": collector.next_episode_id,
            "seed_cursor": collector.next_episode_id,
            "historical_pool": pool.to_dict(),
            "last_completed_quick_eval": last_quick_eval,
            "best_retention_safe_checkpoint": best_retention_safe,
            "continue_command": f"python scripts/resume_stage_e1.py --pause-state {path}",
        },
    )


def _save_bundle(
    *,
    checkpoint: Path,
    latest: Path,
    model: Any,
    updater: PPOUpdater,
    config: PPOConfig,
    run_dir: Path,
    phase_start: int,
    target: int,
    global_steps: int,
    update_count: int,
    pool: HistoricalPolicyPool,
    collector: LimitedSelfPlayPPORollout,
    scheduler: E1CurriculumScheduler,
    seed_check: dict[str, Any],
    last_quick_eval: str | None,
    best_retention_safe: str | None,
    status: str = "TRAINING",
) -> None:
    stage_state = _stage_state(
        run_dir=run_dir,
        phase_start=phase_start,
        target=target,
        global_steps=global_steps,
        update_count=update_count,
        pool=pool,
        collector=collector,
        scheduler=scheduler,
        seed_check=seed_check,
        last_quick_eval=last_quick_eval,
        best_retention_safe=best_retention_safe,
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
        stage_state,
    )
    save_stage_e_checkpoint(
        latest,
        model,
        updater.optimizer,
        config,
        global_steps,
        update_count,
        config.seed,
        collector.next_episode_id,
        stage_state,
    )
    sidecar = checkpoint.with_suffix(".json")
    write_json(
        sidecar,
        {
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256_file(checkpoint),
            "global_env_steps": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "health": dict(collector.health),
            "opponent_distribution": collector.distribution_snapshot(),
            "bucket_sample_shares": bucket_sample_shares(collector.distribution_snapshot()),
            "stage_e1_state": stage_state,
        },
    )
    _write_pause_state(
        run_dir.parent / "pause_state.json",
        phase="e1_retention_repair",
        run_dir=run_dir,
        checkpoint=checkpoint,
        global_steps=global_steps,
        update_count=update_count,
        target=target,
        pool=pool,
        collector=collector,
        last_quick_eval=last_quick_eval,
        best_retention_safe=best_retention_safe,
        optimizer_state_entries=len(updater.optimizer.state_dict()["state"]),
        status=status,
    )


def _quick_eval(
    *,
    config_path: Path,
    checkpoint: Path,
    output: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    quick = config["quick_eval"]
    command = [
        sys.executable,
        "scripts/evaluate_stage_e1.py",
        "--config",
        str(config_path),
        "--checkpoint",
        str(checkpoint),
        "--seed-set",
        str(quick["seed_set"]),
        "--output",
        str(output),
        "--workers",
        str(int(quick.get("workers", 1))),
        "--bootstrap-replicates",
        str(int(quick["bootstrap_replicates"])),
        "--protocol",
        *[str(item) for item in quick["protocols"]],
    ]
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"E1 quick evaluation failed with exit code {completed.returncode}")
    payload = json.loads((output / "results.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("E1 quick evaluation results must contain an object")
    return payload


def _metric_delta(result: dict[str, Any]) -> dict[str, float]:
    learner = result["learner"]["summary"]["agents"]["E"]
    baseline = result["baseline"]["summary"]["agents"]["BASELINE"]
    return {
        "first_place_delta": float(learner["first_place_rate"])
        - float(baseline["first_place_rate"]),
        "average_rank_improvement": float(baseline["average_rank"])
        - float(learner["average_rank"]),
        "average_score_margin_delta": float(learner["average_score_margin"])
        - float(baseline["average_score_margin"]),
    }


def _milestone_record(step: int, results: dict[str, Any]) -> dict[str, Any]:
    deltas = {
        "rrr": _metric_delta(results["E+RRR"]),
        "sss": _metric_delta(results["E+SSS"]),
        "d0_anchored": _metric_delta(results["E+D0+D0+D0"]),
        "abc": _metric_delta(results["E+ABC"]),
    }
    sss = deltas["sss"]
    return {
        "global_step": step,
        "deltas": deltas,
        "strategic_delta": sss,
        "strategic_retention_pass": (
            sss["first_place_delta"] >= -0.05
            and sss["average_rank_improvement"] >= -0.25
        ),
        "random_retention_pass": deltas["rrr"]["first_place_delta"] >= -0.15,
        "historical_retention_pass": (
            deltas["abc"]["first_place_delta"] >= -0.10
            and deltas["abc"]["average_rank_improvement"] >= -0.15
        ),
        "evaluation_results": results,
    }


def _load_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("E1 milestone records must be a list of objects")
    return [dict(item) for item in payload]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e1_retention_repair.json"),
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e1_retention_repair"),
    )
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--additional-steps", type=int, default=None)
    parser.add_argument("--recovery-only", action="store_true")
    parser.add_argument("--skip-quick-eval", action="store_true")
    args = parser.parse_args()

    stage_config = _load_config(args.config)
    base_config_path = Path(str(stage_config["base_config"]))
    config = _load_ppo_config(base_config_path)
    schema = stage_config["schema"]
    if (
        config.reward_type != "terminal_rank"
        or config.hidden_dims != (128, 128)
        or schema["action_schema_version"] != 3
        or schema["observation_schema_version"] != 2
    ):
        raise ValueError("Stage E.1 requires the frozen terminal-rank 128-128 PPO contract")
    seed_everything(config.seed)
    configure_torch_threads(config.torch_num_threads)
    seed_check = validate_seed_namespaces(stage_config["seed_sets"])
    if seed_check["status"] != "PASS":
        raise ValueError(f"E1 seed namespaces overlap: {seed_check['overlap']}")

    stage_config["starting_champion"]["checkpoint"] = str(
        stage_config["starting_champion"]["checkpoint"]
    )
    start_path = Path(str(stage_config["starting_champion"]["checkpoint"]))
    resume_path = args.resume or start_path
    if not resume_path.exists():
        raise FileNotFoundError(f"E1 resume checkpoint does not exist: {resume_path}")
    if args.resume is None:
        actual = sha256_file(resume_path)
        expected = str(stage_config["starting_champion"]["sha256"]).upper()
        if actual != expected:
            raise ValueError(f"official D0 SHA-256 mismatch: {actual} != {expected}")

    scheduler = _scheduler_from_config(stage_config)
    compositions = scheduler.compositions
    model = build_policy(config).to(config.device)
    updater = PPOUpdater(model, config)
    payload = load_checkpoint(resume_path, model, updater.optimizer, config)
    stage_state = load_stage_e_state(resume_path, config)
    global_steps = int(payload["global_env_steps"])
    update_count = int(payload["update_count"])
    episode_cursor = int(payload.get("episode_cursor", 0))
    saved_curriculum: dict[str, Any] | None = None
    saved_last_quick_eval: str | None = None
    saved_best_retention_safe: str | None = None
    if isinstance(stage_state, dict):
        raw_curriculum = stage_state.get("curriculum")
        if isinstance(raw_curriculum, dict):
            saved_curriculum = raw_curriculum
            episode_cursor = int(raw_curriculum.get("next_episode_id", episode_cursor))
        if stage_state.get("last_completed_quick_eval") is not None:
            saved_last_quick_eval = str(stage_state["last_completed_quick_eval"])
        if stage_state.get("best_retention_safe_checkpoint") is not None:
            saved_best_retention_safe = str(stage_state["best_retention_safe_checkpoint"])

    pool = HistoricalPolicyPool.from_stage_config(stage_config)
    if isinstance(stage_state, dict) and isinstance(stage_state.get("historical_pool"), dict):
        pool = HistoricalPolicyPool.from_dict(stage_state["historical_pool"])
    pool.assert_integrity()
    frozen_policies = load_model_policies(pool.candidate_payloads())

    phase_start = global_steps
    target = global_steps + int(stage_config["budget"]["additional_steps"])
    if isinstance(stage_state, dict) and stage_state.get("phase") == "e1_retention_repair":
        phase_start = int(stage_state.get("phase_start_global_steps", global_steps))
        saved_target = int(stage_state.get("target_global_steps", target))
        target = (
            saved_target
            if args.additional_steps is None
            else global_steps + args.additional_steps
        )
    elif args.additional_steps is not None:
        target = global_steps + args.additional_steps
    if args.recovery_only:
        if args.additional_steps is None or args.additional_steps <= 0:
            raise ValueError("recovery-only requires positive --additional-steps")
    elif target - global_steps > int(stage_config["budget"]["additional_steps"]):
        raise ValueError("E1 training exceeds its 200k configured budget")
    additional_steps = target - global_steps
    if additional_steps <= 0:
        print("E1 pause state has no remaining steps; nothing to resume.")
        return 0
    if additional_steps % config.num_envs != 0:
        raise ValueError("E1 additional steps must be divisible by num_envs")

    distribution_state = None
    health_state = None
    if saved_curriculum is not None:
        raw_distribution = saved_curriculum.get("distribution")
        raw_health = saved_curriculum.get("health")
        if isinstance(raw_distribution, dict):
            distribution_state = raw_distribution
        if isinstance(raw_health, dict):
            health_state = {key: int(value) for key, value in raw_health.items()}
    collector = LimitedSelfPlayPPORollout(
        model,
        config,
        "e1_retention_repair",
        compositions,
        frozen_policies,
        episode_start=episode_cursor,
        distribution_state=distribution_state,
        health_state=health_state,
        training_seed_base=int(stage_config["training_seed"]["base"]),
        training_seed_stride=int(stage_config["training_seed"]["stride"]),
    )
    run_dir = args.run_dir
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
    write_json(run_dir / "stage_e1_config.json", stage_config)
    write_json(
        run_dir / "metadata.json",
        {
            "protocol": "stage_e1_training_metadata_v1",
            "phase": "e1_retention_repair",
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
            "action_schema_version": 3,
            "observation_schema_version": 2,
            "ruleset_version": "basic-4p-v1",
            "reward_type": config.reward_type,
            "curriculum_sequence": scheduler.sequence_manifest(),
            "seed_namespaces": seed_check,
            "expert_bots_in_training": False,
        },
    )

    records_path = run_dir / "milestones.json"
    milestone_records = _load_records(records_path)
    configured_offsets = tuple(int(item) for item in stage_config["budget"]["milestones"])
    checkpoint_steps = {
        phase_start + offset
        for offset in configured_offsets
        if global_steps < phase_start + offset <= target
    }
    checkpoint_steps.add(target)
    checkpoint_steps = {item for item in checkpoint_steps if item > global_steps}
    next_checkpoint = min(checkpoint_steps)
    last_quick_eval = saved_last_quick_eval
    best_retention_safe = saved_best_retention_safe
    pause_path = run_dir.parent / "pause_state.json"
    latest_checkpoint = run_dir / "checkpoints" / "latest.pt"
    print(
        f"Stage E.1 run={run_dir} start={global_steps} target={target} "
        f"compositions={len(compositions)} expert_bots_in_training=False"
    )
    while global_steps < target:
        boundary = min(target, next_checkpoint)
        remaining = boundary - global_steps
        if remaining <= 0 or remaining % config.num_envs != 0:
            raise RuntimeError("E1 checkpoint boundary is not lane-divisible")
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
        _append_csv(run_dir / "train" / "metrics.csv", row)
        write_json(
            run_dir / "train" / "opponent_distribution.json",
            collector.distribution_snapshot(),
        )
        write_json(run_dir / "train" / "health.json", health)
        print(json.dumps(row, sort_keys=True))
        if global_steps < next_checkpoint:
            continue
        checkpoint = run_dir / "checkpoints" / f"step_{global_steps:09d}.pt"
        _save_bundle(
            checkpoint=checkpoint,
            latest=latest_checkpoint,
            model=model,
            updater=updater,
            config=config,
            run_dir=run_dir,
            phase_start=phase_start,
            target=target,
            global_steps=global_steps,
            update_count=update_count,
            pool=pool,
            collector=collector,
            scheduler=scheduler,
            seed_check=seed_check,
            last_quick_eval=last_quick_eval,
            best_retention_safe=best_retention_safe,
            status="RECOVERY_TRAINING" if args.recovery_only else "TRAINING",
        )
        if not args.recovery_only and not args.skip_quick_eval:
            eval_dir = run_dir / "quick_eval" / f"step_{global_steps:09d}"
            results = _quick_eval(
                config_path=args.config,
                checkpoint=checkpoint,
                output=eval_dir,
                config=stage_config,
            )
            record = _milestone_record(global_steps, results)
            milestone_records = [
                item
                for item in milestone_records
                if int(item.get("global_step", -1)) != global_steps
            ] + [record]
            milestone_records.sort(key=lambda item: int(item["global_step"]))
            write_json(records_path, milestone_records)
            write_json(run_dir / "milestones" / f"step_{global_steps:09d}.json", record)
            last_quick_eval = str(eval_dir)
            guard = early_stop_guard(milestone_records)
            write_json(run_dir / "early_stop_guard.json", guard)
            safe = [
                item
                for item in milestone_records
                if bool(item.get("strategic_retention_pass", False))
            ]
            if safe:
                best_retention_safe = str(
                    run_dir / "checkpoints" / f"step_{int(safe[-1]['global_step']):09d}.pt"
                )
            if guard["triggered"]:
                _write_pause_state(
                    pause_path,
                    phase="e1_retention_repair",
                    run_dir=run_dir,
                    checkpoint=checkpoint,
                    global_steps=global_steps,
                    update_count=update_count,
                    target=global_steps,
                    pool=pool,
                    collector=collector,
                    last_quick_eval=last_quick_eval,
                    best_retention_safe=best_retention_safe,
                    optimizer_state_entries=len(updater.optimizer.state_dict()["state"]),
                    status="EARLY_STOPPED",
                )
                print(f"E1 EARLY STOP at global step {global_steps}")
                target = global_steps
                break
            _write_pause_state(
                pause_path,
                phase="e1_retention_repair",
                run_dir=run_dir,
                checkpoint=checkpoint,
                global_steps=global_steps,
                update_count=update_count,
                target=target,
                pool=pool,
                collector=collector,
                last_quick_eval=last_quick_eval,
                best_retention_safe=best_retention_safe,
                optimizer_state_entries=len(updater.optimizer.state_dict()["state"]),
                status="TRAINING",
            )
        remaining_checkpoints = sorted(item for item in checkpoint_steps if item > global_steps)
        if remaining_checkpoints:
            next_checkpoint = remaining_checkpoints[0]

    distribution = collector.distribution_snapshot()
    shares = bucket_sample_shares(distribution)
    bucket_check = validate_bucket_minimums(
        shares,
        minimum=float(stage_config["curriculum"]["bucket_minimum"]),
    )
    summary: dict[str, Any] = {
        "protocol": "stage_e1_training_summary_v1",
        "phase": "e1_retention_repair",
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
        "bucket_minimum_check": bucket_check,
        "curriculum_sequence": scheduler.sequence_manifest(),
        "seed_namespaces": seed_check,
        "milestones": milestone_records,
        "early_stop": json.loads((run_dir / "early_stop_guard.json").read_text(encoding="utf-8"))
        if (run_dir / "early_stop_guard.json").exists()
        else {"triggered": False, "failure_flags": []},
        "expert_bots_in_training": False,
        "git_commit": current_git_commit(),
        "git_worktree_dirty": git_worktree_dirty(),
    }
    write_json(run_dir / "summary.json", summary)
    _write_pause_state(
        pause_path,
        phase="e1_retention_repair",
        run_dir=run_dir,
        checkpoint=latest_checkpoint,
        global_steps=global_steps,
        update_count=update_count,
        target=target,
        pool=pool,
        collector=collector,
        last_quick_eval=last_quick_eval,
        best_retention_safe=best_retention_safe,
        optimizer_state_entries=len(updater.optimizer.state_dict()["state"]),
        status="RECOVERY_COMPLETE" if args.recovery_only else (
            "EARLY_STOPPED" if summary["early_stop"]["triggered"] else "TRAINING_COMPLETE"
        ),
    )
    print(f"Stage E.1 training complete: global_env_steps={global_steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
