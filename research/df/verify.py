"""Immutable receipt verifier. No action selection, optimizer or production writes."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from itertools import groupby

from land_ops import ARMS, DIRS, FIX, RULES, SIZES, encode, fetch, guard, pair, read, require, sha
from n09_random_evolver_audit import strategy
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus


def verify_game(g: dict, p: dict, arm: str, weights: list) -> list:
    require(
        g["spec"] == p
        and g["arm"] == arm
        and g["weights"] == weights
        and g["rules"] == RULES
        and g["replay_verified"],
        "contract",
    )
    seat = p["seat"]
    for k in [1, 2, 3]:
        a = (seat + k) % 4
        seed = int.from_bytes(
            hashlib.sha256(f"battle-evolver:{p['namespace']}:{a}".encode()).digest()[:3], "big"
        )
        actual = p["lineup"][k - 1] if p["lineup"] else strategy(p["namespace"], a)
        if actual in ("B10", "Random"):
            require(
                p["domain"].endswith("MIX")
                and str(a) not in g["rows"]
                and str(a) not in g["streams"],
                "non-Evolver",
            )
            continue
        require(g["rows"][str(a)] == actual and g["streams"][str(a)] == seed, "stream")
    st = new_game(seed=p["seed"])
    require(
        state_hash(st) == p["opening"] and g["feature"] == arm[0] and g["land"] == "C", "opening"
    )
    for raw in g["actions"]:
        apply_action(st, action_from_dict(raw))
    require(st.game_over and state_hash(st) == g["state_hash"], "hash")
    chips: Counter = Counter()
    for e in st.events:
        if e.event_type.value == "victory_points_earned":
            chips[e.player] += e.amount
    scores = {
        v.seat: chips[v.seat]
        + sum(BUILDING_CATALOG[b.kind].vp for b in v.buildings)
        + large_building_bonus(v)
        for v in st.players
    }

    def key(i: int) -> tuple:
        return scores[i], st.players[i].doubloons + sum(st.players[i].goods.values())

    order = sorted(range(4), key=key, reverse=True)
    groups = [list(t) for _, t in groupby(order, key)]
    rank = 1 + sum(key(i) > key(seat) for i in order)
    w = 1 / len(groups[0]) if rank == 1 else 0.0
    margin = (4 * scores[seat] - sum(scores.values())) / 3
    reward = (
        0.6 * ((2.5 - rank) / 1.5 + 0.25 * min(1, max(-1, margin / 20))) + 0.4 * (w - 0.25) / 0.75
    )
    require(
        groups == g["ranking_groups"]
        and scores == {int(k): v for k, v in g["scores"].items()}
        and rank == g["rank"]
        and w == g["win"]
        and abs(reward - g["reward"]) < 1e-12,
        "ranking",
    )
    require(
        g["choices"] == sum(g["phases"].values())
        and len(g["focal_ids"]) + g["expert_actions"] == g["micro_actions"],
        "counts",
    )

    return [
        int(12 * w),
        int(w == 1),
        rank,
        int(key(seat) == key(order[-1])),
        4 * scores[seat] - sum(scores.values()),
    ]


def resource() -> dict:
    import budget

    games = []
    phases: Counter = Counter()
    for i in range(18):
        k = f"{budget.ROOT}/resource/{i:04}"
        token = json.loads(read(budget.marker(k, "reserved")))["token"]
        g, b = budget.load(k, token)
        spec = json.loads(read("schedule.json"))["plans"]["PROBEREPMIX"][i + 24]
        verify_game(g, spec, ARMS[i % 9], json.loads(read("parents.json"))["P"])
        require(
            not b
            and max(g["max_error"]) <= 1e-6
            and g["zero_checks"] == (3 * g["choices"] if i % 9 else 0),
            "identity",
        )
        phases.update(g["phases"])
        games.append(g)
    return dict(
        games=len(games),
        checks=sum(g["zero_checks"] for g in games),
        phases=dict(phases),
        err=max(max(g["max_error"]) for g in games),
    )


def qualify() -> None:
    import budget
    import control
    from inference import integer_row
    from loop import fixed

    prior = sys.argv[2]
    floor = control.check_exit(prior)
    require(budget.gate() == json.loads(read(f"engineering/{prior}/ledger.json")), "ledger")
    res = resource()
    plans = json.loads(read("schedule.json"))["plans"]
    for panel, names, w in [
        ("FIX", FIX, fixed()),
        ("REP", ARMS, json.loads(read("engineering/locks.json"))),
    ]:
        for b in ["A", "HELD", "E6", "MIX"]:
            for p in plans["PROBE" + panel + b][16:20]:
                for a in names:
                    g = fetch(f"{budget.ROOT}/{panel}/{b}/{p['index']:04}/{a}")
                    require(verify_game(g, p, a, w[a]) == integer_row(g), "independent")
    for rev in ("r01", "r02"):
        control.check_exit(rev)
    require(json.loads(read("pause/r01/released.json"))["position"] == "pilot/9", "resume")
    pair(f"checks/{prior}.json", encode(dict(resource=res, eval=224, floor=floor)))
    print("verified", res, floor)


def verify_eval(panel: str) -> None:
    from inference import integer_row
    from loop import fixed

    names = FIX if panel == "FIX" else ARMS
    weights = fixed() if panel == "FIX" else json.loads(read("locked.json"))
    plan = json.loads(read("schedule.json"))["plans"]
    total = 0
    seals = []
    for b, n in SIZES.items():
        cases = plan[panel + b]
        for i in range(0, n, 6):
            guard()
            unit = f"{panel}/{b}/{i:04}"
            path = "blocks/" + unit + ".json"
            if not (DIRS[0] / path).is_file():
                print("checked", panel, total)
                return
            raw = read(path)
            seals.append(sha(raw))
            expected = cases[i : i + 6]
            ids = [f"eval/{panel}/{b}/{p['index']:04}/{a}" for p in expected for a in names]
            require(
                json.loads(raw) == dict(ids=ids, hashes=[sha(read(k + ".ref")) for k in ids]),
                "block",
            )
            ticket = "checks/eval/" + unit + ".json"
            if (DIRS[0] / ticket).exists():
                require(json.loads(read(ticket))["seal"] == seals[-1], "audit")
            else:
                rows = []
                for p in expected:
                    metrics = []
                    for a in names:
                        g = fetch(f"eval/{panel}/{b}/{p['index']:04}/{a}")
                        val = verify_game(g, p, a, weights[a])
                        require(val == integer_row(g), "settlement")
                        metrics.append(val)
                    rows.append(metrics)
                pair(ticket, encode(dict(rows=rows, seal=seals[-1])))
            total += len(ids)
        print("checked", panel, b, total, flush=True)
    require(
        json.loads(read(f"sealed/{panel}.json")) == dict(blocks=seals, locks=weights, count=total),
        "seal",
    )
    pair(f"checks/{panel}.json", encode(dict(count=total, blocks=seals)))


def verify_training(plan: dict) -> None:
    import torch
    from inputs import SRC

    from land_ops import old, unpack

    parents = json.loads(read("parents.json"))["P"]
    done = 0
    for arm in ARMS[1:]:
        for j in (1, 2, 3):
            weight = parents[j - 1]
            parent = unpack(old(weight[0], SRC))
            start = parent["steps"]
            for k in range(1, 129):
                guard()
                key = f"train/{j}/{arm}/{k:03}"
                g = fetch(key)
                if g is None:
                    print("verified batches", done)
                    return
                expected = plan["plans"][f"R{arm[-1]}{j}"][(k - 1) * 16 : k * 16]
                shuffle = plan["shuffle"][f"R{arm[-1]}{j}"][k - 1]
                require(
                    (g["j"], g["t"], g["arm"], g["parent"], g["plans"], g["shuffle"])
                    == (j, k, arm, weight[1], expected, shuffle),
                    "train",
                )
                child = read(g["model"][0])
                require(sha(child) == g["model"][1], "child")
                nxt = unpack(child)
                ticket = "checks/" + key + ".json"
                link = dict(ref=sha(read(key + ".ref")), model=g["model"][1])
                if (DIRS[0] / ticket).is_file():
                    require(json.loads(read(ticket)) == link, "ticket")
                else:
                    for r, p in zip(g["games"], expected, strict=True):
                        verify_game(r, p, arm, [weight])
                    choices = sum(r["choices"] for r in g["games"])
                    steps = 2 * math.ceil(choices / 128)
                    require(
                        g["report"]["steps"] == steps
                        and g["report"]["n"] == choices
                        and nxt["choices"] == parent["choices"] + choices,
                        "steps",
                    )
                    require(
                        nxt["cursor"] == 10240 + 16 * k
                        and nxt["steps"] == parent["steps"] + steps
                        and nxt["land_steps"] == parent["land_steps"] + steps
                        and nxt["parent"] == weight[1]
                        and nxt["econ_start"] == start
                        and nxt["rep"] == j
                        and nxt["label"] == arm
                        and nxt["arm"] == arm[0]
                        and nxt["land"] == "C"
                        and nxt["shuffle"] == shuffle,
                        "clocks",
                    )
                    opt = nxt["optimizer"]
                    for group, count in zip(
                        opt["param_groups"],
                        [nxt["steps"], nxt["land_steps"], nxt["steps"] - start],
                        strict=True,
                    ):
                        for idx in group["params"]:
                            state = opt["state"][idx]
                            require(
                                state["step"].item() == count
                                and all(
                                    torch.isfinite(state[x]).all()
                                    for x in ("exp_avg", "exp_avg_sq")
                                ),
                                "adam",
                            )
                    pair(ticket, encode(link))
                parent = nxt
                weight = g["model"]
                done += 1
            print("verified chain", arm, j, done, flush=True)
    pair("checks/training.json", encode(dict(batches=done, games=16 * done)))


if __name__ == "__main__":
    import psutil

    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "qualify":
        qualify()
    elif sys.argv[1] == "train":
        verify_training(json.loads(read("schedule.json")))
    elif sys.argv[1] in ("FIX", "REP"):
        verify_eval(sys.argv[1])
    elif sys.argv[1] == "pilot":
        print(resource())
