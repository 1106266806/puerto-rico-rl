"""Immutable receipt verifier. No action selection, optimizer or production writes."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path

from land_ops import ARMS, DIRS, FULL, RULES, encode, fetch, guard, pair, read, require, sha
from n09_random_evolver_audit import strategy
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus


def verify_game(g: dict, p: dict, arm: str, weights: list) -> None:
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
        require(g["rows"][str(a)] == actual and g["streams"][str(a)] == seed, "stream")
    st = new_game(seed=p["seed"])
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


def order() -> list:
    return [
        (rep, a, k)
        for rep, s in enumerate(("ACB", "CBA", "BAC"), 1)
        for k in range(1, 129)
        for a in s
    ]


def verify_train(data: dict, limit: int) -> int:
    parents = {(j, a): [f"parent/{j}.pt", FULL[j - 1]] for j in range(1, 4) for a in "ACB"}
    done = 0
    for j, arm, k in order()[:limit]:
        guard()
        key = f"train/{j}/{arm}/{k:03}"
        if not (DIRS[0] / (key + ".ref")).exists():
            break
        g = fetch(key)
        expected = data["plans"][f"TRAIN{j}"][16 * (k - 1) : 16 * k]
        weight = parents[j, arm]
        require(
            g["plans"] == expected
            and g["parent"] == weight[1]
            and (g["t"], g["arm"], g["j"]) == (k, arm, j)
            and g["shuffle"] == data["shuffle"][str(j)][k - 1],
            "chain",
        )
        require(sha(read(g["model"][0])) == g["model"][1], "weight bytes")
        ticket = f"independent/{key}.json"
        proof = encode(dict(ref=sha(read(key + ".ref")), verifier=sha(Path(__file__).read_bytes())))
        if (DIRS[0] / ticket).exists():
            require(read(ticket) == proof, "stale verification")
        else:
            for game, p in zip(g["games"], expected, strict=True):
                verify_game(game, p, arm, [weight])
            n = sum(game["choices"] for game in g["games"])
            require(
                g["report"]["n"] == n and g["report"]["steps"] == 2 * math.ceil(n / 128), "updates"
            )
            pair(ticket, proof)
        parents[j, arm] = g["model"]
        done += 1
        if done % 64 == 0:
            print("verified", done, flush=True)
    return done


def verify_eval(data: dict) -> int:
    if not (DIRS[0] / "locked.json").exists():
        return 0
    locked = json.loads(read("locked.json"))
    for a in ARMS[1:]:
        require(locked[a] == [fetch(f"train/{j}/{a}/128")["model"] for j in (1, 2, 3)], "endpoints")
    require(locked["N0"] == ["N0"], "N0")
    done = 0
    for b in ["DEV", *"ABCD", "HELD", "E6"]:
        for i, p in enumerate(data["plans"][b]):
            if i % 32 == 0:
                guard()
            key = f"eval/{b}/{i:04}"
            if not all((DIRS[0] / f"{key}/{a}.ref").exists() for a in ARMS):
                return done
            proof = encode(
                dict(
                    refs=[sha(read(f"{key}/{a}.ref")) for a in ARMS],
                    verifier=sha(Path(__file__).read_bytes()),
                )
            )
            ticket = "independent/" + key + ".json"
            if (DIRS[0] / ticket).exists():
                require(read(ticket) == proof, "proof")
            else:
                for a in ARMS:
                    verify_game(fetch(f"{key}/{a}"), p, a, locked[a])
                pair(ticket, proof)
            done += 1
    return done


if __name__ == "__main__":
    data = json.loads(read("schedule.json"))
    n = verify_train(data, int(sys.argv[1]))
    print("checked", n, "matched", verify_eval(data) if n == 1152 else 0, flush=True)
