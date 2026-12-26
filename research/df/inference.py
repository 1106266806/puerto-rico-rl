"""Panel-stratified paired inference. Independent reconstruction via direct gathers."""

from __future__ import annotations

import json

import numpy as np

from land_ops import ARMS, FIX, encode, guard, pair, read, require, sha

DOMAINS = {"RANDOM": 8192, "HELD": 4096, "E6": 1024, "MIX": 1024}
SCALE = np.array([12, 1, 1, 1, 3])
PRIMARY = ("DP", "DZ", "DT", "FP", "FZ")
OTHER = ("ZP", "TZ", "DF")


def integer_row(g: dict) -> list:
    groups = g["ranking_groups"]
    i = g["spec"]["seat"]
    scores = g["scores"]
    require(sorted(sum(groups, [])) == list(range(4)) and all(groups), "rank")
    return [
        12 // len(groups[0]) if i in groups[0] else 0,
        int(groups[0] == [i]),
        1 + sum(len(group) for group in groups[: next(j for j, u in enumerate(groups) if i in u)]),
        int(i in groups[-1]),
        4 * scores[str(i)] - sum(scores.values()),
    ]


def matrix(panel: str, d: str) -> np.ndarray:
    rows = []
    for b in "ABCD" if d == "RANDOM" else [d]:
        for i in range(0, 2048 if d == "RANDOM" else DOMAINS[d], 6):
            rows.extend(json.loads(read(f"checks/eval/{panel}/{b}/{i:04}.json"))["rows"])
    return np.asarray(rows, dtype=np.int32)


