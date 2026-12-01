"""Aggregate frozen DEV full games with a paired seed-block bootstrap."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from final_night01_dev import SEEDS, paired_file, paths, schedule

BASELINE = "F21_r0A"
CORE_TABLES = ("T_S", "T_X", "T_E")
CONDITIONS = (BASELINE,) + tuple(f"s{i}{arm}-u0016" for i in range(3) for arm in "AB")
METRICS = (
    "rank",
    "first_credit",
    "first_group_rate",
    "tied_first_rate",
    "vp",
    "vp_minus_best_opponent",
    "vp_minus_mean_opponent",
)
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 69308417


def read_games(condition: str) -> tuple[np.ndarray[Any, Any], list[dict[str, Any]]]:
    """Return table × seed × seat × metric without dropping incomplete cells."""
    from experiment_ops.core import read, sha

    data = np.empty((len(CORE_TABLES), len(SEEDS), 4, len(METRICS)))
    inventory = []
    identity = None
    for table_index, table in enumerate(CORE_TABLES):
        for seed_index, _ in enumerate(SEEDS):
            for seat in range(4):
                left, right = paths(condition, table, seed_index, seat)
                digest = sha(left)
                raw = read(paired_file(left, right, digest))
                if (
                    raw["spec"] != schedule(table, seed_index, seat)
                    or raw["policy"]["id"] != condition
                    or raw["teacher"] is not False
                    or raw["ruleset"] != "basic-4p-v2"
                    or raw["engine_version"] != "0.1.0"
                    or raw["action_schema"] != 3
                    or raw["observation_schema"] != 2
                ):
                    raise ValueError(f"game does not match the DEV plan: {left}")
                if identity is None:
                    identity = raw["policy"]
                elif raw["policy"] != identity:
                    raise ValueError(f"condition spans multiple model identities: {left}")
                group = raw["ranking_groups"][0]
                opponents = [raw["scores"][str(i)] for i in range(4) if i != seat]
                vp = raw["scores"][str(seat)]
                data[table_index, seed_index, seat] = (
                    raw["terminal"]["rank"],
                    float(seat in group) / len(group),
                    seat in group,
                    seat in group and len(group) > 1,
                    vp,
                    vp - max(opponents),
                    vp - sum(opponents) / 3,
                )
                inventory.append(
                    {
                        "policy": condition,
                        "table": table,
                        "seed_index": seed_index,
                        "seat": seat,
                        "sha256": digest,
                        "source_commit": raw["source_commit"],
                    }
                )
    return data, inventory


def summary(data: np.ndarray[Any, Any]) -> dict[str, Any]:
    return {
        "games": int(np.prod(data.shape[:3])),
        "all_tables": dict(zip(METRICS, data.mean(axis=(0, 1, 2)).tolist(), strict=True)),
        "by_table": {
            table: dict(zip(METRICS, data[i].mean(axis=(0, 1)).tolist(), strict=True))
            for i, table in enumerate(CORE_TABLES)
        },
        "by_focal_seat": {
            str(seat): dict(zip(METRICS, data[:, :, seat].mean(axis=(0, 1)).tolist(), strict=True))
            for seat in range(4)
        },
    }


def paired_comparison(delta: np.ndarray[Any, Any]) -> dict[str, Any]:
    # Axes are training repeat, table, and DEV seed. Seat rotation is a block.
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    fit_draw = rng.integers(0, delta.shape[0], size=(BOOTSTRAP_COUNT, delta.shape[0], 1))
    dev_draw = rng.integers(0, len(SEEDS), size=(BOOTSTRAP_COUNT, 1, len(SEEDS)))
    sampled = delta.transpose(0, 2, 1)[fit_draw, dev_draw].mean(axis=(1, 2))

    def interval(point: float, distribution: np.ndarray[Any, Any]) -> dict[str, Any]:
        return {
            "point": float(point),
            "interval_95": np.quantile(distribution, (0.025, 0.975)).tolist(),
        }

    return {
        "macro": interval(delta.mean(), sampled.mean(axis=1)),
        "by_table": {
            table: interval(delta[:, i].mean(), sampled[:, i])
            for i, table in enumerate(CORE_TABLES)
        },
        "by_training_pair": delta.mean(axis=(1, 2)).tolist(),
    }


def contrasts(arms: dict[str, np.ndarray[Any, Any]]) -> dict[str, Any]:
    parent = arms[BASELINE]
    controls = np.array([arms[f"s{i}A-u0016"] for i in range(3)])
    variants = np.array([arms[f"s{i}B-u0016"] for i in range(3)])
    result: dict[str, Any] = {}
    for name, new, old in (
        ("B_minus_A", variants, controls),
        ("B_minus_parent", variants, parent),
        ("A_minus_parent", controls, parent),
    ):
        delta = (new - old).mean(axis=3)
        result[name] = {
            "rank_improvement": paired_comparison(-delta[:, :, :, 0]),
            "first_credit_change": paired_comparison(delta[:, :, :, 1]),
            "first_group_change": paired_comparison(delta[:, :, :, 2]),
        }
    rank = result["B_minus_A"]["rank_improvement"]
    credit = result["B_minus_A"]["first_credit_change"]
    result["dev_rank_signal"] = (
        rank["macro"]["point"] >= 0.10
        and rank["macro"]["interval_95"][0] > 0
        and all(value > 0 for value in rank["by_training_pair"])
    )
    result["dev_retention_screen"] = all(
        rank["by_table"][table]["interval_95"][0] >= -0.10
        and credit["by_table"][table]["interval_95"][0] >= -0.03
        for table in CORE_TABLES
    )
    return result


def main() -> None:
    from experiment_ops.core import publish, sha

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    conditions = (BASELINE,) if args.baseline_only else CONDITIONS
    raw, inventory = {}, []
    for condition in conditions:
        raw[condition], records = read_games(condition)
        inventory.extend(records)
    result = {
        "scope": "three registered DEV tables",
        "source_games": len(inventory),
        "conditions": {condition: summary(data) for condition, data in raw.items()},
        "bootstrap": {"resamples": BOOTSTRAP_COUNT, "seed": BOOTSTRAP_SEED},
        "comparisons": None if args.baseline_only else contrasts(raw),
        "inventory": inventory,
    }
    publish(args.output, result)
    print(args.output, f"SHA256={sha(args.output)}", f"games={len(inventory)}")


if __name__ == "__main__":
    main()
