"""Evaluate one Stage F PPO checkpoint against a fresh D0 control."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f_eval import (
    PROTOCOL_ASSIGNMENTS,
    run_protocols,
    summarize_protocol_rows,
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
        "--config", type=Path, default=Path("configs/ppo_stage_f_retention_multiecology.json")
    )
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--baseline-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed-start", type=int, required=True)
    parser.add_argument("--seed-count", type=int, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--bootstrap-replicates", type=int, default=100)
    parser.add_argument("--protocol", action="append")
    args = parser.parse_args()
    if args.seed_count <= 0 or args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("seed-count, workers, and bootstrap-replicates must be positive")
    root = Path(__file__).resolve().parents[1]
    config_path = root / args.config if not args.config.is_absolute() else args.config
    checkpoint = root / args.checkpoint if not args.checkpoint.is_absolute() else args.checkpoint
    baseline_checkpoint = (
        root / args.baseline_checkpoint
        if not args.baseline_checkpoint.is_absolute()
        else args.baseline_checkpoint
    )
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage F config must contain an object")
    base_config = root / str(payload["base_config"])
    source = payload["starting_champion"]
    frozen: list[dict[str, str]] = [
        {
            "id": "D0",
            "checkpoint": str(root / str(source["checkpoint"])),
            "config": str(base_config),
        }
    ]
    for candidate in payload["frozen_candidates"]:
        frozen.append(
            {
                "id": str(candidate["id"]),
                "checkpoint": str(root / str(candidate["checkpoint"])),
                "config": str(root / str(candidate["config"])),
            }
        )
    if not checkpoint.is_file() or not baseline_checkpoint.is_file():
        raise FileNotFoundError("candidate or baseline checkpoint is missing")
    protocols = tuple(args.protocol or PROTOCOL_ASSIGNMENTS)
    seeds = tuple(range(args.seed_start, args.seed_start + args.seed_count))
    started = time.perf_counter()
    raw = run_protocols(
        seeds=seeds,
        protocols=protocols,
        candidate_checkpoint=checkpoint,
        baseline_checkpoint=baseline_checkpoint,
        base_config=base_config,
        frozen_payloads=frozen,
        workers=args.workers,
    )
    results: dict[str, Any] = {}
    for index, (protocol, data) in enumerate(raw.items()):
        results[protocol] = summarize_protocol_rows(
            data["rows"],
            bootstrap_replicates=args.bootstrap_replicates,
            bootstrap_seed=159000 + index,
        )
        results[protocol]["assignments"] = data["assignments"]
    manifest = {
        "protocol": "stage_f_checkpoint_evaluation_v1",
        "status": "PASS",
        "candidate_checkpoint": str(checkpoint),
        "candidate_sha256": sha256_file(checkpoint),
        "baseline_checkpoint": str(baseline_checkpoint),
        "baseline_sha256": sha256_file(baseline_checkpoint),
        "seed_set": {"start": args.seed_start, "count": args.seed_count, "seeds": list(seeds)},
        "protocols": list(protocols),
        "same_seeds_and_assignments": True,
        "expert_bots_in_track_a_training": True,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    _write(args.output / "results.json", results)
    _write(args.output / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": "PASS",
                "protocols": list(protocols),
                "elapsed_seconds": manifest["elapsed_seconds"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
