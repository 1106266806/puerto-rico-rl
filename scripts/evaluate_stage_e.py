"""Evaluate a Stage E learner against fixed bots and historical policies."""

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
from puerto_rico.rl.stage_e import HistoricalPolicyPool, evaluate_promotion_gate, sha256_file


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_e_limited_self_play_v1":
        raise ValueError("unsupported Stage E configuration protocol")
    return payload


def _seed_set(stage_config: dict[str, Any], name: str) -> tuple[int, ...]:
    value = stage_config["seed_sets"].get(name)
    if not isinstance(value, dict):
        raise ValueError(f"unknown Stage E seed set {name!r}")
    start = int(value["start"])
    count = int(value["count"])
    if count <= 0:
        raise ValueError("Stage E evaluation seed count must be positive")
    return tuple(range(start, start + count))


def _protocol_tokens(protocol: str) -> tuple[str, ...]:
    raw = tuple(item for item in protocol.split("+") if item)
    if not raw:
        raise ValueError("protocol cannot be empty")
    if len(raw) == 2 and len(raw[1]) == 3 and all(char in "RSABC" for char in raw[1]):
        tokens = (raw[0],) + tuple(raw[1])
    else:
        tokens = raw
    if len(tokens) != 4:
        raise ValueError("Stage E protocol must contain an active policy plus three opponents")
    allowed = {"E", "R", "S", "A", "B", "C", "D0", "E1", "E2", "E3"}
    if any(token not in allowed for token in tokens):
        raise ValueError(f"unknown Stage E protocol token in {protocol!r}")
    return tokens


def _labels(tokens: tuple[str, ...], active_label: str) -> tuple[str, ...]:
    labels: list[str] = [active_label]
    counters = {"R": 0, "S": 0}
    for token in tokens[1:]:
        if token in {"R", "S"}:
            index = counters[token]
            counters[token] += 1
            labels.append(
                f"RandomBot{index}" if token == "R" else f"StrategicHeuristicBot{index}"
            )
        else:
            labels.append(token)
    return tuple(labels)


