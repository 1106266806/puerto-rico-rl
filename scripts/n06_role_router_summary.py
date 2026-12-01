"""Replay the registered N06 quartets and apply frozen DEV selection rules."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import math
import os
import random
import sys
from pathlib import Path
from statistics import fmean, quantiles
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, encoded, publish, read, sha

import n06_role_router_games as runner
from n02_s0m_summary import Outcome, metrics, outcome

TABLES = ("T_S", "T_X", "T_E", "T_E6", "T_1E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
ROTATED_TABLE = "T_1E6"
ARMS = ("A", "F", "L", "R")
ROUTER_CHOICES = ("A", "B", "C", "D")
CONTRASTS = {
    "F_minus_A": ("A", "F"),
    "L_minus_A": ("A", "L"),
    "L_minus_F": ("F", "L"),
    "A_minus_R": ("R", "A"),
    "F_minus_R": ("R", "F"),
    "L_minus_R": ("R", "L"),
}
BLOCK_BINDING = (
    "protocol",
    "source_commit",
    "fixed_arm",
    "fixed_selection_sha256",
    "execution_manifest_sha256",
    "router_model_sha256",
    "fit_receipt_sha256",
    "qualification_sha256",
)
SEED_COUNT = 48
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120206
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
MAX_PRODUCT_RANK = 2.0
ROUTE_THRESHOLD = 0.10
SUMMARY_PATH = Path("evidence/n06-role-router-summary.json")


class Scene(NamedTuple):
    outcomes: dict[str, Outcome]
    rooted: bool
    learned_choice: str
    reference: str | None
    replacements: dict[str, int]
    relative_e6_seat: int | None


def verified_route(scene: dict[str, Any], fixed_arm: str) -> tuple[bool, str, str | None]:
    route = scene["routing"]
    rooted = route["triggered"]
    selected = route["locked_arm"]
    model_scores = route["predicted_rank_gains"]
    base = scene["A"]
    learned = scene["L"]
    fixed = scene["F"]
    first_roots = [row["first_role_root"] for row in (base, fixed, learned)]
    reference = "A" if selected == "A" else "F" if selected == fixed_arm else None
    if scene["matching_formal_reference"] != reference:
        raise ValueError("N06 recorded comparator differs from the locked route")
    if rooted is False:
        if (
            selected != "A"
            or model_scores is not None
            or any(root is not None for root in first_roots)
            or any(
                row[key] != base[key]
                for row in (fixed, learned)
                for key in ("actions", "state_hash", "scores", "ranking_groups", "terminal")
            )
        ):
            raise ValueError("N06 no-root F/L paths must equal A")
        return False, "A", reference
    if (
        rooted is not True
        or not isinstance(model_scores, dict)
        or set(model_scores) != set(ROUTER_CHOICES[1:])
        or not all(
            type(score) in (int, float) and math.isfinite(score) for score in model_scores.values()
        )
    ):
        raise ValueError("N06 matched first-root scores are invalid")
    best = max(ROUTER_CHOICES[1:], key=model_scores.__getitem__)
    expected = best if model_scores[best] > ROUTE_THRESHOLD else "A"
    position = route["semantic_index"]
    if (
        selected != expected
        or type(position) is not int
        or not 0 <= position < min(len(row["actions"]) for row in (base, learned, fixed))
        or any(row["actions"][:position] != base["actions"][:position] for row in (fixed, learned))
        or hashlib.sha256(encoded(base["actions"][:position])).hexdigest() != route["prefix_sha256"]
        or any(
            root is None
            or any(
                root[key] != route[key]
                for key in ("semantic_index", "prefix_sha256", "public_hash", "features")
            )
            for root in first_roots
        )
    ):
        raise ValueError("N06 learned choice or first-root common semantic prefix differs")
    if reference is not None and any(
        learned[key] != scene[reference][key]
        for key in ("actions", "state_hash", "scores", "ranking_groups", "terminal")
    ):
        raise ValueError("N06 live L trace differs from its available formal comparator")
    return True, selected, reference


def one_e6_seat(game: dict[str, Any]) -> int:
    spec = game["spec"]
    opponents: list[str] = spec["opponents"]
    if sorted(opponents) != ["E6", "Strategic", "Strategic"]:
        raise ValueError("N06 one-E6 pressure roster must contain E6 and two Strategic")
    slot = opponents.index("E6") + 1
    e6 = [row["seat"] for row in game["opponents_by_absolute_seat"] if row["id"] == "E6"]
    if slot != 1 + spec["index"] % 3 or e6 != [(spec["seat"] + slot) % 4]:
        raise ValueError("N06 E6 absolute seat differs from the rotated relative position")
    return slot


def verified_scene(
    scene: dict[str, Any], table: str, index: int, seat: int, fixed_arm: str
) -> Scene:
    original = scene["A"]
    spec = original["spec"]
    if scene["seat"] != seat or (spec["table"], spec["index"], spec["seat"], spec["seed"]) != (
        table,
        index,
        seat,
        runner.SEEDS[index],
    ):
        raise ValueError(f"N06 mismatched scenario: {table}/{index}/{seat}")
    labels = scene["labels"]
    arms, replacements = {}, {}
    for arm in ARMS:
        game = scene[arm]
        if (
            game["arm"] != arm
            or game["teacher"] is not False
            or game["spec"] != spec
            or game["source_commit"] != original["source_commit"]
            or game["opponents_by_absolute_seat"] != original["opponents_by_absolute_seat"]
        ):
            raise ValueError(
                f"N06 paired source, teacher mode or opponent RNG differs: {table}/{index}/{seat}"
            )
        result = arms[arm] = outcome(game)
        count = sum(
            root["original_action_id"] != root["actual_action_id"]
            for root in game["role_selections"]
        )
        if (
            labels["ranks"][arm] != result.rank
            or labels["split_wins"][arm] != result.split_first
            or labels["vp"][arm] != game["scores"][str(seat)]
            or labels["role_counts"][arm]["replacements"] != count
        ):
            raise ValueError(f"N06 inconsistent terminal labels or counts: {table}/{index}/{seat}")
        replacements[arm] = count
    rooted, choice, reference = verified_route(scene, fixed_arm)
    slot = one_e6_seat(original) if table == ROTATED_TABLE else None
    return Scene(arms, rooted, choice, reference, replacements, slot)


def paired_interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    sampled = [fmean(values[i] for i in draw) for draw in draws]
    cuts = quantiles(sampled, n=80, method="inclusive")
    return {
        "point": fmean(values),
        "interval_95": [cuts[1], cuts[-2]],
        "interval_97_5": [cuts[0], cuts[-1]],
        "seed_blocks": values,
    }


def coverage(scenes: list[Scene]) -> dict[str, Any]:
    rooted = sum(scene.rooted for scene in scenes)
    root_choices = {
        arm: sum(scene.rooted and scene.learned_choice == arm for scene in scenes)
        for arm in ROUTER_CHOICES
    }
    return {
        "scenes": len(scenes),
        "common_role_roots": rooted,
        "no_root_scenes": len(scenes) - rooted,
        "root_rate": rooted / len(scenes),
        "L_choices_at_root": root_choices,
        "L_choices_all_scenes": {
            arm: sum(scene.learned_choice == arm for scene in scenes) for arm in ROUTER_CHOICES
        },
        "L_non_A_routes": rooted - root_choices["A"],
        "L_matching_formal_trace": {
            "A": sum(scene.reference == "A" for scene in scenes),
            "F": sum(scene.reference == "F" for scene in scenes),
            "no_active_exact_reference": sum(scene.reference is None for scene in scenes),
        },
        "role_replacements_by_active_arm": {
            arm: sum(scene.replacements[arm] for scene in scenes) for arm in ARMS
        },
        "scenes_with_role_replacements_by_active_arm": {
            arm: sum(scene.replacements[arm] > 0 for scene in scenes) for arm in ARMS
        },
    }


def group_summary(
    data: dict[str, list[list[Scene]]],
    tables: tuple[str, ...],
    draws: list[list[int]],
) -> dict[str, Any]:
    scenes = [scene for table in tables for group in data[table] for scene in group]
    by_seed = [[scene for table in tables for scene in data[table][i]] for i in range(SEED_COUNT)]
    comparisons = {}
    for name, (old, new) in CONTRASTS.items():
        rank = [fmean(s.outcomes[old].rank - s.outcomes[new].rank for s in b) for b in by_seed]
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
        comparisons[name] = {
            "rank_improvement": paired_interval(rank, draws),
            "split_first_difference": paired_interval(first, draws),
            "vp_vs_mean_opponents_difference": paired_interval(margin, draws),
        }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([s.outcomes[arm] for s in scenes]) for arm in ARMS},
        "contrasts": comparisons,
        "coverage": coverage(scenes),
    }


def decide_candidate(by_table: dict[str, Any], product: dict[str, Any]) -> dict[str, Any]:
    gates = {}
    for arm in ("F", "L"):
        contrast = f"{arm}_minus_A"
        rank = by_table[PRIMARY_TABLE]["contrasts"][contrast]["rank_improvement"]
        mean_rank = product["arms"][arm]["mean_rank"]
        retention = {}
        for table in PRODUCT_TABLES:
            effects = by_table[table]["contrasts"][contrast]
            retention[table] = {
                "rank": effects["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
                "split_first": (
                    effects["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
                ),
            }
        primary_pass = rank["point"] >= MIN_PRIMARY_GAIN and rank["interval_97_5"][0] > 0
        retention_pass = all(all(bounds.values()) for bounds in retention.values())
        product_pass = mean_rank <= MAX_PRODUCT_RANK
        gates[arm] = {
            "primary": {
                "rank_improvement": rank,
                "passed": primary_pass,
            },
            "retention": {"by_table": retention, "passed": retention_pass},
            "product": {"mean_rank": mean_rank, "passed": product_pass},
            "passed": primary_pass and retention_pass and product_pass,
        }

    prefer_l_rank = (
        by_table[PRIMARY_TABLE]["contrasts"]["L_minus_F"]["rank_improvement"]["interval_95"][0] > 0
    )
    prefer_l_product = product["arms"]["L"]["mean_rank"] <= product["arms"]["F"]["mean_rank"]
    both_pass = gates["F"]["passed"] and gates["L"]["passed"]
    if both_pass:
        selected = "L" if prefer_l_rank and prefer_l_product else "F"
        reason = "learned_tie_break" if selected == "L" else "fixed_tie_break"
    elif gates["F"]["passed"] or gates["L"]["passed"]:
        selected = "F" if gates["F"]["passed"] else "L"
        reason = "sole_passing_candidate"
    else:
        selected = None
        reason = "no_passing_candidate"
    return {
        "primary_table": PRIMARY_TABLE,
        "minimum_primary_improvement": MIN_PRIMARY_GAIN,
        "primary_interval_percent": 97.5,
        "exclusive_primary_lower_bound": 0.0,
        "minimum_retention_rank_lower_95": MIN_RETAINED_RANK,
        "minimum_retention_split_first_lower_95": MIN_RETAINED_FIRST,
        "maximum_product_mean_rank": MAX_PRODUCT_RANK,
        "candidates": gates,
        "both_pass_tie_break": {
            "applies": both_pass,
            "L_over_F_positive_mixed_rank_lower_95": prefer_l_rank,
            "L_product_rank_no_higher_than_F": prefer_l_product,
        },
        "selected_candidate": selected,
        "reason": reason,
    }


def read_digests(table: str, index: int, primary: Path, backup: Path) -> dict[str, str]:
    p_receipt, b_receipt = runner.block_receipt_paths(table, index)
    receipt_digest = sha(p_receipt)
    if (
        sha(b_receipt) != receipt_digest
        or os.path.samestat(p_receipt.stat(), b_receipt.stat())
        or os.path.samestat(primary.stat(), backup.stat())
    ):
        raise ValueError(f"N06 D/F group or receipts are unmatched or aliased: {primary}")
    receipt = read(b_receipt)
    payload = backup.read_bytes()
    compressed = hashlib.sha256(payload).hexdigest()
    decompressed = hashlib.sha256(gzip.decompress(payload)).hexdigest()
    if (
        sha(primary) != compressed
        or receipt["compressed_sha256"] != compressed
        or receipt["decompressed_sha256"] != decompressed
    ):
        raise ValueError(f"N06 compressed payload or receipt digest differs: {primary}")
    return {
        "compressed_sha256": compressed,
        "decompressed_sha256": decompressed,
        "receipt_sha256": receipt_digest,
    }


def summarize() -> tuple[dict[str, Any], Path, Path]:
    if runner.ARMS != ARMS or set(runner.TABLES) != set(TABLES):
        raise ValueError("unexpected N06 arms or tables")
    if len(runner.SEEDS) != SEED_COUNT or len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N06 distinct seed count")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    files = [runner.block_paths(table, index) for table, index in keys]
    receipts = [runner.block_receipt_paths(table, index) for table, index in keys]
    main_root, backup_root = (path.parents[2] for path in files[0])
    for side, root in enumerate((main_root, backup_root)):
        for kind, actual, expected in (
            ("DEV", set((root / "dev").rglob("*.json.gz")), {pair[side] for pair in files}),
            (
                "receipts",
                set((root / "evidence" / "blocks").rglob("*.json")),
                {pair[side] for pair in receipts},
            ),
        ):
            if actual != expected:
                missing = sorted(str(path.relative_to(root)) for path in expected - actual)
                extra = sorted(str(path.relative_to(root)) for path in actual - expected)
                raise ValueError(
                    f"N06 incomplete {kind} at {root}; missing={missing} extra={extra}"
                )

    context = runner.load_context()
    data: dict[str, list[list[Scene]]] = {table: [] for table in TABLES}
    binding: dict[str, Any] | None = None
    inventory = []
    for (table, index), (primary, backup) in zip(keys, files, strict=True):
        digests = read_digests(table, index, primary, backup)
        block = runner.read_block(table, index, replay=True, context=context)
        if (
            sha(primary) != digests["compressed_sha256"]
            or sha(backup) != digests["compressed_sha256"]
        ):
            raise ValueError(f"N06 changed compressed payload during replay: {primary}")
        if len(block["scenes"]) != 4:
            raise ValueError(f"N06 must contain four matched quartets in {primary}")
        registered = {key: block[key] for key in BLOCK_BINDING}
        if binding is None:
            binding = registered
        if binding != registered or any(
            scene["A"]["source_commit"] != registered["source_commit"] for scene in block["scenes"]
        ):
            raise ValueError(f"N06 execution or qualification identity changed: {primary}")
        data[table].append(
            [
                verified_scene(scene, table, index, seat, registered["fixed_arm"])
                for seat, scene in enumerate(block["scenes"])
            ]
        )
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.SEEDS[index],
                "file": primary.relative_to(main_root).as_posix(),
                **digests,
            }
        )
    if binding is None:
        raise ValueError("N06 has no verified production binding")
    positions = []
    for group in data[ROTATED_TABLE]:
        slot = group[0].relative_e6_seat
        if slot not in (1, 2, 3) or any(row.relative_e6_seat != slot for row in group):
            raise ValueError(
                "N06 pressure seed must preserve the E6 relative seat across all focal seats"
            )
        positions.append(slot)
    if any(positions.count(slot) != 16 for slot in (1, 2, 3)):
        raise ValueError("N06 one-E6 rotation must contain 16 seeds per relative seat")

    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]
    by_table = {table: group_summary(data, (table,), draws) for table in TABLES}
    product = group_summary(data, PRODUCT_TABLES, draws)
    return (
        {
            "schema": 1,
            "scope": "N06 fixed DEV quartets",
            "plan": runner.plan(),
            **binding,
            "games": len(keys) * 16,
            "quartets": len(keys) * 4,
            "seed_blocks": SEED_COUNT,
            "table_seed_blocks": len(keys),
            "inventory": inventory,
            "by_table": by_table,
            "product_macro": product,
            "all_table_macro": group_summary(data, TABLES, draws),
            "E6_relative_seat_rotation": {
                "table": ROTATED_TABLE,
                "seeds_per_relative_seat": {str(slot): positions.count(slot) for slot in (1, 2, 3)},
                "relative_seat_by_seed_index": positions,
            },
            "bootstrap": {
                "seed": BOOTSTRAP_SEED,
                "resamples": BOOTSTRAP_COUNT,
                "sampling_unit": "paired seed across four seats and all tables",
                "percentiles_95": [2.5, 97.5],
                "percentiles_97_5": [1.25, 98.75],
                "percentile_method": "linear interpolation",
            },
            "contrast_direction": {
                "rank_improvement": "reference rank minus compared rank",
                "split_first_difference": "compared split first share minus reference share",
                "vp_vs_mean_opponents_difference": "compared margin minus reference margin",
            },
            "selection": decide_candidate(by_table, product),
        },
        main_root / SUMMARY_PATH,
        backup_root / SUMMARY_PATH,
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    result, primary, backup = summarize()
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(f"{backup} SHA256={digest} quartets={result['quartets']} games={result['games']}")


if __name__ == "__main__":
    main()
