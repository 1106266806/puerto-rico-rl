"""Verify N09's matched whole games and apply its frozen DEV strength gates."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import os
import random
import re
import sys
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import copy_verified, encoded, io, publish, read, sha

from n02_s0m_summary import Outcome, metrics, outcome
from n07_policy_summary import paired_interval
from puerto_rico.core.replay import action_from_dict
from puerto_rico.rl.action_codec import ActionCodec

PROTOCOL = "pr-final-20261202-settler-capacity-n9"
TABLES = ("T_S", "T_X", "T_E", "T_E6")
PRODUCT_TABLES = ("T_S", "T_X")
PRIMARY_TABLE = "T_X"
ARMS = ("A", "P")
CONTRAST = "P_minus_A"
SEED_COUNT = 48
BOOTSTRAP_SEED = 2026120209
BOOTSTRAP_COUNT = 10_000
MIN_PRIMARY_GAIN = 0.10
MIN_RETAINED_RANK = -0.10
MIN_RETAINED_FIRST = -0.03
MAX_PRODUCT_RANK = 2.0
SUMMARY_PATH = Path("evidence/n09-settler-summary.json")
CODEC = ActionCodec()

Document = dict[str, Any]
BlockFiles = tuple[Path, Path]


class Coverage(NamedTuple):
    opportunities: int
    eligible: int
    changes: int
    public_ending: int
    first_match_changes: int
    corn_or_capacity_changes: int

    def registered_counts(self) -> dict[str, int]:
        return {
            "opportunities": self.opportunities,
            "eligible": self.eligible,
            "changes": self.changes,
        }


class Scene(NamedTuple):
    outcomes: dict[str, Outcome]
    coverage: dict[str, Coverage]
    diverged: bool


def schedule_keys() -> list[tuple[str, int]]:
    return [(table, index) for table in TABLES for index in range(SEED_COUNT)]


def seed_at(index: int) -> int:
    key = f"{PROTOCOL}/{index}".encode("ascii")
    return int(hashlib.sha256(key).hexdigest()[:15], 16)


def replay_coverage(game: Document, arm: str) -> Coverage:
    previous = -1
    decisions = game["settler_choices"]
    endings = first_match = corn_or_capacity = 0
    for row in decisions:
        index = row["semantic_index"]
        eligible, changed = row["eligible"], row["changed"]
        before, after = row["baseline_action_id"], row["actual_action_id"]
        evidence = row["evidence"]
        ending, tier = bool(evidence["ending_conditions"]), evidence["active_tier"]
        if (
            type(index) is not int
            or not previous < index < len(game["actions"])
            or type(eligible) is not bool
            or type(changed) is not bool
            or changed != (before != after)
            or (changed and (not eligible or ending or arm == "A"))
            or (
                changed
                and (tier not in ("first_match", "corn_or_capacity") or row["reason"] != tier)
            )
            or re.fullmatch(r"[0-9a-f]{64}", row["public_hash"]) is None
            or row["prefix_sha256"] != hashlib.sha256(encoded(game["actions"][:index])).hexdigest()
            or CODEC.encode(action_from_dict(game["actions"][index])) != after
        ):
            raise ValueError(f"N09 invalid scoped Settler ledger at {arm}/{index}")
        previous = index
        endings += ending
        first_match += changed and tier == "first_match"
        corn_or_capacity += changed and tier == "corn_or_capacity"
    result = Coverage(
        len(decisions),
        sum(row["eligible"] for row in decisions),
        sum(row["changed"] for row in decisions),
        endings,
        first_match,
        corn_or_capacity,
    )
    if result.registered_counts() != game["settler_counts"]:
        raise ValueError(f"N09 recorded decision counts disagree with whole-game trace: {arm}")
    return result


def replay_first_difference(scene: Document) -> bool:
    baseline, proposal = scene["A"], scene["P"]
    original, alternative = baseline["actions"], proposal["actions"]
    claimed = scene["first_differences"]["P"]
    for index, (left, right) in enumerate(zip(original, alternative, strict=False)):
        if left == right:
            continue
        prefix_hash = hashlib.sha256(encoded(original[:index])).hexdigest()
        if (
            claimed is None
            or claimed["semantic_index"] != index
            or claimed["prefix_sha256"] != prefix_hash
            or claimed["original_action"] != left
            or claimed["alternative_action"] != right
        ):
            raise ValueError(
                "N09 recorded first semantic difference differs from the matched trace"
            )
        before, after = CODEC.encode(action_from_dict(left)), CODEC.encode(action_from_dict(right))
        if not any(
            choice["semantic_index"] == index
            and choice["prefix_sha256"] == prefix_hash
            and choice["changed"]
            and choice["eligible"]
            and (choice["baseline_action_id"], choice["actual_action_id"]) == (before, after)
            for choice in proposal["settler_choices"]
        ):
            raise ValueError(
                "N09 first semantic divergence did not change an eligible focal Settler choice"
            )
        return True
    if (
        claimed is not None
        or len(original) != len(alternative)
        or any(
            baseline[key] != proposal[key]
            for key in ("state_hash", "scores", "terminal", "ranking_groups")
        )
    ):
        raise ValueError("N09 identical traces differ in stored terminal or action count")
    return False


def summarize_scene(scene: Document, table: str, index: int, seat: int, binding: Document) -> Scene:
    baseline = scene["A"]
    spec = baseline["spec"]
    if scene["seat"] != seat or (spec["table"], spec["index"], spec["seat"], spec["seed"]) != (
        table,
        index,
        seat,
        seed_at(index),
    ):
        raise ValueError(f"N09 unexpected registered pair {table}/{index}/{seat}")
    labels = scene["labels"]
    results, coverage = {}, {}
    for arm in ARMS:
        game = scene[arm]
        if (
            game["arm"] != arm
            or game["teacher"] is not False
            or game["replay_verified"] is not True
            or game["source_commit"] != binding["source_commit"]
            or game["spec"] != spec
            or game["opponents_by_absolute_seat"] != baseline["opponents_by_absolute_seat"]
        ):
            raise ValueError(
                f"N09 convention, arm or paired opponent RNG differs: {table}/{index}/{seat}/{arm}"
            )
        result = outcome(game)
        activity = replay_coverage(game, arm)
        if (
            labels["ranks"][arm] != result.rank
            or labels["split_wins"][arm] != result.split_first
            or labels["vp"][arm] != game["scores"][str(seat)]
            or labels["settler_counts"][arm] != activity.registered_counts()
        ):
            raise ValueError(f"N09 terminal scene labels differ: {table}/{index}/{seat}/{arm}")
        results[arm], coverage[arm] = result, activity
    diverged = replay_first_difference(scene)
    if diverged != (coverage["P"].changes > 0):
        raise ValueError(
            "N09 complete trajectory divergence differs from its changed choice evidence"
        )
    return Scene(results, coverage, diverged)


def bootstrap_draws() -> list[list[int]]:
    rng = random.Random(BOOTSTRAP_SEED)
    return [[rng.randrange(SEED_COUNT) for _ in range(SEED_COUNT)] for _ in range(BOOTSTRAP_COUNT)]


def group_coverage(scenes: list[Scene]) -> Document:
    rows = {}
    for arm in ARMS:
        values = [scene.coverage[arm] for scene in scenes]
        opportunities = sum(row.opportunities for row in values)
        eligible = sum(row.eligible for row in values)
        changes = sum(row.changes for row in values)
        rows[arm] = {
            "games": len(values),
            "ordinary_settler_opportunities": opportunities,
            "eligible_opportunities": eligible,
            "changed_choices": changes,
            "opportunities_after_public_end": sum(row.public_ending for row in values),
            "changed_choices_by_tier": {
                "first_match": sum(row.first_match_changes for row in values),
                "corn_or_capacity": sum(row.corn_or_capacity_changes for row in values),
            },
            "games_with_opportunities": sum(row.opportunities > 0 for row in values),
            "games_with_eligible_opportunity": sum(row.eligible > 0 for row in values),
            "games_with_changed_choice": sum(row.changes > 0 for row in values),
            "eligibility_share": eligible / opportunities if opportunities else None,
            "changed_share_given_eligible": changes / eligible if eligible else None,
        }
    return {
        "arms": rows,
        "games_with_first_semantic_divergence": sum(scene.diverged for scene in scenes),
    }


def group_stats(
    data: dict[str, list[list[Scene]]], tables: tuple[str, ...], draws: list[list[int]]
) -> Document:
    by_seed = [
        [scene for table in tables for scene in data[table][index]] for index in range(SEED_COUNT)
    ]
    scenes = [scene for block in by_seed for scene in block]
    paired = {
        "rank_improvement": [
            fmean(s.outcomes["A"].rank - s.outcomes["P"].rank for s in block) for block in by_seed
        ],
        "split_first_difference": [
            fmean(s.outcomes["P"].split_first - s.outcomes["A"].split_first for s in block)
            for block in by_seed
        ],
        "vp_vs_mean_opponents_difference": [
            fmean(
                s.outcomes["P"].vp_vs_mean_opponents - s.outcomes["A"].vp_vs_mean_opponents
                for s in block
            )
            for block in by_seed
        ],
    }
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([s.outcomes[arm] for s in scenes]) for arm in ARMS},
        "contrasts": {
            CONTRAST: {metric: paired_interval(values, draws) for metric, values in paired.items()}
        },
        "coverage": group_coverage(scenes),
    }


def selection(by_table: dict[str, Document], product: Document) -> Document:
    primary = by_table[PRIMARY_TABLE]["contrasts"][CONTRAST]["rank_improvement"]
    primary_pass = primary["point"] >= MIN_PRIMARY_GAIN and primary["interval_95"][0] > 0
    retained = {}
    for table in PRODUCT_TABLES:
        contrasts = by_table[table]["contrasts"][CONTRAST]
        rank_lower = contrasts["rank_improvement"]["interval_95"][0]
        first_lower = contrasts["split_first_difference"]["interval_95"][0]
        retained[table] = {
            "rank_lower_95": rank_lower,
            "rank_retained": rank_lower >= MIN_RETAINED_RANK,
            "split_first_lower_95": first_lower,
            "split_first_retained": first_lower >= MIN_RETAINED_FIRST,
        }
    retention_pass = all(
        row["rank_retained"] and row["split_first_retained"] for row in retained.values()
    )
    mean_rank = product["arms"]["P"]["mean_rank"]
    product_pass = mean_rank <= MAX_PRODUCT_RANK
    passed = primary_pass and retention_pass and product_pass
    return {
        "primary": {
            "table": PRIMARY_TABLE,
            "contrast": CONTRAST,
            "minimum_point": MIN_PRIMARY_GAIN,
            "exclusive_lower_95": 0.0,
            "effect": primary,
            "passed": primary_pass,
        },
        "retention": {
            "minimum_rank_lower_95": MIN_RETAINED_RANK,
            "minimum_split_first_lower_95": MIN_RETAINED_FIRST,
            "by_table": retained,
            "passed": retention_pass,
        },
        "product": {
            "P_mean_rank": mean_rank,
            "maximum_mean_rank": MAX_PRODUCT_RANK,
            "passed": product_pass,
        },
        "selected_candidate": "P" if passed else "A",
        "P_passed_all_required_gates": passed,
    }


def paired_digests(data: BlockFiles, receipts: BlockFiles) -> dict[str, str]:
    primary, backup = data
    first_proof, second_proof = receipts
    receipt_sha = sha(first_proof)
    if (
        sha(second_proof) != receipt_sha
        or os.path.samestat(first_proof.stat(), second_proof.stat())
        or os.path.samestat(primary.stat(), backup.stat())
    ):
        raise ValueError(f"N09 artifacts differ or alias across independent roots: {primary}")
    proof = read(second_proof)
    payload = io(backup).read_bytes()
    raw = gzip.decompress(payload)
    outer, inner = hashlib.sha256(payload).hexdigest(), hashlib.sha256(raw).hexdigest()
    if (
        proof["protocol"] != PROTOCOL
        or sha(primary) != outer
        or proof["compressed_sha256"] != outer
        or proof["decompressed_sha256"] != inner
        or proof["compressed_bytes"] != len(payload)
        or proof["decompressed_bytes"] != len(raw)
    ):
        raise ValueError(f"N09 paired raw and compressed hashes differ: {primary}")
    return {"compressed_sha256": outer, "decompressed_sha256": inner, "receipt_sha256": receipt_sha}


def require_inventory(
    roots: BlockFiles, blocks: list[BlockFiles], receipts: list[BlockFiles]
) -> None:
    for side, root in enumerate(roots):
        for domain, extension, pairs in (
            ("dev", "*.json.gz", blocks),
            ("evidence/blocks/dev", "*.json", receipts),
        ):
            expected = {files[side] for files in pairs}
            actual = set((root / domain).rglob(extension))
            if actual != expected:
                missing = sorted(str(path.relative_to(root)) for path in expected - actual)
                extras = sorted(str(path.relative_to(root)) for path in actual - expected)
                raise ValueError(
                    f"N09 incomplete {root}/{domain} inventory; absent={missing}, extra={extras}"
                )


def summarize() -> tuple[Document, Path, Path]:
    import n09_settler_games as runner

    seeds = tuple(seed_at(i) for i in range(SEED_COUNT))
    if (
        runner.PROTOCOL != PROTOCOL
        or tuple(runner.ARMS) != ARMS
        or set(runner.TABLES) != set(TABLES)
        or tuple(runner.SEEDS) != seeds
        or len(set(seeds)) != SEED_COUNT
    ):
        raise ValueError("N09 live worker differs from the independent registered summary schedule")
    keys = schedule_keys()
    games = [runner.block_paths(table, index) for table, index in keys]
    receipts = [runner.block_receipt_paths(table, index) for table, index in keys]
    require_inventory(runner.ROOTS, games, receipts)
    context = runner.load_context()
    binding = context.binding()
    if binding["protocol"] != PROTOCOL:
        raise ValueError("N09 current run lacks its frozen incumbent identity")
    data: dict[str, list[list[Scene]]] = {table: [] for table in TABLES}
    inventory = []
    for (table, index), paths, witness in zip(keys, games, receipts, strict=True):
        digests = paired_digests(paths, witness)
        block = runner.read_block(table, index, replay=True, context=context)
        if (
            any(sha(path) != digests["compressed_sha256"] for path in paths)
            or any(sha(path) != digests["receipt_sha256"] for path in witness)
            or any(block[key] != value for key, value in binding.items())
            or len(block["scenes"]) != 4
        ):
            raise ValueError(
                f"N09 frozen identity, paired receipt or seat denominator changed: {paths[0]}"
            )
        data[table].append(
            [
                summarize_scene(row, table, index, seat, binding)
                for seat, row in enumerate(block["scenes"])
            ]
        )
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": seeds[index],
                "file": paths[0].relative_to(runner.ROOTS[0]).as_posix(),
                **digests,
            }
        )
    draws = bootstrap_draws()
    by_table = {table: group_stats(data, (table,), draws) for table in TABLES}
    product = group_stats(data, PRODUCT_TABLES, draws)
    report = {
        "schema": 1,
        "scope": "N09 independently replayed teacher-off matched DEV whole games",
        "plan": runner.plan(),
        **binding,
        "arms": list(ARMS),
        "games": len(keys) * 8,
        "paired_scenes": len(keys) * 4,
        "seed_blocks": SEED_COUNT,
        "table_seed_blocks": len(keys),
        "inventory": inventory,
        "by_table": by_table,
        "product_macro": product,
        "all_table_macro": group_stats(data, TABLES, draws),
        "selection": selection(by_table, product),
        "contrast_direction": {
            "rank_improvement": "A competition rank minus P competition rank",
            "split_first_difference": "P split-first share minus A split-first share",
            "vp_vs_mean_opponents_difference": "P margin over opponents minus A margin",
        },
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_COUNT,
            "sampling_unit": "whole matched seed across all four seats and registered tables",
            "percentiles_95": [2.5, 97.5],
            "percentile_method": "linear interpolation",
        },
    }
    return report, runner.ROOTS[0] / SUMMARY_PATH, runner.ROOTS[1] / SUMMARY_PATH


def main() -> None:
    summary, primary, backup = summarize()
    publish(primary, summary)
    fingerprint = copy_verified(primary, backup)
    print(
        f"{backup} SHA256={fingerprint} pairs={summary['paired_scenes']} games={summary['games']}"
    )


if __name__ == "__main__":
    main()
