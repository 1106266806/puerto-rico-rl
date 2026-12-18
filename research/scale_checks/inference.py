"""Full-domain paired estimates with duplicate independent integer reduction."""

from __future__ import annotations

import gzip
import json
import sys
from collections import defaultdict
from typing import Any

import numpy as np
from research.land_audit.report import mechanism, summary, units

from land_ops import ARMS, encode, guard, pair, read, require, sha
from land_stats import draws, estimates
from scale_source import OLD, source

NAMES = ["N0", "A6", "C6", "B6", "A10", "C10", "B10"]
GA = "A10-A6"
GC = "C10-C6"
GB = "B10-B6"
CONTRASTS = [
    GA,
    GC,
    GB,
    "C10-A10",
    "B10-C10",
    "B10-A10",
    "GC-GA",
    "GB-GC",
    "GB-GA",
    "A10-N0",
    "C10-N0",
    "B10-N0",
]


def contrasts(x: Any) -> dict:
    result = dict(zip(NAMES, x.T, strict=True))
    for label in CONTRASTS:
        left, right = label.split("-")
        result[label] = result[globals().get(left, left)] - result[globals().get(right, right)]
    return result


def verdict(point: float, lo: float, hi: float) -> str:
    if hi < 0:
        return "regression"
    if lo > 0:
        return "practical" if point >= 0.02 else "positive_small"
    if hi < 0.02:
        return "below_target"
    return "uncertain"


def scale_estimates(x: Any, seed: int, layer: int, reps: int = 60000) -> dict:
    totals = draws(x, seed, reps, layer)
    require(np.array_equal(totals, draws(x, seed, reps, layer, True)), "resampling")
    base = contrasts(x)
    samples = contrasts(totals)
    result = {}
    for k, vec in base.items():
        point = float(vec.sum() / (12 * len(x)))
        q = np.quantile(
            samples[k] / (12 * len(x)), [0.025, 0.975, 1 / 480, 479 / 480, 0.05], method="linear"
        )
        d = dict(mean=point, ci=q[:2].tolist(), adjusted=q[2:4].tolist(), lower=float(q[4]))
        if k in CONTRASTS:
            d["status"] = verdict(point, q[2], q[3])
        result[k] = d
    return result


def decisions(groups: list) -> dict:
    tab: dict = defaultdict(lambda: [0, 0, 0.0])
    for group in groups:
        for a in ["B6", "B10", "C6", "C10"]:
            for d in group[a]["diagnosis"]:
                k = d["kind"]
                kind = {
                    "choose_role": "role",
                    "choose_plantation_or_quarry": "land",
                    "hacienda_option": "hacienda",
                    "choose_building_or_pass": "build",
                }.get(k, "other")
                u = d["remaining"]
                bins = (
                    "all",
                    kind,
                    "discard" if d["discard"] else "empty",
                    "u0" if not u else "u1-5" if u <= 5 else "u6-15" if u <= 15 else "u16+",
                )
                for label, v in d["contrast"].items():
                    for b in bins:
                        row = tab[f"{a}/{label}/{b}"]
                        row[0] += 1
                        row[1] += v["changed"]
                        row[2] += v["tv"]
    return {k: dict(n=n, changed=c, rate=c / n, tv=tv / n) for k, (n, c, tv) in tab.items()}


def load(blocks: list, n: int, arms: list, scale: bool) -> list:
    groups = []
    for b in blocks:
        for i in range(0, n, 8):
            guard()
            data = json.loads(gzip.decompress(read(f"proof/{b}/{i:04}.gz")))
            require(len(data["groups"]) == 8, "block")
            for j, g in enumerate(data["groups"]):
                require(set(g) == set(arms), "arms")
                for a in arms:
                    ref = f"eval/{b}/{i + j:04}/{a}.ref"
                    raw = source(ref) if not scale and (OLD[0] / ref).exists() else read(ref)
                    require(
                        sha(raw) == g[a]["ref"]
                        and g[a]["spec"]["index"] == i + j
                        and g[a]["spec"]["seat"] == (i + j) % 4,
                        "index",
                    )
                groups.append(g)
    return groups


def gates(results: dict, a: str) -> dict:
    r = results["main"]
    own = r["summary"][a]["overall"]
    parent = r["summary"]["N0"]["overall"]
    return dict(
        target=all(r[k][a][b]["share"] >= 0.4 for k in ("summary", "subset") for b in "ABCD"),
        rank=own["rank"] - parent["rank"] <= 0.05,
        last=own["last"] - parent["last"] <= 0.02,
        held=results["held"]["estimates"][a + "-N0"]["lower"] >= -0.04,
        e6=results["e6"]["estimates"][a + "-N0"]["lower"] >= -0.06,
    )


def run(scale: bool) -> None:
    arms = NAMES if scale else ARMS
    require(
        json.loads(read("proof/ready.json"))
        == dict(arms=arms, count=9984, locked=sha(read("locked.json"))),
        "audit",
    )
    require(json.loads(read("complete/all.json"))["n"] == 9984, "complete")
    for layer in ("observer", "driver"):
        x = json.loads(read(f"ops/{sys.argv[2]}/{layer}/closed.json"))
        require(x["empty"] and x["exit_code"] == 0, "exit")
    out: dict = {}
    seed = 2026121811 if scale else 2026121711
    for label, blocks, n, rs in [
        ("dev", ["DEV"], 256, 0),
        ("main", list("ABCD"), 2048, seed),
        ("held", ["HELD"], 1024, seed + 1),
        ("e6", ["E6"], 512, seed + 2),
    ]:
        groups = load(blocks, n, arms, scale)
        result: dict = dict(summary=summary(groups))
        x = np.array([[units(g[a]) for a in arms] for g in groups], dtype=np.int64)
        alt = np.rint(12 * np.array([[g[a]["win"] for a in arms] for g in groups])).astype(np.int64)
        require(np.array_equal(x, alt), "independent shares")
        if not rs:
            result["mechanism"] = decisions(groups) if scale else mechanism(groups)
        else:
            result["estimates"] = (scale_estimates if scale else estimates)(x, rs, n // 4)
            if label == "main":
                result["subset"] = summary([g for g in groups if g["N0"]["spec"]["index"] < 512])
        out[label] = result
        print("verified", label, len(groups), flush=True)
    if scale:
        out["tests"] = {a: gates(out, a) for a in NAMES[-3:]}
    else:
        e = out["main"]["estimates"]
        tests = gates(out, "B")
        tests.update(
            practical=e["B-A"]["mean"] >= 0.02,
            adjusted=all(e["B-" + a]["adjusted"][0] > 0 for a in ("N0", "A", "C")),
        )
        out.update(tests=tests, parent="B" if all(tests.values()) else "N0")
    pair("analysis/result.json", encode(out))


if __name__ == "__main__":
    run(sys.argv[1] == "scale")
