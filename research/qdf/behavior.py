"""Exploratory summaries and independent consistency checks of event exports."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

import psutil

Row = dict[str, Any]
M = ["Q", "D0", "F0", "C10", "B10"]
ROLES = "settler mayor builder craftsman trader captain prospector".split()
PERIODS = ["1-8", "9-12", "13+"]
LEVELS = ["0-1", "2", "3", "4-5"]
EARLY = ["none", "low", "single", "repeat"]


def rows(path: Path, key: str) -> Any:
    with (path / (key + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def avg(a: list[Row], k: str) -> float | None:
    nums = [float(v[k]) for v in a if v[k] != ""]
    return mean(nums) if nums else None


def total(a: list[Row], k: str) -> float:
    return sum(float(r[k] or 0) for r in a)


def factory(a: list[Row]) -> Row:
    res: Row = {"n": len(a)}
    if not a:
        return res
    for k in (
        "rd now potential cost staff cash pre working paid_at "
        "prepaid recovered no_later no_legal large ever3 barrels normal bonus share"
    ).split():
        res[k] = avg(a, k)
    res["remaining"] = avg(a, "n")
    res["inactive"] = sum(not v["staff"] for v in a) / len(a)
    res["zero"] = sum(v["cash"] == "0" for v in a) / len(a)
    res["by3"] = sum(0 < int(v["paid_at"] or 0) <= 3 for v in a) / len(a)
    res["by5"] = sum(0 < int(v["paid_at"] or 0) <= 5 for v in a) / len(a)
    res["pre_count"] = int(total(a, "prepaid"))
    res["recovered_count"] = int(total(a, "recovered"))
    return res


def matched(a: list[Row], cap: bool) -> Row:
    groups: dict[tuple[str, ...], list[list[Row]]] = {}
    for v in a:
        key = tuple(v[k] for k in ("rd", "cost", "barrels"))
        high = int(v["now"]) >= 3 if cap else bool(int(v["ever3"]))
        groups.setdefault(key, [[], []])[int(high)].append(v)
    pairs = [s for s in groups.values() if all(s)]
    w = sum(min(map(len, s)) for s in pairs)
    out: Row = dict(strata=len(pairs), weight=w)
    for i, label in enumerate(["low", "high"]):
        out[label] = dict(purchases=sum(len(s[i]) for s in pairs))
        if w:
            for k in ("prepaid", "recovered", "cash", "n", "large"):
                out[label][k] = sum(min(map(len, s)) * float(avg(s[i], k) or 0) for s in pairs) / w
    return out


def summarize(path: Path) -> None:
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    summary = json.loads((path / "summary.json").read_bytes())
    seats = list(rows(path, "seats"))
    fac = list(rows(path, "factories"))
    lookup = {(v["uid"], int(v["seat"])): v for v in seats}
    check: dict[Any, Counter[str]] = defaultdict(Counter)
    factories = {(v["uid"], int(v["seat"])): v for v in fac}
    assert len(factories) == total(seats, "factory")
    out: Row = {}
    examples: Row = {}
    roles: dict[str, Counter[str]] = defaultdict(Counter)
    capt: dict[str, Counter[str]] = defaultdict(Counter)
    cash: dict[str, Counter[str]] = defaultdict(Counter)
    cseries: dict[Any, list[int]] = defaultdict(list)
    for h in rows(path, "production"):
        prodkey = h["uid"], int(h["seat"])
        i = prodkey[1]
        acc = check[prodkey]
        d = int(h["types"])
        b = int(h["barrels"])
        pay = int(h["cash"])
        made = json.loads(h["goods"])
        assert d == sum(x > 0 for x in made) and b == sum(made)
        assert pay == [0, 0, 1, 2, 3, 5][d] * int(h["staff"])
        which = "active" if int(h["chooser"]) == i else "follow"
        acc[which] += 1
        acc[which + "_made"] += int(b > 0)
        acc[which + "_types"] += d
        acc[which + "_barrels"] += b + int(h["extra"])
        acc[which + "_income"] += pay
        acc["cash"] += pay
        if h["owned"] == "1":
            assert int(h["idx"]) > int(factories[prodkey]["idx"])
            cseries[prodkey].append(pay)
            for m in [h["model"]] + (["all"] if h["model"] in M else []):
                for tag in [str(d), "3+" if d >= 3 else "0-2"]:
                    c = cash[m + "/" + tag]
                    c.update(
                        {
                            "phases": 1,
                            "staff": int(h["staff"]),
                            "cash": pay,
                            "normal": b,
                            "follow": int(which == "follow"),
                        }
                    )
    for fk, v in factories.items():
        series = cseries[fk]
        assert len(series) == int(v["n"]) and sum(series) == int(v["cash"])
        assert next(
            (j for j in range(1, len(series) + 1) if sum(series[:j]) >= int(v["cost"])), 0
        ) == int(v["paid_at"] or 0)
    for h in rows(path, "roles"):
        i = int(h["seat"])
        m = h["model"]
        acc = check[h["uid"], i]
        role = h["role"]
        acc[role] += 1
        avail = json.loads(h["avail"])
        assert role in avail
        for x in avail:
            acc[x + "_avail"] += 1
        for field in ["vp", "harbor", "sales", "ship"]:
            if h[field]:
                for j, n in enumerate(json.loads(h[field])):
                    check[h["uid"], j][dict(vp="chips", harbor="harbor_vp").get(field, field)] += n
        if role == "trader":
            sales = json.loads(h["sales"])
            val = int(h["coins"]) + sales[i] - (sum(sales) - sales[i]) / 3
            assert abs(val - float(h["net"])) < 1e-8
            acc["net"] += val
            acc["trader_coins"] += int(h["coins"])
        for k in ["block", "risk", "solo4"]:
            acc[k] += int(h[k])
        acc["risk4"] += int(h["risk"]) * int(h["solo4"])
        acc["block4"] += int(h["block"]) * int(h["solo4"])
        for g in [h["group"], "all"]:
            band = str(min(4, (int(h["rd"]) - 1) // 4 + 1))
            tag = g + "/" + m
            c = roles[tag + "/" + band]
            c[role] += 1
            c["choices"] += 1
            for x in avail:
                c[x + "_avail"] += 1
            if role == "craftsman":
                y = h["after"]
                c = capt[tag]
                c["count"] += 1
                c[y] += 1
                c["cross"] += int(h["cross"])
                if y == "captain":
                    c["by_" + h["next_model"]] += 1
                    pts = json.loads(h["next_vp"])
                    for j, vp in enumerate(pts):
                        c["vp_" + lookup[h["uid"], j]["model"]] += vp
                        c["vp_pos" + str((j - i) % 4)] += vp
                    c["vp_caller"] += pts[int(h["next_seat"])]
                    c["cross_cap"] += int(h["cross"])
        if h["group"] == "G1":
            if h["block"] == "1" and h["solo4"] == "1" and h["next_model"] == "D0":
                examples.setdefault("trade", h)
            if m == "F0" and role == "craftsman" and h["next_vp"]:
                vp4 = json.loads(h["next_vp"])
                if vp4[i] >= 3 and vp4[i] > sum(vp4) / 4:
                    examples.setdefault("captain", h)
    for index, row in lookup.items():
        for k in [
            *ROLES,
            *[x + "_avail" for x in ROLES],
            *(
                "cash sales trader_coins net ship harbor_vp chips active "
                "follow risk block risk4 block4 solo4"
            ).split(),
        ]:
            assert abs(float(row[k]) - check[index][k]) < 1e-7, (index, k)
    for h in examples.values():
        h["roster"] = [lookup[h["uid"], i]["model"] for i in range(4)]
        t = int(h["idx"])
        h["next"] = next(
            e for e in rows(path, "roles") if e["uid"] == h["uid"] and int(e["idx"]) == t + 1
        )
        if h["role"] == "craftsman":
            h["production"] = [
                e for e in rows(path, "production") if e["uid"] == h["uid"] and int(e["idx"]) == t
            ]
    out.update(roles=roles, captain=capt, payout=cash, examples=examples)
    for g in ["G1", "G2", "G3", "G4", "G5", "overall"]:
        data = [v for v in seats if g in (v["group"], "overall")]
        for m, s in summary[g]["models"].items():
            a = [v for v in data if v["model"] == m]
            assert len(a) == summary[g]["n"]
            for k in ("share", "rank", "vp", "chips", "face", "bonus"):
                assert abs(s[k] - float(avg(a, k) or 0)) < 1e-8
            for pair, h in summary[g]["pairs"].items():
                x, y = pair.split("-")
                if x != m:
                    continue
                ix = {(r["uid"]): int(r["rank"]) for r in data if r["model"] == y}
                assert h["counts"] == [
                    sum(
                        (int(r["rank"]) > ix[r["uid"]]) - (int(r["rank"]) < ix[r["uid"]]) == j
                        for r in a
                    )
                    for j in (-1, 0, 1)
                ]
            if m not in M:
                continue
            res: Row = {"n": len(a)}
            for k in list(a[0])[list(a[0]).index("rank") :]:
                if k in ("early", "layout8", "end8"):
                    continue
                res[k] = avg(a, k)
            for k in ("factory", "harbor"):
                res[k + "_ever"] = sum(int(v[k + "_legal"]) > 0 for v in a)
                res[k + "_count"] = int(total(a, k))
                res[k + "_staffed"] = sum(bool(v[k + "_staff"]) for v in a)
            for threat in ("risk4", "block4", "solo4"):
                for n in [0, 1]:
                    z = [v for v in a if int(int(v[threat]) > 0) == n]
                    res[threat + str(n)] = [len(z), avg(z, "share"), avg(z, "vp")]
            for k in ("seat", "relative", "down", "up"):
                res[k] = {}
                for val in sorted({v[k] for v in a}):
                    z = [v for v in a if v[k] == val]
                    res[k][val] = [len(z), avg(z, "share"), avg(z, "vp")]
            out[g + "/" + m] = res
    for m in ["all", *M]:
        a = [v for v in fac if v["model"] in M and m in (v["model"], "all")]
        res = {"total": factory(a), "cap_match": matched(a, True), "real_match": matched(a, False)}
        for k, vals in [
            ("period", PERIODS),
            ("level", LEVELS),
            ("ever3", ["0", "1"]),
            ("early", EARLY),
            ("potential", list("012345")),
        ]:
            for val in vals:
                z = [v for v in a if v[k] == val]
                res[k + val] = factory(z)
                if k in ("level", "ever3", "early"):
                    for period in PERIODS:
                        res[k + val + "/" + period] = factory(
                            [v for v in z if v["period"] == period]
                        )
        res["2to3"] = factory([v for v in a if v["now"] == "2" and v["ever3"] == "1"])
        res["2low"] = factory([v for v in a if v["now"] == "2" and v["ever3"] == "0"])
        for layout in EARLY:
            z = [
                v
                for v in seats
                if v["model"] in M and m in ("all", v["model"]) and v["layout8"] == layout
            ]
            res["layout" + layout] = dict(
                n=len(z),
                later=total(z, "factory"),
                potential=avg(z, "potential8"),
                bought=avg(z, "factory"),
                cash=avg(z, "cash"),
            )
        out["fac/" + m] = res
    for m in M:
        block = out["fac/" + m]
        mix = out["fac/all"]
        if all(block["period" + t]["n"] for t in PERIODS):
            block["time_standardized"] = (
                sum(mix["period" + t]["n"] * block["period" + t]["recovered"] for t in PERIODS)
                / mix["total"]["n"]
            )
    (path / "behavior.json").write_text(json.dumps(out, indent=1), encoding="utf8")
    print("consistent", len(seats), len(fac), list(examples))


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
