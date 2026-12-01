"""Replay every registered N04 triplet and publish paired DEV statistics."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, publish, sha

import n04_builder_games as runner
from n02_s0m_summary import Outcome, metrics, outcome, paired_interval

TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
ARMS = ("A", "B", "C")
CONTRASTS = {"B_minus_A": ("A", "B"), "C_minus_A": ("A", "C"), "C_minus_B": ("B", "C")}
SEED_COUNT = 32
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120204
CHOICE_THRESHOLD = 0.10
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
SUMMARY_PATH = Path("evidence/n04-builder-summary.json")


class Triplet(NamedTuple):
    games: dict[str, Outcome]
    triggered: bool
    selected_arm: str


def verified_triplet(scene: dict[str, Any], table: str, seed_index: int, seat: int) -> Triplet:
    old, alternate, learned = (scene[arm] for arm in ARMS)
    spec = old["spec"]
    if (
        scene["seat"] != seat
        or (spec["table"], spec["index"], spec["seat"], spec["seed"])
        != (table, seed_index, seat, runner.SEEDS[seed_index])
        or any(
            row["arm"] != arm
            or row["spec"] != spec
            or row["source_commit"] != old["source_commit"]
            or row["teacher"] is not False
            or row["opponents_by_absolute_seat"] != old["opponents_by_absolute_seat"]
            for arm, row in zip(ARMS, (old, alternate, learned), strict=True)
        )
    ):
        raise ValueError(
            f"N04 matched identities or opponent RNG differ: {table}/{seed_index}/{seat}"
        )

    triggered = scene["intervention"]["triggered"]
    choice = scene["learned_gate"]
    prediction, selected_arm = choice["predicted_gain"], choice["selected_reference"]
    if triggered is True:
        if type(prediction) not in (int, float) or not math.isfinite(prediction):
            raise ValueError(f"N04 invalid trigger prediction: {table}/{seed_index}/{seat}")
        expected_decision = "SWITCH" if prediction > CHOICE_THRESHOLD else "HOLD"
    elif triggered is False and prediction is None:
        expected_decision = "NO_TRIGGER"
    else:
        raise ValueError(f"N04 invalid trigger record: {table}/{seed_index}/{seat}")
    if (
        choice["decision"] != expected_decision
        or selected_arm != ("B" if expected_decision == "SWITCH" else "A")
        or choice["threshold"] != CHOICE_THRESHOLD
        or choice["opportunity_consumed"] is not triggered
    ):
        raise ValueError(
            f"N04 learned choice or trigger identity differs: {table}/{seed_index}/{seat}"
        )
    chosen = old if selected_arm == "A" else alternate
    terminal_fields = ("actions", "state_hash", "scores", "ranking_groups", "terminal")
    if any(learned[key] != chosen[key] for key in terminal_fields):
        raise ValueError(
            f"N04 C semantic trace or terminal differs from chosen {selected_arm}: "
            f"{table}/{seed_index}/{seat}"
        )
    if not triggered and any(old[key] != alternate[key] for key in terminal_fields):
        raise ValueError(f"N04 untriggered A/B paths differ: {table}/{seed_index}/{seat}")
    return Triplet({arm: outcome(scene[arm]) for arm in ARMS}, triggered, selected_arm)


def coverage(triplets: list[Triplet]) -> dict[str, float | int | None]:
    triggered = sum(case.triggered for case in triplets)
    switched = sum(case.selected_arm == "B" for case in triplets)
    count = len(triplets)
    return {
        "triplets": count,
        "triggered_triplets": triggered,
        "C_switched_triplets": switched,
        "C_kept_A_at_trigger": triggered - switched,
        "trigger_rate": triggered / count,
        "C_switch_rate": switched / count,
        "C_switch_given_trigger": switched / triggered if triggered else None,
    }


def group_summary(
    data: dict[str, list[list[Triplet]]],
    tables: tuple[str, ...],
    draws: list[list[int]],
) -> dict[str, Any]:
    rows = [case for table in tables for group in data[table] for case in group]
    by_seed = [
        [case for table in tables for case in data[table][index]] for index in range(SEED_COUNT)
    ]
    contrasts = {}
    for name, (old, new) in CONTRASTS.items():
        rank = [mean(case.games[old].rank - case.games[new].rank for case in s) for s in by_seed]
        first = [
            mean(case.games[new].split_first - case.games[old].split_first for case in s)
            for s in by_seed
        ]
        margin = mean(
            case.games[new].vp_vs_mean_opponents - case.games[old].vp_vs_mean_opponents
            for case in rows
        )
        contrasts[name] = {
            "rank_improvement": paired_interval(rank, draws),
            "split_first_difference": paired_interval(first, draws),
            "vp_vs_mean_opponents_difference": margin,
        }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([case.games[arm] for case in rows]) for arm in ARMS},
        "contrasts": contrasts,
        "coverage": coverage(rows),
    }


def summarize() -> tuple[dict[str, Any], Path, Path]:
    if runner.ARMS != ARMS or set(runner.TABLES) != set(TABLES):
        raise ValueError("unexpected N04 arms or tables")
    if len(runner.SEEDS) != SEED_COUNT or len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N04 distinct seed count")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    files = [runner.block_paths(table, index) for table, index in keys]
    primary_root, backup_root = (path.parents[2] for path in files[0])
    for side, root in enumerate((primary_root, backup_root)):
        expected = {pair[side] for pair in files}
        actual = set((root / "dev").rglob("*.json"))
        if actual != expected:
            missing = sorted(str(path.relative_to(root)) for path in expected - actual)
            extra = sorted(str(path.relative_to(root)) for path in actual - expected)
            raise ValueError(
                f"N04 incomplete DEV inventory at {root}; missing={missing} extra={extra}"
            )

    bundle = runner.load_bundle()
    data: dict[str, list[list[Triplet]]] = {table: [] for table in TABLES}
    inventory = []
    binding: tuple[str, str] | None = None
    for (table, index), (primary, backup) in zip(keys, files, strict=True):
        digest = sha(primary)
        block = runner.read_block(table, index, replay=True, bundle=bundle)
        if sha(primary) != digest or sha(backup) != digest:
            raise ValueError(f"N04 changed or unmatched dual block bytes: {primary}")
        if len(block["triplets"]) != 4:
            raise ValueError(f"N04 block must contain four registered triplets: {primary}")
        block_identity = (block["source_commit"], block["model_sha256"])
        if (
            block_identity[1] != bundle.model_sha256
            or block["fit_receipt_sha256"] != bundle.fit_receipt_sha256
        ):
            raise ValueError(f"N04 group differs from the frozen fitted model: {primary}")
        if binding is None:
            binding = block_identity
        elif binding != block_identity:
            raise ValueError(f"N04 changes frozen source or model between blocks: {primary}")
        if any(case["A"]["source_commit"] != block_identity[0] for case in block["triplets"]):
            raise ValueError(f"N04 game source differs from its block: {primary}")
        data[table].append(
            [
                verified_triplet(case, table, index, seat)
                for seat, case in enumerate(block["triplets"])
            ]
        )
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.SEEDS[index],
                "file": primary.relative_to(primary_root).as_posix(),
                "sha256": digest,
            }
        )

    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]
    by_table = {table: group_summary(data, (table,), draws) for table in TABLES}
    product = group_summary(data, PRODUCT_TABLES, draws)
    overall = group_summary(data, TABLES, draws)
    primary_rank = by_table[PRIMARY_TABLE]["contrasts"]["C_minus_A"]["rank_improvement"]
    primary_pass = primary_rank["point"] >= MIN_PRIMARY_GAIN and primary_rank["interval_95"][0] > 0

    retention = {}
    for table in PRODUCT_TABLES:
        effects = by_table[table]["contrasts"]["C_minus_A"]
        retention[table] = {
            "rank": effects["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
            "split_first": (
                effects["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
            ),
        }
    retention_pass = all(all(gates.values()) for gates in retention.values())
    if binding is None:
        raise ValueError("N04 summary has no verified production block")
    return (
        {
            "schema": 1,
            "scope": "N04 fixed DEV triplets",
            "protocol": runner.PROTOCOL,
            "plan": runner.plan(),
            "source_commit": binding[0],
            "model_sha256": binding[1],
            "fit_receipt_sha256": bundle.fit_receipt_sha256,
            "games": len(keys) * 12,
            "triplets": len(keys) * 4,
            "seed_blocks": SEED_COUNT,
            "table_seed_blocks": len(keys),
            "inventory": inventory,
            "contrast_direction": {
                "rank_improvement": "reference arm rank minus compared arm rank",
                "split_first_difference": "compared arm split first share minus reference share",
                "vp_vs_mean_opponents_difference": "compared arm margin minus reference margin",
            },
            "primary": {
                "table": PRIMARY_TABLE,
                "contrast": "C_minus_A",
                "rank_improvement": primary_rank,
            },
            "by_table": by_table,
            "all_table_macro": overall,
            "product_macro": product,
            "pressure_tables": ["T_E", "T_E6"],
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
            },
        },
        primary_root / SUMMARY_PATH,
        backup_root / SUMMARY_PATH,
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    result, primary, backup = summarize()
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(f"{backup} SHA256={digest} triplets={result['triplets']} games={result['games']}")


if __name__ == "__main__":
    main()
