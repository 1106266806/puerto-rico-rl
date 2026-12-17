"""Independent preflight witness, no optimizer updates or fresh rollouts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from land_memory import Memory, projection
from land_ops import ARMS, FULL, encode, fetch, guard, now, pair, read, require, sha, unpack
from land_review import equal, oracle
from land_run import check_exit


def inspect_game(g: dict) -> None:
    from land_ops import RULES
    from n09_random_evolver_audit import strategy
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.replay import action_from_dict, state_hash

    p = g["spec"]
    st = new_game(seed=p["seed"])
    m = Memory(projection(st, 0))
    require(g["rules"] == RULES, "worker imports")
    for raw in g["actions"]:
        apply_action(st, action_from_dict(raw))
        m.update(projection(st, m.seq))
        oracle(st, m)
    require(
        state_hash(st) == g["state_hash"]
        and st.ranking_groups == g["ranking_groups"]
        and st.final_scores == {int(k): v for k, v in g["scores"].items()},
        "terminal",
    )
    for rel in (1, 2, 3):
        seat = (p["seat"] + rel) % 4
        row = p["lineup"][rel - 1] if p["lineup"] else strategy(p["namespace"], seat)
        require(g["rows"][str(seat)] == row, "row")


def review(rev: str) -> None:
    guard(True)
    floor = check_exit(rev)
    root = "engineering/" + rev
    identity = read(root + "/identity.json")
    evidence = json.loads(identity)
    require(
        max(evidence["errors"]) <= 1e-6
        and len(evidence["errors"]) == 18
        and evidence["scenarios"] == 16128,
        "starting equivalence",
    )
    require(json.loads(read(root + "/pass.json"))["paired"] == 48, "complete")
    proofs = []
    workers = set()
    for j, arm in enumerate(ARMS[1:], 1):
        seq = [
            fetch(f"{root}/{kind}/{j}/{arm}/{i:03}")
            for kind, i in [("continuous", 1), ("continuous", 2), ("restored", 2)]
        ]
        a, b, c = seq
        require(a["parent"] == FULL[j - 1] and b["parent"] == c["parent"] == a["model"][1], "link")
        equal(b["report"], c["report"])

        def state(obj: dict) -> dict:
            path, digest = obj["model"]
            raw = read(path)
            require(sha(raw) == digest, "checkpoint")
            return unpack(raw)

        equal(state(b), state(c))
        for obj in seq:
            for game in obj["games"]:
                workers.add(game["worker"])
                inspect_game(game)
        require(
            [g["focal_ids"] for g in b["games"]] == [g["focal_ids"] for g in c["games"]], "sampling"
        )
        ck = state(c)
        require(
            ck["cursor"] == 4128
            and ck["land_steps"] == a["report"]["steps"] + b["report"]["steps"],
            "steps",
        )
        require(bool(ck["model"]["memory.weight"].any()) == (arm != "A"), "isolation")
        proofs.append(
            dict(arm=arm, member=j, matched=16, steps=ck["land_steps"], digest=c["model"][1])
        )
        print(arm, "restored and replayed", flush=True)
    for domain in ["DEV", "RANDOM", "E6"]:
        for i in range(4):
            cohort = [fetch(f"{root}/test/{domain}/{i:04}/{a}") for a in ARMS]
            for g in cohort:
                inspect_game(g)
                require(
                    g["spec"]["seat"] == i
                    and all(
                        g[k] == cohort[0][k]
                        for k in ["spec", "rows", "streams", "state_hash", "focal_ids"]
                    ),
                    "pairing",
                )
    pair(
        "review.json",
        encode(
            dict(
                at=now(),
                identity=sha(identity),
                checks=evidence,
                proofs=proofs,
                verified_games=192,
                workers=len(workers),
                floor=floor,
                source=sha(Path(__file__).read_bytes()),
            )
        ),
    )
    print("independent review passed", flush=True)


if __name__ == "__main__":
    review(sys.argv[1])
