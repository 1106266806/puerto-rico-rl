from collections import defaultdict
from statistics import mean

import numpy as np
from review import curves, export, review

from land_ops import DIRS, get, guard, psutil, require, save


def bootstrap(x, n=20000):
    # Dimensions: training stream, absolute seat, paired opening, arm/table.
    require(x.shape == (3, 4, 64, 6), "matrix")
    rng = np.random.default_rng(27201)
    distributions = []
    for i in range(0, n, 100):
        seeds = rng.integers(3, size=(100, 3, 1, 1))
        idx = rng.integers(64, size=(100, 3, 4, 64))
        draws = x[seeds, np.arange(4)[None, None, :, None], idx]
        distributions.append(draws.mean(axis=(1, 2, 3)))
        if not i:
            for z in range(5):
                sums = np.zeros(6)
                for j in range(3):
                    for s in range(4):
                        counts = np.bincount(idx[z, j, s], minlength=64)
                        sums += counts @ x[seeds[z, j, 0, 0], s]
                np.testing.assert_allclose(sums / 768, distributions[0][z], atol=1e-12)
    return np.concatenate(distributions)


def effects(m):
    oq, oc, gq, gc, sq, sc = m.T
    return dict(
        Q=sq - gq,
        C=sc - gc,
        difference=(sq - gq) - (sc - gc),
        GQ=gq - oq,
        GC=gc - oc,
        SQ=sq - oq,
        SC=sc - oc,
    )


def stats(rows):
    require(len({r["opening"] for r in rows}) == 768 and len(rows) == 4608, "size")
    x = np.full((3, 4, 64, 6), np.nan)
    by: dict[tuple, dict] = defaultdict(dict)
    for r in rows:
        i = r["seed"] - 1
        s = r["seat"]
        k = r["index"] // 4
        a = r["model"] + r["table"]
        x[i, s, k, ["OQ", "OC", "GQ", "GC", "SQ", "SC"].index(a)] = r["share"]
        by[i, r["opening"]][a] = r["share"]
    require(np.isfinite(x).all(), "missing")
    point = effects(x.mean((1, 2)))
    boot = effects(bootstrap(x))
    results = {}
    for name, y in point.items():

        def calc(v, name=name):
            if name == "difference":
                return v["SQ"] + v["GC"] - v["SC"] - v["GQ"]
            if len(name) == 1:
                return v["S" + name] - v["G" + name]
            return v[name] - v["O" + name[-1]]

        manual = [mean(calc(v) for (j, _), v in by.items() if j == i) for i in range(3)]
        np.testing.assert_allclose(y, manual, atol=1e-12)
        results[name] = dict(
            seeds=y.tolist(),
            mean=float(y.mean()),
            ci=np.quantile(boot[name], [0.025, 0.975]).tolist(),
        )
    summary = []
    behavior = []
    for a in "OGS":
        for b in "QC":
            subset = [r for r in rows if r["model"] == a and r["table"] == b]
            for j in range(4):
                z = [r for r in subset if not j or r["seed"] == j]
                summary.append(
                    dict(
                        model=a,
                        table=b,
                        seed=j,
                        n=len(z),
                        **{
                            k: mean(r[k] for r in z)
                            for k in [
                                "share",
                                "rank",
                                "last",
                                "vp",
                                "margin",
                                "chips",
                                "building",
                                "bonus",
                            ]
                        },
                    )
                )
            for status in ["all", "first", "other"]:
                z = [
                    r for r in subset if status == "all" or (r["share"] > 0) == (status == "first")
                ]
                fields = set().union(*(r.keys() for r in z)) - set(
                    "seed opening index seat model table weight hash end_phase".split()
                )
                behavior.append(
                    dict(
                        model=a,
                        table=b,
                        status=status,
                        n=len(z),
                        **{k: sum(r.get(k, 0) for r in z) for k in sorted(fields)},
                    )
                )
    export("games", rows)
    export("summary", summary)
    export("behavior", behavior)
    save("delivery/results.json", results)
    return results


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    curves()
    rows = []
    for j in range(1, 4):
        for t in range(64):
            guard()
            key = f"audit/{j}/{t}.json"
            if not (DIRS[0] / key).exists():
                save(key, review("eval", j, t))
            rows.extend(get(key))
        print("reviewed", j, flush=True)
    print(stats(rows), flush=True)
