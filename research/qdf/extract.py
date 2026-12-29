"""Read-only projection of paired receipts into game, seat, role and production tables."""

from __future__ import annotations

import csv
import json
import sys
from contextlib import ExitStack
from typing import Any

import psutil

from control import fetch, free, source  # isort: skip
from common import OUT, ROOT, Row, assets, check, dual, read, schedule, sha
from statistics_qdf import stats
from table import validate

ROLES = "settler mayor builder craftsman trader captain prospector".split()
DEST = ROOT / "runs/qdf_data"


def kinds(v: list[int]) -> int:
    return sum(n > 0 for n in v)


def market(v: list[int]) -> str:
    return (
        "none" if not sum(v) else "low" if kinds(v) < 3 else "single" if max(v) == 1 else "repeat"
    )


def band(rd: int) -> str:
    return "1-8" if rd <= 8 else "9-12" if rd <= 12 else "13+"


def level(k: int) -> str:
    return "0-1" if k < 2 else str(k) if k <= 3 else "4-5"


def trade(ph: Row) -> tuple[int, int]:
    j = ph["i"]
    return ph["sales"][j] + ph["coins"], sum(ph["sales"]) - ph["sales"][j]


def project(p: Row, a: Row, emit: Any) -> None:
    roles = a["phases"]
    board = a["board"]
    keys = [(v[0], v[4]) for v in board]
    first = keys.count(max(keys))
    common = dict(uid=p["uid"], group=p["group"], governor=p["governor"], seed=p["seed"])
    roster = p["seats"]
    emit(
        "games",
        dict(
            **common,
            terminal=a["terminal"],
            rounds=roles[-1]["r"],
            steps=a["steps"],
            semantic=a["semantic"],
            seats=roster,
            board=board,
            winners=[roster[j] for j, t in enumerate(keys) if t == max(keys)],
            evolver=p["row"],
            evo_seed=p["evo_seed"],
            random_seed=p["random_seed"],
            namespace=p["namespace"],
            block=p["b"],
            order=p["order"],
        ),
    )
    prod = [h for h in roles if "prod" in h]
    final = max([h["idx"] for h in roles if h["role"] == "builder"] or [-1])
    for i, m in enumerate(roster):
        ref = dict(**common, seat=i, model=m)
        vp, chips, face, bonus, tie = board[i]
        rank = 1 + sum(t > keys[i] for t in keys)
        r: Row = dict(
            **ref,
            relative=(i - p["governor"]) % 4,
            down=roster[(i + 1) % 4],
            up=roster[(i - 1) % 4],
            rank=rank,
            share=int(rank == 1) / first,
            vp=vp,
            chips=chips,
            face=face,
            bonus=bonus,
            tie=tie,
            quarries=a["quarries"][i],
            rounds=roles[-1]["r"],
        )
        own = [h for h in roles if h["i"] == i]
        for role in ROLES:
            r[role] = sum(h["role"] == role for h in own)
            r[role + "_avail"] = sum(role in h["avail"] for h in own)
        for k in (
            "risk block took block_took solo4 risk4 block4 cut risk_cross "
            "trader_coins net sales ship harbor_vp cross end next_captain next_trader "
            "next_craftsman next_other own_vp others_vp"
        ).split():
            r[k] = 0
        r["sales"] = sum(h["sales"][i] for h in roles if "sales" in h)
        r["ship"] = sum(h["ship"][i] for h in roles if "ship" in h)
        r["harbor_vp"] = sum(h["harbor"][i] for h in roles if "ship" in h)
        for h in own:
            t = h["idx"]
            nxt = roles[t + 1] if t + 1 < len(roles) else None
            if nxt:
                check(nxt["i"] == h["nxt"], "next seat")
            gain, other = trade(nxt) if nxt and "sales" in nxt else (0, 0)
            solo = gain >= 4 and other == 0
            cross = bool(nxt and nxt["r"] != h["r"])
            risk = h["risk"]
            block = h["block"]
            took = bool(nxt and "sales" in nxt)
            cut = took and len(roles) - 1 < t + 4
            net = 0.0
            if "sales" in h:
                mine, theirs = trade(h)
                net = mine - theirs / 3
                r["net"] += net
                r["trader_coins"] += h["coins"]
            for key, v in dict(
                risk=risk,
                block=block,
                took=risk and took,
                block_took=block and took,
                solo4=solo,
                risk4=risk and solo,
                block4=block and solo,
                cut=risk and cut,
                risk_cross=risk and cross,
            ).items():
                r[key] += int(v)
            after = nxt["role"] if nxt else "end"
            cap = after == "captain" and "prod" in h
            if "prod" in h:
                k = (
                    "next_" + after
                    if after in ("captain", "trader", "craftsman")
                    else "next_other"
                    if nxt
                    else "end"
                )
                r[k] += 1
                r["cross"] += int(cross)
                if cap and nxt:
                    r["own_vp"] += nxt["vp"][i]
                    r["others_vp"] += (sum(nxt["vp"]) - nxt["vp"][i]) / 3
            emit(
                "roles",
                dict(
                    **ref,
                    idx=t,
                    rd=h["r"],
                    role=h["role"],
                    avail=h["avail"],
                    coins=h["coins"],
                    sales=h.get("sales"),
                    net=net,
                    risk=risk,
                    block=block,
                    same=h["same"],
                    last=h["last"],
                    after=after,
                    next_seat=nxt["i"] if nxt else None,
                    next_model=roster[nxt["i"]] if nxt else None,
                    cross=cross,
                    cut=cut,
                    gain=gain,
                    others=other,
                    solo4=solo,
                    vp=h.get("vp"),
                    harbor=h.get("harbor"),
                    ship=h.get("ship"),
                    next_vp=nxt["vp"] if cap and nxt else None,
                ),
            )
        shop = [v for v in a["shops"] if v["i"] == i]
        bu = [b for b in a["builds"] if b["i"] == i]
        by = {b["kind"]: b for b in bu}
        r.update(
            save=sum(b["save"] for b in bu),
            large=sum(b["large"] for b in bu),
            small_market=int("small_market" in by),
            large_market=int("large_market" in by),
        )
        for k in ("factory", "harbor"):
            b = by.get(k)
            r[k] = int(bool(b))
            r[k + "_legal"] = sum(k in v["legal"] for v in shop)
            r[k + "_paid"] = b["cost"] if b else None
            r[k + "_round"] = b["r"] if b else None
            r[k + "_staff"] = a["staff"].get(f"{i}/{k}")
            if b:
                check(r[k + "_legal"] > 0, "shop")
        fac = by.get("factory")
        limit = fac["idx"] if fac else len(roles)
        early = [
            h["prod"][i] for h in prod if h["r"] <= 8 and h["idx"] < limit and sum(h["prod"][i])
        ]
        r["early"] = market(early[-1] if early else [])
        e = a["end8"][i] if a["end8"] and (not fac or fac["r"] > 8) else None
        r["layout8"] = market(e["now"]) if e else None
        r["potential8"] = kinds(e["potential"]) if e else None
        r["end8"] = e
        post = [h for h in prod if h["idx"] > limit]
        r["cash"] = sum(h["cash"][i] for h in prod)
        check(sum(h["cash"][i] for h in post) == r["cash"], "timing")
        if r["cash"]:
            check(bool(r["factory_staff"]), "activation")
        if r["harbor_vp"]:
            check(bool(r["harbor_staff"]), "harbor active")
        for k in ("active", "follow"):
            rows = [h for h in prod if (h["i"] == i) == (k == "active")]
            r[k] = len(rows)
            r[k + "_made"] = sum(sum(h["prod"][i]) > 0 for h in rows)
            r[k + "_types"] = sum(kinds(h["prod"][i]) for h in rows)
            r[k + "_barrels"] = sum(sum(h["prod"][i]) + h["extra"][i] for h in rows)
            r[k + "_income"] = sum(h["cash"][i] for h in rows)
        for h in prod:
            goods = h["prod"][i]
            emit(
                "production",
                dict(
                    **ref,
                    idx=h["idx"],
                    rd=h["r"],
                    chooser=h["i"],
                    goods=goods,
                    types=kinds(goods),
                    barrels=sum(goods),
                    extra=h["extra"][i],
                    owned=h["idx"] > limit,
                    staff=h["factory"][i],
                    cash=h["cash"][i],
                ),
            )
        check(
            r["active"]
            == r["craftsman"]
            == sum(
                r[k] for k in ["next_captain", "next_trader", "next_craftsman", "next_other", "end"]
            ),
            "phases",
        )
        emit("seats", r)
        if not fac:
            continue
        c = fac["cap"]
        cost = fac["cost"]
        total = 0
        pay = None
        for j, h in enumerate(post, 1):
            total += h["cash"][i]
            if pay is None and total >= cost:
                pay = j
        pre = sum(h["cash"][i] for h in post if h["idx"] < final)
        d = [kinds(h["prod"][i]) for h in post]
        now = kinds(c["now"])
        later = any(b["large"] and b["idx"] > limit for b in bu)
        emit(
            "factories",
            dict(
                **ref,
                rd=fac["r"],
                idx=limit,
                period=band(fac["r"]),
                capacity=c,
                now=now,
                potential=kinds(c["potential"]),
                level=level(now),
                early=r["early"],
                cost=cost,
                staff=r["factory_staff"],
                n=len(post),
                working=sum(h["factory"][i] for h in post),
                cash=total,
                pre=pre,
                paid_at=pay,
                prepaid=pre >= cost,
                recovered=total >= cost,
                no_later=final <= limit,
                no_legal=not any(v["idx"] > limit and v["legal"] for v in shop),
                large=later,
                types=d,
                ever3=any(v >= 3 for v in d),
                barrels=sum(sum(h["prod"][i]) + h["extra"][i] for h in post),
                normal=sum(sum(h["prod"][i]) for h in post),
                first=d[0] if d else None,
                bonus=bonus,
                share=r["share"],
            ),
        )


