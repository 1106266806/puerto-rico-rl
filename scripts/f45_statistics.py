"""Exact integer signs; division is restricted to exported descriptive values."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import numpy as np

MODELS = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
TABLES = ("X01", "D01")


def validate(delta: Any, draws: Any) -> tuple[Any, Any]:
    x, d = np.asarray(delta), np.asarray(draws)
    if (
        x.shape != (3, 2, 64, 4)
        or not np.isfinite(x).all()
        or not np.equal(x, np.trunc(x)).all()
        or np.any(np.abs(x) > 3)
    ):
        raise ValueError("delta must contain bounded exact integer outcomes")
    if (
        d.shape != (10000, 64)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= 64))
    ):
        raise ValueError("invalid shared draws")
    return x.astype(np.int64), d


def paired_summary(delta: Any, draws: Any) -> dict[str, Any]:
    x, d = validate(delta, draws)
    seat_sums = x.sum(axis=-1)
    # All rows use denominator 12, so fixed-endpoint and table subtraction stay exact.
    numerators = np.concatenate([seat_sums * 3, seat_sums.sum(axis=0, keepdims=True)])

    def describe(n: Any) -> dict[str, Any]:
        total = n.sum(axis=-1)
        left = total[..., None] - n
        point = total / (12 * 64)
        loo = left / (12 * 63)
        boot = np.take(n, d, axis=-1).sum(axis=-1) / (12 * 64)
        flips = (((total[..., None] > 0) & (left < 0)) | ((total[..., None] < 0) & (left > 0))).sum(
            axis=-1
        )
        return dict(
            point=point.tolist(),
            descriptive_95_ci=np.quantile(boot, [0.025, 0.975], axis=-1, method="linear").tolist(),
            per_seed=(n / 12).tolist(),
            leave_one_seed_out=loo.tolist(),
            loo_min=loo.min(axis=-1).tolist(),
            loo_max=loo.max(axis=-1).tolist(),
            loo_sign_flips=flips.tolist(),
        )

    return dict(
        endpoint_order=[*MODELS[1:], "FIXED_C_MEAN"],
        tables=list(TABLES),
        table_results=describe(numerators),
        D01_minus_X01=describe(numerators[:, 1] - numerators[:, 0]),
        per_seat=(x.sum(axis=2) / 64).tolist(),
    )


def independent_summary(delta: Any, draws: Any) -> dict[str, Any]:
    # Independent scalar extraction, Fraction averaging and multiplicity-weighted bootstrap.
    a = np.asarray(delta)
    d = np.asarray(draws)
    if (
        a.shape != (3, 2, 64, 4)
        or not np.isfinite(a).all()
        or any(float(v) != int(v) or abs(int(v)) > 3 for v in a.flat)
    ):
        raise ValueError("invalid independent integer outcomes")
    if (
        d.shape != (10000, 64)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= 64))
    ):
        raise ValueError("invalid independent draws")
    weights = np.zeros((10000, 64), dtype=np.int64)
    for i, row in enumerate(d):
        for seed in row:
            weights[i, int(seed)] += 1
    values = [
        [[Fraction(sum(int(v) for v in a[m, t, s]), 4) for s in range(64)] for t in range(2)]
        for m in range(3)
    ]
    values.append(
        [
            [sum((values[m][t][s] for m in range(3)), Fraction()) / 3 for s in range(64)]
            for t in range(2)
        ]
    )

    def describe(rows: Any) -> dict[str, Any]:
        shape = np.asarray(rows, dtype=object).shape[:-1]
        flat = np.asarray(rows, dtype=object).reshape(-1, 64)
        ps = []
        cis = []
        loos = []
        flips = []
        for row in flat:
            xs = list(row)
            total = sum(xs, Fraction())
            point = total / 64
            den = math.lcm(*(v.denominator for v in xs))
            nums = np.asarray([v.numerator * (den // v.denominator) for v in xs], dtype=np.int64)
            boot = sorted(int(v) for v in weights @ nums)

            def quantile(q: Fraction, boot: list[int] = boot, den: int = den) -> float:
                position = 9999 * q
                lo = position.numerator // position.denominator
                hi = -(-position.numerator // position.denominator)
                return float(
                    (Fraction(boot[lo]) + (boot[hi] - boot[lo]) * (position - lo)) / (den * 64)
                )

            left = [
                sum((v for j, v in enumerate(xs) if j != i), Fraction()) / 63 for i in range(64)
            ]
            ps.append(float(point))
            cis.append([quantile(Fraction(1, 40)), quantile(Fraction(39, 40))])
            loos.append([float(v) for v in left])
            flips.append(sum((point > 0 and v < 0) or (point < 0 and v > 0) for v in left))
        looa = np.asarray(loos).reshape(*shape, 64)
        return dict(
            point=np.asarray(ps).reshape(shape).tolist(),
            descriptive_95_ci=np.asarray(cis).T.reshape(2, *shape).tolist(),
            per_seed=np.asarray(rows, dtype=float).tolist(),
            leave_one_seed_out=looa.tolist(),
            loo_min=looa.min(axis=-1).tolist(),
            loo_max=looa.max(axis=-1).tolist(),
            loo_sign_flips=np.asarray(flips).reshape(shape).tolist(),
        )

    diff = [[row[1][s] - row[0][s] for s in range(64)] for row in values]
    seats = [
        [
            [float(Fraction(sum(int(a[m, t, s, f]) for s in range(64)), 64)) for f in range(4)]
            for t in range(2)
        ]
        for m in range(3)
    ]
    return dict(
        endpoint_order=[*MODELS[1:], "FIXED_C_MEAN"],
        tables=list(TABLES),
        table_results=describe(values),
        D01_minus_X01=describe(diff),
        per_seat=seats,
    )


def compare(
    expected: Any, actual: Any, path: str = "$", tolerance: float = 1e-12
) -> dict[str, Any]:
    count = 0
    maximum = 0.0

    def fail(e: Any, a: Any, p: str, error: Any = None) -> None:
        raise ValueError(f"{p}: expected={e!r}; actual={a!r}; absolute_error={error!r}")

    def walk(e: Any, a: Any, p: str) -> None:
        nonlocal count, maximum
        if isinstance(e, dict):
            if not isinstance(a, dict) or e.keys() != a.keys():
                fail(list(e), list(a) if isinstance(a, dict) else a, p)
            for k in e:
                walk(e[k], a[k], p + "." + k)
        elif isinstance(e, list):
            if not isinstance(a, list) or len(e) != len(a):
                fail(len(e), len(a) if isinstance(a, list) else a, p)
            for i, (u, v) in enumerate(zip(e, a, strict=True)):
                walk(u, v, f"{p}[{i}]")
        elif type(e) is int:
            count += 1
            if type(a) is not int or e != a:
                fail(e, a, p, abs(e - a) if isinstance(a, (int, float)) else None)
        elif type(e) is float:
            count += 1
            if type(a) not in (int, float) or not math.isfinite(a):
                fail(e, a, p)
            error = abs(e - a)
            maximum = max(maximum, error)
            if error > tolerance:
                fail(e, a, p, error)
        elif e != a:
            fail(e, a, p)

    walk(expected, actual, path)
    return dict(values_checked=count, maximum_absolute_error=maximum)
