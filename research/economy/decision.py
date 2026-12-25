"""Predeclared selection and stratified paired inference. Integer gate arithmetic."""

from __future__ import annotations

import json

import numpy as np

from land_ops import ARMS, encode, fetch, pair, read, require, sha
from land_stats import draws

CAND = "TDQFMVW"
EXTRA = {"D": "T", "W": "V"}
DOMAINS = ["DEV", "RANDOM", "HELD", "E6", "MIX"]
SCALE = np.array([12, 1, 1, 1, 3])


def row(g: dict) -> list:
    i = g["spec"]["seat"]
    groups = g["ranking_groups"]
    scores = list(map(int, [g["scores"][str(j)] for j in range(4)]))
    require(sorted(sum(groups, [])) == list(range(4)) and all(groups), "ranking")
    pos = next(j for j, r in enumerate(groups) if i in r)
    return [
        0 if pos else 12 // len(groups[0]),
        int(not pos and len(groups[0]) == 1),
        1 + sum(map(len, groups[:pos])),
        int(i in groups[-1]),
        4 * scores[i] - sum(scores),
    ]


def safe(x: np.ndarray, n: int) -> bool:
    return bool(20 * x[2] <= n and 50 * x[3] <= n)


def select(data: np.ndarray) -> tuple:
    n = len(data)
    totals = dict(zip(ARMS, data.sum(0), strict=True))
    entries = {}
    for a in CAND:
        v = totals[a]
        refs = ["P", "Z"] + ([EXTRA[a]] if a in EXTRA else [])
        score = min(int(v[0] - totals[b][0]) for b in refs)
        ok = score * 100 >= 12 * n and all(safe(v - totals[b], n) for b in refs[:2])
        entries[a] = dict(units=score, eligible=ok, comparisons=refs)
    eligible = [a for a in CAND if entries[a]["eligible"]]
    if not eligible:
        return [], entries
    a = max(eligible, key=lambda a: (entries[a]["units"], -totals[a][2], totals[a][4]))
    return ["P", "Z", a] + ([EXTRA[a]] if a in EXTRA else []), entries


def nominate(locks: dict) -> list:
    from loop import validate

    require(list(locks) == ARMS and json.loads(read("locked.json")) == locks, "locks")
    plans = json.loads(read("schedule.json"))["plans"]["DEV"]
    require(len(plans) == 2048, "DEV")
    data = []
    for i, p in enumerate(plans):
        games = [fetch(f"eval/DEV/{i:04}/{a}") for a in ARMS]
        for g, a in zip(games, ARMS, strict=True):
            validate(g, p, a, locks[a])
        data.append([row(g) for g in games])
    selected, entries = select(np.array(data))
    pair(
        "nomination.json",
        encode(
            dict(
                selected=selected,
                candidates=entries,
                endpoints=locks,
                schedule=sha(read("schedule.json")),
                totals=np.array(data).sum(0).tolist(),
            )
        ),
    )
    return selected


def infer(data: np.ndarray, names: list, domain: str, reps: int = 60000) -> dict:
    n = len(data)
    layer = n // (16 if domain == "RANDOM" else 4)
    seed = 32201 + DOMAINS.index(domain)

    def sample(z):
        return draws(z, seed, reps, layer, True).reshape(reps, len(names), 5)

    totals = data.sum(0)
    sim = sample(data.reshape(n, -1))
    require(np.array_equal(sim[:, :, 0], draws(data[:, :, 0], seed, reps, layer)), "crosscheck")

    def metric(v, x):
        return dict(
            mean=(v / n / SCALE).tolist(),
            ci=(np.quantile(x, [0.025, 0.975], axis=0) / n / SCALE).tolist(),
        )

    out = {a: metric(totals[i], sim[:, i]) for i, a in enumerate(names)}
    out["seats"] = [(data[i::4].mean(0) / SCALE).tolist() for i in range(4)]
    pairs = [(1, 0)]
    if domain == "DEV":
        for i, a in enumerate(names[2:], 2):
            pairs += [(i, j) for j in [0, 1] + ([names.index(EXTRA[a])] if a in EXTRA else [])]
    else:
        pairs += [(2, j) for j in range(len(names)) if j != 2]
    gates = {}
    for i, j in pairs:
        v = totals[i] - totals[j]
        x = sim[:, i] - sim[:, j]
        r = metric(v, x)
        label = names[i] + "-" + names[j]
        out[label] = r
        if domain == "DEV" or i == 1:
            continue
        if domain == "RANDOM":
            q = 0.025 / (len(names) - 1)
            bounds = np.quantile(x[:, 0], [q, 1 - q])
            r["adjusted"] = (bounds / (12 * n)).tolist()
            gates[label] = bool(v[0] * 100 >= 12 * n * (2 if j < 2 else 1) and bounds[0] > 0)
            if j < 2:
                gates["safety" + label] = safe(v, n)
        elif j < 2:
            lo = np.quantile(x[:, 0], 0.05)
            r["lower"] = float(lo / (12 * n))
            gates[label] = bool(lo * 100 >= -12 * n * (3 if domain == "HELD" else 6))
    if domain == "RANDOM":
        for b, chunk in zip("ABCD", np.split(data, 4), strict=True):
            for m in [512, 2048]:
                out[b + str(m)] = (chunk[:m].mean(0) / SCALE).tolist()
                gates[b + str(m)] = bool(chunk[:m, 2, 0].sum() * 5 >= 2 * m * 12)
        gates["overall"] = bool(np.quantile(sim[:, 2, 0], 0.025) * 5 > 2 * n * 12)
    out["gates"] = gates
    return out
