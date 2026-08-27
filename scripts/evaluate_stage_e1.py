"""Evaluate an E1 retention-repair checkpoint on fresh protocol seeds."""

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


def _load_config(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("protocol") != (
        "ppo_stage_e1_retention_repair_v1"
    ):
        raise ValueError("unsupported Stage E.1 configuration protocol")
    return payload


def _seed_set(config: dict[str, Any], name: str) -> tuple[int, ...]:
    raw = config.get("seed_sets", {}).get(name)
    if not isinstance(raw, dict):
        raise ValueError(f"unknown Stage E.1 seed set {name!r}")
    start = int(raw["start"])
    count = int(raw["count"])
    if start < 0 or count <= 0:
        raise ValueError("Stage E.1 evaluation seed range is invalid")
    return tuple(range(start, start + count))


def protocol_tokens(protocol: str) -> tuple[str, ...]:
    """Parse either ``E+SSS`` or explicit four-token protocol notation."""

    raw = tuple(item for item in protocol.split("+") if item)
    if len(raw) == 2 and len(raw[1]) == 3 and all(char in "RSABC" for char in raw[1]):
        raw = (raw[0],) + tuple(raw[1])
    if len(raw) != 4:
        raise ValueError("E1 protocol must contain one learner and three opponents")
    if raw[0] != "E":
        raise ValueError("E1 protocol learner token must be E")
    allowed = {"E", "R", "S", "A", "B", "C", "D0"}
    if any(token not in allowed for token in raw):
        raise ValueError(f"unknown E1 protocol token in {protocol!r}")
    return raw


def _labels(tokens: tuple[str, ...], active_label: str) -> tuple[str, ...]:
    labels = [active_label]
    counters = {"R": 0, "S": 0}
    for token in tokens[1:]:
        if token == "R":
            labels.append(f"RandomBot{counters['R']}")
            counters["R"] += 1
        elif token == "S":
            labels.append(f"StrategicHeuristicBot{counters['S']}")
            counters["S"] += 1
        else:
            labels.append(token)
    return tuple(labels)


def _groups(labels: tuple[str, ...]) -> tuple[str, ...]:
    groups: list[str] = []
    for label in labels:
        group = _group_for_label(label)
        if group not in groups:
            groups.append(group)
    return tuple(groups)


def _candidate_payloads(
    pool: HistoricalPolicyPool,
    *,
    checkpoint: Path,
    config_path: str,
    active_label: str,
    opponent_tokens: tuple[str, ...],
) -> list[dict[str, str]]:
    result = [{"id": active_label, "checkpoint": str(checkpoint), "config": config_path}]
    seen = {active_label}
    for token in opponent_tokens:
        if token in {"R", "S"} or token in seen:
            continue
        snapshot = pool.get(token)
        result.append(
            {
                "id": snapshot.snapshot_id,
                "checkpoint": snapshot.checkpoint,
                "config": snapshot.config,
            }
        )
        seen.add(token)
    return result


def run_protocol(
    *,
    pool: HistoricalPolicyPool,
    config: dict[str, Any],
    protocol: str,
    seeds: tuple[int, ...],
    checkpoint: Path,
    active_label: str,
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    tokens = protocol_tokens(protocol)
    labels = _labels(tokens, active_label)
    assignments = tuple(permutations(labels))
    groups = _groups(labels)
    balance = validate_assignment_balance(assignments, groups)
    payloads = _candidate_payloads(
        pool,
        checkpoint=checkpoint,
        config_path=str(config["base_config"]),
        active_label=active_label,
        opponent_tokens=tokens[1:],
    )
    rows = run_table(
        seeds=seeds,
        assignments=assignments,
        candidate_payloads=payloads,
        workers=workers,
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
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha256_file(checkpoint),
        "summary": summarize_groups(
            rows,
            groups,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        ),
        "rows": rows,
    }


def _compact(value: dict[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "rows"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e1_retention_repair.json"),
    )
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--baseline-checkpoint", type=Path, default=None)
    parser.add_argument("--seed-set", required=True)
    parser.add_argument("--protocol", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=None)
    parser.add_argument("--bootstrap-seed", type=int, default=20260827)
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--health-json", type=Path, default=None)
    parser.add_argument("--deterministic-pass", action="store_true")
    parser.add_argument("--recovery-pass", action="store_true")
    args = parser.parse_args()

    if args.workers <= 0:
        raise ValueError("workers must be positive")
    config = _load_config(args.config)
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()
    if not args.checkpoint.exists():
        raise FileNotFoundError(f"E1 checkpoint does not exist: {args.checkpoint}")
    if args.baseline_checkpoint is not None and not args.baseline_checkpoint.exists():
        raise FileNotFoundError(
            f"E1 baseline checkpoint does not exist: {args.baseline_checkpoint}"
        )
    seeds = _seed_set(config, args.seed_set)
    bootstrap_replicates = int(
        args.bootstrap_replicates
        if args.bootstrap_replicates is not None
        else config.get("formal_eval", {}).get("bootstrap_replicates", 500)
    )
    if bootstrap_replicates <= 0:
        raise ValueError("bootstrap replicates must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, Any]] = {}
    for protocol in args.protocol:
        learner = run_protocol(
            pool=pool,
            config=config,
            protocol=protocol,
            seeds=seeds,
            checkpoint=args.checkpoint,
            active_label="E",
            workers=args.workers,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=args.bootstrap_seed,
        )
        baseline_checkpoint = args.baseline_checkpoint or Path(
            str(config["starting_champion"]["checkpoint"])
        )
        baseline = run_protocol(
            pool=pool,
            config=config,
            protocol=protocol,
            seeds=seeds,
            checkpoint=baseline_checkpoint,
            active_label="BASELINE",
            workers=args.workers,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=args.bootstrap_seed,
        )
        result = {"protocol": protocol, "learner": learner, "baseline": baseline}
        results[protocol] = result
        learner_metrics = learner["summary"]["agents"]["E"]
        print(
            f"protocol={protocol} games={learner['games']} "
            f"first={learner_metrics['first_place_rate']:.4f} "
            f"rank={learner_metrics['average_rank']:.3f} "
            f"margin={learner_metrics['average_score_margin']:.3f}"
        )
        write_json(args.output / "protocols" / protocol.replace("+", "_") / "result.json", result)

    manifest = {
        "protocol": "stage_e1_evaluation_manifest_v1",
        "config": str(args.config),
        "checkpoint": str(args.checkpoint),
        "checkpoint_sha256": sha256_file(args.checkpoint),
        "baseline_checkpoint": str(
            args.baseline_checkpoint or config["starting_champion"]["checkpoint"]
        ),
        "seed_set": args.seed_set,
        "seeds": list(seeds),
        "protocols": list(args.protocol),
        "bootstrap": {"replicates": bootstrap_replicates, "seed": args.bootstrap_seed},
    }
    compact = {
        protocol: {
            "protocol": protocol,
            "learner": _compact(result["learner"]),
            "baseline": _compact(result["baseline"]),
        }
        for protocol, result in results.items()
    }
    write_json(args.output / "manifest.json", manifest)
    write_json(args.output / "results.json", results)
    write_json(args.output / "summary.json", {"manifest": manifest, "results": compact})
    if args.gate:
        health = {
            "nan_count": 0,
            "inf_count": 0,
            "illegal_actions": 0,
            "empty_mask_failures": 0,
        }
        if args.health_json is not None:
            raw_health = json.loads(args.health_json.read_text(encoding="utf-8"))
            if isinstance(raw_health, dict):
                health.update({key: int(value) for key, value in raw_health.items()})
        gate_config = config.get("promotion_gate", {})
        gate_results = dict(results)
        # The shared Stage E gate consumes compact protocol keys while the
        # formal E1 matrix keeps every seat explicit for auditability.
        aliases = {
            "E+RRR": "E+R+R+R",
            "E+SSS": "E+S+S+S",
            "E+ABC": "E+A+B+C",
        }
        for compact_name, formal_name in aliases.items():
            if formal_name in results:
                gate_results[compact_name] = results[formal_name]
        gate = evaluate_promotion_gate(
            "e1",
            gate_results,
            health=health,
            deterministic_pass=args.deterministic_pass,
            recovery_pass=args.recovery_pass,
            **{key: value for key, value in gate_config.items()},
        )
        write_json(args.output / "promotion_gate.json", gate)
        print(json.dumps(gate, ensure_ascii=False, sort_keys=True))
        return 0 if gate["status"] == "PASS" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
