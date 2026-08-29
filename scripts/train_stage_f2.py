"""Run the controlled, resumable Stage F.2 PPO training protocol."""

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
from puerto_rico.rl.expert_v4 import expert_pool_v4_manifest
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
from puerto_rico.rl.stage_f1 import simulate_sample_weighted_curriculum, validate_sample_floors
from puerto_rico.rl.stage_f2 import (
    F2_PHASE,
    OFFICIAL_D0_SHA256,
    OFFICIAL_D0_STEP,
    StageF2PPORollout,
    checkpoint_identity,
    compositions_from_config,
    load_stage_f2_state,
    restore_f2_rng_state,
    save_stage_f2_checkpoint,
    validate_f2_config,
    verify_frozen_opponents,
)
from puerto_rico.rl.stage_f2_eval import (
    f2_milestone_record,
    run_f2_protocols,
    summarize_f2_table,
)
from puerto_rico.rl.stage_f_eval import conversion_guard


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
        raise ValueError("Stage F.2 config must contain an object")
    contract = validate_f2_config(payload)
    if contract["status"] != "PASS":
        raise ValueError(f"Stage F.2 configuration contract failed: {contract}")
    return payload


def _absolute_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _absolute_pool_config(root: Path, stage_config: dict[str, Any]) -> dict[str, Any]:
    """Copy the JSON registry with paths made explicit for worker processes."""

    result = cast(dict[str, Any], json.loads(json.dumps(stage_config)))
    result["base_config"] = str(_absolute_path(root, stage_config["base_config"]))
    starting = result["starting_champion"]
    starting["checkpoint"] = str(_absolute_path(root, starting["checkpoint"]))
    for candidate in result["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute_path(root, candidate["checkpoint"]))
        candidate["config"] = str(_absolute_path(root, candidate["config"]))
    return result


def _absolute_payloads(root: Path, pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    return [
        {
            "id": str(item["id"]),
            "checkpoint": str(_absolute_path(root, item["checkpoint"])),
            "config": str(_absolute_path(root, item["config"])),
        }
        for item in pool.candidate_payloads()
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
                raise RuntimeError(f"Stage F.2 training lock is held by PID {pid}") from error
            else:
                raise RuntimeError(f"Stage F.2 training process is already running with PID {pid}")
        path.unlink()
    write_json(path, {"pid": os.getpid(), "started_at": time.time(), "phase": F2_PHASE})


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
        probe.write_text("stage_f2", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise RuntimeError(f"Stage F.2 run directory is not writable: {directory}") from error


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
        raise ValueError("Stage F.2 may resume only from official D0 or its own checkpoint")
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def _health(update_stats: Mapping[str, float], collector: StageF2PPORollout) -> dict[str, int]:
    collector.health["nan_count"] += sum(
        math.isnan(float(value)) for value in update_stats.values()
    )
    collector.health["inf_count"] += sum(
        math.isinf(float(value)) for value in update_stats.values()
    )
    return dict(collector.health)


def _stage_state(
    *,
    stage_config: Mapping[str, Any],
    collector: StageF2PPORollout,
    pool: HistoricalPolicyPool,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    parent_checkpoint: Path,
    last_quick_eval: str | None,
    milestones: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    state = collector.state_snapshot()
    manifest = expert_pool_v4_manifest()
    return {
        "protocol": "stage_f2_checkpoint_state_v1",
        "phase": F2_PHASE,
        "phase_start_global_steps": phase_start,
        "target_global_steps": target,
        "global_env_steps": global_steps,
        "update_count": update_count,
        "episode_cursor": collector.next_episode_id,
        "curriculum_cursor": collector.next_episode_id,
        "seed_cursor": collector.sample_scheduler.seed_cursor,
        "curriculum": state,
        "distribution": collector.distribution_snapshot(),
        "sample_weighted_scheduler": collector.sample_scheduler.state_snapshot(),
        "historical_frozen_opponent_registry": pool.to_dict(),
        "opponent_registry": manifest,
        "opponent_hashes": collector.opponent_hashes,
        "expert_bots_in_training": True,
        "new_historical_snapshots": 0,
        "parent_checkpoint": str(parent_checkpoint),
        "parent_checkpoint_sha256": sha256_file(parent_checkpoint),
        "last_completed_quick_eval": last_quick_eval,
        "milestones": [dict(item) for item in milestones],
        "rng_state": state["rng_state"],
        "health": dict(collector.health),
        "training_seed": dict(stage_config["training_seed"]),
        "duplicate_training": False,
    }


def _save_bundle(
    *,
    checkpoint: Path,
    latest: Path,
    model: Any,
    updater: PPOUpdater,
    config: PPOConfig,
    stage_config: Mapping[str, Any],
    collector: StageF2PPORollout,
    pool: HistoricalPolicyPool,
    global_steps: int,
    update_count: int,
    phase_start: int,
    target: int,
    parent_checkpoint: Path,
    last_quick_eval: str | None,
    milestones: Sequence[Mapping[str, Any]],
    status: str,
    write_fixed: bool = True,
) -> dict[str, Any]:
    state = _stage_state(
        stage_config=stage_config,
        collector=collector,
        pool=pool,
        global_steps=global_steps,
        update_count=update_count,
        phase_start=phase_start,
        target=target,
        parent_checkpoint=parent_checkpoint,
        last_quick_eval=last_quick_eval,
        milestones=milestones,
    )
    if write_fixed:
        save_stage_f2_checkpoint(
            checkpoint,
            model,
            updater.optimizer,
            config,
            global_env_steps=global_steps,
            update_count=update_count,
            seed=config.seed,
            episode_cursor=collector.next_episode_id,
            stage_f2_state=state,
        )
    save_stage_f2_checkpoint(
        latest,
        model,
        updater.optimizer,
        config,
        global_env_steps=global_steps,
        update_count=update_count,
        seed=config.seed,
        episode_cursor=collector.next_episode_id,
        stage_f2_state=state,
    )
    if write_fixed:
        write_json(
            checkpoint.with_suffix(".json"),
            {
                "protocol": "stage_f2_checkpoint_sidecar_v1",
                "status": status,
                "checkpoint": str(checkpoint),
                "checkpoint_sha256": sha256_file(checkpoint),
                "global_env_steps": global_steps,
                "update_count": update_count,
                "episode_cursor": collector.next_episode_id,
                "opponent_distribution": collector.distribution_snapshot(),
                "sample_weighted_scheduler": collector.sample_scheduler.state_snapshot(),
                "stage_f2_state": state,
            },
        )
    write_json(
        latest.with_suffix(".json"),
        {
            "protocol": "stage_f2_latest_checkpoint_sidecar_v1",
            "status": status,
            "checkpoint": str(latest),
            "checkpoint_sha256": sha256_file(latest),
            "global_env_steps": global_steps,
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "stage_f2_state": state,
        },
    )
    write_json(
        latest.parent.parent / "pause_state.json",
        {
            "protocol": "ppo_stage_f2_pause_state_v1",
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
            "opponent_registry_hash": state["opponent_registry"]["registry_hash"],
            "continue_command": (
                f"python scripts/train_stage_f2.py --run-dir {latest.parent.parent}"
            ),
        },
    )
    return state


def _quick_eval(
    *,
    root: Path,
    stage_config: Mapping[str, Any],
    base_config: Path,
    checkpoint: Path,
    pool: HistoricalPolicyPool,
    output: Path,
) -> dict[str, Any]:
    spec = stage_config["milestone_quick_eval"]
    seeds = range(int(spec["seed_start"]), int(spec["seed_start"]) + int(spec["seed_count"]))
    raw = run_f2_protocols(
        seeds=tuple(seeds),
        protocols=tuple(str(item) for item in spec["protocols"]),
        candidate_checkpoint=checkpoint,
        baseline_checkpoint=_absolute_path(root, stage_config["starting_champion"]["checkpoint"]),
        base_config=base_config,
        frozen_payloads=_absolute_payloads(root, pool),
        workers=16,
    )
    summaries = {
        name: summarize_f2_table(
            data["candidate_rows"],
            data["baseline_rows"],
            bootstrap_replicates=int(spec["bootstrap_replicates"]),
            bootstrap_seed=159000 + index * 17,
        )
        for index, (name, data) in enumerate(raw.items())
    }
    write_json(output / "results.json", summaries)
    return summaries


def _early_stop_triggered(
    milestones: Sequence[Mapping[str, Any]], stage_config: Mapping[str, Any]
) -> bool:
    """Apply the fixed two-milestone SSS collapse stop rule."""

    if len(milestones) < 2:
        return False
    guard = stage_config["guards"]
    recent = milestones[-2:]
    for record in recent:
        protocols = record.get("protocols", {})
        q2 = protocols.get("Q2_SSS", {}) if isinstance(protocols, Mapping) else {}
        deltas = q2.get("deltas", {}) if isinstance(q2, Mapping) else {}
        if not isinstance(deltas, Mapping):
            return False
        if not (
            float(deltas.get("average_rank_improvement", 0.0))
            < -float(guard["sss_max_average_rank_regression"])
            and float(deltas.get("average_score_margin_delta", 0.0))
            < -float(guard["sss_max_score_margin_regression"])
            and not conversion_guard(
                deltas,
                conversion_delta_fail=float(guard["conversion_rate_delta_fail"]),
                unused_goods_delta_fail=float(guard["unused_goods_delta_fail"]),
            )["pass"]
        ):
            return False
    return True


def _dry_run(root: Path, stage_config: Mapping[str, Any], output: Path) -> int:
    expected = int(stage_config["dry_run"]["equivalent_env_steps"])
    result = simulate_sample_weighted_curriculum(expected)
    write_json(output / "summary.json", result)
    print(
        json.dumps(
            {
                "status": result["validation"]["status"],
                "env_steps": result["total_env_steps"],
                "no_ppo_update": True,
            },
            sort_keys=True,
        )
    )
    if result["validation"]["status"] != "PASS":
        raise RuntimeError("Stage F.2 scheduler dry-run failed its sample floors")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f2_cross_round_sample_weighted.json")
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_f2_sample_weighted_cross_round"),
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
        return _dry_run(root, stage_config, _absolute_path(root, args.run_dir) / "dry_run")

    formal_run_dir = _absolute_path(root, args.run_dir)
    run_dir = formal_run_dir / "smoke" if args.smoke else formal_run_dir
    _assert_writable(run_dir)
    lock_path = run_dir / "active_training.lock"
    _write_lock(lock_path)
    try:
        contract = verify_frozen_opponents(stage_config, root)
        if contract["status"] != "PASS":
            raise RuntimeError(f"frozen opponent preflight failed: {contract}")
        d0 = _absolute_path(root, stage_config["starting_champion"]["checkpoint"])
        if sha256_file(d0) != OFFICIAL_D0_SHA256:
            raise RuntimeError("official D0 SHA-256 mismatch; Stage F.2 STOP")

        base_config_path = _absolute_path(root, stage_config["base_config"])
        config = _load_ppo_config(base_config_path)
        if config.reward_type != "terminal_rank" or config.hidden_dims != (128, 128):
            raise RuntimeError("Stage F.2 PPO network contract mismatch")
        if ActionCodec.schema_version != 3 or OBSERVATION_SCHEMA_VERSION != 2:
            raise RuntimeError("Stage F.2 schema contract mismatch")
        seed_everything(config.seed)
        configure_torch_threads(config.torch_num_threads)

        resume_path = _resolve_resume(root, stage_config, run_dir, args.resume)
        is_d0 = resume_path == d0
        if is_d0 and sha256_file(resume_path) != OFFICIAL_D0_SHA256:
            raise RuntimeError("D0 identity changed during preflight")
        model = build_policy(config).to(config.device)
        updater = PPOUpdater(model, config)
        payload = load_checkpoint(resume_path, model, updater.optimizer, config)
        if is_d0 and int(payload["global_env_steps"]) != OFFICIAL_D0_STEP:
            raise RuntimeError("official D0 global step is not 1,300,000")
        saved_state = load_stage_f2_state(resume_path, config)
        if not is_d0 and saved_state is None:
            raise RuntimeError("F.2 resume checkpoint has no recovery state")

        pool_config = _absolute_pool_config(root, stage_config)
        pool = HistoricalPolicyPool.from_stage_config(pool_config)
        if saved_state and isinstance(saved_state.get("historical_frozen_opponent_registry"), dict):
            pool = HistoricalPolicyPool.from_dict(
                saved_state["historical_frozen_opponent_registry"]
            )
        pool.assert_integrity()
        pool_payloads = _absolute_payloads(root, pool)
        frozen_policies = load_model_policies(pool_payloads)
        expert_manifest = expert_pool_v4_manifest()
        if saved_state:
            old_manifest = saved_state.get("opponent_registry", {})
            if (
                not isinstance(old_manifest, dict)
                or old_manifest.get("registry_hash") != expert_manifest["registry_hash"]
            ):
                raise RuntimeError("opponent registry hash drift on resume")

        scheduler_state = saved_state.get("sample_weighted_scheduler") if saved_state else None
        if scheduler_state is not None and not isinstance(scheduler_state, Mapping):
            raise RuntimeError("saved F.2 scheduler state is malformed")
        episode_cursor = int(saved_state["episode_cursor"]) if saved_state else 0
        distribution = saved_state.get("distribution") if saved_state else None
        health = saved_state.get("health") if saved_state else None
        compositions = compositions_from_config(stage_config)
        opponent_hashes = {item.snapshot_id: item.sha256 for item in pool.snapshots}
        opponent_hashes.update(
            {str(item["label"]): str(item["config_hash"]) for item in expert_manifest["bots"]}
        )
        collector = StageF2PPORollout(
            model,
            config,
            F2_PHASE,
            compositions,
            frozen_policies,
            episode_start=episode_cursor,
            distribution_state=distribution if isinstance(distribution, Mapping) else None,
            health_state=health if isinstance(health, Mapping) else None,
            training_seed_base=int(stage_config["training_seed"]["base"]),
            training_seed_stride=int(stage_config["training_seed"]["stride"]),
            scheduler_state=scheduler_state if isinstance(scheduler_state, Mapping) else None,
            stage_state=saved_state,
            opponent_registry=expert_manifest,
            opponent_hashes=opponent_hashes,
        )
        if saved_state and isinstance(saved_state.get("rng_state"), Mapping):
            restore_f2_rng_state(saved_state["rng_state"], collector.lanes)

        global_steps = int(payload["global_env_steps"])
        update_count = int(payload["update_count"])
        phase_start = OFFICIAL_D0_STEP
        budget = stage_config["budget"]
        default_target = min(
            phase_start + int(budget["additional_steps"]), int(budget["absolute_cap_global_step"])
        )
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
        if target > int(budget["absolute_cap_global_step"]):
            raise RuntimeError("Stage F.2 target exceeds global step 1,500,000")
        if target <= global_steps:
            print(
                json.dumps(
                    {"status": "ALREADY_COMPLETE", "global_step": global_steps}, sort_keys=True
                )
            )
            return 0

        for name in (
            "checkpoints",
            "milestone_eval",
            "guards",
            "sample_accounting",
            "cross_round_diagnostics",
            "fixed_prefix",
            "final_holdout",
            "formal_gate",
            "recovery",
            "determinism",
            "seed_manifests",
        ):
            (run_dir / name).mkdir(parents=True, exist_ok=True)
        (run_dir / "smoke").mkdir(parents=True, exist_ok=True) if not args.smoke else None
        write_json(run_dir / "config.json", config.to_dict())
        write_json(run_dir / "stage_f2_config.json", stage_config)
        write_json(
            run_dir / "manifest.json",
            {
                "protocol": "stage_f2_training_manifest_v1",
                "phase": F2_PHASE,
                "python": platform.python_version(),
                "pytorch": __import__("torch").__version__,
                "device": str(config.device),
                "starting_checkpoint": str(resume_path),
                "starting_checkpoint_sha256": sha256_file(resume_path),
                "starting_global_env_steps": int(payload["global_env_steps"]),
                "starting_update_count": int(payload["update_count"]),
                "target_global_env_steps": target,
                "official_d0": {"step": OFFICIAL_D0_STEP, "sha256": OFFICIAL_D0_SHA256},
                "expert_pool": expert_manifest,
                "historical_pool": pool.to_dict(),
                "opponent_hashes": opponent_hashes,
                "curriculum": collector.sample_scheduler.sequence_manifest(),
                "warmup_steps": int(stage_config["guards"]["warmup_steps"]),
                "recovery_window_steps": int(stage_config["guards"]["recovery_window_steps"]),
                "duplicate_training": False,
                "git_commit": current_git_commit(),
                "git_worktree_dirty": git_worktree_dirty(),
            },
        )
        milestones_path = run_dir / "milestones.json"
        milestones: list[dict[str, Any]] = []
        if milestones_path.exists():
            raw_milestones = json.loads(milestones_path.read_text(encoding="utf-8"))
            if isinstance(raw_milestones, list):
                milestones = [dict(item) for item in raw_milestones if isinstance(item, dict)]
        checkpoint_steps = {
            phase_start + int(offset)
            for offset in budget["milestones"]
            if global_steps < phase_start + int(offset) <= target
        }
        checkpoint_steps.add(target)
        next_checkpoint = min(step for step in checkpoint_steps if step > global_steps)
        latest = run_dir / "checkpoints" / "latest.pt"
        parent_checkpoint = resume_path
        saved_last_quick_eval = (
            saved_state.get("last_completed_quick_eval") if saved_state else None
        )
        last_quick_eval: str | None = (
            str(saved_last_quick_eval) if saved_last_quick_eval is not None else None
        )
        early_stop = False
        print(f"Stage F.2 run={run_dir} start={global_steps} target={target}", flush=True)
        while global_steps < target:
            boundary = min(target, next_checkpoint)
            remaining = boundary - global_steps
            if remaining <= 0 or remaining % config.num_envs != 0:
                raise RuntimeError("Stage F.2 checkpoint boundary is not lane-divisible")
            rollout_steps = min(config.rollout_steps, remaining // config.num_envs)
            started = time.perf_counter()
            buffer, rollout_stats = collector.collect(steps=rollout_steps)
            update_stats = updater.update(buffer)
            elapsed = max(time.perf_counter() - started, 1.0e-9)
            global_steps += rollout_steps * config.num_envs
            update_count += 1
            health_now = _health(update_stats, collector)
            if any(
                health_now[key]
                for key in ("nan_count", "inf_count", "illegal_actions", "empty_mask_failures")
            ):
                raise RuntimeError("Stage F.2 immediate health STOP")
            distribution = collector.sample_scheduler.sample_shares()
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
                "HISTORICAL_share": distribution["HISTORICAL"],
                "STRATEGIC_HEAVY_share": distribution["STRATEGIC_HEAVY"],
                "HUMAN_EXPERT_STYLES_share": distribution["HUMAN_EXPERT_STYLES"],
                "MIXED_ANCHORS_share": distribution["MIXED_ANCHORS"],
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

            # latest.pt is updated every PPO update so a terminal disconnect
            # loses at most one bounded rollout, while fixed milestone files
            # remain immutable audit points.
            _save_bundle(
                checkpoint=run_dir / "checkpoints" / f"step_{global_steps:09d}.pt",
                latest=latest,
                model=model,
                updater=updater,
                config=config,
                stage_config=stage_config,
                collector=collector,
                pool=pool,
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

            if not args.smoke and not args.skip_quick_eval:
                eval_dir = run_dir / "milestone_eval" / f"step_{global_steps:09d}"
                summaries = _quick_eval(
                    root=root,
                    stage_config=stage_config,
                    base_config=base_config_path,
                    checkpoint=run_dir / "checkpoints" / f"step_{global_steps:09d}.pt",
                    pool=pool,
                    output=eval_dir,
                )
                record = f2_milestone_record(
                    global_steps,
                    summaries,
                    sample_shares=collector.sample_scheduler.sample_shares(),
                    health=collector.health,
                )
                record["checkpoint"] = str(run_dir / "checkpoints" / f"step_{global_steps:09d}.pt")
                record["checkpoint_sha256"] = sha256_file(record["checkpoint"])
                milestones = [
                    item for item in milestones if int(item.get("global_step", -1)) != global_steps
                ]
                milestones.append(record)
                milestones.sort(key=lambda item: int(item["global_step"]))
                write_json(milestones_path, milestones)
                write_json(run_dir / "guards" / f"step_{global_steps:09d}.json", record)
                last_quick_eval = str(eval_dir)
                write_json(
                    run_dir / "sample_accounting" / f"step_{global_steps:09d}.json",
                    {
                        "global_step": global_steps,
                        "scheduler": collector.sample_scheduler.state_snapshot(),
                        "sample_floor_check": validate_sample_floors(
                            collector.sample_scheduler.sample_shares()
                        ),
                    },
                )
                if global_steps >= phase_start + int(stage_config["guards"]["warmup_steps"]) + int(
                    stage_config["guards"]["recovery_window_steps"]
                ):
                    floor = validate_sample_floors(collector.sample_scheduler.sample_shares())
                    if floor["status"] != "PASS":
                        raise RuntimeError("unrecoverable sample-floor violation; Stage F.2 STOP")
                _save_bundle(
                    checkpoint=run_dir / "checkpoints" / f"step_{global_steps:09d}.pt",
                    latest=latest,
                    model=model,
                    updater=updater,
                    config=config,
                    stage_config=stage_config,
                    collector=collector,
                    pool=pool,
                    global_steps=global_steps,
                    update_count=update_count,
                    phase_start=phase_start,
                    target=target,
                    parent_checkpoint=parent_checkpoint,
                    last_quick_eval=last_quick_eval,
                    milestones=milestones,
                    status="TRAINING",
                    write_fixed=False,
                )
                if _early_stop_triggered(milestones, stage_config):
                    early_stop = True
                    write_json(
                        run_dir / "early_stop.json",
                        {
                            "protocol": "stage_f2_early_stop_v1",
                            "status": "EARLY_STOP",
                            "global_step": global_steps,
                            "reason": "two consecutive SSS retention and conversion failures",
                            "milestones": [int(item["global_step"]) for item in milestones[-2:]],
                        },
                    )
                    break
            remaining_steps = sorted(step for step in checkpoint_steps if step > global_steps)
            if remaining_steps:
                next_checkpoint = remaining_steps[0]

        final_distribution = collector.sample_scheduler.sample_shares()
        final_floor = validate_sample_floors(final_distribution)
        summary = {
            "protocol": "stage_f2_training_summary_v1",
            "phase": F2_PHASE,
            "starting_checkpoint": str(resume_path),
            "starting_checkpoint_sha256": sha256_file(resume_path),
            "starting_global_env_steps": int(payload["global_env_steps"]),
            "final_global_env_steps": global_steps,
            "additional_steps": global_steps - int(payload["global_env_steps"]),
            "update_count": update_count,
            "episode_cursor": collector.next_episode_id,
            "latest_checkpoint": checkpoint_identity(latest, config),
            "milestone_checkpoints": [
                checkpoint_identity(run_dir / "checkpoints" / f"step_{step:09d}.pt", config)
                for step in sorted(checkpoint_steps)
                if (run_dir / "checkpoints" / f"step_{step:09d}.pt").exists()
            ],
            "health": dict(collector.health),
            "sample_shares": final_distribution,
            "sample_floor_check": final_floor,
            "sample_weighted_scheduler": collector.sample_scheduler.state_snapshot(),
            "curriculum": collector.state_snapshot(),
            "milestones": milestones,
            "expert_pool": expert_manifest,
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
                    "status": "EARLY_STOP" if early_stop else "PASS",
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
