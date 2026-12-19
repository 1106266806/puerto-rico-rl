"""Opening-level summaries and internal replications of the frozen cup statistics."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict

import numpy as np
from flow import get_flow
from readback import BASE, BC, JOINT, OUT, ROOT, Row, get, load, verify
from statistics_cup import ci, samples

REPORT = ROOT / "reports/evidence/mix321"
SEATS = ("A10", "B10", "C10", "G")


def collect() -> dict[str, list[Row]]:
    records: dict[str, list[Row]] = defaultdict(list)
    for block in range(38):
        p = {
            z["uid"]: {r["step"]: r for r in z["rows"]}
            for z in load("policy", block)
            if z["group"] in JOINT
        }
        opts = {z["uid"]: z["phases"] for z in load("options", block)}
        old = get(BASE / "following" / f"set{block:02d}.json")["items"]
        verify(p.keys() == opts.keys() == old.keys(), "source set")
        for z in load("phases", block):
            if z["group"] not in JOINT:
                continue
            uid = z["uid"]
            x = get_flow(z, opts[uid], p[uid])
            w = Counter(x["windows"])
            for a in SEATS:
                subset = [t for t in old[uid] if t["chooser"] == ("Guest" if a == "G" else a)]
                verify(w[a + "_n"] == len(subset), "production count")
                verify(
                    w[a + "_diff"] == sum(t["chips"][1] - t["chips"][2] for t in subset),
                    "old window totals",
                )
                for k, b in enumerate(BC, 1):
                    for outcome, key in (("made", "made"), ("vp", "chips")):
                        verify(
                            w[a + "_" + b + "_" + outcome] == sum(t[key][k] for t in subset),
                            "window score",
                        )
            records[z["group"]].append(x)
    for j, g in enumerate(JOINT):
        verify([x["i"] for x in records[g]] == list(range(152)), "opening ids")
        save_file = OUT / f"roll{j:02d}.json"
        save_file.write_text(json.dumps(records[g]), encoding="utf8")
    return records


def aggregate(rows: list[Row], seat: str) -> dict[str, int | float]:
    t: Counter[str] = Counter()
    for r in rows:
        t.update(r["seats"][seat] if seat in SEATS else r[seat])
    return dict(t)


def games(rows: list[Row]) -> Row:
    return dict(
        n=len(rows),
        B=sum(x["seats"]["B10"]["first"] for x in rows),
        C=sum(x["seats"]["C10"]["first"] for x in rows),
        vp=sum(x["delta"]["vp"] for x in rows),
    )


def summarize(rows: list[Row], published: Row) -> Row:
    g = rows[0]["group"]
    data: Row = {k: aggregate(rows, k) for k in (*SEATS, "delta", "windows")}
    data["n"] = len(rows)
    for a in ("A10", *BC):
        for key, dest in dict(
            vp="chips",
            made="produced",
            ship="shipped",
            face="printed",
            coins="role_coins",
            other_vp="follow_vp",
            trade_net3="trader_net",
            **{
                k: k
                for k in (
                    "first",
                    "score",
                    "bonus",
                    "sales",
                    "captain",
                    "craftsman",
                    "market_first",
                    "trader",
                    "rounds",
                )
            },
        ).items():
            v = published["cells"][g][a][dest] * len(rows) * (3 if key == "trade_net3" else 1)
            verify(math.isclose(data[a].get(key, 0), v, abs_tol=1e-8), key)
    data["seat_order"] = {str(k): games([x for x in rows if x["offset"] == k]) for k in (1, 2, 3)}
    data["direct"] = {
        str(k): games([x for x in rows if bool(x["windows"].get("B_now", 0)) == k])
        for k in (True, False)
    }
    data["initial"] = {
        str(t): games([x for x in rows if tuple(x["seats"][a]["start_corn"] for a in BC) == t])
        for t in ((1, 1), (1, 0), (0, 1), (0, 0))
    }
    data["corn_by_four"] = {
        str(k): games([x for x in rows if np.sign(x["delta"].get("early_corn", 0)) == k])
        for k in (-1, 0, 1)
    }
    return data


def contrasts(records: dict[str, list[Row]], published: Row) -> list[Row]:
    draws = samples(152)
    metrics = {
        "delta": "first score vp face bonus ship ship_corn other_ship made made_corn "
        "other_made lost privilege harbor_points take_corn early_corn captain "
        "craftsman mayor settler own_vp other_vp staff_corn ship_indigo ship_sugar "
        "ship_tobacco ship_coffee peer_vp shared_vp peer_stock shared_stock",
        "windows": "C10_diff B10_diff G_diff A10_diff agree_delta differ_delta "
        "B_now_diff B_now_diff_unique C_now_diff C10_first",
    }
    out: list[Row] = []
    for key, cols in metrics.items():
        for name in cols.split():
            values = {
                g: np.asarray([r[key].get(name, 0) for r in rows], dtype=float)
                for g, rows in records.items()
            }
            values["JRandom_minus_JN0"] = values["JRandom"] - values["JN0"]
            for g, y in values.items():
                avg, lo, hi = ci(y, draws)
                out.append(
                    dict(
                        panel=g,
                        metric=name,
                        B_minus_C=round(avg, 7),
                        lower=round(lo, 7),
                        upper=round(hi, 7),
                    )
                )
                if name == "first" and g in JOINT:
                    v, ql, qh = published["contrast"][g]["B10"]
                    verify(bool(np.allclose([avg, lo, hi], [-v, -qh, -ql])), "historical CI")
    return out


def publish(records: dict[str, list[Row]]) -> None:
    published = get(ROOT / "reports/evidence/mix1219/summary.json")
    totals = {g: summarize(rows, published) for g, rows in records.items()}
    table = contrasts(records, published)
    REPORT.mkdir(exist_ok=True, parents=True)
    (REPORT / "totals.json").write_text(
        json.dumps(totals, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    with (REPORT / "contrasts.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    print("Opening checks complete", {k: len(v) for k, v in records.items()})


if __name__ == "__main__":
    publish(collect())
