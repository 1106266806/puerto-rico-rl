"""Run a small frozen historical-policy tournament for Stage E."""

from __future__ import annotations

import argparse
import json
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import run_table, summarize_groups, validate_assignment_balance
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import (
    HistoricalPolicyPool,
    historical_nontransitivity_status,
    sha256_file,
)


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_e_limited_self_play_v1":
        raise ValueError("unsupported Stage E configuration protocol")
    return payload


def _seeds(stage_config: dict[str, Any], name: str) -> tuple[int, ...]:
    item = stage_config["seed_sets"].get(name)
    if not isinstance(item, dict):
        raise ValueError(f"unknown Stage E seed set {name!r}")
    return tuple(range(int(item["start"]), int(item["start"]) + int(item["count"])))


def _default_protocol(pool: HistoricalPolicyPool) -> tuple[str, ...]:
    ids = list(pool.snapshot_ids)
    promoted = [item for item in ids if item not in {"D0", "A", "B", "C"}]
    if not promoted:
        raise ValueError("historical tournament requires at least one promoted E snapshot")
    selected = ["D0", *promoted]
    for fallback in ("A", "B", "C"):
        if len(selected) >= 4:
            break
        if fallback not in selected:
            selected.append(fallback)
    return tuple(selected[:4])


def _run_table(
    pool: HistoricalPolicyPool,
    labels: tuple[str, ...],
    seeds: tuple[int, ...],
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    assignments = tuple(permutations(labels))
    groups = tuple(labels)
    balance = validate_assignment_balance(assignments, groups)
    rows = run_table(
        seeds=seeds,
        assignments=assignments,
        candidate_payloads=pool.candidate_payloads(labels),
        workers=workers,
    )
    summary = summarize_groups(
        rows,
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    return {
        "labels": list(labels),
        "seeds": list(seeds),
        "games": len(rows),
        "assignment_count": len(assignments),
        "assignment_balance": balance,
        "summary": summary,
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--pool-state", type=Path, required=True)
    parser.add_argument("--seed-set", type=str, default="report_samples")
    parser.add_argument("--protocol", nargs="+", default=None)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=None)
    args = parser.parse_args()

    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers and bootstrap replicates must be positive")
    stage_config = _load_stage_config(args.stage_config)
    pool = HistoricalPolicyPool.load(args.pool_state)
    pool.assert_integrity()
    labels = tuple(args.protocol) if args.protocol else _default_protocol(pool)
    if len(labels) != 4 or len(set(labels)) != 4:
        raise ValueError("historical tournament protocol needs four distinct policy ids")
    if any(label not in pool.snapshot_ids for label in labels):
        raise ValueError("historical tournament protocol references an unknown snapshot")
    seeds = _seeds(stage_config, args.seed_set)
    bootstrap_seed = (
        int(stage_config["bootstrap"]["seed"])
        if args.bootstrap_seed is None
        else args.bootstrap_seed
    )
    result = _run_table(
        pool,
        labels,
        seeds,
        args.workers,
        args.bootstrap_replicates,
        bootstrap_seed,
    )
    summary = result["summary"]
    result["nontransitivity"] = historical_nontransitivity_status(
        summary["pairwise"], labels
    )
    result["pool_ids"] = list(pool.snapshot_ids)
    result["pool_sha256"] = {
        snapshot.snapshot_id: sha256_file(snapshot.checkpoint)
        for snapshot in pool.snapshots
    }
    args.output.mkdir(parents=True, exist_ok=True)
    write_json(args.output / "result.json", result)
    compact = {key: value for key, value in result.items() if key != "rows"}
    write_json(args.output / "summary.json", compact)
    print(json.dumps(compact, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
