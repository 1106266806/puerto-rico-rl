"""Replay the frozen N07 DEV bank and summarize candidate strength."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import random
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from statistics import fmean, median, quantiles
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, io, publish, read, sha

import n07_policy_games as runner
from n02_s0m_summary import Outcome, metrics, outcome

TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
ENDPOINT_ARMS = ("E0", "E1", "E2")
CORE_ARMS = ("A", "M", *ENDPOINT_ARMS)
BLOCK_BINDING = (
    "protocol",
    "source_commit",
    "execution_manifest_sha256",
    "dev_plan_sha256",
    "centers_sha256",
    "qualification_sha256",
)
PHASES = ("role", "builder", "trader")
SEED_COUNT = 32
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120207
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
MAX_PRODUCT_RANK = 2.0
SUMMARY_PATH = Path("evidence/n07-policy-summary.json")


class PhaseCount(NamedTuple):
    opportunities: int
    eligible: int
    changes: int


class Scene(NamedTuple):
    outcomes: dict[str, Outcome]
    activity: dict[str, dict[str, PhaseCount]]


def verify_centers(centers: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    if set(centers) != set(CORE_ARMS):
        raise ValueError("N07 requires original, median and all three registered final centers")
    vectors = {arm: [Fraction(value) for value in centers[arm]] for arm in CORE_ARMS}
    if any(vectors["A"]) or any(
        len(vector) != 8 or any(abs(value) > 8 for value in vector) for vector in vectors.values()
    ):
        raise ValueError("N07 frozen vectors must have eight bounded coordinates and a zero A")
    endpoints = [vectors[arm] for arm in ENDPOINT_ARMS]
    if vectors["M"] != [median(column) for column in zip(*endpoints, strict=True)]:
        raise ValueError("N07 median is not the coordinate median of the three frozen endpoints")
    return {arm: [str(x) for x in vector] for arm, vector in vectors.items()}


def phase_activity(game: dict[str, Any], arm: str) -> dict[str, PhaseCount]:
    expected = game["phase_counts"]
    if set(expected) != set(PHASES):
        raise ValueError("N07 recorded phase counters do not cover all three focus phases")
    adjustments: dict[str, list[dict[str, Any]]] = {phase: [] for phase in PHASES}
    last_index = -1
    for row in game["adjustments"]:
        phase = row["phase"]
        index = row["semantic_index"]
        eligible, changed = row["eligible"], row["changed"]
        if (
            phase not in adjustments
            or type(index) is not int
            or not last_index < index < len(game["actions"])
            or type(eligible) is not bool
            or type(changed) is not bool
            or changed != (row["actual_action_id"] != row["original_action_id"])
            or (changed and not eligible)
            or (arm == "A" and changed)
            or (arm == "H" and phase != "role" and changed)
        ):
            raise ValueError(f"N07 invalid adjustment ledger for arm {arm}")
        last_index = index
        adjustments[phase].append(row)

    verified = {}
    for phase, rows in adjustments.items():
        count = PhaseCount(
            len(rows), sum(row["eligible"] for row in rows), sum(row["changed"] for row in rows)
        )
        if expected[phase] != count._asdict():
            raise ValueError(f"N07 phase counter differs from its semantic ledger: {arm}/{phase}")
        verified[phase] = count
    return verified


def verified_scene(
    scene: dict[str, Any],
    table: str,
    index: int,
    seat: int,
    arms: tuple[str, ...],
    centers: dict[str, list[str]],
) -> Scene:
    original = scene["A"]
    spec = original["spec"]
    if scene["seat"] != seat or (spec["table"], spec["index"], spec["seat"], spec["seed"]) != (
        table,
        index,
        seat,
        runner.DEV_SEEDS[index],
    ):
        raise ValueError(f"N07 wrong scenario or seat: {table}/{index}/{seat}")
    labels = scene["labels"]
    results, activity = {}, {}
    for arm in arms:
        game = scene[arm]
        if (
            game["arm"] != arm
            or game["teacher"] is not False
            or game["spec"] != spec
            or game["source_commit"] != original["source_commit"]
            or game["opponents_by_absolute_seat"] != original["opponents_by_absolute_seat"]
        ):
            raise ValueError(f"N07 opponent RNG or arm identity differs: {table}/{index}/{seat}")
        if arm == "H":
            if (
                game["policy_kind"] != "N06"
                or game["theta"] is not None
                or game["n06_arm"] not in ("F", "L")
            ):
                raise ValueError("N07 frozen H is not the qualified N06 F or L")
        elif (
            game["policy_kind"] != ("raw" if arm == "A" else "theta")
            or game["n06_arm"] is not None
            or [str(Fraction(x)) for x in game["theta"]] != centers[arm]
        ):
            raise ValueError(f"N07 game coefficients differ from the frozen {arm} center")
        results[arm] = outcome(game)
        activity[arm] = phase_activity(game, arm)
        if (
            labels["ranks"][arm] != results[arm].rank
            or labels["split_wins"][arm] != results[arm].split_first
            or labels["vp"][arm] != game["scores"][str(seat)]
            or labels["phase_counts"][arm] != game["phase_counts"]
        ):
            raise ValueError(f"N07 outcome label differs: {table}/{index}/{seat}/{arm}")
    return Scene(results, activity)


def paired_interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    sampled = [fmean(values[i] for i in draw) for draw in draws]
    cuts = quantiles(sampled, n=40, method="inclusive")
    return {
        "point": fmean(values),
        "interval_95": [cuts[0], cuts[-1]],
        "seed_blocks": values,
    }


def phase_summary(scenes: list[Scene], arms: tuple[str, ...]) -> dict[str, Any]:
    result: dict[str, dict[str, dict[str, int | float | None]]] = {}
    for arm in arms:
        result[arm] = {}
        for phase in PHASES:
            counts = [scene.activity[arm][phase] for scene in scenes]
            opportunities = sum(row.opportunities for row in counts)
            eligible = sum(row.eligible for row in counts)
            changes = sum(row.changes for row in counts)
            result[arm][phase] = {
                "games": len(scenes),
                "opportunities": opportunities,
                "eligible": eligible,
                "overrides": changes,
                "games_with_eligible_action": sum(row.eligible > 0 for row in counts),
                "games_with_override": sum(row.changes > 0 for row in counts),
                "eligibility_share": eligible / opportunities if opportunities else None,
                "override_share_given_eligible": changes / eligible if eligible else None,
            }
    return result


def group_summary(
    data: dict[str, list[list[Scene]]],
    tables: tuple[str, ...],
    draws: list[list[int]],
    arms: tuple[str, ...],
) -> dict[str, Any]:
    scenes = [scene for table in tables for block in data[table] for scene in block]
    by_seed = [[scene for table in tables for scene in data[table][i]] for i in range(SEED_COUNT)]
    comparisons = {f"{arm}_minus_A": ("A", arm) for arm in arms if arm != "A"}
    if "H" in arms:
        comparisons["M_minus_H"] = ("H", "M")
    effects = {}
    for name, (old, new) in comparisons.items():
        gains = [fmean(s.outcomes[old].rank - s.outcomes[new].rank for s in b) for b in by_seed]
        first = [
            fmean(s.outcomes[new].split_first - s.outcomes[old].split_first for s in b)
            for b in by_seed
        ]
        margin = [
            fmean(
                s.outcomes[new].vp_vs_mean_opponents - s.outcomes[old].vp_vs_mean_opponents
                for s in b
            )
            for b in by_seed
        ]
        effects[name] = {
            "rank_improvement": paired_interval(gains, draws),
            "split_first_difference": paired_interval(first, draws),
            "vp_vs_mean_opponents_difference": paired_interval(margin, draws),
        }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([s.outcomes[arm] for s in scenes]) for arm in arms},
        "contrasts": effects,
        "phase_activity": phase_summary(scenes, arms),
    }


def decide_candidate(
    by_table: dict[str, Any], product: dict[str, Any], has_incumbent: bool
) -> dict[str, Any]:
    primary = by_table[PRIMARY_TABLE]["contrasts"]["M_minus_A"]["rank_improvement"]
    primary_pass = primary["point"] >= MIN_PRIMARY_GAIN and primary["interval_95"][0] > 0
    retention = {}
    for table in PRODUCT_TABLES:
        effects = by_table[table]["contrasts"]["M_minus_A"]
        retention[table] = {
            "rank": effects["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
            "split_first": (
                effects["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
            ),
        }
    retention_pass = all(all(checks.values()) for checks in retention.values())
    mean_rank = product["arms"]["M"]["mean_rank"]
    product_pass = mean_rank <= MAX_PRODUCT_RANK
    passes_baseline = primary_pass and retention_pass and product_pass
    incumbent = "H" if has_incumbent else "A"
    direct = None
    if has_incumbent:
        compared = by_table[PRIMARY_TABLE]["contrasts"]["M_minus_H"]["rank_improvement"]
        mixed_pass = compared["interval_95"][0] > 0
        better_product = mean_rank <= product["arms"]["H"]["mean_rank"]
        direct = {
            "mixed_rank_improvement": compared,
            "mixed_positive_lower_95": mixed_pass,
            "M_product_rank_no_higher_than_H": better_product,
            "passed": mixed_pass and better_product,
        }
    selected = "M" if passes_baseline and (direct is None or direct["passed"]) else incumbent
    return {
        "primary": {
            "table": PRIMARY_TABLE,
            "contrast": "M_minus_A",
            "minimum_point": MIN_PRIMARY_GAIN,
            "exclusive_lower_95": 0.0,
            "effect": primary,
            "passed": primary_pass,
        },
        "retention": {
            "minimum_rank_lower_95": MIN_RETAINED_RANK,
            "minimum_split_first_lower_95": MIN_RETAINED_FIRST,
            "by_table": retention,
            "passed": retention_pass,
        },
        "product": {
            "M_mean_rank": mean_rank,
            "maximum_mean_rank": MAX_PRODUCT_RANK,
            "passed": product_pass,
        },
        "baseline_passed": passes_baseline,
        "incumbent_direct_comparison": direct,
        "current_reference": incumbent,
        "selected_candidate": selected,
        "M_passed_all_required_gates": selected == "M",
    }


def verified_digests(data: tuple[Path, Path], receipts: tuple[Path, Path]) -> dict[str, str]:
    left, right = data
    main_receipt, backup_receipt = receipts
    receipt_sha = sha(main_receipt)
    if (
        sha(backup_receipt) != receipt_sha
        or os.path.samestat(main_receipt.stat(), backup_receipt.stat())
        or os.path.samestat(left.stat(), right.stat())
    ):
        raise ValueError(f"N07 block or receipt copies are unmatched or aliased: {left}")
    receipt = read(backup_receipt)
    compressed = io(right).read_bytes()
    compressed_sha = hashlib.sha256(compressed).hexdigest()
    raw_sha = hashlib.sha256(gzip.decompress(compressed)).hexdigest()
    if (
        sha(left) != compressed_sha
        or receipt["compressed_sha256"] != compressed_sha
        or receipt["decompressed_sha256"] != raw_sha
    ):
        raise ValueError(f"N07 raw or compressed SHA differs from the registered receipt: {left}")
    return {
        "compressed_sha256": compressed_sha,
        "decompressed_sha256": raw_sha,
        "receipt_sha256": receipt_sha,
    }


def summarize() -> tuple[dict[str, Any], Path, Path]:
    if set(runner.DEV_TABLES) != set(TABLES):
        raise ValueError("unexpected N07 DEV tables")
    if len(runner.DEV_SEEDS) != SEED_COUNT or len(set(runner.DEV_SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N07 distinct DEV seed count")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    files = [runner.block_paths(table, index) for table, index in keys]
    receipts = [runner.block_receipt_paths(table, index) for table, index in keys]
    main_root, backup_root = (path.parents[2] for path in files[0])
    for side, root in enumerate((main_root, backup_root)):
        for kind, actual, expected in (
            ("DEV", set((root / "dev").rglob("*.json.gz")), {pair[side] for pair in files}),
            (
                "receipts",
                set((root / "evidence" / "blocks" / "dev").rglob("*.json")),
                {pair[side] for pair in receipts},
            ),
        ):
            if actual != expected:
                missing = sorted(str(path.relative_to(root)) for path in expected - actual)
                extra = sorted(str(path.relative_to(root)) for path in actual - expected)
                raise ValueError(
                    f"N07 incomplete {kind} at {root}; missing={missing} extra={extra}"
                )

    context = runner.load_context()
    arms = tuple(context.dev_arms)
    if arms not in (CORE_ARMS, (*CORE_ARMS, "H")):
        raise ValueError("N07 frozen DEV arms differ from preregistration")
    if context.centers is None or context.dev_plan is None:
        raise ValueError("N07 requires the complete frozen DEV plan and endpoint snapshot")
    incumbent_arm = context.dev_plan["n06_selected_candidate"]
    if incumbent_arm not in (None, "F", "L") or ("H" in arms) != (incumbent_arm is not None):
        raise ValueError("N07 H must match the frozen qualified N06 comparator")
    centers = verify_centers(context.centers)
    data: dict[str, list[list[Scene]]] = {table: [] for table in TABLES}
    inventory = []
    binding: dict[str, Any] | None = None
    for (table, index), pair, receipt in zip(keys, files, receipts, strict=True):
        block_sha = verified_digests(pair, receipt)
        block = runner.read_block(table, index, replay=True, context=context)
        if any(sha(path) != block_sha["compressed_sha256"] for path in pair):
            raise ValueError(f"N07 payload changed during replay: {pair[0]}")
        if tuple(block["arms"]) != arms or len(block["scenes"]) != 4:
            raise ValueError(f"N07 block must contain four complete matched arm sets: {pair[0]}")
        seeded = {key: block[key] for key in BLOCK_BINDING}
        if binding is None:
            binding = seeded
        if (
            seeded != binding
            or seeded["protocol"] != runner.PROTOCOL
            or seeded["source_commit"] != context.execution["source_commit"]
            or seeded["execution_manifest_sha256"] != context.execution_manifest_sha256
            or seeded["centers_sha256"] != context.centers_sha256
            or seeded["dev_plan_sha256"] != context.dev_plan_sha256
            or any(
                scene["A"]["source_commit"] != seeded["source_commit"] for scene in block["scenes"]
            )
        ):
            raise ValueError(f"N07 frozen source changed between blocks: {pair[0]}")
        if "H" in arms and any(scene["H"]["n06_arm"] != incumbent_arm for scene in block["scenes"]):
            raise ValueError(f"N07 frozen H changed between scenarios: {pair[0]}")
        data[table].append(
            [
                verified_scene(scene, table, index, seat, arms, centers)
                for seat, scene in enumerate(block["scenes"])
            ]
        )
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.DEV_SEEDS[index],
                "file": pair[0].relative_to(main_root).as_posix(),
                **block_sha,
            }
        )

    if binding is None:
        raise ValueError("N07 has no verified production binding")
    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]
    by_table = {table: group_summary(data, (table,), draws, arms) for table in TABLES}
    product = group_summary(data, PRODUCT_TABLES, draws, arms)
    endpoint_signs: dict[str, dict[str, dict[str, float | str]]] = {}
    for table in TABLES:
        endpoint_signs[table] = {}
        for arm in ENDPOINT_ARMS:
            gain = by_table[table]["contrasts"][f"{arm}_minus_A"]["rank_improvement"]["point"]
            endpoint_signs[table][arm] = {
                "rank_improvement": gain,
                "sign": "positive" if gain > 0 else "negative" if gain < 0 else "zero",
            }
    return (
        {
            "schema": 1,
            "scope": "N07 independent DEV matched whole games",
            "plan": runner.plan(),
            **binding,
            "arms": list(arms),
            "H_N06_arm": incumbent_arm,
            "frozen_centers": centers,
            "games": len(keys) * 4 * len(arms),
            "paired_scenes": len(keys) * 4,
            "seed_blocks": SEED_COUNT,
            "table_seed_blocks": len(keys),
            "inventory": inventory,
            "by_table": by_table,
            "product_macro": product,
            "all_table_macro": group_summary(data, TABLES, draws, arms),
            "endpoint_rank_signs_vs_A": endpoint_signs,
            "contrast_direction": {
                "rank_improvement": "reference rank minus compared rank",
                "split_first_difference": "compared split first share minus reference share",
                "vp_vs_mean_opponents_difference": "compared margin minus reference margin",
            },
            "bootstrap": {
                "seed": BOOTSTRAP_SEED,
                "resamples": BOOTSTRAP_COUNT,
                "sampling_unit": "paired DEV seed across four seats and all tables",
                "percentiles_95": [2.5, 97.5],
                "percentile_method": "linear interpolation",
            },
            "selection": decide_candidate(by_table, product, "H" in arms),
        },
        main_root / SUMMARY_PATH,
        backup_root / SUMMARY_PATH,
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    result, primary, backup = summarize()
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(f"{backup} SHA256={digest} scenes={result['paired_scenes']} games={result['games']}")


if __name__ == "__main__":
    main()
