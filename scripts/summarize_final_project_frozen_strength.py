"""Estimate frozen-policy playing strength across two prospectively collected seed cohorts."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
from pathlib import Path
from statistics import fmean
from typing import Any

import numpy as np

import audit_final_project_replication as first

SECOND = "FINAL_PROJECT_20261214_N06_ROLE_ROUTER"
PROTOCOL = "pr-final-20261202-role-router-n6"
COMMIT = "b7b927ae7c3645fb42f3ece7b2e608d79f534dd1"
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode()).hexdigest()[:15], 16) for i in range(48)
)
METRICS = ("mean_rank", "split_first", "vp_margin")
ARMS = (first.PARENT, first.CANDIDATE)


def read_second(primary: Path, backup: Path) -> tuple[dict[str, np.ndarray], str]:
    """Replay the unaltered s0M and r0A arms for all three shared lineups."""
    digests = hashlib.sha256()
    tables = {table: np.empty((48, 2, 3)) for table in first.TABLES}
    for table, array in tables.items():
        for index, seed in enumerate(SEEDS):
            relative = Path("dev") / table / f"seed{index:02d}.json.gz"
            receipt_path = Path("evidence/blocks") / table / f"seed{index:02d}.json"
            compressed = first.mirror_bytes(primary / relative, backup / relative)
            receipt = json.loads(first.mirror_bytes(primary / receipt_path, backup / receipt_path))
            fingerprint = hashlib.sha256(compressed).hexdigest()
            raw = gzip.decompress(compressed)
            first.require(
                fingerprint == receipt["compressed_sha256"]
                and hashlib.sha256(raw).hexdigest() == receipt["decompressed_sha256"],
                str(relative),
            )
            digests.update(f"{relative.as_posix()} {fingerprint}\n".encode())
            block = json.loads(raw)
            first.require(
                (
                    block["protocol"],
                    block["source_commit"],
                    block["table"],
                    block["seed_index"],
                    block["seed"],
                )
                == (PROTOCOL, COMMIT, table, index, seed),
                str(relative),
            )
            first.require(len(block["scenes"]) == 4, str(relative))
            for arm_index, arm in enumerate(("R", "A")):
                results = {}
                for scene in block["scenes"]:
                    game = scene[arm]
                    first.require(
                        game["arm"] == arm and game["source_commit"] == COMMIT, str(relative)
                    )
                    name, seat, result = first.replay(
                        game, table, index, protocol=PROTOCOL, seeds=SEEDS
                    )
                    first.require(
                        name == ARMS[arm_index] and seat == scene["seat"] and seat not in results,
                        str(relative),
                    )
                    results[seat] = result
                first.require(set(results) == set(range(4)), str(relative))
                array[index, arm_index] = tuple(map(fmean, zip(*results.values(), strict=True)))
    return tables, digests.hexdigest()


def estimate(
    cohorts: tuple[np.ndarray, np.ndarray], draws: tuple[np.ndarray, np.ndarray]
) -> dict[str, Any]:
    """Each resampled seed retains its seats, paired models, and contributing tables."""
    pooled = np.concatenate(cohorts).mean(axis=0)
    means = sum(
        values[indices].sum(axis=1) for values, indices in zip(cohorts, draws, strict=True)
    ) / sum(map(len, cohorts))
    metrics = {}
    for number, metric in enumerate(METRICS):
        sign = -1 if metric == "mean_rank" else 1
        changes = sign * (means[:, 1, number] - means[:, 0, number])
        groups = {
            arm: {
                "point": float(pooled[i, number]),
                "interval_95": np.quantile(means[:, i, number], [0.025, 0.975]).tolist(),
            }
            for i, arm in enumerate(ARMS)
        }
        metrics[metric] = {
            "pooled_policies": groups,
            "improvement": {
                "point": float(sign * (pooled[1, number] - pooled[0, number])),
                "interval_95": np.quantile(changes, [0.025, 0.975]).tolist(),
            },
            "cohort_improvements": [
                float(sign * (v[:, 1, number] - v[:, 0, number]).mean()) for v in cohorts
            ],
        }
    return metrics


def summarize(primary: Path, backup: Path) -> dict[str, Any]:
    first.require(len(set(first.SEEDS) | set(SEEDS)) == 72, "seed cohorts must be disjoint")
    one, sha_one, sources = first.seed_blocks(primary / first.STUDY, backup / first.STUDY)
    first_tables = {t: np.stack([v[a] for a in ARMS], axis=1) for t, v in one.items()}
    second_tables, sha_two = read_second(primary / SECOND, backup / SECOND)
    rng = random.Random(2026120210)
    samples = [
        ([rng.randrange(24) for _ in range(24)], [rng.randrange(48) for _ in range(48)])
        for _ in range(10000)
    ]
    draws = (np.array([a for a, _ in samples]), np.array([b for _, b in samples]))
    for tables in (first_tables, second_tables):
        tables["regular_and_mixed"] = (tables["T_S"] + tables["T_X"]) / 2
    return {
        "ruleset": "basic-4p-v2",
        "cohorts": [first.STUDY, SECOND],
        "seed_counts": [24, 48],
        "paired_four_seat_table_blocks": 216,
        "verified_games_in_shared_tables": 1728,
        "holdout_games": 0,
        "human_games": 0,
        "arm_order": list(ARMS),
        "checkpoint_sha256": first.WEIGHTS,
        "config_sha256": first.CONFIG_SHA,
        "frozen_sources": [sources["source_commit"], COMMIT],
        "block_index_sha256": [sha_one, sha_two],
        "statistic": (
            "Stratified paired bootstrap, fixed 24:48 seed counts, four seats per seed, "
            "10000 draws, RNG 2026120210. Positive differences favor s0M."
        ),
        "results": {t: estimate((first_tables[t], second_tables[t]), draws) for t in first_tables},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, default=Path("D:/PuertoRicoArtifacts"))
    parser.add_argument(
        "--backup", type=Path, default=Path("F:/puertorico/PuertoRicoArtifactBackup")
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = summarize(args.primary, args.backup)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
