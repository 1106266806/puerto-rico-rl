"""Run small isolated Expert Bot Pool v3 calibration suites."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.expert_v3 import (
    CALIBRATION_SUITES,
    EXPERT_BOT_LABELS,
    expert_pool_v3_manifest,
    pairwise_outrank_matrix,
    run_expert_v3_calibration,
    summarize_expert_v3_suite,
    validate_expert_pool_v3_registry,
)
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_e3_protocol import SEED_MANIFEST, validate_seed_manifests


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _default_d0_payload(root: Path) -> dict[str, str]:
    checkpoint = root / (
        "runs/ppo_baseline/stage_d_curriculum/phase3/"
        "resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt"
    )
    config = root / "configs/ppo_stage_c.json"
    return {
        "id": "D0",
        "checkpoint": str(checkpoint),
        "config": str(config),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_calibration/v3"),
    )
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.seeds <= 0 or args.workers <= 0:
        raise ValueError("--seeds and --workers must be positive")

    root = Path(__file__).resolve().parents[1]
    registry = validate_expert_pool_v3_registry()
    if registry["status"] != "PASS":
        raise RuntimeError(f"Expert Pool v3 registry failed: {registry}")
    seed_start = int(SEED_MANIFEST["EXPERT_GUARD_SEEDS"]["start"])
    seeds = tuple(range(seed_start, seed_start + args.seeds))
    d0_payload = _default_d0_payload(root)
    if not Path(d0_payload["checkpoint"]).is_file():
        raise FileNotFoundError(d0_payload["checkpoint"])
    d0_payload["sha256"] = sha256_file(d0_payload["checkpoint"])
    model_policies = load_model_policies([d0_payload])
    results = run_expert_v3_calibration(
        seeds=seeds,
        suites=CALIBRATION_SUITES,
        workers=1 if model_policies else args.workers,
        model_policies=model_policies,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    summaries: dict[str, Any] = {}
    all_mixed_rows: list[dict[str, Any]] = []
    for suite, rows in results.items():
        _write(args.output / suite / "rows.json", rows)
        summary = summarize_expert_v3_suite(rows)
        summaries[suite] = summary
        _write(args.output / suite / "result.json", summary)
        if suite.startswith("sld_qb_hhe_"):
            all_mixed_rows.extend(rows)
    manifest = {
        "protocol": "expert_bot_pool_v3_calibration",
        "status": "PASS",
        "trained": False,
        "expert_bots_in_track_a_training": False,
        "registry": expert_pool_v3_manifest(),
        "registry_validation": registry,
        "seed_set": {"name": "EXPERT_GUARD_SEEDS", "seeds": list(seeds)},
        "seed_validation": validate_seed_manifests(),
        "suites": list(CALIBRATION_SUITES),
        "games_by_suite": {suite: len(rows) for suite, rows in results.items()},
        "required_suites_complete": set(results) == set(CALIBRATION_SUITES),
    }
    _write(args.output / "manifest.json", manifest)
    _write(
        args.output / "summary.json",
        {
            "manifest": manifest,
            "suites": summaries,
            "pairwise_outrank_matrix": pairwise_outrank_matrix(all_mixed_rows, EXPERT_BOT_LABELS),
        },
    )
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "suites": manifest["games_by_suite"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
