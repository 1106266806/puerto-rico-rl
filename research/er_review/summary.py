"""Aggregate only already verified economic ledgers. No simulator or network."""

import csv
import io
import json
from collections import Counter, defaultdict

from independent import b, rows


def savecsv(name, items):
    entries = list(items)
    s = io.StringIO()
    w = csv.DictWriter(s, list(dict.fromkeys(k for x in entries for k in x)), restval=0)
    w.writeheader()
    w.writerows(entries)
    b.put("review/" + name + ".csv", s.getvalue().encode("utf-8-sig"))


def period(r):
    return ["1-4", "5-8", "9-12", "13+"][min(3, (int(r["round"]) - 1) // 4)]


def summarize():
    count = defaultdict(Counter)
    unique = defaultdict(set)

    def add(topic, r, kind="", **kwargs):
        arm = r["arm"]
        for band in ["all"] + (
            [period(r)] if "round" in r and r["round"] and int(r["round"]) > 0 else []
        ):
            k = topic, arm, kind, band
            c = count[k]
            c["n"] += 1
            c.update(kwargs)
            unique[k].add(int(r["index"]))

    def ix(r):
        return r["arm"], r["index"]

    bigs = {}
    money = defaultdict(set)
    for r in rows("big"):
        k = ix(r) + (r["action"],)
        bigs[k] = r
        for group in ("all", r["group"], r["asset"]):
            add(
                "big",
                r,
                group,
                mayor=int(int(r["mayors"]) > 0),
                ever=int(bool(r["first_staff"])),
                active=int(r["active"]),
                university=int(r["university"]),
                immediate=int(r["immediate"]),
                own=int(int(r["own_mayor"]) > 0),
                choice=int(int(r["opportunities"]) > 0),
                no_choice_empty=int(r["status"] == "no_mayor" and not int(r["opportunities"])),
                bypass_empty=int(r["status"] == "no_mayor" and int(r["opportunities"]) > 0),
                withdrawn=int(r["status"] == "withdrawn"),
                never=int(r["status"] == "never"),
                zero=int(not int(r["reward"])),
                reward=int(r["reward"]),
                fills=int(r["fills"]),
                trigger=int(r["triggered"]),
                mechanical=int(r["mechanical"]),
            )
    for r in rows("money"):
        if r["source"] == "initial":
            continue
        for kind in ("all", r["source"]):
            add(
                "money",
                r,
                kind,
                coins=int(r["value"]),
                spent=int(r["spent"]),
                next_builder=int(bool(r["builder"])),
                any_gap=int(bool(json.loads(r["gaps"]))),
                bought=int(bool(r["purchase"])),
                active=int(r["active"] or 0),
                direct=float(r["income"]),
                face=float(r["face"]),
                reward=float(r["reward"]),
                **{r["status"]: 1},
            )
        if int(r["critical"]):
            for band in ("all", period(r)):
                money[r["arm"], band].add((r["index"], r["purchase"]))
    for (a, band), s in money.items():
        count["money", a, "all", band]["distinct_purchases"] = len(s)
    for r in rows("cash"):
        positive = int(r["cost"]) > 0
        add(
            "cash",
            r,
            r["asset"] + "_" + r["cutoff"],
            positive=int(positive),
            amount=int(r["amount"]),
            cost=int(r["cost"]),
            recovered=int(r["paid"] or 0),
            zero_hits=int(not int(r["hits"])),
            hits=int(r["hits"]),
            absent=int(r["no_builder"]),
            automatic=int(r["auto_only"]),
            **{"reason_" + r["reason"]: 1},
        )
    for r in rows("triggers"):
        add(
            "triggers",
            r,
            r["asset"],
            events=int(int(r["amount"]) > 0),
            amount=int(r["amount"]),
            **{"cause_" + r["reason"]: 1},
        )
    for r in rows("quarry"):
        add(
            "mine",
            r,
            min(int(r["tier"]), 3),
            saved=int(r["saved"]),
            zero=int(not int(r["saved"])),
            changed=int(r["decisive"]),
            active_builds=int(r["staffed"]),
        )
    for r in rows("hospice"):
        add(
            "hospice",
            r,
            uses=len(json.loads(r["uses"])),
            triggered=int(bool(json.loads(r["uses"]))),
            options=len(json.loads(r["options"])),
            staff=int(bool(r["first_staff"])),
            active=int(r["active"]),
        )
    for r in rows("trade"):
        own = r["owner"] == r["seat"]
        add(
            "trade",
            r,
            "own" if own else "follow",
            **{r["status"]: 1},
            coins=float(r["own"]),
            others=float(r["mean"]),
            most=float(r["highest"]),
            champion=float(r["strongest"]),
            net=float(r["net"]),
            large=int(bool(r["large"])),
            staffed=int(r["active"] or 0),
            critical=int(r["critical"] or 0),
            reward=int(r["reward"] or 0),
        )
    for r in rows("mix"):
        k = [q[0] for q in json.loads(r["order"])]
        sim = json.loads(r["simultaneous"])
        fac = "factory" in k
        lm = "large_market" in k
        sm = "small_market" in k
        add(
            "mix",
            r,
            small_factory=int(sm and fac),
            small_large=int(sm and lm),
            factory_large=int(fac and lm),
            factory_first=int(fac and lm and k.index("factory") < k.index("large_market")),
            joint_offer=int(bool(sim)),
            picked_f=int(bool(sim) and sim[0][2] == "factory"),
            picked_l=int(bool(sim) and sim[0][2] == "large_market"),
        )
    for r in rows("shipping"):
        if r["good"] == r["rich"]:
            add(
                "high_ship",
                r,
                r["rich"],
                forced_last=int(r["forced_last"]),
                alternative=int({"True": True, "False": False}[r["alternate"]]),
            )
        else:
            add(
                "other_ship",
                r,
                r["rich"],
                kept=int(int(r["kept"]) > 0),
                sold=int(bool(r["sale"])),
                alternate=int({"True": True, "False": False}[r["alternate"]]),
            )
    for r in rows("role_options"):
        add(
            "choose",
            r,
            r["role"],
            legal=int(r["legal"]),
            opportunities=int(r["options"]),
            picked=int(r["picked_optional"]),
            all_selected=int(r["picked"]),
        )
    for r in rows("windows"):
        if r["window"] != "current" and not (
            r["role"] == "craftsman" and r["window"] == "production"
        ):
            continue
        if not int(r["length"]):
            continue
        fields = {}
        for k in ("cash", "change", "chips", "face"):
            for tag, y in zip(
                ["self", "others", "highest", "champion", "net", "versus_peak", "versus_champ"],
                json.loads(r[k]),
                strict=True,
            ):
                fields[k + "_" + tag] = y
        add(
            "benefit",
            r,
            r["role"] + "_" + r["window"] + ("_own" if r["owner"] == r["seat"] else "_follow"),
            **fields,
        )
    for r in rows("production"):
        if r["player"] != r["seat"]:
            continue
        add(
            "production",
            r,
            "own" if r["owner"] == r["seat"] else "follow",
            repeated=int(r["repeated"]),
            missed=int(r["missed"]),
            first=int(r["chooser"] == r["seat"]),
            sold=int(bool(r["first_sale"])),
            shipped=int(bool(r["first_ship"])),
            **{"next_" + r["role"]: 1},
        )
    for r in rows("build_turn"):
        add(
            "build",
            r,
            auto=int(r["auto"]),
            pass_choice=int(
                bool(r["turn"]) and not any(q[1] == int(r["seat"]) for q in json.loads(r["taken"]))
            ),
            preempted=int(bool(json.loads(r["preempted"]))),
        )
    for topic in sorted({k[0] for k in count}):
        savecsv(
            topic,
            (
                dict(arm=a, kind=k, period=band, games=len(unique[t, a, k, band]), **c)
                for (t, a, k, band), c in count.items()
                if t == topic
            ),
        )
    b.save(
        "review/summary.json",
        {"|".join(map(str, k)): dict(c, games=len(unique[k])) for k, c in count.items()},
    )


if __name__ == "__main__":
    summarize()
