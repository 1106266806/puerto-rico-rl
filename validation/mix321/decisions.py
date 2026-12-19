"""Compare two policies on the same logged actor's information and legal actions."""

from __future__ import annotations

import json
from collections import Counter, defaultdict

from readback import BC, JOINT, OUT, ROOT, Row, load, select, verify

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import Role

REPORT = ROOT / "reports/evidence/mix321"
TILE = "choose_plantation_or_quarry"
ROLE = "choose_role"
BUILD = "choose_building_or_pass"
MEMBERS = ("BB", "BC", "B0", "CB", "CC", "C0")
Count = Counter[str]


def label(r: Row, a: int) -> str:
    """Collapse market slots with equal goods. A Pass is always distinct from a quarry."""
    if a == 112:
        return "pass"
    if r["kind"] == TILE:
        return "quarry" if a == 16 else str(r["tiles"][a - 17])
    if r["kind"] == ROLE:
        return list(Role)[a].value
    if r["kind"] == BUILD:
        return list(BUILDING_CATALOG)[a - 32].value
    return str(a)


def include(c: Count, r: Row) -> None:
    v = r["top"]
    same = r["same"]
    meta = (
        ("n", True),
        ("different", v[0] != v[4]),
        ("input_equal", same),
        ("equal_disagree", same and v[0] != v[4]),
        ("change_B", v[0] != v[1]),
        ("change_C", v[4] != v[3]),
        ("zero_B", v[0] != v[2]),
        ("zero_C", v[4] != v[5]),
        ("both_C", v[1] != v[4]),
        ("both_B", v[0] != v[3]),
        ("both_zero", v[2] != v[5]),
        ("exact_native_pair_after_C", v[0] != v[4] and v[1] == v[0]),
        ("agreed_after_C", v[0] != v[4] and v[1] == v[4]),
        ("agreed_after_B", v[0] != v[4] and v[0] == v[3]),
        ("single", r.get("single", False)),
    )
    for k, flag in meta:
        c[k] += int(flag)


def subset(r: Row) -> list[str]:
    out = ["all", r["kind"]]
    if r["kind"] == TILE and "corn" in r["tiles"]:
        out.append("corn_open")
        if 16 in r["ids"]:
            out.append("corn_quarry")
            if r["turn"] <= 4:
                out.append("early_corn_quarry")
    if r["kind"] == ROLE and 3 in r["ids"] and 5 in r["ids"]:
        out.append("make_or_ship")
    return out


def first_diff(a: Row, b: Row, left: Row, right: Row) -> Row:
    """Only compare the common prefix before any divergent action is executed."""
    p, q = a["spec"], b["spec"]
    verify(
        all(p[k] == q[k] for k in ("seed", "seat", "namespace", "random_seed", "group", "i")),
        "pair",
    )
    verify(
        all(
            x == y
            for j, (x, y) in enumerate(zip(p["seats"], q["seats"], strict=True))
            if j != p["seat"]
        ),
        "rivals",
    )
    for j, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=False)):
        if x == y:
            continue
        r, s = (next(t for t in data["rows"] if t["step"] == j) for data in (left, right))
        verify(
            all(r[k] == s[k] for k in ("top", "ids", "kind", "turn", "same", "discard", "left")),
            "common position",
        )
        verify(x == r["top"][0] and y == s["top"][4], "pair choice")
        return dict(
            group=p["group"],
            i=p["i"],
            step=j,
            turn=r["turn"],
            kind=r["kind"],
            b=label(r, x),
            c=label(r, y),
            same=r["same"],
            discard=r["discard"],
            bswap=r["top"][0] != r["top"][1],
            cswap=r["top"][4] != r["top"][3],
        )
    verify(a["actions"] == b["actions"], "strict prefix")
    return dict(group=p["group"], i=p["i"], kind="identical")


