"""Predeclared F32 comparisons and an independent multiplicity-weight audit."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from scripts.stage_f21 import ProtocolViolation, check_deadline

BOOTSTRAP_SEED = 30032
COMPARISONS = (
    "T_minus_U",
    "T_minus_K",
    "K_minus_U",
    "U_minus_START",
    "K_minus_START",
    "T_minus_START",
    "U_minus_PARENT",
    "K_minus_PARENT",
    "T_minus_PARENT",
)
MODEL_ORDER = (
    "PARENT",
    *(f"START_s{i}" for i in range(5)),
    *(f"s{i}{arm}" for i in range(5) for arm in ("U", "K", "T")),
)


def draws() -> tuple[Any, Any]:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    return rng.integers(0, 5, size=(10000, 5)), rng.integers(0, 48, size=(10000, 48))


def gains(values: Any, first: bool = False) -> dict[str, Any]:
    values = np.asarray(values, dtype=float)
    if values.shape != (21, 28, 48, 4) or not np.isfinite(values).all():
        raise ProtocolViolation("incomplete F32 statistics tensor")
    mean = values.mean(axis=3)
    arms = {
        arm: np.stack([mean[MODEL_ORDER.index(f"s{i}{arm}")] for i in range(5)])
        for arm in ("U", "K", "T")
    }
    starts = mean[1:6]
    base = np.broadcast_to(mean[0], (5, 28, 48))
    sign = 1 if first else -1
    return {
        "T_minus_U": sign * (arms["T"] - arms["U"]),
        "T_minus_K": sign * (arms["T"] - arms["K"]),
        "K_minus_U": sign * (arms["K"] - arms["U"]),
        **{f"{arm}_minus_START": sign * (arms[arm] - starts) for arm in arms},
        **{f"{arm}_minus_PARENT": sign * (arms[arm] - base) for arm in arms},
    }


def crossed_ci(
    values: Any, group: Sequence[int], reps: Any, seeds: Any, alpha: float = 0.05
) -> tuple[float, tuple[float, float]]:
    values = np.asarray(values, dtype=float)
    if (
        values.shape != (5, 28, 48)
        or not np.isfinite(values).all()
        or not group
        or len(set(group)) != len(group)
        or any(type(i) is not int or not 0 <= i < 28 for i in group)
        or alpha not in (0.05, 0.025)
    ):
        raise ValueError("invalid F32 CI inputs")
    paired = values[:, list(group), :].mean(axis=1)
    results = np.empty(10000)
    for begin in range(0, 10000, 256):
        end = min(begin + 256, 10000)
        results[begin:end] = paired[reps[begin:end, :, None], seeds[begin:end, None, :]].mean(
            axis=(1, 2)
        )
    low, high = np.quantile(results, (alpha / 2, 1 - alpha / 2))
    return float(paired.mean()), (float(low), float(high))


def fixed_ci(values: Any, seeds: Any) -> tuple[float, float]:
    mean = np.asarray(values, dtype=float).mean(axis=1)
    if mean.shape != (48,) or not np.isfinite(mean).all():
        raise ValueError("invalid fixed-endpoint data")
    low, high = np.quantile(mean[seeds].mean(1), (0.025, 0.975))
    return float(low), float(high)


def gates(comparisons: Mapping[str, Any]) -> dict[str, bool]:
    from scripts.evaluate_stage_f32 import GUARD_TABLES

    def positive(name: str, minimum: float, primary: bool = False) -> bool:
        stat = comparisons[name]["primary_retention_rank" if primary else "retention_rank"]
        return bool(stat[0] >= minimum and stat[1][0] > 0)

    def stable(name: str) -> bool:
        values = comparisons[name]["replicate_retention"]
        return bool(len(values) == 5 and sum(v > 0 for v in values) >= 4 and min(values) >= -0.10)

    def guard(name: str) -> bool:
        tables = comparisons[name]["tables"]
        return all(
            tables[t]["rank"][1][0] >= -0.10 and tables[t]["first_place"][1][0] >= -0.03
            for t in GUARD_TABLES
        )

    parent = comparisons["T_minus_PARENT"]
    return {
        "primary_T_U": positive("T_minus_U", 0.10, True),
        "primary_T_K": positive("T_minus_K", 0.05, True),
        "stable_T_U": stable("T_minus_U"),
        "stable_T_K": stable("T_minus_K"),
        "repair_T_START": positive("T_minus_START", 0.05),
        "pool_T_U": comparisons["T_minus_U"]["pool_rank"][1][0] >= -0.10,
        "pool_T_START": comparisons["T_minus_START"]["pool_rank"][1][0] >= -0.10,
        "pool_T_PARENT": parent["pool_rank"][0] >= 0.10 and parent["pool_rank"][1][0] > 0,
        "guards_T_PARENT": guard("T_minus_PARENT"),
        "guards_T_START": guard("T_minus_START"),
        "broad_T_PARENT": all(r["rank"][0] >= -0.10 for r in parent["tables"].values())
        and parent["macro_rank"][1][0] >= 0,
    }


def summarize_arrays(
    ranks: Any, first: Any, scores: Any, margins: Any, deadline: float | None = None
) -> dict[str, Any]:
    from scripts.evaluate_stage_f32 import POOL_TABLES, RETENTION_TABLES, TABLE_ORDER

    for values in (ranks, first, scores, margins):
        if np.asarray(values).shape != (21, 28, 48, 4) or not np.isfinite(values).all():
            raise ProtocolViolation("F32 full tensor required")
    rep_draws, seed_draws = draws()
    rank_gains, first_gains = gains(ranks), gains(first, True)
    pool = [TABLE_ORDER.index(t) for t in POOL_TABLES]
    retention = [TABLE_ORDER.index(t) for t in RETENTION_TABLES]
    comparisons = {}
    for name in COMPARISONS:
        if deadline is not None:
            check_deadline(deadline)
        rank, win = rank_gains[name], first_gains[name]
        result = {
            "tables": {
                t: {
                    "rank": crossed_ci(rank, [i], rep_draws, seed_draws),
                    "first_place": crossed_ci(win, [i], rep_draws, seed_draws),
                }
                for i, t in enumerate(TABLE_ORDER)
            },
            "replicate_retention": rank[:, retention, :].mean(axis=(1, 2)).tolist(),
            "replicate_pool": rank[:, pool, :].mean(axis=(1, 2)).tolist(),
        }
        for group_name, group in (("retention", retention), ("pool", pool)):
            result[f"{group_name}_rank"] = crossed_ci(rank, group, rep_draws, seed_draws)
            result[f"{group_name}_first_place"] = crossed_ci(win, group, rep_draws, seed_draws)
        result["macro_rank"] = crossed_ci(rank, list(range(28)), rep_draws, seed_draws)
        if name in {"T_minus_U", "T_minus_K"}:
            result["primary_retention_rank"] = crossed_ci(
                rank, retention, rep_draws, seed_draws, 0.025
            )
        comparisons[name] = result
    absolute = {
        name: {
            table: {
                "mean_rank": float(ranks[m, t].mean()),
                "mean_rank_ci": fixed_ci(ranks[m, t], seed_draws),
                "first_place_rate": float(first[m, t].mean()),
                "first_place_ci": fixed_ci(first[m, t], seed_draws),
                "mean_score": float(scores[m, t].mean()),
                "mean_margin": float(margins[m, t].mean()),
                "ci_scope": "FIXED_ENDPOINT_SEED_ONLY",
            }
            for t, table in enumerate(TABLE_ORDER)
        }
        for m, name in enumerate(MODEL_ORDER)
    }
    passed = gates(comparisons)
    label = (
        "FROZEN_STATE_REHEARSAL_FOLLOWUP_CANDIDATE"
        if all(passed.values())
        else (
            "RETENTION_SIGNAL_WITH_TRADEOFFS"
            if passed["primary_T_U"]
            else "NO_SUPPORTED_FROZEN_STATE_REHEARSAL_REPAIR"
        )
    )
    return {
        "shape": [21, 28, 48, 4],
        "shards": 28224,
        "games": 112896,
        "comparisons": comparisons,
        "absolute": absolute,
        "gates": passed,
        "learning_evidence_status": label,
        "promotion_status": "NOT_AUTHORIZED",
        "bootstrap_seed": BOOTSTRAP_SEED,
        "primary_ci_level": 0.975,
        "other_ci_level": 0.95,
    }


def independent_audit(
    ranks: Any,
    first: Any,
    scores: Any,
    margins: Any,
    summary: Mapping[str, Any],
    deadline: float | None = None,
) -> dict[str, Any]:
    """Recompute every published point/CI using count weights, not crossed_ci."""
    from scripts.evaluate_stage_f32 import POOL_TABLES, RETENTION_TABLES, TABLE_ORDER

    if summary["shape"] != [21, 28, 48, 4]:
        raise ProtocolViolation("audit shape differs")
    rng = np.random.default_rng(30032)
    reps = rng.integers(0, 5, (10000, 5))
    seeds = rng.integers(0, 48, (10000, 48))
    rw = np.stack([(reps == i).sum(1) / 5 for i in range(5)], 1)
    sw = np.stack([(seeds == i).sum(1) / 48 for i in range(48)], 1)
    points = 0
    intervals = 0

    def equal(actual: Any, expected: Any) -> None:
        if not np.allclose(actual, expected, atol=1e-12, rtol=0):
            raise ProtocolViolation("independent F32 numerical audit failed")

    def verify(values: Any, group: Sequence[int], actual: Any, alpha: float = 0.05) -> None:
        nonlocal points, intervals
        if deadline is not None:
            check_deadline(deadline)
        paired = values[:, list(group), :].mean(1)
        samples = np.einsum("bi,ij,bj->b", rw, paired, sw, optimize=True)
        equal(actual[0], paired.mean())
        equal(actual[1], np.quantile(samples, (alpha / 2, 1 - alpha / 2)))
        points += 1
        intervals += 1

    # Construct contrasts independently by model IDs and seat means.
    for name in COMPARISONS:
        left, right = name.split("_minus_")
        r = np.empty((5, 28, 48))
        w = np.empty_like(r)
        for i in range(5):
            a = MODEL_ORDER.index(f"s{i}{left}")
            b = MODEL_ORDER.index(
                "PARENT"
                if right == "PARENT"
                else f"START_s{i}"
                if right == "START"
                else f"s{i}{right}"
            )
            r[i] = (ranks[b] - ranks[a]).mean(2)
            w[i] = (first[a] - first[b]).mean(2)
        actual = summary["comparisons"][name]
        for i, table in enumerate(TABLE_ORDER):
            verify(r, [i], actual["tables"][table]["rank"])
            verify(w, [i], actual["tables"][table]["first_place"])
        for key, tables in (("pool", POOL_TABLES), ("retention", RETENTION_TABLES)):
            group = [TABLE_ORDER.index(t) for t in tables]
            verify(r, group, actual[f"{key}_rank"])
            verify(w, group, actual[f"{key}_first_place"])
            equal(actual[f"replicate_{key}"], r[:, group, :].mean(axis=(1, 2)))
            points += 5
        verify(r, list(range(28)), actual["macro_rank"])
        if name in {"T_minus_U", "T_minus_K"}:
            verify(
                r,
                [TABLE_ORDER.index(t) for t in RETENTION_TABLES],
                actual["primary_retention_rank"],
                0.025,
            )
    for m, model in enumerate(MODEL_ORDER):
        for t, table in enumerate(TABLE_ORDER):
            if deadline is not None:
                check_deadline(deadline)
            actual = summary["absolute"][model][table]
            for key, values in (("mean_rank", ranks[m, t]), ("first_place", first[m, t])):
                sample = sw @ values.mean(1)
                equal(
                    actual["mean_rank" if key == "mean_rank" else "first_place_rate"], values.mean()
                )
                equal(actual[f"{key}_ci"], np.quantile(sample, (0.025, 0.975)))
                points += 1
                intervals += 1
            equal(actual["mean_score"], scores[m, t].mean())
            equal(actual["mean_margin"], margins[m, t].mean())
            points += 2
    if gates(summary["comparisons"]) != summary["gates"]:
        raise ProtocolViolation("F32 gate output changed")
    return {
        "status": "PASS",
        "points_checked": points,
        "intervals_checked": intervals,
        "tolerance": 1e-12,
        "method": "MULTIPLICITY_EINSUM",
        "shape": [21, 28, 48, 4],
    }
