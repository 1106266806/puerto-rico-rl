"""Post-seal opportunity denominators and outcome counts. No model or simulator."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import psutil

from land_ops import ARMS, encode, fetch, guard, pair, read, require, sha


def tally(c: Counter, g: dict) -> None:
    d = g["diagnosis"]
    seat = g["spec"]["seat"]
    c["games"] += 1
    c.update(d["counts"])
    for k in ("paid", "before_last", "first", "bought"):
        for b, v in d[k].items():
            c[k + "." + b + ".sum"] += v
            c[k + "." + b + ".n"] += 1
    for rec in d["gaps"]:
        prefix = rec[1] + ".gap"
        c[prefix + ".observed"] += 1
        if len(rec) == 4:
            c[prefix + ".follow"] += 1
            for j, (old, new) in enumerate(zip(rec[2], rec[3], strict=True)):
                if min(old, new) < 0:
                    continue
                name = f"{prefix}.{j}."
                c[name + "n"] += 1
                c[name + "old"] += old
                c[name + "new"] += new
                c[name + "met"] += int(old > 0 and not new)
    for t in d["threats"]:
        c["risk"] += 1
        for name in ("last", "same", "available", "took"):
            c["risk." + name] += int(t[name])
        if "gain" not in t:
            continue
        for name in ("gain", "net3", "other"):
            c["risk." + name] += t[name]
        for n in [4, 5, 6]:
            c[f"risk.solo{n}"] += int(t["gain"] >= n and t["other"] == 0)
        c["risk.relative4"] += int(t["gain"] >= 4 + t["other"])
    for t in d["trades"]:
        who = t["seat"]
        name = ("own." if who == seat else "other.") + ("lead." if t["active"] else "follow.")
        c[name + "trades"] += 1
        c[name + "income"] += t["income"]
        c[name + "first"] += int(t.get("first_buyer") == who)
        c[name + "any_buy"] += int("first_buyer" in t)
        c[name + "lost"] += int(bool(t.get("sold_out")))
        c[name + "bought"] += int(bool(t["buys"]))
        c[name + "staffed"] += int(bool(t["staffed"]))
        c[name + "threshold"] += int(any(0 < v <= t["income"] for v in t["gaps"][who]))
        for b, need, _ in t["buys"]:
            c[name + "purchase." + b] += 1
            c[name + "needed"] += int(need > 0)
            c[name + "shortfall"] += need
            if b in t["staffed"] and need:
                c[name + "needed_staffed"] += 1
            if need and who in g["ranking_groups"][0]:
                c[name + "needed_top"] += 1


def analyze() -> None:
    require(
        sha(read("sealed/manifest.json")) == json.loads(read("sealed/complete.json"))["manifest"],
        "seal",
    )
    names = json.loads(read("checks/evaluation.json"))["selected"]
    out: dict[str, Any] = {}
    curves = []
    for a in ARMS[1:]:
        counts: Counter = Counter()
        for j in (1, 2, 3):
            for i in range(1, 129):
                if i % 16 == 1:
                    guard()
                g = fetch(f"train/{j}/{a}/{i:03}")
                curves.append(dict(arm=a, member=j, batch=i, seconds=g["seconds"], **g["report"]))
                for x in g["games"]:
                    tally(counts, x)
        require(counts["games"] == 6144, "training")
        out["train/" + a] = dict(counts)
    for b, n in [
        ("DEV", 2048),
        *((b, 2048) for b in "ABCD"),
        ("HELD", 4096),
        ("E6", 1024),
        ("MIX", 1024),
    ]:
        for a in ARMS if b == "DEV" else names:
            counts = Counter()
            for i in range(n):
                if not i % 128:
                    guard()
                tally(counts, fetch(f"eval/{b}/{i:04}/{a}"))
            require(counts["games"] == n, "evaluation")
            out[b + "/" + a] = dict(counts)
    pair("delivery/mechanisms.json", encode(out))
    pair("delivery/curves.json", encode(curves))
    print(len(out), len(curves))


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    analyze()
