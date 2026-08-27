"""Calibrate SLD and QB without adding either bot to PPO training."""

from __future__ import annotations

import argparse
import json
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import (
    _group_for_label,
    run_table,
    summarize_groups,
    validate_assignment_balance,
)
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_e1 import validate_seed_namespaces

SUITES: dict[str, tuple[str, ...]] = {
    "sld_vs_random": ("SLD", "RandomBot0", "RandomBot1", "RandomBot2"),
    "sld_vs_strategic": (
        "SLD",
        "StrategicHeuristicBot0",
        "StrategicHeuristicBot1",
        "StrategicHeuristicBot2",
    ),
    "qb_vs_random": ("QB", "RandomBot0", "RandomBot1", "RandomBot2"),
    "qb_vs_strategic": (
        "QB",
        "StrategicHeuristicBot0",
        "StrategicHeuristicBot1",
        "StrategicHeuristicBot2",
    ),
    "expert_crossplay": ("SLD", "QB", "RandomBot0", "StrategicHeuristicBot0"),
    "expert_history_crossplay": ("SLD", "QB", "A", "D0"),
}


def _groups(labels: tuple[str, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for label in labels:
        group = _group_for_label(label)
        if group not in result:
            result.append(group)
    return tuple(result)


def _load_config(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("expert calibration config must contain an object")
    return payload


def _seeds(config: dict[str, Any]) -> tuple[int, ...]:
    raw = config["seed_sets"]["expert_calibration"]
    return tuple(range(int(raw["start"]), int(raw["start"]) + int(raw["count"])))


def _payloads(pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    return [
        {
            "id": snapshot.snapshot_id,
            "checkpoint": snapshot.checkpoint,
            "config": snapshot.config,
        }
        for snapshot in pool.snapshots
        if snapshot.snapshot_id in {"A", "D0"}
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e1_retention_repair.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_calibration/v1"),
    )
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=100)
    args = parser.parse_args()
    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers and bootstrap replicates must be positive")
    config = _load_config(args.config)
    seed_check = validate_seed_namespaces(config["seed_sets"])
    if seed_check["status"] != "PASS":
        raise ValueError(f"expert calibration seed overlap: {seed_check['overlap']}")
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()
    seeds = _seeds(config)
    args.output.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    for index, (name, labels) in enumerate(SUITES.items()):
        assignments = tuple(permutations(labels))
        groups = _groups(labels)
        balance = validate_assignment_balance(assignments, groups)
        rows = run_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=_payloads(pool) if name == "expert_history_crossplay" else (),
            workers=args.workers,
        )
        result: dict[str, Any] = {
            "suite": name,
            "labels": list(labels),
            "groups": list(groups),
            "seeds": list(seeds),
            "assignments": len(assignments),
            "assignment_balance": balance,
            "games": len(rows),
            "summary": summarize_groups(
                rows,
                groups,
                bootstrap_replicates=args.bootstrap_replicates,
                bootstrap_seed=20260827 + index,
            ),
            "rows": rows,
        }
        suite_dir = args.output / name
        write_json(suite_dir / "result.json", result)
        summary[name] = {key: value for key, value in result.items() if key != "rows"}
        print(
            f"suite={name} games={len(rows)} "
            f"groups={','.join(groups)} "
            "first="
            + json.dumps(
                {
                    group: result["summary"]["agents"][group]["first_place_rate"]
                    for group in groups
                },
                sort_keys=True,
            )
        )
    write_json(
        args.output / "manifest.json",
        {
            "protocol": "expert_bot_calibration_v1",
            "config": str(args.config),
            "seed_set": "expert_calibration",
            "seeds": list(seeds),
            "seed_namespaces": seed_check,
            "trained": False,
            "track_a_isolation": "Expert Bots are absent from Stage E.1 training and promotion.",
            "checkpoint_bindings": {
                snapshot.snapshot_id: {
                    "checkpoint": snapshot.checkpoint,
                    "sha256": sha256_file(snapshot.checkpoint),
                }
                for snapshot in pool.snapshots
                if snapshot.snapshot_id in {"A", "D0"}
            },
        },
    )
    write_json(args.output / "summary.json", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
