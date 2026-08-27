"""Calibrate SLD/QB/HHE in an isolated, untrained expert-bot pool."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import _group_for_label, validate_assignment_balance
from puerto_rico.rl.expert_v2 import (
    run_expert_table,
    summarize_expert_table,
    unique_assignments,
)
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_e2 import load_config, seed_set

SUITES: dict[str, tuple[str, ...]] = {
    "hhe_vs_rrr": ("HHE", "RandomBot0", "RandomBot1", "RandomBot2"),
    "hhe_vs_sss": (
        "HHE",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
        "StrategicHeuristicBot",
    ),
    "sld_qb_hhe_r": ("SLD", "QB", "HHE", "RandomBot"),
    "sld_qb_hhe_s": ("SLD", "QB", "HHE", "StrategicHeuristicBot"),
    "sld_qb_hhe_d0": ("SLD", "QB", "HHE", "D0"),
}


def _groups(labels: tuple[str, ...]) -> tuple[str, ...]:
    groups: list[str] = []
    for label in labels:
        group = _group_for_label(label)
        if group not in groups:
            groups.append(group)
    return tuple(groups)


def _d0_payload(config: dict[str, Any]) -> list[dict[str, str]]:
    for candidate in config["candidates"]:
        if candidate["id"] == "D0":
            return [
                {
                    "id": "D0",
                    "checkpoint": str(candidate["checkpoint"]),
                    "config": str(candidate["config"]),
                }
            ]
    raise ValueError("Stage E.2 config has no D0 candidate")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e2_behavior_diagnosis.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_calibration/v2"),
    )
    parser.add_argument(
        "--seed-count",
        type=int,
        default=4,
        help="Use this prefix of the disjoint v2 calibration namespace (default: 4).",
    )
    parser.add_argument("--bootstrap-replicates", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.bootstrap_replicates <= 0 or args.seed_count <= 0 or args.workers <= 0:
        raise ValueError("bootstrap replicates, seed count, and workers must be positive")
    config = load_config(args.config)
    all_seeds = seed_set(config, "expert_v2_calibration")
    if args.seed_count > len(all_seeds):
        raise ValueError("seed count exceeds the configured v2 calibration namespace")
    seeds = all_seeds[: args.seed_count]
    args.output.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    progress: dict[str, Any] = {"status": "RUNNING", "completed": [], "games": 0}
    write_json(args.output / "progress.json", progress)
    for index, (suite, labels) in enumerate(SUITES.items()):
        assignments = unique_assignments(labels)
        groups = _groups(labels)
        balance = validate_assignment_balance(assignments, groups)
        payloads = _d0_payload(config) if "D0" in labels else ()
        rows = run_expert_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=payloads,
            workers=args.workers,
        )
        result: dict[str, Any] = {
            "suite": suite,
            "labels": list(labels),
            "groups": list(groups),
            "seeds": list(seeds),
            "assignments": len(assignments),
            "assignment_balance": balance,
            "games": len(rows),
            "trained": False,
            "summary": summarize_expert_table(
                rows,
                groups,
                bootstrap_replicates=args.bootstrap_replicates,
                bootstrap_seed=20260827 + index,
            ),
            "rows": rows,
        }
        write_json(args.output / suite / "result.json", result)
        summary[suite] = {key: value for key, value in result.items() if key != "rows"}
        progress["completed"].append(suite)
        progress["games"] = sum(int(item["games"]) for item in summary.values())
        write_json(args.output / "progress.json", progress)
        print(
            f"suite={suite} games={len(rows)} "
            + json.dumps(
                {
                    group: result["summary"]["outcome"]["agents"][group]["first_place_rate"]
                    for group in groups
                },
                sort_keys=True,
            )
        )
    write_json(
        args.output / "manifest.json",
        {
            "protocol": "expert_bot_calibration_v2",
            "config": str(args.config),
            "seed_set": "expert_v2_calibration",
            "seeds": list(seeds),
            "trained": False,
            "track_a_isolation": {
                "hhe_in_ppo_training": False,
                "sld_in_track_a_diagnostics": False,
                "qb_in_track_a_diagnostics": False,
                "hhe_in_track_a_diagnostics": False,
            },
            "d0_checkpoint": {
                "checkpoint": config["official_champion"]["checkpoint"],
                "sha256": sha256_file(config["official_champion"]["checkpoint"]),
            },
            "suites": list(SUITES),
        },
    )
    write_json(args.output / "summary.json", summary)
    progress.update({"status": "COMPLETE", "game_count": progress["games"]})
    write_json(args.output / "progress.json", progress)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
