"""Seed-block paired estimates with exact-integer/Fraction verification."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import numpy as np

METRICS = ("rank", "joint_first", "score_margin")


def linear_percentile(values: list[float], probability: Fraction) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    low = position.numerator // position.denominator
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return float((1 - weight) * Fraction(ordered[low]) + weight * Fraction(ordered[high]))


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != 512:
        raise ValueError("512 actual baseline rows required")
    result: dict[str, Any] = {
        "games": len(rows),
        "bootstrap": 10_000,
        "rng_seed": 55055,
        "interval": "linear95",
        "interpretation": "EXPLORATORY_FIXED_POLICY",
    }
    means: dict[str, Any] = {}
    for kind in ("f21", "strategic"):
        for table in ("strategic", "experts"):
            selected = [r for r in rows if r["policy"] == kind and r["table"] == table]
            if len(selected) != 128:
                raise ValueError("policy/table incomplete")
            summary: dict[str, Any] = {}
            for metric in METRICS:
                exact = Fraction(sum(int(r[metric]) for r in selected), len(selected))
                ordinary = float(np.mean([r[metric] for r in selected]))
                if abs(float(exact) - ordinary) > 1e-12:
                    raise ValueError("independent Fraction mean differs")
                summary[metric] = {"mean": ordinary, "exact": str(exact)}
            summary["per_seat"] = {
                str(seat): {
                    metric: float(np.mean([r[metric] for r in selected if r["seat"] == seat]))
                    for metric in METRICS
                }
                for seat in range(4)
            }
            means[kind + "/" + table] = summary
    rng = np.random.default_rng(55055)
    draws = rng.integers(0, 32, size=(10_000, 32))
    effects: dict[str, Any] = {}
    for metric in METRICS:
        differences = []
        for table in ("strategic", "experts"):
            paired = []
            for index in range(32):
                selected = [r for r in rows if r["table"] == table and r["seed_index"] == index]
                a = sum(int(r[metric]) for r in selected if r["policy"] == "f21")
                b = sum(int(r[metric]) for r in selected if r["policy"] == "strategic")
                paired.append((a - b) / 4)
            differences.append(np.asarray(paired, dtype=np.float64))
        for name, values in (
            ("strategic", differences[0]),
            ("experts", differences[1]),
            ("equal_tables", (differences[0] + differences[1]) / 2),
        ):
            samples = values[draws].mean(axis=1)
            low, high = np.quantile(samples, [0.025, 0.975], method="linear")
            independent = [
                linear_percentile(samples.tolist(), p) for p in (Fraction(1, 40), Fraction(39, 40))
            ]
            if max(abs(float(low) - independent[0]), abs(float(high) - independent[1])) > 1e-12:
                raise ValueError("independent linear CI differs")
            effects[metric + "/" + name] = {
                "f21_minus_strategic": float(values.mean()),
                "ci95": [float(low), float(high)],
            }
    result.update(
        means=means,
        paired_effects=effects,
        independent_fraction_means=True,
        independent_linear_ci=True,
        seed_blocks=32,
        seats_per_block=4,
        promotion_status="NOT_AUTHORIZED",
    )
    return result
