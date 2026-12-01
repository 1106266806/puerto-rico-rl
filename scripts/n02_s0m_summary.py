"""Verify and summarize every frozen N02 paired DEV game."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path
from statistics import mean, quantiles
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, publish, sha

import n02_s0m_replication as runner

PRIMARY_TABLES = ("T_S", "T_X")
PRESSURE_TABLE = "T_E"
TABLES = (*PRIMARY_TABLES, PRESSURE_TABLE)
BOOTSTRAP_SEED = 2026120201
BOOTSTRAP_RESAMPLES = 10_000
SEED_COUNT = 24
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST_SHARE = -0.03
MAX_PRODUCT_MEAN_RANK = 2.0
SUMMARY_PATH = Path("evidence/n02-s0m-replication-summary.json")


class Outcome(NamedTuple):
    rank: int
    split_first: float
    vp_vs_mean_opponents: float


def outcome(game: dict[str, Any]) -> Outcome:
    seat = game["spec"]["seat"]
    groups = game["ranking_groups"]
    rank = 1
    for group in groups:
        if seat in group:
            break
        rank += len(group)
    else:
        raise ValueError("focal seat missing from replayed ranking groups")
    split_first = (1 / len(groups[0])) if seat in groups[0] else 0.0
    if (rank, split_first) != (game["terminal"]["rank"], game["terminal"]["win_credit"]):
        raise ValueError("replayed ranking group and recorded focal outcome disagree")
    scores = game["scores"]
    margin = scores[str(seat)] - mean(scores[str(other)] for other in range(4) if other != seat)
    return Outcome(rank, split_first, margin)


def metrics(games: list[Outcome]) -> dict[str, float | int]:
    return {
        "games": len(games),
        "mean_rank": mean(game.rank for game in games),
        "split_first": mean(game.split_first for game in games),
        "vp_vs_mean_opponents": mean(game.vp_vs_mean_opponents for game in games),
    }


def paired_interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    distribution = [mean(values[i] for i in draw) for draw in draws]
    cuts = quantiles(distribution, n=40, method="inclusive")
    return {
        "point": mean(values),
        "interval_95": [cuts[0], cuts[-1]],
        "seed_blocks": values,
    }


def summarize() -> tuple[dict[str, Any], Path, Path]:
    baseline, candidate = runner.POLICIES
    if (baseline, candidate) != ("F21_r0A", "s0M"):
        raise ValueError("unexpected frozen N02 policy identities")
    if set(runner.TABLES) != set(TABLES) or len(runner.SEEDS) != SEED_COUNT:
        raise ValueError("unexpected frozen N02 tables or seed identities")
    if len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("duplicate frozen N02 seed")
    block_keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    block_files = [runner.block_paths(table, index) for table, index in block_keys]
    primary_root, backup_root = (path.parents[2] for path in block_files[0])
    for position, root in enumerate((primary_root, backup_root)):
        expected = {paths[position] for paths in block_files}
        observed = set((root / "dev").rglob("*.json"))
        if observed != expected:
            missing = sorted(str(path.relative_to(root)) for path in expected - observed)
            extra = sorted(str(path.relative_to(root)) for path in observed - expected)
            raise ValueError(
                f"N02 incomplete DEV inventory at {root}; missing={missing} extra={extra}"
            )

    arms: dict[tuple[str, str], list[Outcome]] = {
        (table, policy): [] for table in TABLES for policy in runner.POLICIES
    }
    rank_gain: dict[str, list[float]] = {table: [] for table in TABLES}
    first_gain: dict[str, list[float]] = {table: [] for table in TABLES}
    inventory = []
    for (table, index), (primary, backup) in zip(block_keys, block_files, strict=True):
        digest = sha(primary)
        block = runner.read_block(table, index, replay=True)
        if sha(primary) != digest or sha(backup) != digest:
            raise ValueError(f"N02 block changed during verification: {primary}")
        games = block["games"]
        if len(games) != 8:
            raise ValueError(f"N02 block must contain four complete pairs: {primary}")
        baseline_rows, candidate_rows = games[:4], games[4:]
        for seat, (old, new) in enumerate(zip(baseline_rows, candidate_rows, strict=True)):
            if (
                (old["policy"]["id"], new["policy"]["id"]) != (baseline, candidate)
                or old["spec"] != new["spec"]
                or old["spec"]["seat"] != seat
                or old["spec"]["seed"] != runner.SEEDS[index]
                or old["opponents_by_absolute_seat"] != new["opponents_by_absolute_seat"]
                or old["teacher"] is not False
                or new["teacher"] is not False
            ):
                raise ValueError(
                    f"N02 pair identity or opponent RNG mismatch: {primary}, seat {seat}"
                )
        baseline_outcomes = [outcome(game) for game in baseline_rows]
        candidate_outcomes = [outcome(game) for game in candidate_rows]
        arms[table, baseline].extend(baseline_outcomes)
        arms[table, candidate].extend(candidate_outcomes)
        pairs = list(zip(baseline_outcomes, candidate_outcomes, strict=True))
        rank_gain[table].append(mean(old.rank - new.rank for old, new in pairs))
        first_gain[table].append(mean(new.split_first - old.split_first for old, new in pairs))
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.SEEDS[index],
                "pairs": len(pairs),
                "file": primary.relative_to(primary_root).as_posix(),
                "sha256": digest,
            }
        )

    rng = random.Random(BOOTSTRAP_SEED)
    draws = [
        [rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_RESAMPLES)
    ]
    by_table = {
        table: {
            "policies": {policy: metrics(arms[table, policy]) for policy in runner.POLICIES},
            "rank_improvement": paired_interval(rank_gain[table], draws),
            "split_first_difference": paired_interval(first_gain[table], draws),
        }
        for table in TABLES
    }
    primary_rank = paired_interval(
        [mean(values) for values in zip(*(rank_gain[t] for t in PRIMARY_TABLES), strict=True)],
        draws,
    )
    primary_first = paired_interval(
        [mean(values) for values in zip(*(first_gain[t] for t in PRIMARY_TABLES), strict=True)],
        draws,
    )
    primary_policy_rank = {
        policy: mean(by_table[t]["policies"][policy]["mean_rank"] for t in PRIMARY_TABLES)
        for policy in runner.POLICIES
    }
    retention_by_table = {
        table: {
            "rank": by_table[table]["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
            "split_first": (
                by_table[table]["split_first_difference"]["interval_95"][0]
                >= MIN_RETAINED_FIRST_SHARE
            ),
        }
        for table in PRIMARY_TABLES
    }
    primary_pass = primary_rank["point"] >= MIN_PRIMARY_GAIN and primary_rank["interval_95"][0] > 0
    retained = all(all(checks.values()) for checks in retention_by_table.values())
    product_target_met = primary_policy_rank[candidate] <= MAX_PRODUCT_MEAN_RANK
    result = {
        "schema": 1,
        "protocol": runner.PROTOCOL,
        "plan": runner.plan(),
        "games": len(block_keys) * 8,
        "pairs": len(block_keys) * 4,
        "seed_blocks": SEED_COUNT,
        "table_seed_blocks": len(block_keys),
        "contrast_direction": {
            "rank_improvement": "F21_r0A rank minus s0M rank",
            "split_first_difference": "s0M split first share minus F21_r0A split first share",
        },
        "by_table": by_table,
        "primary": {
            "equal_weight_tables": list(PRIMARY_TABLES),
            "mean_rank": primary_policy_rank,
            "rank_improvement": primary_rank,
            "split_first_difference": primary_first,
        },
        "pressure_table": PRESSURE_TABLE,
        "bootstrap": {
            "resamples": BOOTSTRAP_RESAMPLES,
            "seed": BOOTSTRAP_SEED,
            "sampling_unit": "paired seed across all four seats and tables",
            "percentiles": [2.5, 97.5],
            "percentile_method": "linear interpolation",
        },
        "screens": {
            "primary_rank": {
                "minimum_point": MIN_PRIMARY_GAIN,
                "exclusive_minimum_lower_95": 0.0,
                "passed": primary_pass,
            },
            "primary_table_retention": {
                "minimum_rank_lower_95": MIN_RETAINED_RANK,
                "minimum_split_first_lower_95": MIN_RETAINED_FIRST_SHARE,
                "by_table": retention_by_table,
                "passed": retained,
            },
            "replication": primary_pass and retained,
            "product_rank_target": {
                "maximum_candidate_mean_rank": MAX_PRODUCT_MEAN_RANK,
                "passed": product_target_met,
            },
        },
        "inventory": inventory,
    }
    return result, primary_root / SUMMARY_PATH, backup_root / SUMMARY_PATH


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    result, primary, backup = summarize()
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(f"{backup} SHA256={digest} pairs={result['pairs']} games={result['games']}")


if __name__ == "__main__":
    main()
