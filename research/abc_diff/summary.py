"""Post-seal census only. No policy loads or new tables."""

from __future__ import annotations

import csv
import gzip
import json
import os
from collections import Counter, defaultdict
from typing import Any

import psutil

os.environ.update(MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
# ruff: noqa: E402
import numpy as np
import trial as t

Row = dict[str, Any]
OUT = t.OUT
DEST = t.ROOT / "reports/evidence/abc_diff01"
TOURS = ["T1", "T2", "T3"]
SCORES = "share solo rank last vp chips face bonus margin".split()
LEVELS = "SMH"


def decision(d: Row) -> Counter[str]:
    main = not d["forced"] and not d["micro"]
    eligible = d["c"] > 0
    change = d["first"] != d["action"]
    t.check(
        (not change or (main and eligible and d["p"][0] < 0.9)) and (d["rank"] > 1) == change,
        "protection",
    )
    x = Counter(
        all=1,
        main=int(main),
        eligible=int(eligible),
        changed=int(change),
        same=int(d["same"]),
        expected=1 - d["q"][0],
        high=int(eligible and d["p"][0] >= 0.90),
        filter=int(eligible and d["p"][0] < 0.9 and d["p"][1] / d["p"][0] <= 0.10),
        micro=int(d["micro"]),
        forced=int(d["forced"]),
    )
    if main:
        x["r" + str(d["rank"])] += 1
    if eligible:
        for level in "SM":
            x.update({"static" + level: 1 - t.adjust(d["p"], level, d["c"])[0]})
    return x


def ratios(x: Counter[str]) -> Row:
    return {
        **dict(x),
        **{
            k: (x[v] / x[w] if x[w] else None)
            for k, v, w in [
                ("all_rate", "changed", "all"),
                ("rate", "changed", "main"),
                ("opp_rate", "changed", "eligible"),
                ("confidence", "high", "eligible"),
                ("mean_q", "expected", "main"),
                ("per_seat", "changed", "n"),
                ("static_S", "staticS", "main"),
                ("static_M", "staticM", "main"),
            ]
            + [(f"rank{i}", f"r{i}", "main") for i in range(1, 5)]
        },
    }


def census() -> tuple[list[Row], Row]:
    seal = json.loads((OUT / "sealed.json").read_bytes())
    plans = t.schedule()
    t.check(len(seal) == 720 and t.encode(plans) == (OUT / "plan.json").read_bytes(), "sealed")
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    rows = []
    examples = {}
    direct: dict[str, Counter[str]] = defaultdict(Counter)
    phases: dict[str, Counter[str]] = defaultdict(Counter)
    total = 0
    byscene: dict[str, dict[str, Any]] = defaultdict(dict)
    for p in plans:
        uid = p["uid"]
        raw = (OUT / "formal/records" / (uid + ".json.gz")).read_bytes()
        t.check(t.h(raw) == seal[uid] == (OUT / "formal/verified" / uid).read_text(), "receipt")
        r = json.loads(gzip.decompress(raw))
        t.check(
            p == r["spec"] and p["rows"] == r["rows"] and p["streams"] == r["streams"], "identity"
        )
        total += len(r["actions"])
        b = r["board"]
        keys = [(v[0], v[4]) for v in b]
        tour = p["tour"]
        table = []
        for j, model in enumerate(p["seats"]):
            v, ch, face, bonus, tie = b[j]
            rank = 1 + sum(a > keys[j] for a in keys)
            t.check(v == ch + face + bonus and j in next(g for g in r["groups"] if j in g), "score")
            level = p["levels"][j]
            ref = level == "-"
            row = {
                k: p[k]
                for k in [
                    "uid",
                    "scene",
                    "batch",
                    "tour",
                    "group",
                    "name",
                    "i",
                    "seed",
                    "anchor",
                    "code",
                ]
            }
            row.update(
                seat=j,
                model=model,
                level=level,
                reference=ref,
                evolver=p["rows"].get(str(j)),
                stream=p["streams"].get(str(j)),
                governor=r["governor"],
                rounds=r["rounds"],
                terminal=r["terminal"],
                tie=tie,
                share=int(rank == 1) / keys.count(keys[j]),
                solo=int(rank == 1 and keys.count(keys[j]) == 1),
                rank=rank,
                last=int(keys[j] == min(keys)),
                vp=v,
                chips=ch,
                face=face,
                bonus=bonus,
                margin=v - (sum(a[0] for a in b) - v) / 3,
            )
            if not ref:
                acc = Counter(n=1)
                first = None
                for d in r["logs"]:
                    if d["seat"] != j:
                        continue
                    x = decision(d)
                    acc.update(x)
                    phases[f"{tour}/{level}/{d['kind']}"].update(x)
                    if x["changed"] and first is None:
                        first = d
                acc["zero"] = int(not acc["changed"])
                t.check(level != "H" or not acc["changed"], "H")
                counts[f"{tour}/{level}"].update(acc)
                if tour == "T1":
                    for lab in [model, p["group"], model + "/" + p["group"]]:
                        counts[f"{tour}/{level}/{lab}"].update(acc)
                    byscene[p["scene"]][level] = (row, first, r["actions"])
                for k, y in enumerate(p["seats"]):
                    if p["levels"][k] != "-":
                        continue
                    lab = y if y != "E" else "pool"
                    for key in [f"{tour}/{level}/{lab}", f"{tour}/{level}/{p['group']}/{lab}"]:
                        direct[key].update(
                            n=1,
                            ahead=int(keys[j] > keys[k]),
                            tied=int(keys[j] == keys[k]),
                            behind=int(keys[j] < keys[k]),
                            delta=v - b[k][0],
                        )
                row.update(
                    {
                        k: acc[k]
                        for k in "all main eligible changed high same expected r1 r2 r3 r4".split()
                    }
                )
            table.append(row)
        t.check(abs(sum(x["share"] for x in table) - 1) < 1e-9, "sum")
        rows.extend(table)
    for _scene, items in byscene.items():
        hard, _, trace = items["H"]
        for mode in "SM":
            row, d, acts = items[mode]
            if not d:
                continue
            step = d["step"]
            t.check(acts[:step] == trace[:step] and d["first"] == trace[step], "first divergence")
            if row["rank"] == hard["rank"] or d["same"]:
                continue
            key = "better" if row["rank"] < hard["rank"] else "worse"
            if key not in examples:
                examples[key] = dict(
                    uid=row["uid"],
                    step=step,
                    rd=d["round"],
                    seat=d["seat"],
                    kind=d["kind"],
                    action=d["action"],
                    first=d["first"],
                    labels=d["label"],
                    chosen=d["rank"],
                    hard=[hard["rank"], hard["vp"]],
                    actual=[row["rank"], row["vp"]],
                )
    return rows, dict(
        actions=total,
        examples=examples,
        rates={k: ratios(v) for k, v in counts.items()},
        phases={k: ratios(v) for k, v in phases.items()},
        direct={k: dict(**v, avg=v["delta"] / v["n"]) for k, v in direct.items()},
    )


def score(rows: list[Row]) -> Row:
    return dict(
        n=len(rows),
        wins=sum(x["solo"] for x in rows),
        **{k: sum(x[k] for x in rows) / len(rows) for k in SCORES},
    )


def statistics(rows: list[Row]) -> Row:
    cells: dict[str, list[Row]] = defaultdict(list)
    buckets: dict[tuple[str, str, str], list[Row]] = defaultdict(list)
    rng = np.random.default_rng(122829)
    for r in rows:
        tour, group, model, level = r["tour"], r["group"], r["model"], r["level"]
        ref = r["reference"]
        x = r["code"] if tour == "T2" or tour == "T1" else "R" if ref else level
        if tour == "T1":
            if not ref:
                labs = ["all", model, group, model + "/" + group]
                for lab in labs:
                    cells[f"T1/{x}/{lab}"].append(r)
            else:
                cells[f"T1/{x}/{group}/{model}"].append(r)
                continue
        else:
            tag = "ref" if ref else "ai"
            for key in [f"{tour}/{x}/{tag}", f"{tour}/{x}/{tag}/{r['name']}"]:
                cells[key].append(r)
            if not ref:
                cells[f"{tour}/{x}/model/{model}"].append(r)
        role = "ref" if ref else "ai"
        buckets[tour, x, role].append(r)
    summaries = {k: score(v) for k, v in cells.items()}
    intervals = {}
    changes: Row = {}
    for mode in ("T1", "shared"):
        scenes = sorted({r["scene"] for r in rows if r["tour"] == ("T1" if mode == "T1" else "T2")})
        n = len(scenes)
        t.check(n == (144 if mode == "T1" else 48), "cluster")
        weights = np.concatenate(
            [rng.multinomial(12, [1 / 12] * 12, size=10000) for _ in range(n // 12)], axis=1
        )
        for tour in ["T1"] if mode == "T1" else ["T2", "T3"]:
            for role in ["ai"] if tour == "T1" else ["ai", "ref"]:
                bs = {}
                for x in "R" if tour == "T3" and role == "ref" else LEVELS:
                    items = buckets[tour, x, role]
                    by: dict[str, list[Row]] = defaultdict(list)
                    for r in items:
                        by[r["scene"]].append(r)
                    mult = 3 if (tour == "T2" and role == "ai") or tour == "T3" else 1
                    t.check(all(len(by[u]) == mult for u in scenes), "cluster sizes")
                    fields = SCORES + (
                        ["changed", "all", "main", "eligible"] if role == "ai" else []
                    )
                    data = np.array([[sum(r[k] for r in by[u]) for k in fields] for u in scenes])
                    draws = weights @ data
                    values = {k: draws[:, idx] / (n * mult) for idx, k in enumerate(fields)}
                    if role == "ai":
                        for denom in ("all", "main", "eligible"):
                            values["rate_" + denom] = values["changed"] / values[denom]
                    bs[x] = values
                    intervals[f"{tour}/{x}/{role}"] = {
                        k: np.percentile(v, [2.5, 97.5]).tolist() for k, v in values.items()
                    }
                if len(bs) == 3:
                    for a, b in [("M", "S"), ("H", "M"), ("H", "S")]:
                        key = f"{tour}/{role}/{a}-{b}"
                        changes[key] = {}
                        for k in SCORES + (["rate_main"] if role == "ai" else []):
                            if k == "rate_main":
                                diff = ratios_for(buckets[tour, a, role]) - ratios_for(
                                    buckets[tour, b, role]
                                )
                            else:
                                diff = (
                                    score(buckets[tour, a, role])[k]
                                    - score(buckets[tour, b, role])[k]
                                )
                            changes[key][k] = [
                                diff,
                                *np.percentile(bs[a][k] - bs[b][k], [2.5, 97.5]).tolist(),
                            ]
    return dict(scores=summaries, ci=intervals, delta=changes)


def ratios_for(rows: list[Row]) -> float:
    return float(sum(r["changed"] for r in rows) / sum(r["main"] for r in rows))


def main() -> None:
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    rows, summary = census()
    summary.update(statistics(rows))
    DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "seats.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
    t.once(DEST / "summary.json", t.encode(summary))
    for file in ["assets.json", "protocol.json", "freeze.json", "plan.json", "sealed.json"]:
        t.once(DEST / file, (OUT / file).read_bytes())
    print(len(rows), summary["actions"])
    for k in (
        "T1/S/all",
        "T1/M/all",
        "T1/H/all",
        "T2/S/ref",
        "T2/M/ref",
        "T2/H/ref",
        "T3/S/ai",
        "T3/M/ai",
        "T3/H/ai",
        "T3/R/ref",
    ):
        print(k, summary["scores"][k]["share"])


if __name__ == "__main__":
    main()
