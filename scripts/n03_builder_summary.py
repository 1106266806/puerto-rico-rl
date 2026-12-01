"""Replay locked N03 pairs and publish statistics and public-root outcome labels."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path
from statistics import mean
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, encoded, publish, sha

import n03_builder_once as runner
from n02_s0m_summary import Outcome, metrics, outcome, paired_interval

TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
SEED_COUNT = 48
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120203
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
MAX_PRODUCT_RANK = 2.0
SUMMARY_PATH = Path("evidence/n03-builder-summary.json")
LABELS_PATH = Path("evidence/n03-builder-paired-labels.json")


def outcome_record(value: Outcome) -> dict[str, float | int]:
    return {
        "rank": value.rank,
        "split_first": value.split_first,
        "vp_vs_mean_opponents": value.vp_vs_mean_opponents,
    }


def gain(old: Outcome, new: Outcome) -> tuple[float, float, float]:
    return (
        old.rank - new.rank,
        new.split_first - old.split_first,
        new.vp_vs_mean_opponents - old.vp_vs_mean_opponents,
    )


def scene_label(
    pair: dict[str, Any],
    table: str,
    index: int,
    seat: int,
    block_path: str,
    block_sha: str,
) -> tuple[dict[str, Any], Outcome, Outcome]:
    old, new = pair["A"], pair["B"]
    before = old["spec"]
    if (
        pair["seat"] != seat
        or (before["table"], before["index"], before["seat"], before["seed"])
        != (table, index, seat, runner.SEEDS[index])
        or before != new["spec"]
        or old["opponents_by_absolute_seat"] != new["opponents_by_absolute_seat"]
        or old["teacher"] is not False
        or new["teacher"] is not False
    ):
        raise ValueError(
            f"N03 paired scenario, seat, or opponent RNG differs: {block_path}, {seat}"
        )

    action = pair["intervention"]
    trigger, root = action["triggered"], action["root"]
    first_difference = pair["first_difference"]
    if type(trigger) is not bool or trigger != (first_difference is not None):
        raise ValueError(f"N03 trigger and first difference disagree: {block_path}, {seat}")
    if not trigger and (old["actions"], old["state_hash"]) != (new["actions"], new["state_hash"]):
        raise ValueError(f"N03 untriggered arms must replay identically: {block_path}, {seat}")
    public = prefix = candidate_actions = None
    if root is not None:
        count = root["semantic_index"]
        if (
            type(count) is not int
            or not 0 <= count < min(len(old["actions"]), len(new["actions"]))
            or old["actions"][:count] != new["actions"][:count]
            or hashlib.sha256(encoded(old["actions"][:count])).hexdigest() != root["prefix_sha256"]
        ):
            raise ValueError(f"N03 pre-action root does not share a prefix: {block_path}, {seat}")
        public = {"sha256": root["public_hash"], "features": root["features"]}
        prefix = {"semantic_action_count": count, "sha256": root["prefix_sha256"]}
        candidate_actions = {
            "original_action_id": root["original_action_id"],
            "alternative_action_id": root["alternative_action_id"],
            "original_semantic_action": old["actions"][count],
            "alternative_semantic_action": new["actions"][count],
        }
        if trigger and (
            first_difference["semantic_index"] != count
            or first_difference["prefix_sha256"] != prefix["sha256"]
            or first_difference["public_hash"] != public["sha256"]
            or (first_difference["A"], first_difference["B"])
            != (old["actions"][count], new["actions"][count])
            or old["actions"][count] == new["actions"][count]
            or root["original_action_id"] == root["alternative_action_id"]
        ):
            raise ValueError(
                f"N03 first difference differs from the public root: {block_path}, {seat}"
            )
    elif trigger:
        raise ValueError(f"N03 triggered scene has no public root: {block_path}, {seat}")

    old_result, new_result = outcome(old), outcome(new)
    label = {
        "table": table,
        "seed_index": index,
        "seed": runner.SEEDS[index],
        "seat": seat,
        "source": {"block": block_path, "sha256": block_sha},
        "pre_action_public": public,
        "prefix": prefix,
        "actions": candidate_actions,
        "triggered": trigger,
        "terminal_labels": {"A": outcome_record(old_result), "B": outcome_record(new_result)},
    }
    return label, old_result, new_result


def triggered_stats(
    cases: list[tuple[float, float, float]],
    pair_count: int,
) -> dict[str, float | int | None]:
    return {
        "triggered_pairs": len(cases),
        "all_pairs": pair_count,
        "frequency": len(cases) / pair_count,
        "rank_improvement": mean(x[0] for x in cases) if cases else None,
        "split_first_difference": mean(x[1] for x in cases) if cases else None,
        "vp_vs_mean_opponents_difference": mean(x[2] for x in cases) if cases else None,
    }


def summarize() -> tuple[dict[str, Any], dict[str, Any], Path, Path]:
    if runner.ARMS != ("A", "B") or set(runner.TABLES) != set(TABLES):
        raise ValueError("unexpected N03 arms or tables")
    if len(runner.SEEDS) != SEED_COUNT or len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N03 distinct seed count")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    files = [runner.block_paths(table, index) for table, index in keys]
    primary_root, backup_root = (path.parents[2] for path in files[0])
    for side, root in enumerate((primary_root, backup_root)):
        expected = {pair[side] for pair in files}
        actual = set((root / "dev").rglob("*.json"))
        missing = sorted(str(path.relative_to(root)) for path in expected - actual)
        extra = sorted(str(path.relative_to(root)) for path in actual - expected)
        if missing or extra:
            raise ValueError(
                f"N03 incomplete DEV inventory at {root}; missing={missing} extra={extra}"
            )

    outcomes: dict[tuple[str, str], list[Outcome]] = {
        (table, arm): [] for table in TABLES for arm in runner.ARMS
    }
    rank_gains: dict[str, list[float]] = {table: [] for table in TABLES}
    first_gains: dict[str, list[float]] = {table: [] for table in TABLES}
    triggered: dict[str, list[tuple[float, float, float]]] = {table: [] for table in TABLES}
    labels, inventory = [], []
    for (table, index), (primary, backup) in zip(keys, files, strict=True):
        digest = sha(primary)
        payload = runner.read_block(table, index, replay=True)
        if sha(primary) != digest or sha(backup) != digest:
            raise ValueError(f"N03 block changed during verification: {primary}")
        if len(payload["pairs"]) != 4:
            raise ValueError(f"N03 block must contain four paired seats: {primary}")
        relative = primary.relative_to(primary_root).as_posix()
        deltas = []
        for seat, pair in enumerate(payload["pairs"]):
            label, old, new = scene_label(pair, table, index, seat, relative, digest)
            outcomes[table, "A"].append(old)
            outcomes[table, "B"].append(new)
            delta = gain(old, new)
            deltas.append(delta)
            if label["triggered"]:
                triggered[table].append(delta)
            labels.append(label)
        rank_gains[table].append(mean(x[0] for x in deltas))
        first_gains[table].append(mean(x[1] for x in deltas))
        inventory.append({"table": table, "seed_index": index, "file": relative, "sha256": digest})

    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]
    by_table = {
        table: {
            "arms": {arm: metrics(outcomes[table, arm]) for arm in runner.ARMS},
            "rank_improvement": paired_interval(rank_gains[table], draws),
            "split_first_difference": paired_interval(first_gains[table], draws),
            "triggered": triggered_stats(triggered[table], SEED_COUNT * 4),
        }
        for table in TABLES
    }

    def macro(tables: tuple[str, ...]) -> dict[str, Any]:
        rank = [mean(block) for block in zip(*(rank_gains[t] for t in tables), strict=True)]
        first = [mean(block) for block in zip(*(first_gains[t] for t in tables), strict=True)]
        return {
            "equal_weight_tables": list(tables),
            "mean_rank": {
                arm: mean(by_table[t]["arms"][arm]["mean_rank"] for t in tables)
                for arm in runner.ARMS
            },
            "rank_improvement": paired_interval(rank, draws),
            "split_first_difference": paired_interval(first, draws),
        }

    product = macro(PRODUCT_TABLES)
    primary_rank = by_table[PRIMARY_TABLE]["rank_improvement"]
    primary_pass = primary_rank["point"] >= MIN_PRIMARY_GAIN and primary_rank["interval_95"][0] > 0
    retention = {
        table: {
            "rank": by_table[table]["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
            "split_first": (
                by_table[table]["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
            ),
        }
        for table in PRODUCT_TABLES
    }
    retention_pass = all(all(gates.values()) for gates in retention.values())
    label_bundle = {
        "schema": 1,
        "protocol": runner.PROTOCOL,
        "scope": "N03 paired DEV outcomes",
        "label_count": len(labels),
        "future_use": {
            "fit_performed": False,
            "candidate_training_rows": "triggered scenes with a verified public root",
            "eligible_feature_path": "pre_action_public.features",
            "outcome_path": "terminal_labels",
            "group_split": (
                "split by seed before fitting or model selection, "
                "with all tables and seats kept together"
            ),
            "provenance_only": [
                "seed",
                "seed_index",
                "table",
                "seat",
                "source",
                "prefix",
                "pre_action_public.sha256",
            ],
            "excluded_features": [
                "opponent identity",
                "hidden plantations",
                "opponent private VP",
                "future production",
                "post-action fields including outcome labels",
            ],
            "independent_eval_excludes": [
                "N02 24 seeds",
                "N03 48 seeds",
                "already reserved tables and seeds",
            ],
        },
        "labels": labels,
    }
    summary = {
        "schema": 1,
        "protocol": runner.PROTOCOL,
        "plan": runner.plan(),
        "games": len(labels) * 2,
        "pairs": len(labels),
        "seed_blocks": SEED_COUNT,
        "table_seed_blocks": len(keys),
        "inventory": inventory,
        "paired_labels": {
            "file": LABELS_PATH.as_posix(),
            "sha256": hashlib.sha256(encoded(label_bundle)).hexdigest(),
        },
        "contrast_direction": {
            "rank_improvement": "A rank minus B rank",
            "split_first_difference": "B split first share minus A split first share",
            "vp_vs_mean_opponents_difference": "B VP margin minus A VP margin",
        },
        "by_table": by_table,
        "primary": {"table": PRIMARY_TABLE, "rank_improvement": primary_rank},
        "product_macro": product,
        "all_table_macro": macro(TABLES),
        "challenge_table": "T_E6",
        "triggered": {
            "scope": "descriptive effects within triggered pairs",
            **triggered_stats([x for table in TABLES for x in triggered[table]], len(labels)),
        },
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_COUNT,
            "sampling_unit": "paired seed across four seats and shared across tables",
            "percentiles": [2.5, 97.5],
            "percentile_method": "linear interpolation",
        },
        "screens": {
            "primary": {
                "minimum_point": MIN_PRIMARY_GAIN,
                "exclusive_minimum_lower_95": 0.0,
                "passed": primary_pass,
            },
            "retention": {
                "minimum_rank_lower_95": MIN_RETAINED_RANK,
                "minimum_split_first_lower_95": MIN_RETAINED_FIRST,
                "by_table": retention,
                "passed": retention_pass,
            },
            "dev_signal": primary_pass and retention_pass,
            "product_rank_target": {
                "maximum_B_mean_rank": MAX_PRODUCT_RANK,
                "passed": product["mean_rank"]["B"] <= MAX_PRODUCT_RANK,
            },
        },
    }
    return summary, label_bundle, primary_root, backup_root


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    summary, label_bundle, primary, backup = summarize()
    publish(primary / LABELS_PATH, label_bundle)
    label_sha = copy_verified(primary / LABELS_PATH, backup / LABELS_PATH)
    if label_sha != summary["paired_labels"]["sha256"]:
        raise ValueError("published pair labels differ from frozen result")
    publish(primary / SUMMARY_PATH, summary)
    summary_sha = copy_verified(primary / SUMMARY_PATH, backup / SUMMARY_PATH)
    print(f"{backup / SUMMARY_PATH} SHA256={summary_sha} pairs={summary['pairs']}")


if __name__ == "__main__":
    main()
