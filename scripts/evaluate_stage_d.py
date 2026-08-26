"""Evaluate Stage D checkpoints on balanced fixed-opponent protocols."""

from __future__ import annotations

import argparse
import hashlib
import json
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.crossplay import (
    load_model_policies,
    run_table,
    summarize_groups,
    validate_assignment_balance,
)
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_d import evaluate_promotion_gate


def _load_stage_config(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("protocol") != "ppo_stage_d_opponent_curriculum_v1":
        raise ValueError("unsupported Stage D configuration protocol")
    return payload


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _rows_sha256(rows: list[dict[str, Any]]) -> str:
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest().upper()


def _seed_set(stage_config: dict[str, Any], name: str) -> tuple[int, ...]:
    value = stage_config["seed_sets"].get(name)
    if not isinstance(value, dict):
        raise ValueError(f"unknown Stage D seed set {name!r}")
    start = int(value["start"])
    count = int(value["count"])
    if count <= 0:
        raise ValueError("Stage D evaluation seed count must be positive")
    return tuple(range(start, start + count))


def _protocol_tokens(protocol: str) -> tuple[str, ...]:
    raw_tokens = tuple(item for item in protocol.split("+") if item)
    if not raw_tokens:
        raise ValueError("protocol cannot be empty")
    return (raw_tokens[0],) + tuple(
        character for item in raw_tokens[1:] for character in item
    )


def _protocol_labels(protocol: str) -> tuple[str, ...]:
    tokens = _protocol_tokens(protocol)
    if len(tokens) != 4 or tokens[0] != "D":
        raise ValueError("protocol must contain D plus exactly three opponents")
    labels: list[str] = []
    counters = {"R": 0, "S": 0}
    for token in tokens:
        if token in {"A", "B", "C", "D"}:
            labels.append(token)
        elif token in {"R", "S"}:
            index = counters[token]
            counters[token] += 1
            labels.append(
                f"RandomBot{index}" if token == "R" else f"StrategicHeuristicBot{index}"
            )
        else:
            raise ValueError(f"unknown Stage D protocol token {token!r}")
    return tuple(labels)


def _group(label: str) -> str:
    if label in {"A", "B", "C", "D"}:
        return label
    if label.startswith("RandomBot"):
        return "RandomBot"
    if label.startswith("StrategicHeuristicBot"):
        return "StrategicHeuristicBot"
    raise ValueError(f"unknown Stage D evaluation label {label!r}")


def _groups(labels: tuple[str, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for label in labels:
        group = _group(label)
        if group not in result:
            result.append(group)
    return tuple(result)


def _candidate_payloads(
    stage_config: dict[str, Any],
    active_checkpoint: Path,
    protocol: str,
) -> list[dict[str, str]]:
    tokens = set(_protocol_tokens(protocol))
    payloads = [
        {
            "id": "D",
            "checkpoint": str(active_checkpoint),
            "config": str(stage_config["base_config"]),
        }
    ]
    for candidate in stage_config["frozen_candidates"]:
        if str(candidate["id"]) in tokens:
            payloads.append(
                {
                    "id": str(candidate["id"]),
                    "checkpoint": str(candidate["checkpoint"]),
                    "config": str(candidate["config"]),
                }
            )
    return payloads


def _run_one(
    *,
    stage_config: dict[str, Any],
    protocol: str,
    seeds: tuple[int, ...],
    checkpoint: Path,
    baseline_checkpoint: Path | None,
    output_dir: Path,
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    labels = _protocol_labels(protocol)
    assignments = tuple(permutations(labels))
    groups = _groups(labels)
    balance = validate_assignment_balance(assignments, groups)
    payloads = _candidate_payloads(stage_config, checkpoint, protocol)
    load_model_policies(payloads)
    rows = run_table(
        seeds=seeds,
        assignments=assignments,
        candidate_payloads=payloads,
        workers=workers,
    )
    learner_summary = summarize_groups(
        rows,
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    result: dict[str, Any] = {
        "protocol": protocol,
        "labels": list(labels),
        "groups": list(groups),
        "games": len(rows),
        "seeds": list(seeds),
        "assignment_count": len(assignments),
        "assignment_balance": balance,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": _sha256(checkpoint),
        "evaluation_rows_sha256": _rows_sha256(rows),
        "learner": {"summary": learner_summary, "rows": rows},
    }
    if baseline_checkpoint is not None:
        baseline_payloads = _candidate_payloads(stage_config, baseline_checkpoint, protocol)
        baseline_rows = run_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=baseline_payloads,
            workers=workers,
        )
        baseline_summary = summarize_groups(
            baseline_rows,
            groups,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        )
        result["baseline"] = {
            "checkpoint": str(baseline_checkpoint),
            "checkpoint_sha256": _sha256(baseline_checkpoint),
            "evaluation_rows_sha256": _rows_sha256(baseline_rows),
            "summary": baseline_summary,
            "rows": baseline_rows,
        }
    protocol_dir = output_dir / "protocols" / protocol
    protocol_dir.mkdir(parents=True, exist_ok=True)
    write_json(protocol_dir / "result.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_d.json"))
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--baseline-checkpoint", type=Path, default=None)
    parser.add_argument(
        "--no-baseline",
        action="store_true",
        help="write learner-only evaluation results for milestone selection",
    )
    parser.add_argument("--seed-set", type=str, required=True)
    parser.add_argument("--protocol", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260826)
    parser.add_argument("--phase", choices=("phase1", "phase2", "phase3"), default=None)
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--health-json", type=Path, default=None)
    parser.add_argument("--deterministic-pass", action="store_true")
    parser.add_argument("--recovery-pass", action="store_true")
    args = parser.parse_args()

    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers and bootstrap replicates must be positive")
    stage_config = _load_stage_config(args.stage_config)
    seeds = _seed_set(stage_config, args.seed_set)
    args.output.mkdir(parents=True, exist_ok=True)
    baseline = None if args.no_baseline else args.baseline_checkpoint
    if baseline is None and not args.no_baseline:
        baseline = Path(str(stage_config["starting_champion"]["checkpoint"]))
    results: dict[str, Any] = {}
    for protocol in args.protocol:
        result = _run_one(
            stage_config=stage_config,
            protocol=protocol,
            seeds=seeds,
            checkpoint=args.checkpoint,
            baseline_checkpoint=baseline,
            output_dir=args.output,
            workers=args.workers,
            bootstrap_replicates=args.bootstrap_replicates,
            bootstrap_seed=args.bootstrap_seed,
        )
        results[protocol] = result
        learner = result["learner"]["summary"]["agents"]["D"]
        print(
            f"protocol={protocol} games={result['games']} "
            f"first={learner['first_place_rate']:.4f} "
            f"rank={learner['average_rank']:.3f} "
            f"margin={learner['average_score_margin']:.3f}"
        )
    manifest = {
        "protocol": "ppo_stage_d_evaluation_manifest_v1",
        "checkpoint": str(args.checkpoint),
        "checkpoint_sha256": _sha256(args.checkpoint),
        "baseline_checkpoint": str(baseline) if baseline else None,
        "baseline_checkpoint_sha256": _sha256(baseline) if baseline else None,
        "seed_set": args.seed_set,
        "seeds": list(seeds),
        "protocols": list(args.protocol),
        "bootstrap": {"replicates": args.bootstrap_replicates, "seed": args.bootstrap_seed},
    }
    write_json(args.output / "manifest.json", manifest)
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
        print(json.dumps(gate, sort_keys=True))
    compact_results: dict[str, Any] = {}
    for protocol, result in results.items():
        compact: dict[str, Any] = {
            key: value for key, value in result.items() if key not in {"learner", "baseline"}
        }
        compact["learner"] = result["learner"]["summary"]
        if "baseline" in result:
            compact["baseline"] = result["baseline"]["summary"]
        compact_results[protocol] = compact
    write_json(
        args.output / "summary.json",
        {"manifest": manifest, "results": compact_results},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
