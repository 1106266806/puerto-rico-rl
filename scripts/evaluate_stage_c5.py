"""Run frozen PPO Stage C.5 calibration and cross-play experiments."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    four_way_permutations,
    load_ppo_config,
    nontransitivity_status,
    run_table,
    strategic_calibration_assignments,
    summarize_groups,
    validate_assignment_balance,
)
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
from puerto_rico.rl.ppo import (
    build_policy,
    configure_torch_threads,
    current_git_commit,
    load_checkpoint,
    require_torch,
    write_json,
)


def _expand_range(payload: dict[str, Any], name: str) -> tuple[int, ...]:
    start = int(payload["start"])
    count = int(payload["count"])
    if count <= 0:
        raise ValueError(f"seed range {name} must have a positive count")
    return tuple(range(start, start + count))


def load_seed_manifest(path: str | Path) -> dict[str, Any]:
    """Load and validate all new seed ranges and their required disjointness."""

    manifest: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    excluded = {
        name: set(_expand_range(value, name))
        for name, value in manifest["excluded_ranges"].items()
    }
    sets = {
        name: _expand_range(value, name)
        for name, value in manifest["sets"].items()
    }
    all_excluded = set().union(*excluded.values())
    for name, values in sets.items():
        overlap = all_excluded.intersection(values)
        if overlap:
            raise ValueError(f"{name} overlaps an excluded seed: {sorted(overlap)[:3]}")
    names = tuple(sets)
    for index, left_name in enumerate(names):
        for right_name in names[index + 1 :]:
            overlap = set(sets[left_name]).intersection(sets[right_name])
            if overlap:
                raise ValueError(
                    f"{left_name} overlaps {right_name}: {sorted(overlap)[:3]}"
                )
    manifest["expanded_sets"] = {name: list(values) for name, values in sets.items()}
    manifest["expanded_excluded_ranges"] = {
        name: sorted(values) for name, values in excluded.items()
    }
    return manifest


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_candidate_registry(path: str | Path) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Strictly validate A/B/C checkpoint identity and return worker payloads."""

    registry: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    t = require_torch()
    records: list[dict[str, Any]] = []
    worker_payloads: list[dict[str, str]] = []
    for spec in registry["candidates"]:
        checkpoint = Path(spec["checkpoint"])
        config_path = Path(spec["config"])
        if not checkpoint.exists():
            raise FileNotFoundError(f"candidate checkpoint is missing: {checkpoint}")
        config = load_ppo_config(config_path)
        configure_torch_threads(config.torch_num_threads)
        model = build_policy(config).to(config.device)
        optimizer = t.optim.Adam(model.parameters(), lr=config.learning_rate)
        payload = load_checkpoint(checkpoint, model, optimizer, config)
        expected_step = int(spec["global_env_steps"])
        if int(payload["global_env_steps"]) != expected_step:
            raise ValueError(
                f"{spec['id']} global step {payload['global_env_steps']} != {expected_step}"
            )
        if config.reward_type != spec["reward_type"]:
            raise ValueError(f"{spec['id']} config reward type is not registry-bound")
        if payload["config"]["reward_type"] != spec["reward_type"]:
            raise ValueError(f"{spec['id']} checkpoint reward type is not registry-bound")
        records.append(
            {
                "id": spec["id"],
                "reward_type": spec["reward_type"],
                "expected_global_env_steps": expected_step,
                "global_env_steps": int(payload["global_env_steps"]),
                "update_count": int(payload["update_count"]),
                "checkpoint": str(checkpoint),
                "checkpoint_sha256": _file_sha256(checkpoint),
                "config": str(config_path),
                "action_schema_version": int(payload["action_schema_version"]),
                "observation_schema_version": int(payload["observation_schema_version"]),
                "ruleset_version": payload["ruleset_version"],
                "source_commit": payload.get("git_commit"),
                "checkpoint_worktree_dirty": payload.get("git_worktree_dirty"),
            }
        )
        worker_payloads.append(
            {
                "id": spec["id"][0],
                "config": str(config_path.resolve()),
                "checkpoint": str(checkpoint.resolve()),
            }
        )
    if len(records) != 3 or {record["id"][0] for record in records} != {"A", "B", "C"}:
        raise ValueError("candidate registry must contain exactly A, B, and C")
    for record in records:
        if record["action_schema_version"] != ActionCodec.schema_version:
            raise ValueError(f"{record['id']} action schema mismatch")
        if record["observation_schema_version"] != OBSERVATION_SCHEMA_VERSION:
            raise ValueError(f"{record['id']} observation schema mismatch")
    return records, worker_payloads


