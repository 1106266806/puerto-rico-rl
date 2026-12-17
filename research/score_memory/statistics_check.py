"""Three-arm paired bootstrap. All returns use shares, not percent."""

from __future__ import annotations

import numpy as np
from session import MODES


def assess(x: np.ndarray, layer: int, seed: int, reps: int = 60000) -> dict:
    if x.shape[1] != 3 or len(x) % (layer * 4) or not np.isin(x, [0, 3, 4, 6, 12]).all():
        raise ValueError("incomplete")
    rng = np.random.Generator(np.random.PCG64(seed))
    draws: np.ndarray = np.zeros((reps, 3), np.int64)
    for start in range(0, len(x), 4 * layer):
        for seat in range(4):
            block = x[start + seat : start + 4 * layer : 4]
            for i in range(0, reps, 500):
                n = min(500, reps - i)
                ix = rng.integers(layer, size=(n, layer))
                totals = block[ix].sum(1)
                counts = np.bincount(
                    (ix + np.arange(n)[:, None] * layer).ravel(), minlength=n * layer
                ).reshape(n, layer)
                np.testing.assert_array_equal(totals, counts @ block)
                draws[i : i + n] += totals
    result = {}
    for label, v in zip(
        [*MODES, "V-Z", "V-F", "Z-F"],
        np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, 1], [-1, 0, 1], [-1, 1, 0]]),
        strict=True,
    ):
        q = np.quantile((draws @ v) / (12 * len(x)), [0.025, 0.975, 0.0125, 0.9875, 0.05])
        result[label] = dict(
            mean=float((x @ v).mean() / 12),
            ci=q[:2].tolist(),
            adjusted=q[2:4].tolist(),
            lower=float(q[4]),
        )
    return result


def decide(sets: dict) -> dict:
    out: dict = {}
    for k, n, layer, seed in [
        ("main", 8192, 512, 2026121801),
        ("held", 1024, 256, 2026121802),
        ("e6", 512, 128, 2026121803),
    ]:
        x = sets[k]
        if x.shape != (n, 3, 3):
            raise ValueError("expected twelfths, rank and last per arm")
        out[k] = assess(x[:, :, 0].astype(np.int64), layer, seed)
    x = sets["main"]
    tests = dict(
        target=all(
            x[i : i + m, 2, 0].mean() / 12 >= 0.4 for i in range(0, 8192, 2048) for m in (512, 2048)
        ),
        practical=out["main"]["V-Z"]["mean"] >= 0.02,
        positive=all(out["main"][k]["adjusted"][0] > 0 for k in ["V-Z", "V-F"]),
        rank=(x[:, 2, 1] - x[:, 0, 1]).mean() <= 0.05,
        last=(x[:, 2, 2] - x[:, 0, 2]).mean() <= 0.02,
        held=out["held"]["V-F"]["lower"] >= -0.04,
        e6=out["e6"]["V-F"]["lower"] >= -0.06,
    )
    out.update(tests=tests, parent="V" if all(tests.values()) else "F")
    return out
