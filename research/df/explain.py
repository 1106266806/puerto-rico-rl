"""Descriptive, post-seal contrasts only. Never pick a model by diagnostics."""

from __future__ import annotations

import json
from collections import Counter

import psutil
from features import LARGE

from land_ops import ARMS, FIX, SIZES, encode, fetch, guard, pair, read, require, sha


def first(g: dict, h: dict) -> str:
    for i, (x, y) in enumerate(zip(g["focal_ids"], h["focal_ids"], strict=False)):
        require(g["prefixes"][i] == h["prefixes"][i], "prefix divergence before focal")
        if x != y:
            kinds = (g["categories"][i], h["categories"][i])
            return next(
                (a for a in ["small_market", "first_quarry", "role", "staff"] if a in kinds),
                "other",
            )
    require(
        g["focal_ids"] == h["focal_ids"] and g["state_hash"] == h["state_hash"],
        "missing divergence",
    )
    return "identical"


def tally(g: dict) -> Counter:
    d = g["diagnosis"]
    c = Counter(d["counts"])
    c["games"] = 1
    for r in d["threats"]:
        for bucket in ["risk"] + (["block"] if r["available"] and (r["same"] or r["last"]) else []):
            c[bucket] += 1
            for k in ("same", "last", "took", "gain", "coins", "sale", "net3"):
                c[bucket + "." + k] += int(r.get(k, 0))
            for n in (4, 5, 6):
                c[f"{bucket}.solo{n}"] += int(r.get("gain", 0) >= n and r["other"] == 0)
            if not r["took"]:
                continue
            p = r["phase"]
            c[bucket + ".cut"] += int(d["last_phase"] < p + 3)
            c[bucket + ".builder"] += int(any(0 < v - p <= 3 for v in d["builders"]))
            for t in d["trades"]:
                if t["phase"] != p:
                    continue
                key = bucket + (".active" if t["active"] else ".follower")
                c[key] += 1
                c[key + ".first"] += int(t.get("first_buyer") == t["seat"])
                c[key + ".gap"] += int(any(0 < n <= t["income"] for n in t["gaps"][t["seat"]]))
                c[key + ".need"] += sum(v[1] > 0 for v in t["buys"])
                c[key + ".large_staff"] += sum(k.value in t["staffed"] for k in LARGE)
                c[key + ".soldout"] += int(bool(t.get("sold_out")))
    for t in d["shop"]:
        mask = "".join(str(int(v)) for v in t["available"])
        c["shop." + mask + "." + t["picked"]] += 1
        for i, a in enumerate(["small", "large", "factory"]):
            if t["available"][i]:
                c["price." + a] += t["prices"][i]
            c["active." + a] += int(t["active"][i])
        if t["available"][2]:
            name = "factory_by." + ".".join(
                map(
                    str,
                    [
                        int(t["available"][1]),
                        int(t["owned"][0]),
                        int(t["path"]),
                        sum(v > 0 for v in t["capacity"]),
                    ],
                )
            )
            c[name + ".n"] += 1
            c[name + ".take"] += int(t["picked"] == "factory")
    for v in d["production"]:
        k = "lead" if v["lead"] else "follow"
        c[k + ".production"] += 1
        c[k + ".types"] += v["types"]
        c[k + ".staffed"] += int(v["factory"])
        c[k + ".sale"] += len(v["sold"])
        c[k + ".lost"] += len(v["lost"])
        c[k + ".ship"] += len(v["shipped"])
    for col in ("paid", "before_last"):
        for key, value in d[col].items():
            c[col + "." + key] += value
    for k, v in d["first"].items():
        c["activation." + k] += 1
        c["time." + k] += v
    return c


def summarize() -> None:
    require(
        sha(read("sealed/manifest.json")) == json.loads(read("sealed/complete.json"))["manifest"],
        "seal",
    )
    curves = []

    def add(label, games, names, flows):
        totals = {a: Counter() for a in names}
        pairs = {a + flow + "-" + b + flow: Counter() for flow in flows for a, b in ("DT", "FZ")}
        for j, group in enumerate(games):
            if j % 64 == 0:
                guard()
            counts = {a: tally(g) for a, g in group.items()}
            for a, c in counts.items():
                totals[a].update(c)
            for k, c in pairs.items():
                a, b = k.split("-")
                require(group[a]["spec"] == group[b]["spec"], "pair")
                c["first." + first(group[a], group[b])] += 1
                for metric in [
                    "risk",
                    "risk.solo4",
                    "block.solo4",
                    "factory.buy",
                    "factory.uses",
                    "paid.factory",
                    "before_last.factory",
                    "lead.production",
                    "follow.production",
                    "lead.lost",
                    "follow.lost",
                ]:
                    diff = counts[a][metric] - counts[b][metric]
                    c["sum." + metric] += diff
                    c["sumsq." + metric] += diff * diff
        pair("delivery/mechanism/" + label + ".json", encode(dict(totals=totals, pairs=pairs)))
        print(label, flush=True)

    for panel, names, flows in (("FIX", FIX, "0"), ("REP", ARMS, "12")):
        for b, n in SIZES.items():
            add(
                panel + "/" + b,
                ({a: fetch(f"eval/{panel}/{b}/{i:04}/{a}") for a in names} for i in range(n)),
                names,
                flows,
            )

    def train(names):
        for j in (1, 2, 3):
            for t in range(1, 129):
                group = {a: fetch(f"train/{j}/{a}/{t:03}") for a in names}
                for a, g in group.items():
                    curves.append(dict(label=a, member=j, t=t, seconds=g["seconds"], **g["report"]))
                for i in range(16):
                    yield {a: g["games"][i] for a, g in group.items()}

    for flow in "12":
        names = [a + flow for a in "ZTDF"]
        add("R" + flow, train(names), names, flow)
    pair("delivery/curves.json", encode(curves))


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    summarize()
