"""Complete finite-manifest accounting, paired diagnostic estimates, fixed investment gate."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np

from scripts.p2_diag_storage_eval import (
    CONDITIONS,
    manifest,
    put,
    read_block,
    schedule,
    seed,
    validate_game,
)


def investment_gate(cubes):
    decisions = {}
    for arm in "AB":
        gain = cubes[f"{arm}_init_sample"] - cubes[f"{arm}_final_sample"]
        deterministic = cubes[f"{arm}_init_argmax"] - cubes[f"{arm}_final_argmax"]
        checks = dict(
            sample_gain=float(gain.mean()) >= 0.10,
            tables_improve=int((gain.mean(axis=(1, 2)) > 0).sum()) >= 4,
            seed_blocks_improve=int((gain.mean(axis=(0, 2)) > 0).sum()) >= 3,
            better_than_random=float((cubes["Random"] - cubes[f"{arm}_final_sample"]).mean())
            >= 0.10,
            argmax_not_degraded=float(deterministic.mean()) >= -0.10,
        )
        decisions[arm] = dict(
            checks=checks,
            passes=all(checks.values()),
            sample_gain=float(gain.mean()),
            table_gains=gain.mean(axis=(1, 2)).tolist(),
            seed_gains=gain.mean(axis=(0, 2)).tolist(),
            gain_over_random=float((cubes["Random"] - cubes[f"{arm}_final_sample"]).mean()),
            argmax_gain=float(deterministic.mean()),
        )
    return dict(eligible=all(v["passes"] for v in decisions.values()), arms=decisions)


def analyze():
    m = manifest()
    cubes, descriptive = {}, {}
    timings = []
    for condition in CONDITIONS:
        ranks = np.empty((6, 4, 4))
        games = []
        for table in range(1, 7):
            for index in range(4):
                row, receipt = read_block(m, condition, f"T{table}", index)
                if (row["condition"], row["table"], row["index"]) != (
                    condition,
                    f"T{table}",
                    index,
                ) or len(row["games"]) != 4:
                    raise ValueError("block identity/count mismatch")
                specs = [
                    s for s in schedule() if s["table"] == f"T{table}" and s["episode"] == index
                ]
                for seat, (game, spec) in enumerate(zip(row["games"], specs, strict=True)):
                    validate_game(game, spec)
                    ranks[table - 1, index, seat] = game["rank"]
                    games.append(game)
                timings.append(receipt["seconds_with_save"])
        cubes[condition] = ranks
        from puerto_rico.core.catalog import FOUR_PLAYER_ROLES

        roles = {r.value: dict(available=0, chosen=0) for r in FOUR_PLAYER_ROLES}
        by_decision = {}
        for game in games:
            for record in game["diagnostics"]["records"]:
                key = record["decision"]
                entry = by_decision.setdefault(
                    key,
                    dict(
                        count=0,
                        nonforced=0,
                        entropy_sum=0.0,
                        normalized_entropy_sum=0.0,
                        gae_sum=0.0,
                        gae_count=0,
                        return_sum=0.0,
                        distance_sum=0,
                    ),
                )
                entry["count"] += 1
                entry["return_sum"] += record["return"]
                entry["distance_sum"] += record["terminal_distance"]
                if "gae" in record:
                    entry["gae_sum"] += record["gae"]
                    entry["gae_count"] += 1
                if record["entropy"] is not None and len(record["legal"]) > 1:
                    entry["nonforced"] += 1
                    entry["entropy_sum"] += record["entropy"]
                    entry["normalized_entropy_sum"] += record["entropy"] / np.log(
                        len(record["legal"])
                    )
                if key == "choose_role":
                    for action in record["legal"]:
                        roles[FOUR_PLAYER_ROLES[action].value]["available"] += 1
                    roles[FOUR_PLAYER_ROLES[record["action"]].value]["chosen"] += 1
        descriptive[condition] = dict(
            games=96,
            mean_rank=float(ranks.mean()),
            win=float(np.mean([g["win"] for g in games])),
            score=float(
                np.mean(
                    [
                        g["scores"].get(str(g["spec"]["seat"]), g["scores"].get(g["spec"]["seat"]))
                        for g in games
                    ]
                )
            ),
            roles=roles,
            decisions=by_decision,
            learner_transitions=int(sum(g["diagnostics"]["learner_transitions"] for g in games)),
            value_explained_variance=[g["diagnostics"]["explained_variance"] for g in games],
        )
    rng = np.random.default_rng(seed("statistics", "paired-bootstrap"))
    indices = rng.integers(0, 4, (10000, 4))
    intervals = {}
    for arm in "AB":
        for mode in ("argmax", "sample"):
            gains = (cubes[f"{arm}_init_{mode}"] - cubes[f"{arm}_final_{mode}"]).mean(axis=(0, 2))
            intervals[f"{arm}_{mode}"] = np.quantile(
                gains[indices].mean(axis=1), [0.025, 0.975]
            ).tolist()
    result = dict(
        protocol=m["protocol"],
        games=960,
        gate=investment_gate(cubes),
        descriptive=descriptive,
        paired_seed_block_bootstrap_ci=intervals,
        bootstrap_repetitions=10000,
        maximum_block_seconds=max(timings),
        formal_not_started=True,
        statistical_scope="four scenario blocks, one historical training seed; diagnostic only",
        at=time.time(),
    )
    put(m, "analysis/diagnostic.json", result)
    return result


if __name__ == "__main__":
    import json

    print(json.dumps(analyze()["gate"]), flush=True)
