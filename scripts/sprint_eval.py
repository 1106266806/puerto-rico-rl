"""Immutable per-arm tables. The screening set is disjoint from the sealed comparisons."""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_core as core
import sprint_play as play
from n09_random_evolver import require
from n09_random_evolver_audit import strategy
from sprint_core import store

FILES = play.FILES + ["scripts/sprint_eval.py"]


def identity(name: str, split: str) -> dict:
    if name in ("B", "D", "N"):
        return play.reference(name)
    if split == "blind":
        require(name == "S", "unsealed test arm")
        candidate = store.record("selection")["winner"]
        return dict(candidate, arm="S")
    require(name.isalnum(), "policy name")
    obj = store.record("candidates/" + name)
    require(obj and name == obj["arm"], "candidate identity")
    return obj


def check(game: dict, plan: dict, spec: dict) -> None:
    require(game["arm"] == spec["arm"] and game["weights"] == spec["sha"], "policy")
    require(game["spec"] == plan and game["replay_verified"], "plan or replay")
    require(
        game["rows"]
        == {str(s): strategy(plan["namespace"], s) for s in range(4) if s != plan["seat"]},
        "pool",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "blind"])
    parser.add_argument("arms", nargs="+")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    require(1 <= args.workers <= 12 and len(set(args.arms)) == len(args.arms), "eval arguments")
    require("N" not in args.arms or len(args.arms) == 1, "N09 separate")
    start = time.monotonic()
    plans = core.schedule()[args.split]
    todo = []
    specs = []
    for arm in args.arms:
        spec = identity(arm, args.split)
        specs.append(spec)
        root = f"{args.split}/{arm}"
        core.freeze(root, FILES, dict(policy=spec, plans=plans))
        for p in plans:
            name = f"{root}/{p['index']:04d}"
            game = store.record(name)
            if game is None:
                todo.append((name, p, spec))
            else:
                check(game, p, spec)
    if todo:
        with ProcessPoolExecutor(
            max_workers=args.workers, initializer=play.init, initargs=("N" in args.arms,)
        ) as pool:
            for start_id in range(0, len(todo), args.workers * 4):
                core.guard(seconds=60)
                tasks = todo[start_id : start_id + args.workers * 4]
                for (name, p, spec), game in zip(
                    tasks,
                    pool.map(play.evaluate, [(p, s) for _, p, s in tasks], timeout=320),
                    strict=True,
                ):
                    game = store.record(name, game)
                    check(game, p, spec)
                print(
                    args.split,
                    "new",
                    start_id + len(tasks),
                    "/",
                    len(todo),
                    "seconds",
                    round(time.monotonic() - start),
                    flush=True,
                )
    for spec in specs:
        root = f"{args.split}/{spec['arm']}"
        games = [store.record(f"{root}/{p['index']:04d}") for p in plans]
        for p, g in zip(plans, games, strict=True):
            check(g, p, spec)
        store.record(root + "/done", dict(policy=spec, hashes=[g["state_hash"] for g in games]))
    print("complete", args.split, args.arms, flush=True)


if __name__ == "__main__":
    main()