def _write_table_artifacts(
    root: Path,
    name: str,
    rows: list[dict[str, Any]],
    groups: tuple[str, ...],
    *,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / "rows.json", {"rows": rows})
    summary = summarize_groups(
        rows,
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    write_json(directory / "summary.json", summary)
    return summary


def _run_calibration(
    root: Path,
    seeds: tuple[int, ...],
    *,
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    assignments = strategic_calibration_assignments()
    balance = validate_assignment_balance(assignments, ("StrategicHeuristicBot", "RandomBot"))
    rows = run_table(seeds=seeds, assignments=assignments, workers=workers)
    summary = _write_table_artifacts(
        root,
        "strategic_calibration",
        rows,
        ("StrategicHeuristicBot", "RandomBot"),
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    summary["assignment_balance"] = balance
    write_json(root / "strategic_calibration" / "summary.json", summary)
    return summary


def _run_crossplay(
    root: Path,
    directory_name: str,
    anchor: str,
    seeds: tuple[int, ...],
    candidate_payloads: tuple[dict[str, str], ...],
    *,
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    assignments = four_way_permutations(anchor)
    balance = validate_assignment_balance(assignments, ("A", "B", "C", anchor))
    rows = run_table(
        seeds=seeds,
        assignments=assignments,
        candidate_payloads=candidate_payloads,
        workers=workers,
    )
    groups = ("A", "B", "C", anchor)
    summary = _write_table_artifacts(
        root,
        directory_name,
        rows,
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    summary["assignment_balance"] = balance
    summary["permutations"] = len(assignments)
    summary["non_transitivity"] = nontransitivity_status(summary["pairwise"])
    write_json(root / directory_name / "summary.json", summary)
    return summary


def _run_determinism_subset(
    root: Path,
    seeds: tuple[int, ...],
    candidate_payloads: tuple[dict[str, str], ...],
    *,
    workers: int,
) -> dict[str, Any]:
    output: dict[str, Any] = {"seed_set": list(seeds), "runs": {}}
    for anchor in ("RandomBot", "StrategicHeuristicBot"):
        assignments = four_way_permutations(anchor)
        first = run_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=candidate_payloads,
            workers=workers,
        )
        second = run_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=candidate_payloads,
            workers=workers,
        )
        first_json = json.dumps(first, indent=2, sort_keys=True) + "\n"
        second_json = json.dumps(second, indent=2, sort_keys=True) + "\n"
        first_hash = sha256(first_json.encode("utf-8")).hexdigest().upper()
        second_hash = sha256(second_json.encode("utf-8")).hexdigest().upper()
        output["runs"][anchor] = {
            "games": len(first),
            "first_sha256": first_hash,
            "second_sha256": second_hash,
            "identical": first_json == second_json,
        }
        if first_json != second_json:
            raise AssertionError(f"deterministic repeat failed for {anchor}")
    write_json(root / "determinism" / "summary.json", output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--experiment",
        choices=("calibration", "random", "strategic", "determinism"),
        required=True,
    )
    parser.add_argument(
        "--candidate-config",
        type=Path,
        default=Path("configs/ppo_stage_c5_candidates.json"),
    )
    parser.add_argument(
        "--seed-config",
        type=Path,
        default=Path("configs/ppo_stage_c5_seed_sets.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/ppo_baseline/stage_c5_crossplay"),
    )
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    args = parser.parse_args()
    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        parser.error("--workers and --bootstrap-replicates must be positive")
    manifest = load_seed_manifest(args.seed_config)
    candidate_records, candidate_payloads_list = load_candidate_registry(args.candidate_config)
    candidate_payloads = tuple(candidate_payloads_list)
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    write_json(root / "seed_manifest.json", manifest)
    write_json(
        root / "candidate_integrity.json",
        {
            "evaluation_source_commit": current_git_commit(),
            "action_schema_version": ActionCodec.schema_version,
            "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
            "roles": [role.value for role in FOUR_PLAYER_ROLES],
            "candidates": candidate_records,
        },
    )
    bootstrap = manifest["bootstrap"]
    bootstrap_replicates = int(args.bootstrap_replicates)
    bootstrap_seed = int(bootstrap["seed"])
    if args.experiment == "calibration":
        summary = _run_calibration(
            root,
            tuple(manifest["expanded_sets"]["SET_A"]),
            workers=args.workers,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        )
    elif args.experiment == "random":
        summary = _run_crossplay(
            root,
            "crossplay_random",
            "RandomBot",
            tuple(manifest["expanded_sets"]["SET_B"]),
            candidate_payloads,
            workers=args.workers,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        )
    elif args.experiment == "strategic":
        summary = _run_crossplay(
            root,
            "crossplay_strategic",
            "StrategicHeuristicBot",
            tuple(manifest["expanded_sets"]["SET_C"]),
            candidate_payloads,
            workers=args.workers,
            bootstrap_replicates=bootstrap_replicates,
            bootstrap_seed=bootstrap_seed,
        )
    else:
        summary = _run_determinism_subset(
            root,
            tuple(manifest["expanded_sets"]["SET_D"]),
            candidate_payloads,
            workers=args.workers,
        )
    print(json.dumps({"experiment": args.experiment, **summary}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