def extract(formal: bool) -> None:
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    path = DEST if formal else DEST.parent / "qdf_test"
    path.mkdir(exist_ok=True, parents=True)
    plan = read("schedule.json")
    check(plan == schedule() and read("assets.json") == assets(), "schedule and identity")
    raw, review = ("formal", "review") if formal else ("qual-play-1", "qual-audit-1")
    ids = sha(dual("identity.json"))
    rows = sum(plan["formal"], []) if formal else plan["engineering"]
    names = {p["uid"] for p in rows}
    if formal:
        check(source() == read("freeze.json")["source"], "source")
        for root in (raw, review):
            seal = read(root + "/seal.json")
            check(set(seal) == names, "seal")
            for side in OUT:
                for suffix in ("gz", "json"):
                    check(
                        {f.stem for f in (side / root / "units").glob("*." + suffix)} == names,
                        "units",
                    )
            for uid, v in seal.items():
                check(read(root + "/units/" + uid + ".json")["sha"] == v, "sealed digest")
    counts: dict[str, int] = {}
    with ExitStack() as stack:
        writers: dict[str, Any] = {}

        def emit(key: str, row: Row) -> None:
            if key not in writers:
                w = csv.DictWriter(
                    stack.enter_context(
                        (path / (key + ".csv")).open("w", encoding="utf-8-sig", newline="")
                    ),
                    fieldnames=list(row),
                )
                w.writeheader()
                writers[key] = w
            writers[key].writerow(
                {
                    k: json.dumps(v, separators=(",", ":"))
                    if isinstance(v, (list, dict))
                    else int(v)
                    if type(v) is bool
                    else v
                    for k, v in row.items()
                }
            )
            counts[key] = counts.get(key, 0) + 1

        for j, p in enumerate(rows):
            if j % 48 == 0:
                check(free() > 5 * 2**30, "ram")
            rec = fetch(raw, p)
            validate(rec, p)
            a = fetch(review, p)
            check(
                rec["identity"] == ids
                and rec["terminal"] == a["terminal"]
                and rec["board"] == a["board"]
                and a["uid"] == p["uid"],
                "audit",
            )
            for root in (raw, review):
                check(
                    read(root + "/units/" + p["uid"] + ".json")["terminal"] == a["terminal"],
                    "receipt",
                )
            project(p, a, emit)
    check(counts["games"] == len(names) == len(rows) and counts["seats"] == 4 * len(rows), "counts")
    result = stats(path / "seats.csv", 30000 if formal else 100, formal)
    (path / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    (path / "validation.json").write_text(
        json.dumps(
            dict(
                counts=counts,
                unique=len(names),
                excluded=plan["excluded"],
                identity=ids,
                plan=sha(dual("schedule.json")),
                illegal=0,
                missing=0,
                score_mismatch=0,
                terminal_mismatch=0,
            ),
            indent=2,
        ),
        encoding="utf8",
    )
    print(counts)


if __name__ == "__main__":
    extract(sys.argv[1] == "sealed")
