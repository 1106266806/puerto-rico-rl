"""Post-seal direct resampling from verified event totals, independent of decision.py."""

from __future__ import annotations

import json
import math

import numpy as np
import psutil

from land_ops import encode, guard, pair, read, require, sha


def percentile(x: np.ndarray, p: float) -> np.ndarray:
    pos = (len(x) - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return x[lo] + (x[hi] - x[lo]) * (pos - lo)


def inspect() -> None:
    require(
        sha(read("sealed/manifest.json")) == json.loads(read("sealed/complete.json"))["manifest"],
        "seal",
    )
    r = json.loads(read("delivery/results.json"))
    require(r["selected"] == list("PZQ"), "locked")
    scale = np.array([12, 1, 1, 1, 3])
    out: dict = {}
    checks = []
    for seed, (d, n) in enumerate(
        [("DEV", 2048), ("RANDOM", 8192), ("HELD", 4096), ("E6", 1024), ("MIX", 1024)], 32201
    ):
        guard()
        names = "PZTDQFMVW" if d == "DEV" else "PZQ"
        e = r["results"][d]
        rng = np.random.Generator(np.random.PCG64(seed))
        groups = list("ABCD") if d == "RANDOM" else [d]
        length = n // len(groups)
        shape = (60000, len(names), 5)
        seats: list[np.ndarray] = [np.zeros(shape, dtype=np.int32) for _ in range(4)]
        tables = []
        bygroup = {}

        def describe(y, sim):
            v = np.sort(sim, axis=0)
            return dict(
                mean=(y.mean(0) / scale).tolist(),
                ci=[(percentile(v, p) / len(y) / scale).tolist() for p in (0.025, 0.975)],
            )

        for b in groups:
            t = np.concatenate(
                [
                    np.asarray(
                        json.loads(read(f"checks/eval/{b}/{i:04}.json"))["rows"], dtype=np.int16
                    )
                    for i in range(0, length, 32)
                ]
            )
            tables.append(t)
            bybatch: np.ndarray = np.zeros(shape, dtype=np.int32)
            for seat in range(4):
                z = t[seat::4]
                for j in range(0, 60000, 250):
                    idx = rng.integers(0, len(z), size=(250, len(z)))
                    sample = np.take(z, idx, axis=0).sum(axis=1, dtype=np.int32)
                    seats[seat][j : j + 250] += sample
                    bybatch[j : j + 250] += sample
            if d == "RANDOM":
                bygroup[b] = describe(t, bybatch)
                for k in [512, 2048]:
                    checks.append(t[:k, 2, 0].sum() * 5 >= 24 * k)
                    np.testing.assert_allclose(
                        t[:k].mean(0) / scale, e[b + str(k)], atol=1e-12, rtol=0
                    )
        x = np.concatenate(tables)
        total = np.sum(seats, axis=0, dtype=np.int32)
        byseat = [describe(x[i::4], seats[i]) for i in range(4)]
        np.testing.assert_allclose([k["mean"] for k in byseat], e["seats"], rtol=0, atol=1e-12)
        for label, record in e.items():
            if not isinstance(record, dict) or "mean" not in record:
                continue
            parts = label.split("-")
            i = names.index(parts[0])
            v = x[:, i].astype(np.int32)
            y = total[:, i].copy()
            if len(parts) > 1:
                j = names.index(parts[1])
                v -= x[:, j]
                y -= total[:, j]
            z = describe(v, y)
            for key in ("mean", "ci"):
                np.testing.assert_allclose(z[key], record[key], atol=1e-12, rtol=0)
            if d == "RANDOM" and label == "Q":
                checks.append(z["ci"][0][0] > 0.4)
            if label in ("Q-P", "Q-Z") and d != "DEV":
                ordered = np.sort(y[:, 0])
                if d == "RANDOM":
                    ci = [percentile(ordered, p) / (12 * n) for p in (0.0125, 0.9875)]
                    np.testing.assert_allclose(ci, record["adjusted"], atol=1e-12, rtol=0)
                    checks.extend(
                        [
                            z["mean"][0] >= 0.02,
                            ci[0] > 0,
                            z["mean"][2] <= 0.05,
                            z["mean"][3] <= 0.02,
                        ]
                    )
                else:
                    low = percentile(ordered, 0.05) / (12 * n)
                    require(abs(low - record["lower"]) < 1e-12, "retention bound")
                    checks.append(low >= (-0.03 if d == "HELD" else -0.06))
        out[d] = dict(names=names, seats=byseat, batches=bygroup)
        print("replicated", d, flush=True)
    require(len(checks) == 23 and all(checks) == r["passed"], "criteria")
    pair("delivery/recount.json", encode(dict(checks=list(map(bool, checks)), tables=out)))


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    inspect()
