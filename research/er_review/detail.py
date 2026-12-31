"""Additional denominator and timing tables, from frozen compact facts only."""

import csv
import gzip
import io
from collections import Counter, defaultdict

from independent import b
from main import data
from summary import savecsv


def more():
    q = defaultdict(Counter)
    events = {}
    examples = {}

    def putcase(kind, flag, i, a, j, h, ix, v):
        if a != "Q":
            return
        tag = (kind, int(flag))
        if tag not in examples or (i, ix) < (examples[tag]["index"], examples[tag]["action"]):
            examples[tag] = dict(
                kind=kind,
                success=int(flag),
                index=i,
                arm=a,
                seat=j,
                round=h["rd"],
                action=ix,
                value=v,
            )

    def open_table(k, fields):
        buf = io.BytesIO()
        f = io.TextIOWrapper(
            gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=1, mtime=0),
            encoding="utf8",
            newline="",
        )
        w = csv.writer(f)
        w.writerow(fields.split())
        events[k] = (f, buf)
        return w.writerow

    builds = open_table(
        "chronology",
        "index arm seat opportunity first_bought first_sale first_market first_staff first_sale_after_staff first_factory_large first_choice",
    )
    phase = open_table(
        "economy_turns",
        "index arm seat phase action round role owner trigger eligible opportunity automatic status",
    )
    fire = open_table("use", "index arm seat action round asset opportunities count definition")
    hpay = open_table("hospice_actual", "index arm seat purchase action phase round received")
    early = open_table(
        "critical",
        "index arm seat action purchase_phase round asset status critical_lots critical_total pay_after_next income face bonus",
    )
    for u in range(3):
        for block in range(64):
            for r in data(f"work/{u}/{block:02}"):
                i, a, j = r["i"], r["a"], r["j"]
                prefix = [i, a, j]
                ph = r["ph"]
                actions = r["actions"]
                buys = {z["name"]: z for z in r["buys"]}
                builders = [t for t, h in enumerate(ph) if h["role"] == "builder"]
                first = next(
                    (h["turn"] for h in ph if h["role"] == "builder" and h["turn"] is not None),
                    None,
                )
                sold = [e[0] for h in ph for e in h["sales"] if e[1] == j]
                small = buys.get("small_market", {}).get("ix")
                occupied = next((k for k, t, typ, z, m in r["staff"] if "small_market" in z), None)
                joint = next(
                    (
                        h
                        for h in ph
                        if "factory" in h.get("afford", {}) and "large_market" in h["afford"]
                    ),
                    {},
                )
                builds(
                    [
                        *prefix,
                        first,
                        r["buys"][0]["ix"] if buys else None,
                        sold[0] if sold else None,
                        small,
                        occupied,
                        next((ix for ix in sold if occupied is not None and ix > occupied), None),
                        joint.get("turn"),
                        next((e[2] for e in joint.get("taken", []) if e[1] == j), None),
                    ]
                )
                for name, z in buys.items():
                    after = [h for h in ph[z["t"] + 1 :] if name in h["active"]]
                    opts = None
                    hits = None
                    definition = "unknown"
                    if name in ("small_market", "large_market", "factory"):
                        opts = sum(
                            h["role"] == ("craftsman" if name == "factory" else "trader")
                            for h in after
                        )
                        hits = sum(src == name for _, _, _, src, v in r["income"])
                        definition = "positive_income"
                    if name == "harbor":
                        opts = sum(h["role"] == "captain" for h in after)
                        hits = sum(e[-1] for h in after for e in h["ships"] if e[1] == j)
                        definition = "bonus_points"
                    if name in ("hacienda", "university", "hospice"):
                        subset = [x for x in actions if x[0] > z["ix"] and x[2] == name + "_option"]
                        opts = len(subset)
                        hits = sum(x[3]["action_type"] == "use_" + name for x in subset)
                        definition = "accepted"
                        if name == "hospice":
                            for ix, t, _, choice, _ in subset:
                                hpay(
                                    [
                                        *prefix,
                                        z["ix"],
                                        ix,
                                        t,
                                        ph[t]["rd"],
                                        int(choice["action_type"] == "use_hospice"),
                                    ]
                                )
                    if name == "office":
                        opts = sum(h["role"] == "trader" for h in after)
                        hits = sum(
                            any(e[1] == j and e[2] in h["at"][1] for e in h["sales"])
                            for h in after
                            if h["role"] == "trader"
                        )
                        definition = "duplicate_sale"
                    if name == "construction_hut":
                        opts = sum(h["role"] == "settler" and h["owner"] != j for h in after)
                        hits = sum(ph[t]["owner"] != j and k > z["ix"] for k, t, _ in r["ore"])
                        definition = "follower_quarry"
                    if name == "wharf":
                        opts = sum(h["role"] == "captain" for h in after)
                        hits = sum(e[1] == j and e[4] is None for h in after for e in h["ships"])
                        definition = "private_ship"
                    if name in ("small_warehouse", "large_warehouse"):
                        opts = sum(h["role"] == "captain" for h in after)
                        hits = sum(
                            sum(keep) > 1
                            for h in after
                            for _, actor, loss, keep in h["waste"]
                            if actor == j
                        )
                        definition = "joint_storage_above_one"
                    if name in r["bonus"]:
                        hits = int(name in ph[-1]["endOn"])
                        definition = "occupied_at_score"
                    for g in ("indigo", "sugar", "coffee", "tobacco"):
                        if g in name:
                            opts = sum(h["role"] == "craftsman" for h in after)
                            hits = sum(
                                e[1] == j and not e[3] and g in e[2]
                                for h in after
                                for e in h["prod"]
                            )
                            definition = "joint_output"
                    fire([*prefix, z["ix"], z["rd"], name, opts, hits, definition])
                    c = q[a, "trigger", name]
                    c.update(bought=1, observed=int(hits is not None), hits=hits or 0)
                    if name == "factory":
                        kinds = z["kinds"]
                        later = max([y.get("atKinds", 0) for y in after] + [0])
                        last = max(builders)
                        earn = sum(
                            v
                            for _, t, _, source, v in r["income"]
                            if source == "factory" and t < last
                        )
                        q[
                            a, "factory_lines", str(min(3, kinds)) + "_" + str(int(later >= 3))
                        ].update(n=1, paid=int(earn >= z["cost"]), amount=earn)
                    if name == "hospice":
                        q[a, "hospice", str(min(3, (z["rd"] - 1) // 4))].update(
                            n=1,
                            used=int(bool(hits)),
                            active=int(bool(after)),
                            face_only=int(not hits),
                        )
                    prev = max([v for v in builders if v < z["t"]] + [-1])
                    lots = [
                        (ix, value)
                        for ix, t, rd, src, value in r["income"]
                        if prev < t <= z["t"] and z["bal"] - value < z["cost"]
                    ]
                    gain = sum(v for k, t, rd, src, v in r["income"] if src == name)
                    nextbuild = next((v for v in builders if v > z["t"]), len(ph))
                    early(
                        [
                            *prefix,
                            z["ix"],
                            z["t"],
                            z["rd"],
                            name,
                            int(name in ph[-1]["endOn"]),
                            len(lots),
                            sum(v for _, v in lots),
                            sum(
                                v
                                for k, t, rd, src, v in r["income"]
                                if src == name and t >= nextbuild
                            ),
                            gain,
                            z["face"],
                            r["bonus"].get(name, 0),
                        ]
                    )
                    if lots:
                        q[a, "reinvest_build", str(min(3, (z["rd"] - 1) // 4))].update(
                            n=1,
                            occupied=int(name in ph[-1]["endOn"]),
                            income=gain,
                            face=z["face"],
                            reward=r["bonus"].get(name, 0),
                        )
                for t, h in enumerate(ph):
                    role = h["role"]
                    rd = h["rd"]
                    ix = h["ix"]
                    if role not in ("builder", "trader", "craftsman", "captain"):
                        continue
                    if role == "captain":
                        turn = next((e[0] for e in h["ships"] if e[1] == j), None)
                        status = (
                            "ship"
                            if turn is not None
                            else "no_goods"
                            if not sum(h["before"][j][3:])
                            else "no_slot"
                            if not h["potential"]
                            else "blocked"
                        )
                    else:
                        turn = h["turn"]
                        field = {"builder": "taken", "trader": "sales", "craftsman": "prod"}[role]
                        status = (
                            "used"
                            if any(e[1] == j for e in h[field])
                            else "pass"
                            if turn is not None
                            else "auto"
                        )
                    phase(
                        [
                            *prefix,
                            t,
                            ix,
                            rd,
                            role,
                            h["owner"],
                            h["trigger"],
                            int(turn is not None),
                            turn,
                            int(turn is None),
                            status,
                        ]
                    )
                    q[
                        a,
                        "stage",
                        f"{role}_{int(h['owner'] == j)}_{min(3, (rd - 1) // 4)}_{h['trigger']}",
                    ][status] += 1
                    if role == "craftsman":
                        stop = next(
                            (w for w in range(t + 1, len(ph)) if ph[w]["role"] == "craftsman"),
                            len(ph),
                        )
                        for seat in range(4):
                            cash_at = h["before"][seat][0]
                            if cash_at >= 10:
                                continue
                            reached = next(
                                (
                                    v
                                    for v in range(t, stop)
                                    if ph[v]["before"][seat][0] + ph[v]["cash"][seat] >= 10
                                ),
                                None,
                            )
                            if reached is not None:
                                q[a, "reach10", "self" if seat == j else "other"]["crossings"] += 1
                    if role == "trader" and h["owner"] == j:
                        v = next(
                            (z for z in r["buys"] if t < z["t"] <= t + 3 and z["size"] == 2), None
                        )
                        putcase("trade_to_big", bool(v), i, a, j, h, ix, v["ix"] if v else None)
                for ix, t, g, _ship, alt, _n, stock, _kind in r["cargo"]:
                    for k, typ in [(3, "tobacco"), (4, "coffee")]:
                        if g == typ or stock[k] == 0:
                            continue
                        h = ph[t]
                        stop = next(
                            (w for w in range(t + 1, len(ph)) if ph[w]["role"] == "craftsman"),
                            len(ph),
                        )
                        sale = any(
                            e[1] == j and e[2] == typ for y in ph[t + 1 : stop] for e in y["sales"]
                        )
                        rival = sum(
                            e[3] + e[5] + e[6] for e in h["ships"] if e[1] != j and e[0] > ix
                        )
                        q[a, "shipping", typ + "_" + str(int(alt))].update(
                            n=1,
                            sold=int(sale),
                            lost=int(h["after"][j][3 + k] == 0),
                            rival_points=rival,
                        )
                        if alt:
                            putcase("alternative_" + typ, sale, i, a, j, h, ix, rival)
    for name, (f, buf) in events.items():
        f.close()
        b.put("review/" + name + ".csv.gz", buf.getvalue())
    savecsv(
        "detail", (dict(arm=a, topic=topic, group=k, **c) for (a, topic, k), c in sorted(q.items()))
    )
    savecsv("additional_cases", examples.values())
    print("additional tables OK", flush=True)
