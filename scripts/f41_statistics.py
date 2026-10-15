"""Predeclared exploratory C/K comparison; no nomination or confirmation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f39_f41 import FAMILIES, OLD_TABLES, RUN_IDS


def exploratory_method_summary(
    c_rank: Any, k_rank: Any, c_first: Any, k_first: Any, table_order: Any = OLD_TABLES
) -> dict[str, Any]:
    values = [np.asarray(x, dtype=np.float64) for x in (c_rank, k_rank, c_first, k_first)]
    if tuple(table_order) != OLD_TABLES or any(
        x.shape != (3, 28, 32, 4) or not np.isfinite(x).all() for x in values
    ):
        raise ProtocolViolation("incomplete paired DEV identity/tensors")
    cr, kr, cf, kf = values
    if any(np.any((x < 1) | (x > 4) | (x != np.floor(x))) for x in (cr, kr)) or any(
        np.any((x != 0) & (x != 1)) for x in (cf, kf)
    ):
        raise ProtocolViolation("invalid DEV rank/first")
    if np.any(cf != (cr == 1)) or np.any(kf != (kr == 1)):
        raise ProtocolViolation("first-place/rank mismatch")
    rg = (cr - kr).mean(3)
    fg = (kf - cf).mean(3)
    rng = np.random.default_rng(41041)
    reps = rng.integers(0, 3, (10000, 3))
    seeds = rng.integers(0, 32, (10000, 32))

    def describe(x: Any, indices: list[int]) -> dict[str, Any]:
        paired = x[:, indices, :].mean(1)
        boot = paired[reps[:, :, None], seeds[:, None, :]].mean((1, 2))
        return {
            "overall": float(paired.mean()),
            "per_repeat": paired.mean(1).tolist(),
            "descriptive_95_ci": np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        }

    groups = {
        "M13": [OLD_TABLES.index(t) for t in FAMILIES[0]],
        "X9": [OLD_TABLES.index(t) for t in FAMILIES[1]],
        "POOL6": [OLD_TABLES.index(t) for t in FAMILIES[2]],
    }
    return {
        "overall_rank_K_minus_C": describe(rg, list(range(28))),
        "X9_first_K_minus_C": describe(fg, groups["X9"]),
        "groups": {
            name: {"rank": describe(rg, idx), "first": describe(fg, idx)}
            for name, idx in groups.items()
        },
        "scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON",
        "bootstrap_count": 10000,
        "bootstrap_seed": 41041,
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
    }


def summarize(ranks: Mapping[str, Any], first: Mapping[str, Any]) -> dict[str, Any]:
    expected = {"P", "H", *RUN_IDS}
    if (
        set(ranks) != expected
        or set(first) != expected
        or any(
            np.asarray(v).shape != (28, 32, 4) or not np.isfinite(v).all()
            for data in (ranks, first)
            for v in data.values()
        )
    ):
        raise ProtocolViolation("complete eight-model DEV required")
    for model in expected:
        rank = np.asarray(ranks[model])
        rate = np.asarray(first[model])
        if (
            np.any((rank < 1) | (rank > 4) | (rank != np.floor(rank)))
            or np.any((rate != 0) & (rate != 1))
            or np.any(rate != (rank == 1))
        ):
            raise ProtocolViolation("invalid complete DEV baseline or learner outcome")
    method = exploratory_method_summary(
        *(
            np.stack([data[f"s{i}{arm}"] for i in range(3)])
            for data, arm in ((ranks, "C"), (ranks, "K"), (first, "C"), (first, "K"))
        )
    )
    absolute = {
        m: {
            t: {
                "mean_rank": float(ranks[m][j].mean()),
                "first_place_rate": float(first[m][j].mean()),
            }
            for j, t in enumerate(OLD_TABLES)
        }
        for m in ranks
    }
    comparisons: dict[str, Any] = {}
    for m in RUN_IDS:
        comparisons[m] = {}
        for base in ("H", "P"):
            rg = (ranks[base] - ranks[m]).mean((1, 2))
            fg = (first[m] - first[base]).mean((1, 2))
            family = [float(rg[[OLD_TABLES.index(t) for t in g]].mean()) for g in FAMILIES]
            checks = {
                "overall": float(rg.mean()) >= 0.05,
                "families": min(family) >= -0.10,
                "table_rank": bool(np.all(rg >= -0.25)),
                "table_first": bool(np.all(fg >= -0.05)),
            }
            comparisons[m][base] = {
                "overall_rank_gain": float(rg.mean()),
                "family_rank_gain": family,
                "worst_table_rank": float(rg.min()),
                "worst_table_first": float(fg.min()),
                "rank_violations": [t for t, x in zip(OLD_TABLES, rg, strict=True) if x < -0.25],
                "first_violations": [t for t, x in zip(OLD_TABLES, fg, strict=True) if x < -0.05],
                "point_guards": checks,
                "all_point_guards": all(checks.values()),
                "tables": {
                    t: {"rank_gain": float(rg[j]), "first_gain": float(fg[j])}
                    for j, t in enumerate(OLD_TABLES)
                },
            }
    repeat_counts = {
        arm: {
            base: {
                t: sum(t in comparisons[f"s{i}{arm}"][base]["first_violations"] for i in range(3))
                for t in OLD_TABLES
            }
            for base in ("H", "P")
        }
        for arm in ("C", "K")
    }
    return {
        "learning_evidence_status": "EXPLORATORY_COMPLETE",
        "recommendation_role": "H",
        "candidate_status": "NOT_SELECTED_BY_DESIGN",
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
        "method": method,
        "absolute": absolute,
        "comparisons": comparisons,
        "first_loss_repeat_counts": repeat_counts,
        "confirmation_games": 0,
    }
