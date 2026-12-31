"""Cold F replay by event sequence, independent of the primary extractor."""

from collections import Counter

import base as b

from puerto_rico.core.catalog import BUILDING_CATALOG as cat
from puerto_rico.core.catalog import GOODS_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus


def independent(i, a):
    g, row = b.game(i, a)
    spec = g["spec"]
    j = spec["seat"]
    s = new_game(seed=spec["seed"])
    p = s.players[j]
    t = -1
    mayors = []
    builds = []
    Counter()
    staff = []
    earned = [0] * 4
    role = None
    active = set()
    mine = []
    harbor = []
    earned_events = []
    for k, x in enumerate(g["actions"]):
        actor = s.pending_decision.actor
        if x["action_type"] == "choose_role":
            t += 1
            owner = actor
            role = x["role"]
            if role == "mayor":
                mayors.append([k, owner])
        active = {v.kind.value for v in p.buildings if v.colonists > 0}
        before = p.doubloons
        start = len(s.events)
        apply_action(s, action_from_dict(x))
        if actor == j and x["action_type"] in (
            "use_university",
            "submit_colonist_allocation",
            "use_hospice",
            "build_building",
        ):
            staff.append(
                [
                    k,
                    t,
                    x["action_type"],
                    sorted(y.kind.value for y in p.buildings if y.colonists),
                    sum(bool(z.colonists) for z in p.quarries),
                ]
            )
        for e in s.events[start:]:
            kind = e.event_type.value
            if kind == "victory_points_earned":
                earned[e.player] += e.amount
            if getattr(e, "player", None) != j:
                continue
            if kind == "building_built":
                costs = [
                    max(
                        0,
                        cat[e.building].cost
                        - int(j == owner)
                        - min(v, cat[e.building].quarry_discount_limit),
                    )
                    for v in range(1 + sum(q.colonists > 0 for q in p.quarries))
                ]
                b.ck(costs[-1] == before - p.doubloons == e.cost_paid, "cost")
                builds.append(
                    [
                        k,
                        t,
                        e.building.value,
                        e.cost_paid,
                        [x - y for x, y in zip(costs[:-1], costs[1:], strict=True)],
                    ]
                )
            if kind == "plantation_taken" and e.plantation.value == "quarry":
                mine.append([k, t, len(p.quarries)])
            if kind == "goods_produced" and x["action_type"] == "produce_goods":
                if p.doubloons > before:
                    earned_events.append([k, "factory", p.doubloons - before])
            if kind == "good_sold":
                extra = e.doubloons - GOODS_CATALOG[e.good].trading_price - int(owner == j)
                b.ck(
                    extra == int("small_market" in active) + 2 * int("large_market" in active),
                    "market",
                )
                if extra % 2:
                    earned_events.append([k, "small_market", 1])
                if extra >= 2:
                    earned_events.append([k, "large_market", 2])
            if kind == "goods_shipped" and "harbor" in active:
                harbor.append(k)
    score = [
        earned[z.seat] + sum(cat[q.kind].vp for q in z.buildings) + large_building_bonus(z)
        for z in s.players
    ]
    b.ck(
        score == [g["scores"][str(x)] for x in range(4)] and state_hash(s) == g["state_hash"],
        "score",
    )
    big = [
        [
            k,
            int(any(m > k for m, _ in mayors)),
            int(any(z.kind.value == name and z.occupied for z in p.buildings)),
        ]
        for k, t, name, c, save in builds
        if cat[name].is_large
    ]
    return dict(
        i=i,
        a=a,
        staff=staff,
        mine=mine,
        builds=builds,
        earn=earned_events,
        harbor=harbor,
        score=score,
        big=big,
        hash=state_hash(s),
    )


def compare(r, v):
    j = r["j"]
    core = dict(
        i=r["i"],
        a=r["a"],
        staff=r["staff"],
        mine=r["ore"],
        builds=[[z["ix"], z["t"], z["name"], z["cost"], z["mine"]] for z in r["buys"]],
        earn=[
            [k, name, value]
            for k, _, _, name, value in r["income"]
            if name in ("factory", "small_market", "large_market")
        ],
        harbor=[k for h in r["ph"] for k, w, _, _, _, _, extra in h["ships"] if w == j and extra],
        score=[x[0] for x in r["board"]],
        big=[
            [
                z["ix"],
                int(any(y["role"] == "mayor" for y in r["ph"][z["t"] + 1 :])),
                int(z["name"] in r["ph"][-1]["endOn"]),
            ]
            for z in r["buys"]
            if z["size"] == 2
        ],
        hash=r["hash"],
    )
    b.ck(v == core, (r["i"], r["a"], [k for k in core if core[k] != v[k]]))
