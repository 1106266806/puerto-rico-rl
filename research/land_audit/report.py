"""Descriptive training data are separate from sealed endpoint comparisons."""

from __future__ import annotations

import csv
import io
import json
import statistics
import sys
from collections import Counter, defaultdict

from verify import order

from land_ops import ARMS, DIRS, encode, fetch, pair, read, require, sha
from land_stats import estimates


def curves(limit: int) -> tuple:
    points = []
    by: dict = defaultdict(list)
    for j, a, t in order()[:limit]:
        key = f"train/{j}/{a}/{t:03}"
        if not (DIRS[0] / (key + ".ref")).exists():
            break
        info = fetch(key)
        r = info["report"]
        games = info["games"]
        row = dict(
            rep=j,
            arm=a,
            batch=t,
            episodes=16 * t,
            at=json.loads(read(key + ".ref"))["at"],
            seconds=info["seconds"],
            choices=r["n"],
            updates=r["steps"],
            changed=r["changed"],
            **r["metric_means"],
        )
        for k in ("reward", "rank", "win", "shuffles"):
            row[k] = statistics.mean(g[k] for g in games)
        points.append(row)
        by[f"{j}{a}"].append(row)
    summary = {}
    for key, vals in by.items():

        def avg(rows: list) -> dict:
            return {
                k: statistics.mean(x[k] for x in rows)
                for k in (
                    "loss",
                    "entropy",
                    "approx_kl",
                    "value_mse",
                    "clip_fraction",
                    "changed",
                    "reward",
                    "rank",
                    "win",
                )
            }

        summary[key] = dict(
            batches=len(vals),
            steps=sum(x["updates"] for x in vals),
            choices=sum(x["choices"] for x in vals),
            seconds=sum(x["seconds"] for x in vals),
            first=avg(vals[:16]),
            last=avg(vals[-16:]),
        )
    raw = io.StringIO()
    if points:
        writer = csv.DictWriter(raw, fieldnames=list(points[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    elapsed = points[-1]["at"] - points[0]["at"] + points[0]["seconds"] if points else 0.0
    return dict(
        n=len(points),
        chains=summary,
        seconds=elapsed,
        games_hour=len(points) * 57600 / elapsed if elapsed else 0,
    ), raw.getvalue().encode()


def units(g: dict) -> int:
    top = g["ranking_groups"][0]
    return 12 // len(top) if g["spec"]["seat"] in top else 0


def mechanism(groups: list) -> dict:
    out = {}
    for arm in ["A", "C"]:
        counts: dict = defaultdict(Counter)
        for group in groups:
            b = group["B"]
            alt = group[arm]
            delta = units(b) - units(alt)
            for x, y in zip(b["diagnosis"], alt["diagnosis"], strict=False):
                require(
                    all(x[k] == y[k] for k in ["at", "prefix", "legal", "kind", "micro"]),
                    "not shared",
                )
                k = x["kind"]
                label = {
                    "choose_role": "role",
                    "choose_plantation_or_quarry": "settler",
                    "hacienda_option": "hacienda",
                    "choose_building_or_pass": "builder",
                    "choose_shipment": "shipping",
                    "wharf_option": "shipping",
                    "wharf_shipment": "shipping",
                    "colonist_allocation": "mayor_micro",
                    "storage_plan": "storage_micro",
                }.get(k, "other")
                counts[label]["comparable"] += 1
                if x["chosen"] != y["chosen"]:
                    counts[label]["first"] += 1
                    counts[label]["delta12"] += delta
                    if x["micro"]:
                        counts[label]["plan_changed"] += int(
                            b["actions"][x["at"]] != alt["actions"][y["at"]]
                        )
                    break
            else:
                require(b["state_hash"] == alt["state_hash"], "missing divergence")
                counts["same"]["games"] += 1
        for t in counts.values():
            if t["comparable"]:
                t["change_rate"] = t["first"] / t["comparable"]
            if t["first"]:
                t["paired"] = t["delta12"] / (12 * t["first"])
        out[arm] = dict(
            classes=counts,
            same=counts["same"]["games"] / len(groups),
            share_delta=statistics.mean(units(g["B"]) - units(g[arm]) for g in groups) / 12,
        )
    rep: dict = defaultdict(Counter)
    for g in groups:
        for d in g["B"]["diagnosis"]:
            u = d["remaining"]
            for k in [
                "all",
                "discard" if d["discard"] else "empty",
                "u0" if not u else "u1-5" if u <= 5 else "u6-15" if u <= 15 else "u16+",
                "hacienda" if d["hacienda"] else "other",
            ]:
                rep[k].update(n=1, tv=d["tv"], changed=d["changed"])
    out["same_state"] = {
        k: dict(n=t["n"], tv=t["tv"] / t["n"], rate=t["changed"] / t["n"]) for k, t in rep.items()
    }
    return out


def summary(groups: list) -> dict:
    by: dict = defaultdict(lambda: defaultdict(Counter))
    for cohort in groups:
        for a, g in cohort.items():
            s = g["spec"]["seat"]
            scores = g["scores"]
            for k in (
                "overall",
                f"seat{s}",
                g["spec"]["batch"],
                "reshuffle" if g["shuffles"] else "no_reshuffle",
            ):
                by[a][k].update(
                    n=1,
                    units=units(g),
                    rank=g["rank"],
                    last=int(s in g["ranking_groups"][-1]),
                    solo=int(units(g) == 12),
                    margin=(4 * scores[str(s)] - sum(scores.values())) / 3,
                )
    return {
        a: {
            k: dict(
                n=c["n"],
                share=c["units"] / (12 * c["n"]),
                **{v: c[v] / c["n"] for v in ("rank", "last", "solo", "margin")},
            )
            for k, c in m.items()
        }
        for a, m in by.items()
    }


def complete() -> dict:
    import numpy as np

    require(
        all((DIRS[0] / f"complete/{b}.json").exists() for b in ["DEV", *"ABCD", "HELD", "E6"]),
        "blind",
    )
    out: dict = {}
    for label, batches, n, seed, layer in [
        ("dev", ["DEV"], 256, 0, 64),
        ("main", list("ABCD"), 2048, 2026121711, 512),
        ("held", ["HELD"], 1024, 2026121712, 256),
        ("e6", ["E6"], 512, 2026121713, 128),
    ]:
        groups = []
        for b in batches:
            for i in range(n):
                key = f"eval/{b}/{i:04}"
                proof = json.loads(read(f"independent/{key}.json"))
                require(
                    proof["refs"] == [sha(read(f"{key}/{a}.ref")) for a in ARMS],
                    "not independently reviewed",
                )
                group = {a: fetch(key + "/" + a) for a in ARMS}
                if seed:
                    for g in group.values():
                        for field in ["actions", "focal_ids", "diagnosis"]:
                            g.pop(field)
                groups.append(group)
        result = dict(summary=summary(groups))
        if not seed:
            result["mechanism"] = mechanism(groups)
        else:
            x = np.array([[units(g[a]) for a in ARMS] for g in groups], dtype=np.int64)
            result["estimates"] = estimates(x, seed, layer)
            if label == "main":
                result["subset"] = summary([g for g in groups if g["B"]["spec"]["index"] < 512])
        out[label] = result
    r = out["main"]
    e = r["estimates"]
    b = r["summary"]["B"]["overall"]
    base = r["summary"]["N0"]["overall"]
    tests = dict(
        target=all(r[k]["B"][i]["share"] >= 0.4 for k in ("summary", "subset") for i in "ABCD"),
        practical=e["B-A"]["mean"] >= 0.02,
        adjusted=all(e["B-" + a]["adjusted"][0] > 0 for a in ("N0", "A", "C")),
        rank=b["rank"] - base["rank"] <= 0.05,
        last=b["last"] - base["last"] <= 0.02,
        held=out["held"]["estimates"]["B-N0"]["lower"] >= -0.04,
        e6=out["e6"]["estimates"]["B-N0"]["lower"] >= -0.06,
    )
    out.update(tests=tests, parent="B" if all(tests.values()) else "N0")
    return out


if __name__ == "__main__":
    role = sys.argv[1]
    if role == "complete":
        pair("analysis/complete.json", encode(complete()))
    elif role == "curves":
        data, raw = curves(int(sys.argv[2]))
        pair(f"analysis/curve{data['n']}.csv", raw)
        pair(f"analysis/summary{data['n']}.json", encode(data))
        print(data["n"], data["games_hour"], flush=True)
    else:
        raise ValueError(role)
