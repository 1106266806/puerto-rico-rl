"""Independent raw-shard multiplicity bootstrap for authorized F31 postprocessing."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from scripts import evaluate_stage_f31 as e
from scripts.stage_f21 import read_json


def audit(root: Path, summary: dict[str, Any], deadline: float) -> dict[str, Any]:
    """Reconstruct tensors independently and check every predeclared interval."""
    arrays = {key: np.full((11, 28, 48, 4), np.nan) for key in ("rank", "first", "score", "margin")}
    coverage = np.zeros((11, 28, 48, 4), dtype=np.int8)
    specs = e.verify_tasks(root, "EVALUATION")
    assert len(specs) == 14784
    for spec in specs:
        if time.time() >= deadline:
            raise TimeoutError("independent statistics cutoff")
        receipt = e.validated_shard(root, spec)
        assert receipt is not None
        pointer = read_json(e.shard_dir(root, spec) / "commit.json")
        schedule = read_json(root / "windows" / pointer["window_id"] / "phase_schedule.json")
        assert pointer["dispatched_at"] < schedule["evaluation_dispatch_stop_at"]
        assert pointer["deadline_at"] <= schedule["evaluation_finish_at"]
        record = read_json(e.shard_dir(root, spec) / "shard.json")
        model_idx = e.EVAL_MODELS.index(spec["model_id"])
        table_idx = e.TABLE_ORDER.index(spec["table_id"])
        seed = spec["seed_index"]
        for row in record["rows"]:
            seat = row["focal"]
            assert coverage[model_idx, table_idx, seed, seat] == 0
            coverage[model_idx, table_idx, seed, seat] = 1
            for key, field in (
                ("rank", "terminal_rank"),
                ("first", "first_place"),
                ("score", "terminal_score"),
                ("margin", "score_margin"),
            ):
                arrays[key][model_idx, table_idx, seed, seat] = row[field]
    assert (coverage == 1).all()
    assert all(np.isfinite(value).all() for value in arrays.values())

    rng = np.random.default_rng(30030)
    rep_draws = rng.integers(0, 5, (10000, 5))
    seed_draws = rng.integers(0, 48, (10000, 48))
    rep_weights = np.stack([np.bincount(row, minlength=5) for row in rep_draws]) / 5
    seed_weights = np.stack([np.bincount(row, minlength=48) for row in seed_draws]) / 48

    def check(actual: Any, expected: Any) -> None:
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12)

    intervals = 0
    method_points = 0
    groups = {
        "retention": [e.TABLE_ORDER.index(t) for t in e.RETENTION_TABLES],
        "pool": [e.TABLE_ORDER.index(t) for t in e.POOL_TABLES],
        "macro": list(range(28)),
    }
    for name, baseline, candidate in (
        ("R_minus_U", [1, 3, 5, 7, 9], [2, 4, 6, 8, 10]),
        ("R_minus_PARENT", [0] * 5, [2, 4, 6, 8, 10]),
        ("U_minus_PARENT", [0] * 5, [1, 3, 5, 7, 9]),
    ):
        comp = summary["comparisons"][name]
        for metric in ("rank", "first"):
            gain = (
                (arrays[metric][baseline] - arrays[metric][candidate])
                if metric == "rank"
                else (arrays[metric][candidate] - arrays[metric][baseline])
            )
            gain = gain.mean(axis=-1)
            jobs = [
                (comp["tables"][table]["rank" if metric == "rank" else "first_place"], [index])
                for index, table in enumerate(e.TABLE_ORDER)
            ]
            jobs += [
                (comp[f"{group}_{'rank' if metric == 'rank' else 'first_place'}"], indices)
                for group, indices in groups.items()
                if group != "macro" or metric == "rank"
            ]
            for expected, indices in jobs:
                by_rep_seed = gain[:, indices, :].mean(axis=1)
                sampled = np.einsum(
                    "br,rs,bs->b", rep_weights, by_rep_seed, seed_weights, optimize=True
                )
                check(expected[0], by_rep_seed.mean())
                check(expected[1], np.quantile(sampled, (0.025, 0.975)))
                intervals += 1
                method_points += 1
            if metric == "rank":
                for group in ("retention", "pool"):
                    check(comp[f"replicate_{group}"], gain[:, groups[group], :].mean(axis=(1, 2)))

    absolute_points = 0
    for model_index, model in enumerate(e.EVAL_MODELS):
        for table_index, table in enumerate(e.TABLE_ORDER):
            expected = summary["absolute"][model][table]
            for key, field in (
                ("rank", "mean_rank"),
                ("first", "first_place_rate"),
                ("score", "mean_terminal_score"),
                ("margin", "mean_terminal_margin"),
            ):
                by_seed = arrays[key][model_index, table_index].mean(axis=-1)
                check(expected[field], by_seed.mean())
                absolute_points += 1
                if key in ("rank", "first"):
                    ci_field = "mean_rank_ci" if key == "rank" else "first_place_ci"
                    check(expected[ci_field], np.quantile(seed_weights @ by_seed, (0.025, 0.975)))
                    intervals += 1
    assert intervals == 799 and absolute_points == 1232 and method_points == 183

    if time.time() >= deadline:
        raise TimeoutError("independent statistics cutoff")
    return dict(
        status="PASS",
        at=time.time(),
        shape=[11, 28, 48, 4],
        raw_shards=14784,
        games=59136,
        checked_intervals=intervals,
        checked_absolute_points=absolute_points,
        checked_method_points=method_points,
        tolerance=1e-12,
        bootstrap_seed=30030,
        new_games=0,
        training_updates=0,
        implementation="RAW_ARRAYS_MULTIPLICITY_EINSUM_NOT_PRODUCTION_CI_FUNCTION",
    )
