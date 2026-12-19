"""Descriptive paired bootstrap for independently replayed four-player tables."""

from __future__ import annotations

import csv
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from verify import CUP, FOCAL, JOINT, MAIN, OLD, OUT, get, ranking, receipts, rows_in, sha, verify

NBOOT = 20000
SEED = 12192026
Row = dict[str, Any]


def collect(final: bool) -> tuple[list[Row], dict[str, Any]]:
    commits = sorted(CUP.glob("set*/commit.json"))
    audited = [x for x in commits if (OUT / (x.parent.name + ".json")).exists()]
    verify(bool(audited), "nothing to report")
    n = len(audited)
    if final:
        done = get(CUP / "done.json")
        finished = get(CUP / "job/closed.json")
        verify(
            n == len(commits) == done["blocks"]
            and done["total"] == 80 * n
            and finished["empty"]
            and finished["exit_code"] == 0,
            "unfinished",
        )
        verify(len(list(CUP.glob("set*/*.json.gz"))) == 80 * n, "partial blocks")
    verify([d.parent.name for d in audited] == [f"set{j:02d}" for j in range(n)], "block order")
    replay: Counter[str] = Counter()
    data = []
    seeds: set[int] = set()
    profiles: list[int] = []
    for j, path in enumerate(audited):
        cert = get(OUT / (path.parent.name + ".json"))
        verify(sha(path.read_bytes()) == cert["commit"], "receipt change")
        games = receipts(path.parent)
        for k, game in enumerate(games):
            spec = game["spec"]
            rows_in(game)
            i = spec["i"]
            check = cert["items"][spec["uid"]]
            replay.update({name: v for name, v in check.items() if name != "stats"})
            g = spec["group"]
            phase = k % 20
            verify(i == j * 4 + k // 20, "wrong opening")
            expected = MAIN[phase // 4] if phase < 16 else JOINT[phase - 16]
            verify(
                g == expected and spec["candidate"] == (FOCAL[k % 4] if phase < 16 else "joint"),
                "grid",
            )
            if phase in (0, 16):
                verify(spec["seed"] not in seeds, "seed collision")
                seeds.add(spec["seed"])
            if phase == 0:
                profiles.extend(game["rows"].values())
            if phase < 16:
                ref = games[k - phase]["spec"]["seats"]
                exemplar = games[k - phase % 4]["spec"]["seats"]
                for r in range(4):
                    if r != spec["seat"]:
                        verify(spec["seats"][r] == exemplar[r], "swap changed rival")
                        if spec["seats"][r] == "E":
                            verify(ref[r] == "E", "position drift")
                if phase >= 12:
                    mix = spec["seats"]
                    rseat = games[k - phase + 4]["spec"]["seats"].index("Random")
                    hseat = next(
                        m for m, x in enumerate(games[k - phase + 8]["spec"]["seats"]) if x in OLD
                    )
                    # Frozen EER and EEH each replace slot 3. ERH puts R in slot
                    # 2 and keeps H in slot 3. Report319's intended fixed R
                    # position across EER/ERH is not met. Do not estimate a
                    # factorial interaction or treat EER->ERH as a single swap.
                    verify(
                        rseat == hseat and mix[hseat] in OLD and mix.index("Random") != rseat,
                        "order differs from frozen adapter",
                    )
            verify(game["groups"] == ranking(game["board"]), "tie order")
            data.append(dict(**game, extras=check["stats"]))
    meta = dict(
        blocks=n,
        total=len(data),
        per_cell=n * 4,
        seeds=len(seeds),
        rows=len(profiles),
        distinct=len(set(profiles)),
        ties=sum(len(g["groups"][0]) > 1 for g in data),
        replay=dict(replay),
        boot=NBOOT,
        seed=SEED,
    )
    return data, meta


def line(z: Row, k: int) -> Row:
    p = z["spec"]
    b = z["board"][k]
    others = [r for j, r in enumerate(z["board"]) if j != k]
    order = z["groups"]
    rank = 1 + sum((r[0], r[4]) > (b[0], b[4]) for r in others)
    s = Counter(z["extras"][k])
    first = float(k in order[0]) / len(order[0])
    out = dict(
        first=first,
        sole=float(first == 1),
        rank=rank,
        top2=float(rank <= 2),
        last=float(rank == 4),
        score=b[0],
        chips=b[1],
        printed=b[2],
        bonus=b[3],
        margin=b[0] - sum(r[0] for r in others) / 3,
        closest=b[0] - max(r[0] for r in others),
        rounds=z["rounds"],
        market_first=s["market_first"],
        buildings=s["buildings"],
        sales=s["sales"],
        trader_net=s["trader_net3"] / 3,
        role_coins=s["role_coins"],
        trader=s["role_trader"],
        craftsman=s["role_craftsman"],
        captain=s["role_captain"],
        shipped=s["shipped"],
        follow_vp=s["follow_vp"],
        produced=s["production"],
    )
    old = next((x for x in p["seats"] if x in OLD), "")
    return dict(
        uid=p["uid"],
        i=p["i"],
        group=p["group"],
        seat=k,
        turn=(k - z["governor"]) % 4 + 1,
        version=p["seats"][k],
        legacy=old,
        profile=z["rows"].get(str(k), ""),
        **out,
    )


def samples(n: int) -> Any:
    # Index i=4*block + stratum. Draw the same index for every group/arm of the design.
    rng = np.random.Generator(np.random.PCG64(SEED))
    draws = rng.integers(0, n // 4, (NBOOT, n // 4, 4))
    out = (4 * draws + np.arange(4)).reshape(NBOOT, n)
    verify(bool(np.all(out % 4 == np.arange(n) % 4)), "stratum error")
    return out


def ci(v: Any, s: Any) -> list[float]:
    dist = v[s].mean(axis=1)
    lo, hi = np.quantile(dist, [0.025, 0.975], method="linear")
    return [float(v.mean()), float(lo), float(hi)]


def summarize(x: list[Row]) -> Row:
    keys = list(x[0])
    result = {k: math.fsum(d[k] for d in x) / len(x) for k in keys[keys.index("first") :]}
    return dict(n=len(x), **result)


def compute(data: list[Row], meta: Row) -> Row:
    n = meta["per_cell"]
    s = samples(n)
    seats = [[line(z, k) for k in range(4)] for z in data]
    flat = [d for z in seats for d in z]
    verify(all(abs(sum(r["first"] for r in rows) - 1) < 1e-9 for rows in seats), "first shares")
    bygroup = {g: [rows for rows in seats if rows[0]["group"] == g] for g in MAIN + JOINT}
    cells: Row = {}
    vals: Row = {}
    contrasts: Row = {}
    for g in (*MAIN, "Mix", *JOINT, "Joint"):
        vs = FOCAL if g in (*MAIN, "Mix") else (*FOCAL[1:], "Guest")
        cells[g] = {}
        vals[g] = {}
        for version in vs:
            groups = MAIN[1:] if g == "Mix" else JOINT if g == "Joint" else (g,)
            parts = []
            for group in groups:
                if group in MAIN:
                    match = [z for z in bygroup[group] if z[0]["uid"].endswith("-" + version)]
                    rows = [z[z[0]["i"] % 4] for z in match]
                else:
                    rows = [
                        next(
                            r
                            for r in z
                            if (
                                r["version"] not in FOCAL[1:]
                                if version == "Guest"
                                else r["version"] == version
                            )
                        )
                        for z in bygroup[group]
                    ]
                verify(len(rows) == n and [r["i"] for r in rows] == list(range(n)), "unpaired")
                verify(
                    all(r["version"] == version or version == "Guest" for r in rows), "wrong agent"
                )
                parts.append(rows)
            current = [r for a in parts for r in a]
            result = summarize(current)
            a = np.asarray([[r["first"] for r in z] for z in parts]).mean(axis=0)
            vals[g][version] = a
            result["ci"] = ci(a, s)
            cells[g][version] = result
        contrasts[g] = {
            other: ci(vals[g]["C10"] - vals[g][other], s)
            for other in vs
            if other not in ("C10", "Guest")
        }
    effects = {
        v: {g: ci(vals[g][v] - vals["EEE"][v], s) for g in (*MAIN[1:], "Mix")} for v in FOCAL
    }
    direct: Row = {}
    for version in FOCAL[1:]:
        direct[version] = {}
        for other in FOCAL:
            if version == other:
                continue
            matches = [
                z for z in seats if z[0]["group"] in JOINT and any(r["version"] == other for r in z)
            ]
            w: Counter[str] = Counter()
            for z in matches:
                diff = next(r["rank"] for r in z if r["version"] == other) - next(
                    r["rank"] for r in z if r["version"] == version
                )
                w["ahead" if diff > 0 else "behind" if diff < 0 else "tied"] += 1
            direct[version][other] = dict(w)
    wins: Row = {}
    legacy: Row = {}
    start: Row = {}
    for v in FOCAL:
        wins[v] = {}
        for g in MAIN:
            bunch = [z for z in bygroup[g] if z[0]["uid"].endswith("-" + v)]
            wins[v][g] = {
                x: sum(
                    r["first"]
                    for z in bunch
                    for r in z
                    if (r["version"] in OLD if x == "Old" else r["version"] == x)
                )
                for x in (v, "E", "Random", "Old")
            }
            verify(abs(sum(wins[v][g].values()) - n) < 1e-8, "winner attribution")
        legacy[v] = {
            b: summarize(
                [
                    r
                    for r in flat
                    if r["version"] == v and r["group"] in ("EEH", "ERH") and r["legacy"] == b
                ]
            )
            for b in OLD
        }
        start[v] = {
            j: summarize(
                [r for r in flat if r["version"] == v and r["group"] in MAIN[1:] and r["turn"] == j]
            )
            for j in (1, 2, 3, 4)
            if any(r["version"] == v and r["group"] == "ERH" and r["turn"] == j for r in flat)
        }
    return dict(
        meta=meta,
        cells=cells,
        contrast=contrasts,
        effect=effects,
        wins=wins,
        legacy=legacy,
        start=start,
        direct=direct,
    )


def dump(data: list[Row], report: Row, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    rows = [line(z, k) for z in data for k in range(4)]
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, b in [
        ("seats.csv.gz", __import__("gzip").compress(f.getvalue().encode(), mtime=0)),
        (
            "summary.json",
            json.dumps(report, allow_nan=False, sort_keys=True, separators=(",", ":")).encode(),
        ),
    ]:
        p = folder / name
        if not p.exists():
            with p.open("xb") as stream:
                stream.write(b)
        verify(p.read_bytes() == b, name)


if __name__ == "__main__":
    final = "--final" in sys.argv
    data, meta = collect(final)
    report = compute(data, meta)
    print(meta)
    for g, r in report["cells"].items():
        print(g, " ".join(f"{v} {100 * d['first']:.1f}% / {d['rank']:.2f}" for v, d in r.items()))
    if final:
        dump(data, report, CUP.parent / "summary")
