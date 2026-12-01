"""Replay the complete N10 confirmation and evaluate its fixed two-table gates."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import random
import re
import sys
from fractions import Fraction
from pathlib import Path
from statistics import fmean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import copy_verified, encoded, publish, sha

from n02_s0m_summary import metrics, outcome
from n07_policy_summary import (
    Scene,
    decide_candidate,
    paired_interval,
    phase_activity,
    phase_summary,
    verified_digests,
)
from puerto_rico.core.replay import action_from_dict
from puerto_rico.rl.action_codec import ActionCodec

PROTOCOL = "pr-final-20261202-economic-confirm-n10"
TABLES = ("T_S", "T_X")
ARMS = ("A", "M")
SEED_COUNT = 96
BOOTSTRAP_COUNT = 10_000
BOOTSTRAP_SEED = 2026120212
SUMMARY_PATH = Path("evidence/n10-economic-summary.json")
CODEC = ActionCodec()

Document = dict[str, Any]
Pair = tuple[Path, Path]


def seed_at(index: int) -> int:
    key = f"{PROTOCOL}/{index}".encode("ascii")
    return int(hashlib.sha256(key).hexdigest()[:15], 16)


def first_difference(scene: Document) -> str | None:
    baseline, median = scene["A"], scene["M"]
    old, new = baseline["actions"], median["actions"]
    printed = scene["first_difference"]
    for index, (left, right) in enumerate(zip(old, new, strict=False)):
        if left == right:
            continue
        prefix = hashlib.sha256(encoded(old[:index])).hexdigest()
        matching = [row for row in median["adjustments"] if row["semantic_index"] == index]
        if len(matching) != 1 or printed is None:
            raise ValueError("N10 first semantic difference lacks one changed public decision")
        proof = matching[0]
        before = CODEC.encode(action_from_dict(left))
        after = CODEC.encode(action_from_dict(right))
        expected = {
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": proof["public_hash"],
            "phase": proof["phase"],
            "original_action": left,
            "alternative_action": right,
        }
        if (
            printed != expected
            or proof["prefix_sha256"] != prefix
            or re.fullmatch(r"[0-9a-f]{64}", proof["public_hash"]) is None
            or proof["changed"] is not True
            or proof["eligible"] is not True
            or (proof["original_action_id"], proof["actual_action_id"]) != (before, after)
        ):
            raise ValueError(
                "N10 first difference differs from its common public prefix and actions"
            )
        return proof["phase"]
    if (
        printed is not None
        or len(old) != len(new)
        or any(
            baseline[key] != median[key]
            for key in ("state_hash", "scores", "terminal", "ranking_groups")
        )
    ):
        raise ValueError("N10 identical semantic traces disagree in stored actions or terminal")
    return None


def verify_scenario(
    scene: Document,
    table: str,
    seed_index: int,
    seat: int,
    theta: tuple[str, ...],
    source_commit: str,
) -> tuple[Scene, str | None]:
    original = scene["A"]
    spec = original["spec"]
    if scene["seat"] != seat or (spec["table"], spec["index"], spec["seat"], spec["seed"]) != (
        table,
        seed_index,
        seat,
        seed_at(seed_index),
    ):
        raise ValueError(f"N10 unexpected registered scenario {table}/{seed_index}/{seat}")
    labels = scene["labels"]
    outcomes, coverage = {}, {}
    for arm in ARMS:
        game = scene[arm]
        if (
            game["arm"] != arm
            or game["teacher"] is not False
            or game["replay_verified"] is not True
            or game["spec"] != spec
            or game["source_commit"] != source_commit
            or game["opponents_by_absolute_seat"] != original["opponents_by_absolute_seat"]
            or game["policy_kind"] != ("raw" if arm == "A" else "theta")
            or game["n06_arm"] is not None
            or tuple(game["theta"]) != (("0",) * 8 if arm == "A" else theta)
        ):
            raise ValueError(
                f"N10 game identity or paired RNG differs: {table}/{seed_index}/{seat}/{arm}"
            )
        result = outcome(game)
        counts = phase_activity(game, arm)
        if (
            labels["ranks"][arm] != result.rank
            or labels["split_wins"][arm] != result.split_first
            or labels["vp"][arm] != game["scores"][str(seat)]
            or labels["phase_counts"][arm] != game["phase_counts"]
        ):
            raise ValueError(
                f"N10 scenario outcome or phase labels differ: {table}/{seed_index}/{seat}/{arm}"
            )
        outcomes[arm], coverage[arm] = result, counts
    phase = first_difference(scene)
    if (phase is None) != (not any(row.changes for row in coverage["M"].values())):
        raise ValueError("N10 semantic divergence differs from its recorded changed choices")
    return Scene(outcomes, coverage), phase


def shared_draws() -> list[list[int]]:
    randomizer = random.Random(BOOTSTRAP_SEED)
    return [
        [randomizer.randrange(SEED_COUNT) for _ in range(SEED_COUNT)]
        for _ in range(BOOTSTRAP_COUNT)
    ]


def group_stats(
    rows: dict[str, list[list[Scene]]],
    first_phases: dict[str, list[str | None]],
    tables: tuple[str, ...],
    draws: list[list[int]],
) -> Document:
    by_seed = [
        [row for table in tables for row in rows[table][index]] for index in range(SEED_COUNT)
    ]
    flat = [row for block in by_seed for row in block]
    values = {
        "rank_improvement": [
            fmean(row.outcomes["A"].rank - row.outcomes["M"].rank for row in block)
            for block in by_seed
        ],
        "split_first_difference": [
            fmean(row.outcomes["M"].split_first - row.outcomes["A"].split_first for row in block)
            for block in by_seed
        ],
        "vp_vs_mean_opponents_difference": [
            fmean(
                row.outcomes["M"].vp_vs_mean_opponents - row.outcomes["A"].vp_vs_mean_opponents
                for row in block
            )
            for block in by_seed
        ],
    }
    divergences = [phase for table in tables for phase in first_phases[table]]
    return {
        "equal_weight_tables": list(tables),
        "arms": {arm: metrics([row.outcomes[arm] for row in flat]) for arm in ARMS},
        "contrasts": {
            "M_minus_A": {kind: paired_interval(gain, draws) for kind, gain in values.items()}
        },
        "phase_activity": phase_summary(flat, ARMS),
        "first_semantic_divergences": {
            "unchanged": divergences.count(None),
            **{phase: divergences.count(phase) for phase in ("role", "builder", "trader")},
        },
    }


def inventory_check(roots: Pair, games: list[Pair], receipts: list[Pair]) -> None:
    for side, root in enumerate(roots):
        for relative, extension, pairs in (
            ("dev", "*.json.gz", games),
            ("evidence/blocks/dev", "*.json", receipts),
        ):
            actual = set((root / relative).rglob(extension))
            expected = {pair[side] for pair in pairs}
            if actual != expected:
                missing = sorted(str(path.relative_to(root)) for path in expected - actual)
                extra = sorted(str(path.relative_to(root)) for path in actual - expected)
                raise ValueError(
                    f"N10 incomplete paired inventory {root}/{relative}. "
                    f"Missing={missing} extra={extra}"
                )


def summarize() -> tuple[Document, Path, Path]:
    import n10_economic_games as runner

    seeds = tuple(seed_at(index) for index in range(SEED_COUNT))
    if (
        runner.PROTOCOL != PROTOCOL
        or tuple(runner.ARMS) != ARMS
        or set(runner.TABLES) != set(TABLES)
        or tuple(runner.SEEDS) != seeds
        or len(set(seeds)) != SEED_COUNT
    ):
        raise ValueError("N10 live runner does not match its frozen registered schedule")
    keys = [(table, index) for table in TABLES for index in range(SEED_COUNT)]
    games = [runner.block_paths(*key) for key in keys]
    receipts = [runner.block_receipt_paths(*key) for key in keys]
    inventory_check(runner.ROOTS, games, receipts)
    context = runner.load_context()
    binding = context.binding()
    theta = tuple(str(Fraction(value)) for value in runner.THETA)
    if (
        binding["protocol"] != PROTOCOL
        or tuple(context.centers["M"]) != theta
        or tuple(context.centers["A"]) != ("0",) * 8
        or len(theta) != 8
    ):
        raise ValueError("N10 frozen median context or baseline coefficients differ")
    data: dict[str, list[list[Scene]]] = {table: [] for table in TABLES}
    first_phases: dict[str, list[str | None]] = {table: [] for table in TABLES}
    inventory = []
    for (table, index), payload, proof in zip(keys, games, receipts, strict=True):
        digests = verified_digests(payload, proof)
        block = runner.read_block(table, index, replay=True, context=context)
        if (
            any(sha(path) != digests["compressed_sha256"] for path in payload)
            or any(sha(path) != digests["receipt_sha256"] for path in proof)
            or any(block[key] != value for key, value in binding.items())
            or (block["table"], block["seed_index"], block["seed"]) != (table, index, seeds[index])
            or len(block["scenes"]) != 4
        ):
            raise ValueError(f"N10 frozen pair or source changed during replay: {payload[0]}")
        parsed = [
            verify_scenario(game, table, index, seat, theta, binding["source_commit"])
            for seat, game in enumerate(block["scenes"])
        ]
        data[table].append([scene for scene, _ in parsed])
        first_phases[table].extend(phase for _, phase in parsed)
        inventory.append(
            {
                "table": table,
                "seed_index": index,
                "seed": seeds[index],
                "file": payload[0].relative_to(runner.ROOTS[0]).as_posix(),
                **digests,
            }
        )
    draws = shared_draws()
    by_table = {table: group_stats(data, first_phases, (table,), draws) for table in TABLES}
    product = group_stats(data, first_phases, TABLES, draws)
    report = {
        "schema": 1,
        "scope": "N10 independent teacher-off two-table matched confirmation whole games",
        "plan": runner.plan(),
        **binding,
        "arms": list(ARMS),
        "frozen_theta": list(theta),
        "games": len(keys) * 8,
        "paired_scenes": len(keys) * 4,
        "seed_blocks": SEED_COUNT,
        "table_seed_blocks": len(keys),
        "inventory": inventory,
        "by_table": by_table,
        "product_macro": product,
        "selection": decide_candidate(by_table, product, has_incumbent=False),
        "contrast_direction": {
            "rank_improvement": "A competition rank minus M competition rank",
            "split_first_difference": "M split-first share minus A split-first share",
            "vp_vs_mean_opponents_difference": "M own-minus-mean VP margin minus A margin",
        },
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_COUNT,
            "sampling_unit": "whole matched seed across all four seats and both tables",
            "percentiles_95": [2.5, 97.5],
            "percentile_method": "linear interpolation",
        },
    }
    return report, runner.ROOTS[0] / SUMMARY_PATH, runner.ROOTS[1] / SUMMARY_PATH


def main() -> None:
    summary, primary, backup = summarize()
    publish(primary, summary)
    fingerprint = copy_verified(primary, backup)
    games = summary["games"]
    print(f"{backup} SHA256={fingerprint} games={games}")


if __name__ == "__main__":
    main()
