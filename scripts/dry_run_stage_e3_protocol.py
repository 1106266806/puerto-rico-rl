"""Validate the Stage E.3 retention-repair protocol without training."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.expert_v3 import play_expert_v3_game, validate_expert_pool_v3_registry
from puerto_rico.rl.stage_e3_protocol import (
    CURRICULUM_BUCKETS,
    SEED_MANIFEST,
    curriculum_bucket_assignments,
    run_protocol_dry_run,
    validate_opponent_registry,
    validate_seed_manifests,
)


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e3_repair_protocol"),
    )
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)

    dry_run = run_protocol_dry_run()
    _write(output / "dry_run" / "result.json", dry_run)

    evaluator_checks = {
        "expert_registry": validate_expert_pool_v3_registry(),
        "opponent_registry": validate_opponent_registry(pool_ready=True),
        "seed_validation": validate_seed_manifests(),
        "bucket_assignments": {
            bucket: {
                "count": len(curriculum_bucket_assignments(bucket, pool_ready=True)),
                "labels": list(CURRICULUM_BUCKETS[bucket]),
            }
            for bucket in CURRICULUM_BUCKETS
        },
    }
    smoke = play_expert_v3_game(
        seed=SEED_MANIFEST["DRY_RUN_SEEDS"]["start"],
        labels=("SLD_v2", "QB_v2", "HHE_v2", "R"),
        permutation_index=0,
    )
    evaluator_checks["one_game_smoke"] = {
        "status": "PASS" if smoke["players"] and smoke["state_hash"] else "FAIL",
        "state_hash": smoke["state_hash"],
        "episode_length": smoke["episode_length"],
    }
    evaluator_checks["status"] = (
        "PASS"
        if all(
            item.get("status", "PASS") == "PASS"
            for item in evaluator_checks.values()
            if isinstance(item, dict) and "status" in item
        )
        else "FAIL"
    )
    _write(output / "evaluator_validation" / "result.json", evaluator_checks)

    guard_validation = {
        "status": dry_run["behavior_guards"]["status"],
        "behavior_guards": dry_run["behavior_guards"],
        "checkpoint_selection": dry_run["checkpoint_selection"],
        "selection_layers": ["hard_behavior_gate", "strength_selection"],
    }
    _write(output / "guard_validation" / "result.json", guard_validation)
    _write(
        output / "seed_manifests" / "manifest.json",
        {"status": "PASS", "seed_manifest": SEED_MANIFEST, "validation": validate_seed_manifests()},
    )
    manifest = {
        "protocol": "ppo_stage_e3_retention_aware_repair_protocol",
        "status": "PASS"
        if dry_run["status"] == "PASS" and evaluator_checks["status"] == "PASS"
        else "FAIL",
        "training_started": False,
        "checkpoint_written": False,
        "dry_run": "dry_run/result.json",
        "evaluator_validation": "evaluator_validation/result.json",
        "guard_validation": "guard_validation/result.json",
        "seed_manifests": "seed_manifests/manifest.json",
    }
    _write(output / "manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
