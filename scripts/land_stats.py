"""Whole scenario stratified bootstrap, integer twelfths, protocol 312."""

from __future__ import annotations

from typing import Any

import numpy as np

from land_ops import ARMS, require


def draws(
    x: np.ndarray, seed: int, reps: int = 60000, layer: int = 512, independent: bool = False
) -> np.ndarray:
    rng = np.random.Generator(np.random.PCG64(seed))
    total: Any = np.zeros((reps, x.shape[1]), np.int64)
    for start in range(0, len(x), layer * 4):
        for seat in range(4):
            values = x[start + seat : start + 4 * layer : 4]
            require(len(values) == layer, "layer")
            for j in range(0, reps, 1000):
                n = min(1000, reps - j)
                idx = rng.integers(layer, size=(n, layer))
                if independent:
                    counts = np.bincount(
                        (idx + layer * np.arange(n)[:, None]).ravel(), minlength=n * layer
                    ).reshape(n, layer)
                    total[j : j + n] += counts @ values
                else:
                    for k in range(x.shape[1]):
                        total[j : j + n, k] += values[:, k][idx].sum(1)
    return total


def estimates(x: np.ndarray, seed: int, layer: int, reps: int = 60000) -> dict:
    v = draws(x, seed, reps, layer)
    require(np.array_equal(v, draws(x, seed, reps, layer, True)), "bootstrap")

    def metric(a: np.ndarray, b: np.ndarray) -> dict:
        q = np.quantile(
            b / [12 * len(x)], [0.025, 0.975, 1 / 120, 119 / 120, 0.05], method="linear"
        )
        return dict(
            mean=float(a.mean() / 12),
            ci=q[:2].tolist(),
            adjusted=q[2:4].tolist(),
            lower=float(q[4]),
        )

    out = {arm: metric(x[:, i], v[:, i]) for i, arm in enumerate(ARMS)}
    for i, j in [(3, 1), (3, 2), (3, 0), (2, 1), (1, 0)]:
        out[ARMS[i] + "-" + ARMS[j]] = metric(x[:, i] - x[:, j], v[:, i] - v[:, j])
    return out


def check_synthetic() -> None:
    x: np.ndarray = np.arange(64, dtype=np.int64).reshape(16, 4) % 13
    v = estimates(x, 71, 2, 200)
    r = np.random.default_rng(71)
    y = np.zeros(200)
    for i in (0, 8):
        for s in range(4):
            for j, t in enumerate(r.integers(2, size=(200, 2))):
                for u in t:
                    y[j] += int(x[i + s + 4 * u, 3]) - int(x[i + s + 4 * u, 1])
    np.testing.assert_allclose(
        np.percentile(y / 192, [100 / 120, 11900 / 120]), v["B-A"]["adjusted"]
    )
    same = np.tile(np.arange(16)[:, None] % 13, (1, 4))
    require(estimates(same, 1, 4, 125)["B-A"]["ci"] == [0.0, 0.0], "pairing")
