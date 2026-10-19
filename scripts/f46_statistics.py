"""Integer paired effects and independent multiplicity audit; H is stored once."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import numpy as np


def validate(delta: Any, draws: Any, repeats: Any) -> tuple[Any, Any, Any]:
    x = np.asarray(delta)
    d = np.asarray(draws)
    r = np.asarray(repeats)
    if (
        x.ndim != 3
        or x.shape[0] != 3
        or x.shape[2] != 4
        or x.shape[1] not in (32, 64)
        or not np.issubdtype(x.dtype, np.integer)
        or np.any(np.abs(x) > 6)
    ):
        raise ValueError("delta must be 3 x seed x 4 bounded integers")
    n = x.shape[1]
    if (
        d.shape != (10000, n)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= n))
    ):
        raise ValueError("shared seed draws differ")
    if (
        r.shape != (10000, 3)
        or not np.issubdtype(r.dtype, np.integer)
        or np.any((r < 0) | (r >= 3))
    ):
        raise ValueError("repeat sensitivity draws differ")
    return x.astype(np.int64), d, r


def paired(delta: Any, draws: Any, repeats: Any) -> dict[str, Any]:
    x, d, r = validate(delta, draws, repeats)
    n = x.shape[1]
    a = x.sum(axis=2)
    total = int(a.sum())
    seed = a.sum(axis=0)
    boot = seed[d].sum(axis=1) / (12 * n)
    cross = a[r[:, :, None], d[:, None, :]].sum(axis=(1, 2)) / (12 * n)
    loo = total - seed

    def sign(v: int) -> int:
        return (v > 0) - (v < 0)

    return dict(
        point=total / (12 * n),
        exact_point=dict(numerator=total, denominator=12 * n),
        per_repeat=(a.sum(axis=1) / (4 * n)).tolist(),
        per_seed=(seed / 12).tolist(),
        per_seat=(x.sum(axis=(0, 1)) / (3 * n)).tolist(),
        descriptive_95_ci=np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        cross_repeat_sensitivity_95_ci=np.quantile(cross, [0.025, 0.975], method="linear").tolist(),
        leave_one_seed_out=(loo / (12 * (n - 1))).tolist(),
        loo_sign_flips=sum(sign(total) * sign(int(v)) < 0 for v in loo),
        exact_sign=sign(total),
    )


def independent(delta: Any, draws: Any, repeats: Any) -> dict[str, Any]:
    # Separate scalar extraction and independently constructed occurrence weights.
    raw = np.asarray(delta)
    sd = np.asarray(draws)
    rd = np.asarray(repeats)
    if raw.ndim != 3 or raw.shape[0] != 3 or raw.shape[2] != 4 or raw.shape[1] not in (32, 64):
        raise ValueError("independent shape differs")
    n = raw.shape[1]
    vals = [[[int(raw[i, j, k]) for k in range(4)] for j in range(n)] for i in range(3)]
    if any(
        raw[i, j, k] != vals[i][j][k] or abs(vals[i][j][k]) > 6
        for i in range(3)
        for j in range(n)
        for k in range(4)
    ):
        raise ValueError("independent integer extraction differs")
    weights = np.zeros((10000, n), dtype=np.int64)
    rw = np.zeros((10000, 3), dtype=np.int64)
    if sd.shape != (10000, n) or rd.shape != (10000, 3):
        raise ValueError("independent draw shape differs")
    for b in range(10000):
        for j in sd[b]:
            if type(j.item()) is not int or not 0 <= int(j) < n:
                raise ValueError("independent seed draw differs")
            weights[b, int(j)] += 1
        for i in rd[b]:
            if type(i.item()) is not int or not 0 <= int(i) < 3:
                raise ValueError("independent repeat draw differs")
            rw[b, int(i)] += 1
    a = np.array([[sum(v) for v in rep] for rep in vals], dtype=np.int64)
    per_rep = weights @ a.T
    boot = per_rep.sum(axis=1) / (12 * n)
    cross = (per_rep * rw).sum(axis=1) / (12 * n)
    totals = [sum(sum(v) for v in rep) for rep in vals]
    total = sum(totals)
    seed = [sum(sum(vals[i][j]) for i in range(3)) for j in range(n)]
    remaining = [total - v for v in seed]
    return dict(
        point=float(Fraction(total, 12 * n)),
        exact_point=dict(numerator=total, denominator=12 * n),
        per_repeat=[float(Fraction(v, 4 * n)) for v in totals],
        per_seed=[float(Fraction(v, 12)) for v in seed],
        per_seat=[
            float(Fraction(sum(vals[i][j][k] for i in range(3) for j in range(n)), 3 * n))
            for k in range(4)
        ],
        descriptive_95_ci=np.quantile(boot, [0.025, 0.975], method="linear").tolist(),
        cross_repeat_sensitivity_95_ci=np.quantile(cross, [0.025, 0.975], method="linear").tolist(),
        leave_one_seed_out=[float(Fraction(v, 12 * (n - 1))) for v in remaining],
        loo_sign_flips=sum((total > 0 and v < 0) or (total < 0 and v > 0) for v in remaining),
        exact_sign=1 if total > 0 else -1 if total < 0 else 0,
    )


def compare(expected: Any, actual: Any, path: str = "root") -> dict[str, Any]:
    errors = []
    maximum = 0.0
    checked = 0

    def visit(e: Any, a: Any, p: str) -> None:
        nonlocal maximum, checked
        if isinstance(e, dict):
            if not isinstance(a, dict) or set(e) != set(a):
                raise ValueError(
                    f"{p}: expected keys {list(e)}, "
                    f"actual {list(a) if isinstance(a, dict) else a!r}, error=structure"
                )
            for k in e:
                visit(e[k], a[k], f"{p}.{k}")
        elif isinstance(e, list):
            if not isinstance(a, list) or len(e) != len(a):
                raise ValueError(
                    f"{p}: expected length {len(e)}, "
                    f"actual {len(a) if isinstance(a, list) else a!r}, error=structure"
                )
            for i, (v, w) in enumerate(zip(e, a, strict=True)):
                visit(v, w, f"{p}[{i}]")
        elif type(e) in (int, bool):
            checked += 1
            if type(a) is not type(e) or a != e:
                errors.append(
                    f"{p}: expected={e!r}, actual={a!r}, "
                    f"error={a - e if type(a) in (int, float, bool) else 'type'}"
                )
        elif isinstance(e, float):
            checked += 1
            error = abs(e - a) if type(a) in (int, float) else float("inf")
            maximum = max(maximum, error)
            if not np.isfinite(error) or error > 1e-12:
                errors.append(f"{p}: expected={e!r}, actual={a!r}, error={error!r}")
        elif e != a:
            errors.append(f"{p}: expected={e!r}, actual={a!r}, error=value")

    visit(expected, actual, path)
    if errors:
        raise ValueError("\n".join(errors[:40]))
    return dict(status="PASS", values_checked=checked, max_absolute_error=maximum)
