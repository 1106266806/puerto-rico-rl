"""Recompute stratified game bootstrap from seats.csv, with no simulator dependencies."""

from __future__ import annotations

import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"
import numpy as np  # noqa: E402

M = ["Q", "D0", "F0"]
X = ["C10", "E6", "Random", "B10", "E"]
PAIRS = [(1, 0), (2, 0), (1, 2), (0, 3), (1, 3), (2, 3), (0, 1), (0, 2), (2, 1)]
Row = dict[str, Any]


def stats(path: Path, reps: int = 30000, formal: bool = True) -> Row:
    groups: dict[str, list[Row]] = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for v in csv.DictReader(f):
            groups[v["uid"]].append(v)
    strata: dict[tuple[int, tuple[str, ...], int], list[int]] = defaultdict(list)
    vec: list[list[float]] = []
    indices: list[list[int]] = [[] for _ in X]
    seeds = set()
    for uid in sorted(groups):
        a = sorted(groups[uid], key=lambda v: int(v["seat"]))
        g = int(a[0]["group"][1]) - 1
        names = M + [X[g]]
        seats = [v["model"] for v in a]
        assert [int(v["seat"]) for v in a] == list(range(4)) and sorted(seats) == sorted(names)
        assert len({(v["governor"], v["seed"], v["group"]) for v in a}) == 1
        key = (g, tuple(seats), int(a[0]["governor"]))
        assert a[0]["seed"] not in seeds
        seeds.add(a[0]["seed"])
        strata[key].append(len(vec))
        indices[g].append(len(vec))
        a = [a[seats.index(x)] for x in names]
        scores = [(int(v["vp"]), int(v["tie"])) for v in a]
        ranks = [1 + sum(t > s for t in scores) for s in scores]
        share = [float(r == 1) / ranks.count(1) for r in ranks]
        assert abs(sum(share) - 1) < 1e-12
        vals = share + [float(ranks[i] < ranks[j]) for i, j in PAIRS]
        for i, v in enumerate(a):
            pts = [int(v[x]) for x in ("chips", "face", "bonus")]
            assert (
                int(v["rank"]) == ranks[i]
                and abs(float(v["share"]) - share[i]) < 1e-12
                and sum(pts) == scores[i][0]
            )
            vals.extend(
                [
                    float(share[i] == 1),
                    float(0 < share[i] < 1),
                    ranks[i],
                    float(ranks[i] <= 2),
                    float(ranks[i] == max(ranks)),
                    sum(pts),
                    *pts,
                    (4 * sum(pts) - sum(s[0] for s in scores)) / 3,
                ]
            )
        for i, j in PAIRS:
            vals.extend(
                [
                    float(ranks[i] == ranks[j]),
                    float(ranks[i] > ranks[j]),
                    scores[i][0] - scores[j][0],
                ]
            )
        vec.append(vals)
    if formal:
        assert len(strata) == 480 and list(map(len, indices)) == [1024, 512, 512, 512, 512]
        assert all(len(v) in (5, 6, 10, 11) for v in strata.values())
    data = np.array(vec)
    width = 4 + len(PAIRS)
    rng = np.random.Generator(np.random.PCG64(12293071))
    res = np.zeros((reps, 5, width))
    for start in range(0, reps, 1000):
        part = res[start : start + 1000]
        for (g, _, _), ix in sorted(strata.items()):
            n = len(ix)
            counts = rng.multinomial(n, [1 / n] * n, size=len(part))
            part[:, g, :] += counts @ data[ix, :width]
    sizes = np.array(list(map(len, indices)))
    res /= sizes[:, None]
    assert np.allclose(res[:, :, :4].sum(axis=2), 1)
    out: Row = dict(reps=reps, seed=12293071, strata=len(strata), sizes=sizes.tolist())
    point = np.array([data[ix].mean(axis=0) for ix in indices])

    def ci(arr: Any, adj: bool = False) -> list[float]:
        return list(
            map(
                float,
                np.quantile(arr, [1 / 120, 119 / 120] if adj else [0.025, 0.975], method="linear"),
            )
        )

    for g in range(7):
        tag = "G" + str(g + 1) if g < 5 else ["overall", "equal"][g - 5]
        w = np.eye(5)[g] if g < 5 else sizes / sizes.sum() if g == 5 else np.full(5, 0.2)
        v = w @ point
        draws = np.einsum("ijk,j->ik", res, w)
        n = int(sizes[g]) if g < 5 else len(vec)
        names = M + [X[g]] if g < 5 else M
        r: Row = {"models": {}, "pairs": {}, "n": n}
        out[tag] = r
        for i, x in enumerate(names):
            offset = width + 10 * i
            row = dict(
                zip(
                    [
                        "solo_rate",
                        "joint_rate",
                        "rank",
                        "top2",
                        "last",
                        "vp",
                        "chips",
                        "face",
                        "bonus",
                        "margin",
                    ],
                    v[offset : offset + 10],
                    strict=True,
                )
            )
            row.update(share=v[i], ci=ci(draws[:, i]))
            if g != 6:
                row.update(solo=round(v[offset] * n), joint=round(v[offset + 1] * n))
            r["models"][x] = row
        for k, (i, j) in enumerate(PAIRS):
            if j >= len(names):
                continue
            offset = width + 40 + k * 3
            diff = draws[:, i] - draws[:, j]
            row = dict(
                lead=v[4 + k],
                ci=ci(draws[:, 4 + k]),
                tie=v[offset],
                behind=v[offset + 1],
                vp=v[offset + 2],
                diff=v[i] - v[j],
                ci_diff=ci(diff),
            )
            if g != 6:
                row["counts"] = [round(row[x] * n) for x in ("lead", "tie", "behind")]
                assert sum(row["counts"]) == n
            if g == 5 and k < 3:
                row["adjusted"] = ci(diff, True)
                row["passes"] = bool(abs(row["diff"]) >= 0.02 and np.prod(row["adjusted"]) > 0)
            r["pairs"][names[i] + "-" + names[j]] = row
    return out


if __name__ == "__main__":
    print(json.dumps(stats(Path(sys.argv[1])), indent=2))
