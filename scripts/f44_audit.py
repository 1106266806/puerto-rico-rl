"""Independent scalar extraction and seed-multiplicity bootstrap for F44."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scripts.f42_audit import compare
from scripts.f44_context import MODELS, RUN_ROOT, TABLES, read
from scripts.f44_evaluation import committed, directory, validate_task_set
from scripts.f44_protocol import check, publish, sha


def independent_summary(delta: Any, draws: Any) -> dict[str, Any]:
    a = np.asarray(delta, dtype=float)
    d = np.asarray(draws)
    if a.shape != (3, 2, 64, 4) or not np.isfinite(a).all() or d.shape != (10000, 64):
        raise ValueError("invalid independent input")
    weights = np.asarray([np.bincount(row, minlength=64) for row in d], dtype=np.int64)
    seed = np.asarray(
        [
            [[math.fsum(float(x) for x in seat) / 4 for seat in table] for table in model]
            for model in a
        ]
    )
    fixed = [
        [math.fsum(float(seed[m, t, s]) for m in range(3)) / 3 for s in range(64)] for t in range(2)
    ]
    allvalues = [*seed.tolist(), fixed]

    def scalar(values: Any) -> dict[str, Any]:
        shape = np.asarray(values).shape[:-1]
        rows = np.asarray(values).reshape(-1, 64)
        points = []
        intervals = []
        loos = []
        flips = []
        for row in rows:
            xs = list(map(float, row))
            p = math.fsum(xs) / 64
            boot = sorted(map(float, weights @ np.asarray(xs) / 64))

            def q(v: float, boot: list[float] = boot) -> float:
                at = 9999 * v
                lo = math.floor(at)
                hi = math.ceil(at)
                return boot[lo] + (boot[hi] - boot[lo]) * (at - lo)

            loo = [math.fsum(x for j, x in enumerate(xs) if j != i) / 63 for i in range(64)]
            points.append(p)
            intervals.append([q(0.025), q(0.975)])
            loos.append(loo)
            flips.append(sum((p > 0 and x < 0) or (p < 0 and x > 0) for x in loo))
        loo_array = np.asarray(loos).reshape(*shape, 64)
        return {
            "point": np.asarray(points).reshape(shape).tolist(),
            "descriptive_95_ci": np.asarray(intervals).T.reshape(2, *shape).tolist(),
            "per_seed": np.asarray(values).tolist(),
            "leave_one_seed_out": loo_array.tolist(),
            "loo_min": np.asarray([min(x) for x in loos]).reshape(shape).tolist(),
            "loo_max": np.asarray([max(x) for x in loos]).reshape(shape).tolist(),
            "loo_sign_flips": np.asarray(flips).reshape(shape).tolist(),
        }

    diffs = [[float(v[1][s]) - float(v[0][s]) for s in range(64)] for v in allvalues]
    seats = [
        [
            [math.fsum(float(a[m, t, s, f]) for s in range(64)) / 64 for f in range(4)]
            for t in range(2)
        ]
        for m in range(3)
    ]
    return {
        "endpoint_order": [*MODELS[1:], "FIXED_C_MEAN"],
        "tables": list(TABLES),
        "table_results": scalar(allvalues),
        "D01_minus_X01": scalar(diffs),
        "per_seat": seats,
    }


def audit(finish: float) -> dict[str, Any]:
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.model import GameConfig
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.core.scoring import rank_by_player

    started = time.time()
    tasks = read(RUN_ROOT / "task_manifest.json")["tasks"]
    validate_task_set(tasks)
    rank = np.full((4, 2, 64, 4), np.nan)
    first = np.full_like(rank, np.nan)
    last = np.full_like(rank, np.nan)
    replayed = 0
    for spec in tasks:
        check(finish)
        if committed(RUN_ROOT / "evaluation", spec) is None:
            raise ValueError("independent missing task")
        rows = read(directory(RUN_ROOT / "evaluation", spec) / "shard.json")["rows"]
        for row in rows:
            players = {p["seat"]: p for p in row["players"]}
            f = row["focal"]
            if any(
                p["rank"] != 1 + sum(q["rank"] < p["rank"] for q in players.values())
                for p in players.values()
            ):
                raise ValueError("invalid competition-rank gaps")
            ix = (
                MODELS.index(spec["model_id"]),
                TABLES.index(spec["table_id"]),
                spec["seed_index"],
                f,
            )
            rank[ix] = players[f]["rank"]
            first[ix] = f in [i for i, p in players.items() if p["first_place"]]
            last[ix] = players[f]["rank"] == max(p["rank"] for p in players.values())
            if spec["seed_index"] < 2:
                state = new_game(GameConfig(), seed=spec["seed"])
                for action in row["trace"]["semantic_actions"]:
                    check(finish)
                    apply_action(state, action_from_dict(action))
                actual = rank_by_player(state.players, state.final_scores)
                if state_hash(state) != row["terminal_digest"] or any(
                    actual[i] != p["rank"] or state.final_scores[i] != p["score"]
                    for i, p in players.items()
                ):
                    raise ValueError("independent terminal scoring differs")
                replayed += 1
    if not all(np.isfinite(x).all() for x in (rank, first, last)):
        raise ValueError("independent incomplete tensor")
    saved = read(RUN_ROOT / "analysis_result.json")
    draws = np.load(RUN_ROOT / "bootstrap_draws_frozen.npy", allow_pickle=False)
    from scripts.f44_statistics import shared_draws

    if not np.array_equal(draws, shared_draws()):
        raise ValueError("independent shared draws differ")
    deltas = {
        "rank_gain": rank[0:1] - rank[1:],
        "first_gain": first[1:] - first[0:1],
        "last_place_gain": last[0:1] - last[1:],
        "rank_four_gain": (rank[0:1] == 4).astype(float) - (rank[1:] == 4).astype(float),
    }
    count = [0]
    errors = [0.0]
    for name, delta in deltas.items():
        check(finish)
        compare(independent_summary(delta, draws), saved["summaries"][name], count, errors)
    if replayed != 64:
        raise ValueError("independent fixed replay subset incomplete")
    value = {
        "status": "PASS",
        "method": "SCALAR_FSUM_EXTRACTION_AND_SEED_MULTIPLICITY_WEIGHTS",
        "values_checked": count[0],
        "maximum_absolute_error": errors[0],
        "tolerance": 1e-12,
        "games": 2048,
        "tasks": 512,
        "independent_semantic_scoring_replays": replayed,
        "analysis_result_sha256": sha(RUN_ROOT / "analysis_result.json"),
        "wall_seconds": time.time() - started,
        "ended_at": time.time(),
    }
    publish(RUN_ROOT / "independent_numeric_audit.json", value)
    return value
