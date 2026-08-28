"""Run the Stage F.1 sample-weighted curriculum protocol without PPO."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from puerto_rico.rl.expert_v4 import validate_expert_pool_v4_registry
from puerto_rico.rl.stage_f1 import (
    DEFAULT_EXPECTED_EPISODE_SAMPLES,
    STAGE_F1_PROTOCOL,
    f1_composition_bucket,
    reproduce_prompt15_historical_failure,
    simulate_sample_weighted_curriculum,
    validate_f1_curriculum_contract,
    validate_scheduler_resume_and_determinism,
    validate_stage_f1_guard_contract,
)


def _load_prompt15_observations(path: Path) -> tuple[dict[str, float], dict[str, Any]]:
    """Read old distribution evidence, retaining a safe default if absent."""

    default = dict(DEFAULT_EXPECTED_EPISODE_SAMPLES)
    if not path.exists():
        return default, reproduce_prompt15_historical_failure()
    payload = json.loads(path.read_text(encoding="utf-8"))
    distribution = payload.get("opponent_distribution", {})
    raw = distribution.get("compositions", {}) if isinstance(distribution, dict) else {}
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    if isinstance(raw, dict):
        for name, record in raw.items():
            if not isinstance(record, dict):
                continue
            try:
                bucket = f1_composition_bucket(str(name))
                episodes = int(record.get("episode_count", 0))
                samples = int(record.get("sample_count", 0))
            except (TypeError, ValueError):
                continue
            totals[bucket][0] += episodes
            totals[bucket][1] += samples
    estimates = {
        bucket: (samples / episodes if episodes else default[bucket])
        for bucket, (episodes, samples) in totals.items()
    }
    for bucket, value in default.items():
        estimates.setdefault(bucket, value)
    old_share = payload.get("bucket_sample_shares", {}).get("HISTORICAL", 0.186245)
    old = reproduce_prompt15_historical_failure(float(old_share))
    old["source"] = str(path)
    old["observed_episode_sample_estimates"] = estimates
    return estimates, old


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-steps", type=int, default=200_000)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_f1_curriculum_repair"),
    )
    args = parser.parse_args()
    root = Path.cwd()
    prompt15 = root / "runs/ppo_baseline/stage_f_retention_multiecology/summary.json"
    estimates, old_failure = _load_prompt15_observations(prompt15)
    protocol = validate_f1_curriculum_contract()
    dry_run = simulate_sample_weighted_curriculum(
        args.env_steps,
        episode_lengths={bucket: (max(1, round(value)),) for bucket, value in estimates.items()},
    )
    resume = validate_scheduler_resume_and_determinism()
    expert_registry = validate_expert_pool_v4_registry()
    future_config_path = root / "configs/ppo_stage_f2_cross_round_sample_weighted.json"
    future_config = json.loads(future_config_path.read_text(encoding="utf-8"))
    guard_contract = validate_stage_f1_guard_contract(future_config)
    guard_validation = {
        "status": "PASS"
        if protocol["status"] == "PASS"
        and dry_run["validation"]["status"] == "PASS"
        and resume["status"] == "PASS"
        and expert_registry["status"] == "PASS"
        and guard_contract["status"] == "PASS"
        else "FAIL",
        "protocol": protocol,
        "expert_registry": expert_registry,
        "guard_contract": guard_contract,
        "future_config_training_enabled": future_config.get("training_enabled"),
        "official_champion": future_config.get("starting_champion"),
        "no_ppo_update": True,
    }
    accounting = {
        "protocol": STAGE_F1_PROTOCOL,
        "target_env_steps": args.env_steps,
        "actual_env_steps": dry_run["total_env_steps"],
        "bucket_sample_counters": dry_run["bucket_sample_counts"],
        "bucket_decision_counters": dry_run["bucket_decision_counts"],
        "bucket_episode_counters": dry_run["bucket_episode_counts"],
        "sample_shares": dry_run["sample_shares"],
        "decision_shares": dry_run["decision_shares"],
        "rolling_sample_shares": dry_run["rolling_sample_shares"],
        "target_deviation": dry_run["validation"]["target_deviation"],
        "observed_episode_sample_estimates": estimates,
    }
    _write(args.output_dir / "scheduler_dry_run/summary.json", dry_run)
    _write(args.output_dir / "sample_accounting/summary.json", accounting)
    _write(args.output_dir / "resume_validation/summary.json", resume)
    _write(args.output_dir / "guard_validation/summary.json", guard_validation)
    _write(args.output_dir / "future_stage_f2_config/config.json", future_config)
    _write(args.output_dir / "prompt15_failure_reproduction.json", old_failure)
    _write(
        args.output_dir / "summary.json",
        {
            "protocol": STAGE_F1_PROTOCOL,
            "training_started": False,
            "checkpoint_written": False,
            "prompt15_failure": old_failure,
            "dry_run": dry_run,
            "resume_validation": resume,
            "guard_validation": guard_validation,
            "future_stage_f2_config": str(future_config_path),
        },
    )
    print(
        json.dumps(
            {
                "status": guard_validation["status"],
                "dry_run": dry_run["validation"],
                "resume": resume,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
