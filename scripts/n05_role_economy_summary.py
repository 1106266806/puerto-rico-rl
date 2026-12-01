"""Replay registered N05 games and summarize the paired role-policy factorial."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import random
import sys
from itertools import combinations
from pathlib import Path
from statistics import fmean, quantiles
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, encoded, publish, sha

import n05_role_economy_games as runner
from n02_s0m_summary import Outcome, metrics, outcome

TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
ARMS = ("A", "B", "C", "D")
ARM_PAIRS = tuple(combinations(ARMS, 2))
CONTRASTS = {
    "B_minus_A": {"B": 1, "A": -1},
    "C_minus_A": {"C": 1, "A": -1},
    "D_minus_A": {"D": 1, "A": -1},
    "D_minus_B": {"D": 1, "B": -1},
    "D_minus_C": {"D": 1, "C": -1},
    "factorial_interaction": {"D": 1, "B": -1, "C": -1, "A": 1},
}
SEED_COUNT = 48
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120205
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
SUMMARY_PATH = Path("evidence/n05-role-economy-summary.json")


class Activity(NamedTuple):
    selections: int
    captain_eligible: int
    craftsman_eligible: int
    overlaps: int
    captain_applied: int
    craftsman_applied: int


class Scene(NamedTuple):
    games: dict[str, Outcome]
    activity: dict[str, Activity]
    first_divergences: dict[str, int | None]


def role_activity(arm: str, game: dict[str, Any]) -> tuple[Activity, dict[int, dict[str, Any]]]:
    events = game["role_selections"]
    locations: dict[int, dict[str, Any]] = {}
    captains = craftsmen = overlaps = captain_applied = craftsman_applied = 0
    for event in events:
        index = event["semantic_index"]
        captain, craftsman = event["captain_eligible"], event["craftsman_eligible"]
        tag = event["rule_applied"]
        changed = event["actual_action_id"] != event["original_action_id"]
        expected = None
        if arm in ("C", "D") and craftsman:
            expected = "craftsman"
        elif arm in ("B", "D") and captain:
            expected = "captain"
        if (
            type(index) is not int
            or not 0 <= index < len(game["actions"])
            or index in locations
            or type(captain) is not bool
            or type(craftsman) is not bool
            or event["overlap"] is not (captain and craftsman)
            or changed != (tag is not None)
            or tag != expected
        ):
            raise ValueError(f"N05 inconsistent role selection or overlap for arm {arm}")
        locations[index] = event
        captains += captain
        craftsmen += craftsman
        overlaps += captain and craftsman
        captain_applied += tag == "captain"
        craftsman_applied += tag == "craftsman"
    return (
        Activity(len(events), captains, craftsmen, overlaps, captain_applied, craftsman_applied),
        locations,
    )


def first_divergence(
    scene: dict[str, Any],
    left: str,
    right: str,
    positions: dict[str, dict[int, dict[str, Any]]],
) -> int | None:
    pair = f"{left}_{right}"
    old, new = scene[left], scene[right]
    a, b = old["actions"], new["actions"]
    recorded = scene["first_differences"][pair]
    for index, (a_action, b_action) in enumerate(zip(a, b, strict=False)):
        if a_action == b_action:
            continue
        first, second = positions[left].get(index), positions[right].get(index)
        prefix = hashlib.sha256(encoded(a[:index])).hexdigest()
        if (
            first is None
            or second is None
            or recorded is None
            or recorded["semantic_index"] != index
            or (recorded[left], recorded[right]) != (a_action, b_action)
            or recorded["prefix_sha256"] != prefix
            or first["prefix_sha256"] != prefix
            or second["prefix_sha256"] != prefix
            or first["public_hash"] != second["public_hash"]
            or recorded["public_hash"] != first["public_hash"]
            or first["original_action_id"] != second["original_action_id"]
            or first["actual_action_id"] == second["actual_action_id"]
            or (first["rule_applied"] is None and second["rule_applied"] is None)
        ):
            raise ValueError(
                f"N05 first divergence is not the recorded matched role choice: {pair}"
            )
        return index
    if (
        len(a) != len(b)
        or recorded is not None
        or any(
            old[key] != new[key] for key in ("state_hash", "scores", "ranking_groups", "terminal")
        )
    ):
        raise ValueError(f"N05 identical actions have an unmatched tail, state, or receipt: {pair}")
    return None


def verified_scene(scene: dict[str, Any], table: str, index: int, seat: int) -> Scene:
    old = scene["A"]
    spec = old["spec"]
    if (
        scene["seat"] != seat
        or (spec["table"], spec["index"], spec["seat"], spec["seed"])
        != (table, index, seat, runner.SEEDS[index])
        or set(scene["first_differences"]) != {f"{a}_{b}" for a, b in ARM_PAIRS}
    ):
        raise ValueError(f"N05 scenario or arm pairs differ: {table}/{index}/{seat}")
    activity, positions, outcomes = {}, {}, {}
    labels = scene["labels"]
    for arm in ARMS:
        row = scene[arm]
        if (
            row["arm"] != arm
            or row["spec"] != spec
            or row["source_commit"] != old["source_commit"]
            or row["base_selection_sha256"] != old["base_selection_sha256"]
            or row["teacher"] is not False
            or row["opponents_by_absolute_seat"] != old["opponents_by_absolute_seat"]
        ):
            raise ValueError(
                f"N05 source, teacher mode or opponent RNG differs: {table}/{index}/{seat}"
            )
        events, positions[arm] = role_activity(arm, row)
        activity[arm] = events
        result = outcomes[arm] = outcome(row)
        counts = {
            "choices": events.selections,
            "captain_eligible": events.captain_eligible,
            "craftsman_eligible": events.craftsman_eligible,
            "overlap": events.overlaps,
            "captain_applied": events.captain_applied,
            "craftsman_applied": events.craftsman_applied,
            "replacements": events.captain_applied + events.craftsman_applied,
        }
        if (
            labels["ranks"][arm] != result.rank
            or labels["split_wins"][arm] != result.split_first
            or labels["vp"][arm] != row["scores"][str(seat)]
            or labels["zero_role_replacements"][arm] is not (counts["replacements"] == 0)
            or any(labels["role_counts"][arm][key] != n for key, n in counts.items())
        ):
            raise ValueError(
                f"N05 observed metrics differ from labels: {table}/{index}/{seat}/{arm}"
            )
    first = {f"{a}_{b}": first_divergence(scene, a, b, positions) for a, b in ARM_PAIRS}
    return Scene(outcomes, activity, first)


def coverage(scenes: list[Scene]) -> dict[str, Any]:
    by_arm = {}
    for arm in ARMS:
        events = [scene.activity[arm] for scene in scenes]
        by_arm[arm] = {
            "role_selections": sum(x.selections for x in events),
            "captain_eligible": sum(x.captain_eligible for x in events),
            "craftsman_eligible": sum(x.craftsman_eligible for x in events),
            "overlap": sum(x.overlaps for x in events),
            "role_selections_with_neither_gate": sum(
                x.selections - x.captain_eligible - x.craftsman_eligible + x.overlaps
                for x in events
            ),
            "scenes_with_overlap": sum(x.overlaps > 0 for x in events),
            "scenes_with_no_eligible_role_selection": sum(
                x.captain_eligible == x.craftsman_eligible == 0 for x in events
            ),
            "captain_applied": sum(x.captain_applied for x in events),
            "craftsman_applied": sum(x.craftsman_applied for x in events),
            "actual_role_replacements": sum(
                x.captain_applied + x.craftsman_applied for x in events
            ),
            "scenes_with_zero_role_replacements": sum(
                x.captain_applied == x.craftsman_applied == 0 for x in events
            ),
        }
    first_differences = {}
    for left, right in ARM_PAIRS:
        pair = f"{left}_{right}"
        diverged = sum(scene.first_divergences[pair] is not None for scene in scenes)
        first_differences[pair] = {
            "different_semantic_traces": diverged,
            "identical_semantic_traces": len(scenes) - diverged,
        }
    return {
        "scenes": len(scenes),
        "all_four_semantically_identical": sum(
            all(s.first_divergences[p] is None for p in ("A_B", "A_C", "A_D")) for s in scenes
        ),
        "by_arm": by_arm,
        "first_divergence": first_differences,
    }


def paired_interval(values: list[float], draws: list[list[int]]) -> dict[str, Any]:
    sampled = [fmean(values[i] for i in draw) for draw in draws]
    cuts = quantiles(sampled, n=40, method="inclusive")
    return {"point": fmean(values), "interval_95": [cuts[0], cuts[-1]], "seed_blocks": values}


def group_summary(
    blocks: dict[str, list[list[Scene]]],
    tables: tuple[str, ...],
    draws: list[list[int]],
) -> dict[str, Any]:
    scenes = [scene for table in tables for block in blocks[table] for scene in block]
    seeds = [[scene for table in tables for scene in blocks[table][i]] for i in range(SEED_COUNT)]
    contrasts = {}
    for name, weights in CONTRASTS.items():
        ranks = [
            -fmean(sum(weight * s.games[a].rank for a, weight in weights.items()) for s in seed)
            for seed in seeds
        ]
        shares = [
            fmean(
                sum(weight * s.games[a].split_first for a, weight in weights.items()) for s in seed
            )
            for seed in seeds
        ]
        margins = [
            fmean(
                sum(weight * s.games[a].vp_vs_mean_opponents for a, weight in weights.items())
                for s in seed
            )
            for seed in seeds
        ]
        contrasts[name] = {
            "rank_improvement": paired_interval(ranks, draws),
            "split_first_difference": paired_interval(shares, draws),
            "vp_vs_mean_opponents_difference": paired_interval(margins, draws),
        }
    factorial = contrasts["factorial_interaction"]
    rank_gain = factorial["rank_improvement"]
    low, high = rank_gain["interval_95"]
    factorial["raw_rank_D_minus_B_minus_C_plus_A"] = {
        "point": -rank_gain["point"],
        "interval_95": [-high, -low],
    }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([s.games[arm] for s in scenes]) for arm in ARMS},
        "contrasts": contrasts,
        "coverage": coverage(scenes),
    }


def summarize() -> tuple[dict[str, Any], Path, Path]:
    if runner.ARMS != ARMS or set(runner.TABLES) != set(TABLES):
        raise ValueError("unexpected N05 arms or tables")
    if len(runner.SEEDS) != SEED_COUNT or len(set(runner.SEEDS)) != SEED_COUNT:
        raise ValueError("unexpected N05 distinct seed count")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    files = [runner.block_paths(table, index) for table, index in keys]
    main_root, backup_root = (path.parents[2] for path in files[0])
    for side, root in enumerate((main_root, backup_root)):
        expected = {pair[side] for pair in files}
        actual = set((root / "dev").rglob("*.json"))
        if actual != expected:
            missing = sorted(str(path.relative_to(root)) for path in expected - actual)
            extra = sorted(str(path.relative_to(root)) for path in actual - expected)
            raise ValueError(
                f"N05 incomplete DEV inventory at {root}; missing={missing} extra={extra}"
            )

    base = runner.load_base()
    blocks: dict[str, list[list[Scene]]] = {table: [] for table in TABLES}
    inventory = []
    for (table, index), (primary, backup) in zip(keys, files, strict=True):
        digest = sha(primary)
        block = runner.read_block(table, index, replay=True, base=base)
        if sha(primary) != digest or sha(backup) != digest:
            raise ValueError(f"N05 changed or unmatched dual block bytes: {primary}")
        if len(block["scenes"]) != 4:
            raise ValueError(f"N05 block must contain four registered scenes: {primary}")
        if (
            block["source_commit"] != base.selection["source_commit"]
            or block["selected_base"] != base.selection["selected_base"]
            or block["base_selection_sha256"] != base.base_selection_sha256
            or block["execution_manifest_sha256"] != base.execution_manifest_sha256
            or any(
                scene["A"]["source_commit"] != block["source_commit"]
                or scene["A"]["base_selection_sha256"] != block["base_selection_sha256"]
                for scene in block["scenes"]
            )
        ):
            raise ValueError(f"N05 frozen source or base identity differs: {primary}")
        blocks[table].append(
            [verified_scene(case, table, index, s) for s, case in enumerate(block["scenes"])]
        )
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": runner.SEEDS[index],
                "file": primary.relative_to(main_root).as_posix(),
                "sha256": digest,
            }
        )

    rng = random.Random(BOOTSTRAP_SEED)
    draws = [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]
    by_table = {table: group_summary(blocks, (table,), draws) for table in TABLES}
    product = group_summary(blocks, PRODUCT_TABLES, draws)
    overall = group_summary(blocks, TABLES, draws)
    primary_rank = by_table[PRIMARY_TABLE]["contrasts"]["D_minus_A"]["rank_improvement"]
    primary_pass = primary_rank["point"] >= MIN_PRIMARY_GAIN and primary_rank["interval_95"][0] > 0
    retention = {}
    for table in PRODUCT_TABLES:
        effects = by_table[table]["contrasts"]["D_minus_A"]
        retention[table] = {
            "rank": effects["rank_improvement"]["interval_95"][0] >= MIN_RETAINED_RANK,
            "split_first": (
                effects["split_first_difference"]["interval_95"][0] >= MIN_RETAINED_FIRST
            ),
        }
    retention_pass = all(all(gates.values()) for gates in retention.values())
    return (
        {
            "schema": 1,
            "scope": "N05 fixed DEV scenes with four policy arms",
            "protocol": runner.PROTOCOL,
            "plan": runner.plan(),
            "source_commit": base.selection["source_commit"],
            "selected_base": base.selection["selected_base"],
            "base_selection_sha256": base.base_selection_sha256,
            "execution_manifest_sha256": base.execution_manifest_sha256,
            "games": len(keys) * 16,
            "paired_scenes": len(keys) * 4,
            "seed_blocks": SEED_COUNT,
            "table_seed_blocks": len(keys),
            "inventory": inventory,
            "contrast_direction": {
                "rank_improvement": "reference rank minus compared rank",
                "split_first_difference": "compared split first share minus reference share",
                "vp_vs_mean_opponents_difference": "compared margin minus reference margin",
                "factorial_rank_improvement": "B rank plus C rank minus D rank minus A rank",
                "factorial_split_first_and_vp": "D minus B minus C plus A",
            },
            "primary": {
                "table": PRIMARY_TABLE,
                "contrast": "D_minus_A",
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
        main_root / SUMMARY_PATH,
        backup_root / SUMMARY_PATH,
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    result, primary, backup = summarize()
    publish(primary, result)
    digest = copy_verified(primary, backup)
    print(
        f"{backup} SHA256={digest} paired_scenes={result['paired_scenes']} games={result['games']}"
    )


if __name__ == "__main__":
    main()
