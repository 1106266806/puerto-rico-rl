"""Separate object review. No learner, GPU, model forward pass or sampling."""

import csv
from collections import Counter, defaultdict
from statistics import mean

from land_ops import get, gzip, io, json, pair, raw, read, require, sha
from puerto_rico.core import legal_actions
from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseRole,
    SellGood,
    ShipGoods,
    SubmitColonistAllocation,
    SubmitStoragePlan,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.scoring import large_building_bonus, score_player
from puerto_rico.rl.expert_pool_storage_v2 import (
    action_from_dict,
    apply_action,
    new_game,
    state_hash,
)


def object_at(k):
    r = get(k + ".ref")
    data = read(k + ".gz")
    require(r["key"] == k and sha(data) == r["sha"], "object")
    return json.loads(gzip.decompress(data))


def replay(g):
    p = g["spec"]
    s = new_game(seed=p["seed"])
    j = p["seat"]
    opportunities = defaultdict(list)
    b: Counter[str] = Counter()
    phases = []
    alloc = []
    for actor, _act, n, idx in g["trace"]:
        opportunities[idx].append((actor, n))
    for i, record in enumerate(g["actions"]):
        a = action_from_dict(record)
        actor = s.pending_decision.actor
        require(all(w == actor for w, n in opportunities[i]) and opportunities[i], "actor")
        free = any(n > 1 for w, n in opportunities[i])
        if isinstance(a, ChooseRole):
            phases.append(dict(role=a.role.value, actor=actor))
            if j == actor and free:
                roles = {z.role.value for z in legal_actions(s, j)}
                for v in ("craftsman", "trader", "builder", "mayor", "captain"):
                    if v in roles:
                        b[v + "_eligible"] += 1
                        b[v + "_pick"] += int(v == a.role.value)
        if actor == j:
            b["free" if free else "forced"] += 1
            if isinstance(a, SubmitStoragePlan) and free:

                def rich(x):
                    return x.value in ("coffee", "tobacco")

                if any(rich(x) and n for x, n in s.players[j].goods.items()):
                    b["storage"] += 1
                    b["kept"] += int(any(rich(x) and n for x, n in a.goods_by_type))
            if isinstance(a, SubmitColonistAllocation):
                alloc.append((s.round_index, free))
            if isinstance(a, BuildBuilding) and BUILDING_CATALOG[a.building].is_large:
                phases[-1]["big"] = True
            if isinstance(a, (ShipGoods, UseWharf)):
                b["shipping_choice" if free else "shipping_forced"] += 1
            if isinstance(a, SellGood):
                b["sale_choice" if free else "sale_forced"] += 1
        old = len(s.events)
        apply_action(s, a)
        for e in s.events[old:]:
            kind = e.event_type.value
            if kind == "good_sold":
                phases[-1].setdefault("sold", []).append(e.player)
                if e.player == j:
                    b["coins"] += e.doubloons
            if kind == "goods_produced" and e.player == j:
                b["own_production" if phases[-1]["actor"] == j else "other_production"] += sum(
                    n for _, n in e.goods
                )
            if kind == "game_end_triggered":
                b["end_action"] += int(j == actor)
                b["end_role"] += int(phases[-1]["actor"] == j)
                b["end_free"] += int(j == actor and free)
                b["end_phase"] = phases[-1]["role"]
    require(state_hash(s) == g["state_hash"], "replay")
    for i, ph in enumerate(phases):
        if j in ph.get("sold", []):
            b["sales"] += 1
            b["alone"] += int(len(ph["sold"]) == 1)
            b["conversion"] += int(any(f.get("big") for f in phases[i + 1 : i + 4]))
    player = s.players[j]
    b["last_alloc"] = int(any(rd == s.round_index and free for rd, free in alloc))
    b["big_owned"] = sum(BUILDING_CATALOG[x.kind].is_large for x in player.buildings)
    b["big_active"] = sum(
        BUILDING_CATALOG[x.kind].is_large and x.occupied for x in player.buildings
    )
    b["rounds"] = s.round_index
    scores = [score_player(x) for x in s.players]
    keys = [(scores[x.seat], x.doubloons + x.total_goods) for x in s.players]
    share = (keys[j] == max(keys)) / keys.count(max(keys))
    rank = 1 + sum(v > keys[j] for v in keys)
    require(
        share == g["win"] == g["reward"]
        and rank == g["rank"]
        and [tuple((x[0], x[4])) for x in g["board"]] == keys,
        "independent",
    )
    return dict(
        seed=p["rep"],
        opening=p["seed"],
        index=p["index"],
        seat=j,
        model=g["label"],
        table=g["table"],
        weight=g["weight"],
        hash=g["state_hash"],
        share=share,
        rank=rank,
        last=int(keys[j] == min(keys)),
        vp=scores[j],
        margin=scores[j] - mean(scores[:j] + scores[j + 1 :]),
        chips=player.secret_vp,
        bonus=large_building_bonus(player),
        building=scores[j] - player.secret_vp - large_building_bonus(player),
        **b,
    )


def export(name, rows):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for x in rows for k in x)), restval=0)
    w.writeheader()
    w.writerows(rows)
    pair("delivery/" + name + ".csv", f.getvalue().encode("utf-8-sig"))


def review(stage, j, t):
    schedule = get("schedule.json")[stage + str(j)]
    if stage == "eval":
        k = f"eval/{j}/{t:03}"
        v = object_at(k)
        expected = [(s, a, b) for s in schedule[t * 4 : t * 4 + 4] for a in "OGS" for b in "QC"]
        locks = get("locked.json")[str(j)]
        for g, (s, a, b) in zip(v["games"], expected, strict=True):
            require(
                g["spec"] == s and g["label"] == a and g["table"] == b and g["weight"] == locks[a],
                "pair",
            )
        return [replay(g) for g in v["games"]]
    raise ValueError(stage)


def curves():
    out = []
    for j in range(1, 4):
        for a in "GS":
            h = get("inputs.json")["C"][0]
            steps = 18916
            for t in range(32):
                k = f"train/{j}/{a}/{t + 1:03}"
                v = object_at(k)
                games = v["games"]
                require(
                    [g["spec"] for g in games]
                    == get("schedule.json")["train" + str(j)][16 * t : 16 * t + 16],
                    "train schedule",
                )
                require(v["spec"] == ["train", j, t, a, h], "parent")
                for g in games:
                    s = g["spec"]["seat"]
                    keys = [(x[0], x[-1]) for x in g["board"]]
                    require(
                        g["weight"] == h
                        and g["reward"] == (keys[s] == max(keys)) / keys.count(max(keys))
                        and g["table"] == ("Q" if a == "S" else "R")
                        and g["choices"] == sum(w == s and n > 1 for w, _, n, _ in g["trace"]),
                        "training",
                    )
                r = v["report"]
                steps += r["steps"]
                h = v["model"]
                raw(h)
                out.append(
                    dict(
                        seed=j,
                        arm=a,
                        batch=t + 1,
                        games=16 * (t + 1),
                        steps=steps,
                        share=mean(g["reward"] for g in games),
                        changed=r["changed"],
                        choices=r["n"],
                        **r["metric_means"],
                    )
                )
            require(get("locked.json")[str(j)][a] == h, "endpoint")
    export("curves", out)
    return out
