"""Rebuild estimates directly from terminal rankings, ignoring cached proof metrics."""

from __future__ import annotations

import json
import sys

import numpy as np

from land_ops import encode, fetch, guard, pair, read, require, sha
from scale_resume import union


def run(scale: bool) -> None:
    result = json.loads(read("analysis/result.json"))
    arms = ["N0", "A6", "C6", "B6", "A10", "C10", "B10"] if scale else ["N0", "A", "C", "B"]
    rng0 = 2026121811 if scale else 2026121711
    proof = {}
    for label, blocks, size, seed in (
        ("main", "ABCD", 2048, rng0),
        ("held", ["HELD"], 1024, rng0 + 1),
        ("e6", ["E6"], 512, rng0 + 2),
    ):
        rows = []
        for b in blocks:
            for i in range(size):
                if i % 128 == 0:
                    guard()
                scores = []
                for a in arms:
                    k = f"eval/{b}/{i:04}/{a}"
                    g = fetch(k) if scale else union(k)
                    groups = g["ranking_groups"]
                    seat = i % 4
                    rank = next(t for t, r in enumerate(groups) if seat in r)
                    scores.append(
                        (
                            12 // len(groups[0]) if not rank else 0,
                            1 + sum(map(len, groups[:rank])),
                            int(seat in groups[-1]),
                            int(not rank and len(groups[0]) == 1),
                        )
                    )
                rows.append(scores)
        x = np.array(rows, dtype=np.int64)
        summary = result[label]["summary"]
        for a, data in zip(arms, x.transpose(1, 0, 2), strict=True):
            for k, mean in zip(
                ["share", "rank", "last", "solo"], data.mean(0) / [12, 1, 1, 1], strict=True
            ):
                require(abs(mean - summary[a]["overall"][k]) < 1e-13, k)
            if label == "main":
                for j, b in enumerate(blocks):
                    for field, n in (("subset", 512), ("summary", 2048)):
                        require(
                            abs(
                                result[label][field][a][b]["share"]
                                - data[j * size : j * size + n, 0].sum() / (12 * n)
                            )
                            < 1e-13,
                            "batch",
                        )
        z = x[:, :, 0]
        rng = np.random.Generator(np.random.PCG64(seed))
        v: np.ndarray = np.zeros((60000, len(arms)), dtype=np.int64)
        for block in z.reshape(-1, size // 4, 4, len(arms)):
            for layer in block.transpose(1, 0, 2):
                for j in range(0, 60000, 500):
                    idx = rng.integers(len(layer), size=(500, len(layer)))
                    v[j : j + 500] += layer[idx].sum(axis=1)

        def compare(x: np.ndarray) -> dict:
            m = dict(zip(arms, x.T, strict=True))
            if scale:
                n, a, c, b, u, v, w = x.T
                items = [
                    u - a,
                    v - c,
                    w - b,
                    v - u,
                    w - v,
                    w - u,
                    (v - u) - (c - a),
                    (w - v) - (b - c),
                    (w - u) - (b - a),
                    u - n,
                    v - n,
                    w - n,
                ]
                m.update(
                    zip(
                        "A10-A6 C10-C6 B10-B6 C10-A10 B10-C10 B10-A10 "
                        "GC-GA GB-GC GB-GA A10-N0 C10-N0 B10-N0".split(),
                        items,
                        strict=True,
                    )
                )
            else:
                n, a, c, b = x.T
                m.update(
                    zip(
                        "B-A B-C B-N0 C-A A-N0".split(),
                        [b - a, b - c, b - n, c - a, a - n],
                        strict=True,
                    )
                )
            return m

        points = compare(z)
        tail = 1 / (480 if scale else 120)
        for name, col in compare(v).items():
            ref = result[label]["estimates"][name]
            q = np.quantile(col, [0.025, 0.975, tail, 1 - tail, 0.05]) / (12 * len(z))
            np.testing.assert_allclose(
                q, [*ref["ci"], *ref["adjusted"], ref["lower"]], atol=1e-13, rtol=0
            )
            require(abs(ref["mean"] - points[name].sum() / (12 * len(z))) < 1e-13, "point")
        proof[label] = len(rows)
        print(label, len(rows), flush=True)
    pair(
        "analysis/independent.json",
        encode(dict(counts=proof, result=sha(read("analysis/result.json")), reps=60000)),
    )


if __name__ == "__main__":
    run(sys.argv[1] == "scale")