def _groups(labels: tuple[str, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for label in labels:
        group = _group_for_label(label)
        if group not in result:
            result.append(group)
    return tuple(result)


def _candidate_payloads(
    pool: HistoricalPolicyPool,
    *,
    active_checkpoint: Path,
    active_config: str,
    active_label: str,
    opponent_tokens: tuple[str, ...],
) -> list[dict[str, str]]:
    payloads = [
        {
            "id": active_label,
            "checkpoint": str(active_checkpoint),
            "config": active_config,
        }
    ]
    seen = {active_label}
    for token in opponent_tokens:
        if token in {"R", "S"} or token in seen:
            continue
        snapshot = pool.get(token)
        payloads.append(
            {
                "id": snapshot.snapshot_id,
                "checkpoint": snapshot.checkpoint,
                "config": snapshot.config,
            }
        )
        seen.add(token)
    return payloads


def _run_active(
    *,
    pool: HistoricalPolicyPool,
    stage_config: dict[str, Any],
    protocol: str,
    seeds: tuple[int, ...],
    active_checkpoint: Path,
    active_label: str,
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    tokens = _protocol_tokens(protocol)
    labels = _labels(tokens, active_label)
    assignments = tuple(permutations(labels))
    groups = _groups(labels)
    balance = validate_assignment_balance(assignments, groups)
    payloads = _candidate_payloads(
        pool,
        active_checkpoint=active_checkpoint,
        active_config=str(stage_config["base_config"]),
        active_label=active_label,
        opponent_tokens=tokens[1:],
    )
    rows = run_table(
        seeds=seeds,
        assignments=assignments,
        candidate_payloads=payloads,
        workers=workers,
    )
    summary = summarize_groups(
        rows,
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    return {
        "label": active_label,
        "protocol": protocol,
        "tokens": list(tokens),
        "labels": list(labels),
        "groups": list(groups),
        "games": len(rows),
        "seeds": list(seeds),
        "assignment_count": len(assignments),
        "assignment_balance": balance,
        "checkpoint": str(active_checkpoint),
        "checkpoint_sha256": sha256_file(active_checkpoint),
        "summary": summary,
        "rows": rows,
    }


def _compact_branch(branch: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in branch.items() if key != "rows"}


def _update_pause_state(path: Path | None, output: Path, gate: dict[str, Any] | None) -> None:
    if path is None or not path.exists():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage E pause state must contain an object")
    payload["status"] = "EVALUATION_COMPLETE"
    payload["last_completed_evaluation"] = {
        "output": str(output),
        "gate_status": gate.get("status") if gate else None,
    }
    write_json(path, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--pool-state", type=Path, default=None)
    parser.add_argument(
        "--baseline-checkpoint",
        type=Path,
        default=None,
        help="override the D0 checkpoint used for the baseline branch",
    )
    parser.add_argument("--previous-checkpoint", type=Path, default=None)
    parser.add_argument("--seed-set", type=str, required=True)
    parser.add_argument("--protocol", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=None)
    parser.add_argument("--phase", choices=("e1", "e2", "e3"), default=None)
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--health-json", type=Path, default=None)
    parser.add_argument("--deterministic-pass", action="store_true")
    parser.add_argument("--recovery-pass", action="store_true")
    parser.add_argument("--no-baseline", action="store_true")
    parser.add_argument("--pause-state", type=Path, default=None)
    args = parser.parse_args()

    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers and bootstrap replicates must be positive")
    stage_config = _load_stage_config(args.stage_config)
    pool = (
        HistoricalPolicyPool.load(args.pool_state)
        if args.pool_state
        else HistoricalPolicyPool.from_stage_config(stage_config)
    )
    pool.assert_integrity()
    if not args.checkpoint.exists():
        raise FileNotFoundError(f"Stage E checkpoint does not exist: {args.checkpoint}")
    seeds = _seed_set(stage_config, args.seed_set)
    bootstrap_seed = (
        int(stage_config["bootstrap"]["seed"])
        if args.bootstrap_seed is None
        else args.bootstrap_seed
    )
    args.output.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    for protocol in args.protocol:
        learner = _run_active(
            pool=pool,
            stage_config=stage_config,
            protocol=protocol,
            seeds=seeds,
            active_checkpoint=args.checkpoint,
            active_label="E",
            workers=args.workers,
            bootstrap_replicates=args.bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        )
        result: dict[str, Any] = {"protocol": protocol, "learner": learner}
        if not args.no_baseline:
            baseline_snapshot = pool.get("D0")
            baseline_checkpoint = (
                args.baseline_checkpoint
                if args.baseline_checkpoint is not None
                else Path(str(baseline_snapshot.checkpoint))
            )
            baseline = _run_active(
                pool=pool,
                stage_config=stage_config,
                protocol=protocol,
                seeds=seeds,
                active_checkpoint=(
                    baseline_checkpoint
                ),
                active_label="BASELINE",
                workers=args.workers,
                bootstrap_replicates=args.bootstrap_replicates,
                bootstrap_seed=bootstrap_seed,
            )
            result["baseline"] = baseline
        if args.previous_checkpoint is not None:
            previous = _run_active(
                pool=pool,
                stage_config=stage_config,
                protocol=protocol,
                seeds=seeds,
                active_checkpoint=args.previous_checkpoint,
                active_label="PREVIOUS",
                workers=args.workers,
                bootstrap_replicates=args.bootstrap_replicates,
                bootstrap_seed=bootstrap_seed,
            )
            result["previous"] = previous
        results[protocol] = result
        learner_agent = learner["summary"]["agents"]["E"]
        print(
            f"protocol={protocol} games={learner['games']} "
            f"first={learner_agent['first_place_rate']:.4f} "
            f"rank={learner_agent['average_rank']:.3f} "
            f"margin={learner_agent['average_score_margin']:.3f}"
        )
        write_json(args.output / "protocols" / protocol.replace("+", "_") / "result.json", result)

    manifest = {
        "protocol": "stage_e_evaluation_manifest_v1",
        "checkpoint": str(args.checkpoint),
        "checkpoint_sha256": sha256_file(args.checkpoint),
        "baseline_checkpoint": (
            None
            if args.no_baseline
            else str(
                args.baseline_checkpoint
                or pool.get("D0").checkpoint
            )
        ),
        "seed_set": args.seed_set,
        "seeds": list(seeds),
        "protocols": list(args.protocol),
        "bootstrap": {"replicates": args.bootstrap_replicates, "seed": bootstrap_seed},
    }
    write_json(args.output / "manifest.json", manifest)
    gate: dict[str, Any] | None = None
    if args.gate:
        if args.phase is None:
            raise ValueError("--gate requires --phase")
        health: dict[str, int] = {
            "nan_count": 0,
            "inf_count": 0,
            "illegal_actions": 0,
            "empty_mask_failures": 0,
        }
        if args.health_json is not None:
            loaded_health = json.loads(args.health_json.read_text(encoding="utf-8"))
            if isinstance(loaded_health, dict):
                health.update({key: int(value) for key, value in loaded_health.items()})
        gate = evaluate_promotion_gate(
            args.phase,
            results,
            health=health,
            deterministic_pass=args.deterministic_pass,
            recovery_pass=args.recovery_pass,
            **{
                key: value
                for key, value in stage_config["promotion_gate"].items()
            },
        )
        write_json(args.output / "promotion_gate.json", gate)
        print(json.dumps(gate, ensure_ascii=False, sort_keys=True))

    compact_results: dict[str, Any] = {}
    for protocol, result in results.items():
        compact: dict[str, Any] = {"protocol": protocol}
        for branch_name in ("learner", "baseline", "previous"):
            branch = result.get(branch_name)
            if isinstance(branch, dict):
                compact[branch_name] = _compact_branch(branch)
        compact_results[protocol] = compact
    write_json(args.output / "summary.json", {"manifest": manifest, "results": compact_results})
    _update_pause_state(args.pause_state, args.output, gate)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
