"""Read-only union with new-only atomic publication."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import psutil

import land_game as game
import land_ops as o
from land_ops import commit, encode, fetch, guard, pair, read, require, sha
from land_review import group_check
from land_train import lease
from scale_source import BLOCKS, LOCK, OLD, PLAN, REG, inherited


def init() -> None:
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    game.init()


def run(arg: tuple, stop: float) -> Any:
    if o.now() >= stop:
        return None
    if arg[-1]:
        from research.land_audit.verify import verify_game

        p, a, weights, _, _ = arg
        domain = p["domain"].removeprefix("PROBE")
        require(domain in ("RANDOM", "E6"), "fixture")
        g = inherited(f"engineering/q01/test/{domain}/{p['index']:04}/{a}")
        verify_game(g, p, a, json.loads(encode(weights)))
        g["weights"] = weights
        return g
    try:
        return game.play(arg)[0]
    except ValueError as e:
        if str(e) == "deadline" and o.now() >= stop:
            return None
        raise


def union(key: str, fix: bool = False) -> Any:
    name = key + ".ref"
    if any((p / name).exists() for p in OLD):
        require(not any((p / name).exists() for p in o.DIRS), "conflict")
        return inherited(key)
    return fetch(key, fix)


def verify(g: dict, p: dict, a: str, w: list) -> None:
    require(
        g["arm"] == a
        and g["spec"] == p
        and encode(g["weights"]) == encode(w)
        and g["replay_verified"]
        and g["rules"] == o.RULES,
        "identity",
    )


def batch(
    pool: Any, rev: str, root: str, plans: list, locked: dict, probe: bool, truncate: int = 0
) -> int:
    guard(True)
    lease(rev)
    jobs: dict = {}
    for p in plans:
        for a in locked:
            key = f"{root}/{p['index']:04}/{a}"
            g = union(key, True)
            if g is not None:
                verify(g, p, a, locked[a])
                continue
            if truncate and len(jobs) >= truncate:
                continue
            guard(True)
            weights = tuple(tuple(v) if isinstance(v, list) else v for v in locked[a])
            jobs[key] = (pool.submit(run, (p, a, weights, False, probe), o.STOP), p, a)
    count = 0
    for key, (future, p, a) in jobs.items():
        game_result = future.result(timeout=340)
        if game_result is None:
            continue
        verify(game_result, p, a, locked[a])
        commit(key, game_result)
        count += 1
    if not truncate and o.now() < o.STOP:
        for p in plans:
            group_check([union(f"{root}/{p['index']:04}/{a}") for a in locked])
    return count


def cold(locked: dict) -> None:
    import torch

    from land_model import restore

    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.3)
    require(torch.cuda.mem_get_info()[0] > 2**31, "gpu")
    require(len(game.models(("N0",), "N0")) == 3, "ensemble")
    for a in "ACB":
        for j, (name, h) in enumerate(locked[a], 1):
            raw = read(name)
            require(sha(raw) == h, "parent")
            net, _, _ = restore(raw, j, a, 128)
            if a == "A":
                require(torch.count_nonzero(net.memory.weight).item() == 0, "zero")
    game.cache.clear()


def study(rev: str, probe: bool) -> None:
    require(
        sha(read("registration.json")) == REG
        and sha(read("locked.json")) == LOCK
        and sha(read("schedule.json")) == PLAN,
        "frozen",
    )
    locked = json.loads(read("locked.json"))
    locked = {a: locked[a] for a in o.ARMS}
    schedule = json.loads(read("schedule.json"))
    if probe:
        cold(locked)
        with ProcessPoolExecutor(o.WORKERS, initializer=init) as fixture_pool:
            require(fixture_pool.submit(run, (), o.now() - 1).result() is None, "late")
            for b in ("RANDOM", "E6"):
                root = f"engineering/{rev}/fixtures/{b}"
                src = f"engineering/q01/test/{b}"
                cases = [inherited(f"{src}/{i:04}/N0")["spec"] for i in range(4)]
                fixture = {a: inherited(f"{src}/0000/{a}")["weights"] for a in o.ARMS}
                require(batch(fixture_pool, rev, root, cases, fixture, True, 7) == 7, "partial")
                require(batch(fixture_pool, rev, root, cases, fixture, True) == 9, "resume")
                require(batch(fixture_pool, rev, root, cases, fixture, True) == 0, "duplicate")
        pair(
            f"engineering/{rev}/pass.json", encode(dict(games=0, replayed=32, skipped=7, late=True))
        )
        return
    with ProcessPoolExecutor(o.WORKERS, initializer=init) as pool:
        done = 0
        for b in BLOCKS:
            plans = schedule["plans"][b]
            for i in range(0, len(plans), 8):
                if o.now() >= o.STOP:
                    return
                n = batch(pool, rev, "eval/" + b, plans[i : i + 8], locked, False)
                done += n
                if n:
                    print(b, i + 8, n, done, round(o.now()), flush=True)
            pair(f"complete/{b}.json", encode(dict(n=len(plans), models=locked)))
        require(len(list((o.DIRS[0] / "eval").rglob("*.ref"))) == 21849, "total")
        pair("complete/all.json", encode(dict(n=9984, added=21849)))
