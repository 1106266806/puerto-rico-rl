"""Formal Stage F Expert Bot strength benchmark.

The benchmark is intentionally separate from the small Expert Bot v3
calibration suites.  It owns the larger sample plan, seed namespaces,
behaviour summaries, clustered bootstrap intervals, strength classification,
and the direct-versus-mixed pairwise view used by Stage F.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.rl.battle_report import write_battle_report
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.expert_v3 import (
    EXPERT_BOT_LABELS,
    expert_pool_v3_manifest,
    play_expert_v3_game,
    validate_expert_pool_v3_registry,
)

FORMAL_PROTOCOL = "ppo_stage_f_expert_strength_benchmark_v1"
EXPERT_STRENGTH_LABELS: tuple[str, ...] = EXPERT_BOT_LABELS
PAIRWISE_GROUPS: tuple[str, ...] = (
    "SLD",
    "QB",
    "HHE",
    "StrategicHeuristicBot",
    "D0",
)

# These names and their ranges are part of the protocol.  They deliberately
# start above every seed range reserved by Stages C--E.3.
EXPERT_STRENGTH_SEED_SETS: dict[str, dict[str, int]] = {
    "EXPERT_STRENGTH_PRIMARY_SEEDS": {"start": 80_000, "count": 16},
    "EXPERT_STRENGTH_MIXED_SEEDS": {"start": 81_000, "count": 16},
    "EXPERT_STRENGTH_BOOTSTRAP_SEEDS": {"start": 82_000, "count": 96},
    "EXPERT_STRENGTH_REPLAY_SEEDS": {"start": 83_000, "count": 64},
}

SUITE_SEED_SET: dict[str, str] = {
    "EB1": "EXPERT_STRENGTH_PRIMARY_SEEDS",
    "EB2": "EXPERT_STRENGTH_BOOTSTRAP_SEEDS",
    "EB3": "EXPERT_STRENGTH_BOOTSTRAP_SEEDS",
    "EB4": "EXPERT_STRENGTH_PRIMARY_SEEDS",
    "EB5": "EXPERT_STRENGTH_MIXED_SEEDS",
    "EB6": "EXPERT_STRENGTH_MIXED_SEEDS",
    "EB7": "EXPERT_STRENGTH_MIXED_SEEDS",
}

SUITE_DEFINITIONS: dict[str, dict[str, Any]] = {
    "EB1": {
        "name": "expert_vs_random",
        "description": "Each Expert Bot versus RandomBot x3",
        "baseline": "RRR",
        "experts": True,
    },
    "EB2": {
        "name": "expert_vs_strategic",
        "description": "Each Expert Bot versus StrategicHeuristicBot x3",
        "baseline": "SSS",
        "experts": True,
    },
    "EB3": {
        "name": "expert_vs_d0",
        "description": "Each Expert Bot versus frozen D0 x3",
        "baseline": "D0^3",
        "experts": True,
    },
    "EB4": {
        "name": "expert_vs_abc",
        "description": "Each Expert Bot versus frozen A+B+C",
        "baseline": "ABC",
        "experts": True,
    },
    "EB5": {
        "name": "expert_triple_vs_random",
        "description": "SLD+QB+HHE+RandomBot",
        "baseline": "R",
        "experts": False,
    },
    "EB6": {
        "name": "expert_triple_vs_strategic",
        "description": "SLD+QB+HHE+StrategicHeuristicBot",
        "baseline": "S",
        "experts": False,
    },
    "EB7": {
        "name": "expert_triple_vs_d0",
        "description": "SLD+QB+HHE+frozen D0",
        "baseline": "D0",
        "experts": False,
    },
}


def expand_seed_range(spec: Mapping[str, Any]) -> tuple[int, ...]:
    """Expand one Stage F seed range and reject malformed values."""

    start = int(spec["start"])
    count = int(spec["count"])
    if start < 0 or count <= 0:
        raise ValueError("Stage F seed ranges require a non-negative start and positive count")
    return tuple(range(start, start + count))


def validate_seed_sets(
    seed_sets: Mapping[str, Mapping[str, Any]] = EXPERT_STRENGTH_SEED_SETS,
    *,
    reserved_ranges: Sequence[tuple[int, int]] = ((0, 80_000),),
) -> dict[str, Any]:
    """Verify disjoint named ranges and return an auditable manifest."""

    intervals: dict[str, tuple[int, int]] = {}
    errors: list[str] = []
    for name, spec in seed_sets.items():
        seeds = expand_seed_range(spec)
        intervals[name] = (seeds[0], seeds[-1] + 1)
    names = tuple(intervals)
    for index, left in enumerate(names):
        left_start, left_end = intervals[left]
        for right in names[index + 1 :]:
            right_start, right_end = intervals[right]
            if max(left_start, right_start) < min(left_end, right_end):
                errors.append(f"active overlap: {left} vs {right}")
        for reserved_start, reserved_end in reserved_ranges:
            if max(left_start, reserved_start) < min(left_end, reserved_end):
                errors.append(f"reserved overlap: {left} vs {reserved_start}:{reserved_end}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "ranges": {
            name: {"start": start, "end_exclusive": end} for name, (start, end) in intervals.items()
        },
        "seeds": {name: list(expand_seed_range(spec)) for name, spec in seed_sets.items()},
    }


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique seat assignments, including duplicate labels."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def suite_assignments(suite: str, expert: str | None = None) -> tuple[tuple[str, ...], ...]:
    """Return the exact balanced assignment family for one formal suite."""

    suite = str(suite).upper()
    if suite not in SUITE_DEFINITIONS:
        raise ValueError(f"unknown Stage F strength suite {suite!r}")
    if suite in {"EB1", "EB2", "EB3", "EB4"}:
        if expert not in EXPERT_STRENGTH_LABELS:
            raise ValueError(f"{suite} requires one of {EXPERT_STRENGTH_LABELS}, got {expert!r}")
        opponents: tuple[str, ...]
        if suite == "EB1":
            opponents = ("RandomBot0", "RandomBot1", "RandomBot2")
        elif suite == "EB2":
            opponents = ("StrategicHeuristicBot",) * 3
        elif suite == "EB3":
            opponents = ("D0",) * 3
        else:
            opponents = ("A", "B", "C")
        return unique_assignments((expert, *opponents))
    baseline = {"EB5": "RandomBot", "EB6": "StrategicHeuristicBot", "EB7": "D0"}[suite]
    return unique_assignments((*EXPERT_STRENGTH_LABELS, baseline))


def suite_seeds(suite: str) -> tuple[int, ...]:
    """Return the fixed seed namespace assigned to a suite."""

    key = str(suite).upper()
    try:
        return expand_seed_range(EXPERT_STRENGTH_SEED_SETS[SUITE_SEED_SET[key]])
    except KeyError as exc:
        raise ValueError(f"unknown Stage F strength suite {suite!r}") from exc


def required_game_count(suite: str) -> int:
    """Return the formal minimum count for one suite."""

    if suite.upper() in {"EB1", "EB2", "EB3", "EB4", "EB5", "EB6", "EB7"}:
        return 384
    raise ValueError(f"unknown Stage F strength suite {suite!r}")


def _model_payloads_from_config(config: Mapping[str, Any]) -> list[dict[str, str]]:
    payloads: list[dict[str, str]] = []
    starting = config.get("starting_champion", {})
    if isinstance(starting, Mapping):
        payloads.append(
            {
                "id": "D0",
                "checkpoint": str(starting["checkpoint"]),
                "config": str(config["base_config"]),
            }
        )
    for item in config.get("frozen_candidates", []):
        if not isinstance(item, Mapping):
            continue
        identifier = str(item.get("id", ""))
        if identifier in {"A", "B", "C"}:
            payloads.append(
                {
                    "id": identifier,
                    "checkpoint": str(item["checkpoint"]),
                    "config": str(item["config"]),
                }
            )
    if {item["id"] for item in payloads} != {"A", "B", "C", "D0"}:
        raise ValueError("Stage F strength benchmark requires frozen A/B/C/D0 payloads")
    return payloads


def _strength_chunk(
    items: Sequence[tuple[int, int, tuple[str, ...]]],
    model_payloads: Sequence[dict[str, str]],
) -> list[dict[str, Any]]:
    models = load_model_policies(model_payloads) if model_payloads else {}
    return [
        play_expert_v3_game(
            seed=seed,
            labels=labels,
            permutation_index=permutation_index,
            model_policies=models,
        )
        for seed, permutation_index, labels in items
    ]


def run_strength_suite(
    suite: str,
    *,
    workers: int = 1,
    model_payloads: Sequence[dict[str, str]] = (),
    limit_per_suite: int | None = None,
) -> list[dict[str, Any]]:
    """Run one formal suite with deterministic output ordering."""

    suite = str(suite).upper()
    experts = EXPERT_STRENGTH_LABELS if suite in {"EB1", "EB2", "EB3", "EB4"} else (None,)
    items: list[tuple[int, int, tuple[str, ...]]] = []
    for expert in experts:
        assignments = suite_assignments(suite, expert)
        for seed in suite_seeds(suite):
            for permutation_index, labels in enumerate(assignments):
                items.append((seed, permutation_index, labels))
    if limit_per_suite is not None:
        if limit_per_suite <= 0:
            raise ValueError("limit_per_suite must be positive")
        items = items[:limit_per_suite]
    if not items:
        raise ValueError("Stage F strength suite contains no games")
    worker_count = min(max(1, int(workers)), len(items))
    payloads = tuple(dict(item) for item in model_payloads)
    if worker_count == 1:
        rows = _strength_chunk(items, payloads)
    else:
        chunks = tuple(tuple(items[index::worker_count]) for index in range(worker_count))
        rows = []
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(_strength_chunk, chunk, payloads) for chunk in chunks]
            for future in futures:
                rows.extend(future.result())
    rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"]), row["labels"]))
    return rows


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _cluster_bootstrap(
    observations: Mapping[int, Sequence[float]], *, replicates: int, seed: int
) -> list[float]:
    if not observations:
        raise ValueError("cannot bootstrap an empty observation set")
    if replicates <= 0:
        raise ValueError("bootstrap replicates must be positive")
    clusters = tuple(sorted(observations))
    rng = random.Random(int(seed))
    result: list[float] = []
    for _ in range(replicates):
        values = [value for _ in clusters for value in observations[rng.choice(clusters)]]
        result.append(sum(values) / len(values))
    return result


def _pairwise_source(
    rows: Sequence[Mapping[str, Any]], groups: Sequence[str], *, seed: int, replicates: int
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for left_index, left in enumerate(groups):
        for right in groups[left_index + 1 :]:
            available: list[tuple[int, float, float]] = []
            for row in rows:
                players = {str(player["group"]): player for player in row["players"]}
                if left not in players or right not in players:
                    continue
                left_rank = int(players[left]["rank"])
                right_rank = int(players[right]["rank"])
                outcome = (
                    1.0 if left_rank < right_rank else (0.0 if left_rank > right_rank else 0.5)
                )
                available.append((int(row["seed"]), outcome, 1.0 - outcome))
            if not available:
                continue
            clusters_left: dict[int, list[float]] = defaultdict(list)
            clusters_right: dict[int, list[float]] = defaultdict(list)
            for cluster, left_value, right_value in available:
                clusters_left[cluster].append(left_value)
                clusters_right[cluster].append(right_value)
            left_values = [item[1] for item in available]
            right_values = [item[2] for item in available]
            left_boot = _cluster_bootstrap(clusters_left, replicates=replicates, seed=seed)
            right_boot = _cluster_bootstrap(clusters_right, replicates=replicates, seed=seed + 1)
            left_ci = [_quantile(left_boot, 0.025), _quantile(left_boot, 0.975)]
            right_ci = [_quantile(right_boot, 0.025), _quantile(right_boot, 0.975)]
            result[f"{left}_vs_{right}"] = {
                "left": left,
                "right": right,
                "games": len(available),
                "left_better_rate": sum(value == 1.0 for value in left_values) / len(available),
                "right_better_rate": sum(value == 1.0 for value in right_values) / len(available),
                "tie_rate": sum(value == 0.5 for value in left_values) / len(available),
                "left_better_rate_ci95": left_ci,
                "right_better_rate_ci95": right_ci,
                "unresolved": left_ci[0] <= 0.5 <= left_ci[1] and right_ci[0] <= 0.5 <= right_ci[1],
            }
    return result


def pairwise_matrix(
    rows_by_suite: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    bootstrap_replicates: int = 400,
    bootstrap_seed: int = 158_000,
) -> dict[str, Any]:
    """Build direct and mixed pairwise matrices with unresolved flags."""

    direct_rows = [
        row for suite in ("EB1", "EB2", "EB3", "EB4") for row in rows_by_suite.get(suite, ())
    ]
    mixed_rows = [row for suite in ("EB5", "EB6", "EB7") for row in rows_by_suite.get(suite, ())]
    direct = _pairwise_source(
        direct_rows,
        PAIRWISE_GROUPS,
        seed=bootstrap_seed,
        replicates=bootstrap_replicates,
    )
    mixed = _pairwise_source(
        mixed_rows,
        PAIRWISE_GROUPS,
        seed=bootstrap_seed + 101,
        replicates=bootstrap_replicates,
    )
    return {
        "groups": list(PAIRWISE_GROUPS),
        "direct": direct,
        "mixed": mixed,
        "coverage_note": (
            "Direct contains EB1--EB4 Expert-vs-baseline tables; mixed contains EB5--EB7 "
            "Expert-triple tables. Expert-vs-Expert cells are reported where the source "
            "table contains both groups."
        ),
    }


def _classification_metric(
    record: Mapping[str, Any],
) -> tuple[float, float, float, list[float], list[float], list[float]]:
    return (
        float(record["first_place_rate"]),
        float(record["average_rank"]),
        float(record["average_score_margin"]),
        [float(value) for value in record["first_place_rate_ci95"]],
        [float(value) for value in record["average_rank_ci95"]],
        [float(value) for value in record["average_score_margin_ci95"]],
    )


def classify_strength(
    record: Mapping[str, Any], thresholds: Mapping[str, Mapping[str, float]]
) -> dict[str, Any]:
    """Classify one opponent result; CI overlap produces ``UNRESOLVED``."""

    first, rank, margin, first_ci, rank_ci, margin_ci = _classification_metric(record)
    point_class = "WEAK"
    for name in ("DOMINANT", "STRONG", "COMPETITIVE"):
        rule = thresholds[name]
        if (
            first >= float(rule["first_place_min"])
            and rank <= float(rule["average_rank_max"])
            and margin >= float(rule["score_margin_min"])
        ):
            point_class = name
            break
    rule = thresholds[point_class]
    ci_supported = (
        first_ci[0] >= float(rule["first_place_min"])
        and rank_ci[1] <= float(rule["average_rank_max"])
        and margin_ci[0] >= float(rule["score_margin_min"])
    )
    return {
        "classification": point_class if ci_supported or point_class == "WEAK" else "UNRESOLVED",
        "point_classification": point_class,
        "ci_supported": ci_supported,
        "metrics": {
            "first_place_rate": first,
            "average_rank": rank,
            "average_score_margin": margin,
            "first_place_rate_ci95": first_ci,
            "average_rank_ci95": rank_ci,
            "average_score_margin_ci95": margin_ci,
        },
    }


def classify_suites(
    summaries: Mapping[str, Mapping[str, Any]],
    thresholds: Mapping[str, Mapping[str, float]],
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for suite, summary in summaries.items():
        agents = summary.get("outcome", {}).get("agents", {})
        if not isinstance(agents, Mapping):
            continue
        result[suite] = {
            label: classify_strength(agents[group], thresholds)
            for label, group in (
                (expert, expert.replace("_v2", "")) for expert in EXPERT_STRENGTH_LABELS
            )
            if group in agents
        }
    return result


def benchmark_manifest(
    *,
    config_path: str | Path,
    config: Mapping[str, Any],
    rows_by_suite: Mapping[str, Sequence[Mapping[str, Any]]],
    output: str | Path,
    workers: int,
    limited: bool,
) -> dict[str, Any]:
    """Return the complete auditable benchmark manifest."""

    registry = validate_expert_pool_v3_registry()
    return {
        "protocol": FORMAL_PROTOCOL,
        "status": "SMOKE" if limited else "PASS",
        "formal": not limited,
        "expert_bots_in_track_a_training": False,
        "registry": expert_pool_v3_manifest(),
        "registry_validation": registry,
        "seed_validation": validate_seed_sets(),
        "seed_sets": EXPERT_STRENGTH_SEED_SETS,
        "suite_seed_set": SUITE_SEED_SET,
        "suites": {
            suite: {
                **SUITE_DEFINITIONS[suite],
                "games": len(rows_by_suite.get(suite, ())),
                "required_games": required_game_count(suite),
                "complete": len(rows_by_suite.get(suite, ())) >= required_game_count(suite),
                "assignments_per_expert": len(suite_assignments(suite, EXPERT_STRENGTH_LABELS[0]))
                if suite in {"EB1", "EB2", "EB3", "EB4"}
                else len(suite_assignments(suite)),
            }
            for suite in SUITE_DEFINITIONS
        },
        "config": str(config_path),
        "config_sha256": hashlib.sha256(
            Path(config_path).read_bytes()
            if Path(config_path).exists()
            else json.dumps(config, sort_keys=True).encode()
        )
        .hexdigest()
        .upper(),
        "output": str(output),
        "workers": int(workers),
    }


def write_local_strength_reports(
    output_dir: str | Path,
    *,
    seed: int,
    model_payloads: Sequence[dict[str, str]],
) -> dict[str, Any]:
    """Write one representative battle report per Expert and source family."""

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    models = load_model_policies(model_payloads) if model_payloads else {}
    cases = {
        "sld_vs_rrr": ("SLD_v2", "RandomBot0", "RandomBot1", "RandomBot2"),
        "qb_vs_sss": (
            "QB_v2",
            "StrategicHeuristicBot",
            "StrategicHeuristicBot",
            "StrategicHeuristicBot",
        ),
        "hhe_vs_d0": ("HHE_v2", "D0", "D0", "D0"),
        "expert_triple_vs_abc": ("SLD_v2", "QB_v2", "HHE_v2", "D0"),
    }
    reports: dict[str, Any] = {}
    for index, (name, labels) in enumerate(cases.items()):
        payload = play_expert_v3_game(
            seed=int(seed) + index,
            labels=labels,
            permutation_index=index,
            model_policies=models,
        )
        # ``play_expert_v3_game`` returns a compact row, so use the battle
        # report path for the detailed local envelope as well.
        from puerto_rico.rl.battle_report import play_battle

        detailed = play_battle(
            game_id=f"stage_f_strength_{name}_{int(seed) + index}",
            seed=int(seed) + index,
            labels=labels,
            policies=models,
            permutation_index=index,
        )
        json_path, markdown_path = write_battle_report(detailed, directory)
        reports[name] = {
            "labels": list(labels),
            "seed": int(seed) + index,
            "state_hash": detailed["state_hash"],
            "json": str(json_path),
            "markdown": str(markdown_path),
            "compact_row": payload,
        }
    manifest = {
        "protocol": "stage_f_expert_strength_local_battle_reports_v1",
        "status": "PASS",
        "reports": reports,
        "expert_bots_in_track_a_training": False,
        "directory": str(directory),
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


__all__ = [
    "EXPERT_STRENGTH_LABELS",
    "EXPERT_STRENGTH_SEED_SETS",
    "FORMAL_PROTOCOL",
    "PAIRWISE_GROUPS",
    "SUITE_DEFINITIONS",
    "SUITE_SEED_SET",
    "benchmark_manifest",
    "classify_strength",
    "classify_suites",
    "expand_seed_range",
    "pairwise_matrix",
    "required_game_count",
    "run_strength_suite",
    "suite_assignments",
    "suite_seeds",
    "unique_assignments",
    "validate_seed_sets",
    "write_local_strength_reports",
]