def draw(x: np.ndarray, seed: int, layers: int, direct: bool, reps: int) -> tuple:
    rng = np.random.Generator(np.random.PCG64(seed))
    width = len(x) // layers
    partial = []
    first = []
    for group in np.split(x, layers // 4):
        for i in range(4):
            values = group[i::4].reshape(width, -1)
            out = np.empty((reps, values.shape[1]), np.int32)
            for j in range(0, reps, 250):
                k = min(reps - j, 250)
                indices = rng.integers(width, size=(k, width))
                if not j:
                    first.append(sha(indices.tobytes()))
                if direct:
                    out[j : j + k] = np.take(values, indices, axis=0).sum(1, dtype=np.int32)
                else:
                    counts = np.bincount(
                        (indices + width * np.arange(k)[:, None]).ravel(), minlength=k * width
                    ).reshape(k, width)
                    out[j : j + k] = counts @ values
            partial.append(out.reshape(reps, x.shape[1], 5))
    return partial, first


def paired(x: np.ndarray, panel: str, lhs: str, rhs: str) -> np.ndarray:
    names = FIX if panel == "FIX" else ARMS

    def col(a, j):
        return x[:, names.index(a + j if a != "P" else a)]

    return np.stack([col(lhs, j) - col(rhs, j) for j in ("0" if panel == "FIX" else "12")], axis=1)


def main_gate(m: float, lo: float, directions: list, threshold: int) -> bool:
    return bool(m >= threshold / 100 and lo > 0 and min(directions) > 0)


def infer(panel: str, d: str, x: np.ndarray, direct: bool = False, reps: int = 60000) -> dict:
    names = FIX if panel == "FIX" else ARMS
    n = DOMAINS[d]
    require(x.shape == (n, len(names), 5), "paired shape")
    seed = (3250101 if panel == "FIX" else 3250201) + list(DOMAINS).index(d)
    layers = 16 if d == "RANDOM" else 4
    parts, hashes = draw(x, seed, layers, direct, reps)
    y = sum(parts)

    def q(data, p):
        if not direct:
            return np.quantile(data, p, axis=0)
        z = np.sort(data, axis=0)
        pos = p * (reps - 1)
        k = int(pos)
        return z[k] + (pos - k) * (z[k + 1] - z[k])

    def stats(t, s):
        return dict(
            mean=(t.sum(0) / len(t) / SCALE).tolist(),
            ci=[(q(s, p) / len(t) / SCALE).tolist() for p in (0.025, 0.975)],
        )

    rows = {a: stats(x[:, i], y[:, i]) for i, a in enumerate(names)}
    details = {f"seat{i}": stats(x[i::4], sum(parts[i::4])) for i in range(4)}
    if layers == 16:
        for j, z in enumerate(np.split(x, 4)):
            details["ABCD"[j]] = stats(z, sum(parts[4 * j : 4 * j + 4]))
            details["ABCD"[j] + "512"] = (z[:512].mean(0) / SCALE).tolist()
    checks: dict = {"D": {}, "F": {}}
    for ab in PRIMARY + OTHER:
        a, b = ab[0], ab[1]
        v = paired(x, panel, a, b)
        s = paired(y, panel, a, b)
        if direct:

            def pooled(arr, a=a, b=b):
                def m(label):
                    return arr[:, [i for i, k in enumerate(names) if k[0] == label]].mean(1)

                return m(a) - m(b)

            val, sim = pooled(x), pooled(y)
        else:
            val, sim = v.mean(1), s.mean(1)
        result = stats(val, sim)
        rows[ab] = result
        result["streams"] = [stats(v[:, i], s[:, i]) for i in range(v.shape[1])]
        if d == "RANDOM" and ab in PRIMARY:
            ci = [float(q(sim[:, 0], p) / (12 * n)) for p in (0.0025, 0.9975)]
            result["adjusted"] = ci
            target = 1 if ab == "DT" else 2
            directions = [r["mean"][0] for r in result["streams"]]
            checks[a][ab] = (
                main_gate(result["mean"][0], ci[0], directions, target)
                if not direct
                else bool(
                    100 * val[:, 0].sum() >= 12 * n * target
                    and ci[0] > 0
                    and all(v[:, :, 0].sum(0) > 0)
                )
            )
    for i, a in enumerate(names):
        if a[0] not in "DF":
            continue
        gate = checks[a[0]]
        if d == "RANDOM":
            gate[a + " overall"] = bool(q(y[:, i, 0], 0.025) * 5 > 24 * n)
            for b, z in zip("ABCD", np.split(x, 4), strict=True):
                for length in (512, 2048):
                    gate[a + b + str(length)] = bool(z[:length, i, 0].sum() * 5 >= 24 * length)
        for baseline in ("P", "Z" + a[-1]):
            j = names.index(baseline)
            k = a + "-" + baseline
            delta = x[:, i] - x[:, j]
            samples = y[:, i] - y[:, j]
            rows[k] = stats(delta, samples)
            if d == "RANDOM":
                gate[k + " rank"] = bool(delta[:, 2].sum() * 20 <= n)
                gate[k + " last"] = bool(delta[:, 3].sum() * 50 <= n)
            else:
                bound = float(q(samples[:, 0], 0.05) / (12 * n))
                rows[k]["lower"] = bound
                gate[k] = bool(bound >= (-0.03 if d == "HELD" else -0.06))
    if direct:
        for label in names:
            if label[0] not in ("D", "F"):
                continue
            unit = checks[label[0]]
            z = names.index(label)
            if d == "RANDOM":
                unit[label + " overall"] = rows[label]["ci"][0][0] > 0.4
                for b in "ABCD":
                    for sz in ("512", "2048"):
                        vals = details[b + "512"] if sz == "512" else details[b]["mean"]
                        unit[label + b + sz] = vals[z][0] >= 0.4
            for ref in ("P", "Z" + label[1]):
                tag = label + "-" + ref
                if d == "RANDOM":
                    unit[tag + " rank"] = rows[tag]["mean"][2] <= 0.05
                    unit[tag + " last"] = rows[tag]["mean"][3] <= 0.02
                else:
                    unit[tag] = rows[tag]["lower"] >= dict(HELD=-0.03, MIX=-0.06, E6=-0.06)[d]
    return dict(seed=seed, indices=hashes, rows=rows, checks=checks, details=details)


def analyze() -> None:
    require(
        sha(read("sealed/manifest.json")) == json.loads(read("sealed/complete.json"))["manifest"],
        "seal",
    )
    for panel in ("FIX", "REP"):
        passed = {"D": True, "F": True}
        for d in DOMAINS:
            guard()
            x = matrix(panel, d)
            one = infer(panel, d, x)
            two = infer(panel, d, x, True)

            def compare(u, v):
                if isinstance(u, dict):
                    require(u.keys() == v.keys(), "fields")
                    for k in u:
                        compare(u[k], v[k])
                elif isinstance(u, list):
                    require(len(u) == len(v), "len")
                    for z, w in zip(u, v, strict=True):
                        compare(z, w)
                elif isinstance(u, float):
                    require(abs(u - v) < 1e-12, "precision")
                else:
                    require(u == v, "audit")

            compare(one, two)
            for a in passed:
                passed[a] &= all(one["checks"][a].values())
            pair(f"delivery/{panel}/{d}.json", encode(one))
            print(panel, d, "replicated", flush=True)
        pair(f"delivery/{panel}/verdict.json", encode(passed))


if __name__ == "__main__":
    analyze()