def summarize() -> Row:
    tally: dict[str, dict[str, Count]] = defaultdict(lambda: defaultdict(Counter))
    first: list[Row] = []
    choices: dict[str, dict[str, Count]] = defaultdict(lambda: defaultdict(Counter))
    examples: list[Row] = []
    groups: Counter[str] = Counter()
    for block in range(38):
        games = select(block)
        recs = load("policy", block)
        verify(len(games) == len(recs) == 48, "block")
        for j, (z, h) in enumerate(zip(games, recs, strict=True)):
            verify(z["spec"]["uid"] == h["uid"] and h["group"] == z["spec"]["group"], "input")
            g = h["group"]
            groups[g] += 1
            if h["focal"] == BC[0]:
                first.append(first_diff(z, games[j + 1], h, recs[j + 1]))
            if g in JOINT:
                cohort = ["Joint", g]
            else:
                cohort = ["Replacement", g]
            for r in h["rows"]:
                verify(
                    z["actions"][r["step"]]
                    == r["actual"]
                    == r["top"][0 if r["actor"] == BC[0] else 4],
                    "logged choice",
                )
                verify(all(t in r["ids"] for t in r["top"]), "invalid choice")
                if r["kind"] == TILE:
                    verify(
                        (r["top"][0] != r["top"][4])
                        == (label(r, r["top"][0]) != label(r, r["top"][4])),
                        "aliased tile",
                    )
                for section in [*cohort, "All"]:
                    include(tally[section]["all"], r)
                if g in JOINT:
                    for name in subset(r)[1:]:
                        for section in [g, "Joint"]:
                            include(tally[section][name], r)
                        if r["kind"] in (ROLE, TILE, BUILD):
                            opt = choices[g][name]
                            for column, v in zip(MEMBERS, r["top"], strict=True):
                                opt[column + "_" + label(r, v)] += 1
                            a, b = label(r, r["top"][0]), label(r, r["top"][4])
                            if a != b:
                                opt["B_" + a + "__C_" + b] += 1
                    if r["kind"] in (TILE, ROLE) and (
                        r["top"][0] != r["top"][1] or r["top"][3] != r["top"][4]
                    ):
                        examples.append(
                            dict(
                                uid=h["uid"],
                                step=r["step"],
                                turn=r["turn"],
                                kind=r["kind"],
                                actor=r["actor"],
                                picks=[label(r, x) for x in r["top"]],
                            )
                        )
                    if g == "JRandom":
                        for key in ("actor_" + r["actor"], "actor_" + r["actor"] + "_" + r["kind"]):
                            include(tally[g][key], r)
                        if r["kind"] in (TILE, ROLE, BUILD):
                            for who in ["BB", "CC"]:
                                a = r["top"][MEMBERS.index(who)]
                                choices[g]["from_" + r["actor"]][who + "_" + label(r, a)] += 1
    verify(sum(groups.values()) == 1824 and len(first) == 608, "scope")
    return dict(
        order=MEMBERS, groups=groups, tally=tally, choices=choices, first=first, examples=examples
    )


def brief(obj: Row) -> Row:
    first = obj["first"]
    tables = {}
    for g in ["JRandom", "JN0", "Joint", "Replacement", "All"]:
        t = obj["tally"][g]
        tables[g] = {
            k: v
            for k, v in t.items()
            if k
            in (
                "all",
                ROLE,
                BUILD,
                TILE,
                "corn_quarry",
                "early_corn_quarry",
                "make_or_ship",
                "choose_craftsman_production",
                "choose_shipment",
                "colonist_allocation",
                "actor_B10",
                "actor_C10",
            )
        }
    common = {}
    for g in ("EEE", "EER", "EEH", "ERH", "all"):
        rows = [r for r in first if g == "all" or r["group"] == g]
        common[g] = dict(
            n=len(rows),
            categories=Counter(r["kind"] for r in rows),
            equal=sum(r.get("same", False) for r in rows),
            no_discard=sum(r.get("discard") == 0 for r in rows),
            swapped=sum(r.get("bswap", False) or r.get("cswap", False) for r in rows),
            actions=Counter(r.get("b", "") + " vs " + r.get("c", "") for r in rows).most_common(8),
        )
    return dict(
        order=MEMBERS,
        groups=obj["groups"],
        tally=tables,
        first=common,
        examples=obj["examples"],
        choices={
            k: {
                m: n
                for m, n in v.items()
                if m in (ROLE, "corn_quarry", "early_corn_quarry", "make_or_ship", TILE)
            }
            for k, v in obj["choices"].items()
            if k in ("JRandom", "JN0")
        },
    )


if __name__ == "__main__":
    result = summarize()
    (OUT / "decisions.json").write_text(json.dumps(result, sort_keys=True), encoding="utf8")
    REPORT.mkdir(exist_ok=True, parents=True)
    (REPORT / "policy.json").write_text(
        json.dumps(brief(result), indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    print("paired prefixes and choices verified", result["groups"])
