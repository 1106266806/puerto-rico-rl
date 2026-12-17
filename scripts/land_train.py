"""One serialized GPU optimizer, independent immutable game and update receipts."""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import land_game as game
from land_ops import (
    ARMS,
    DIRS,
    DRAIN,
    FULL,
    STOP,
    WORKERS,
    case,
    commit,
    encode,
    fetch,
    guard,
    native,
    now,
    pair,
    read,
    require,
    seed,
    sha,
    unpack,
)
from land_review import equal, group_check


def lease(rev: str) -> None:
    root = DIRS[0] / "ops" / rev
    with native.lease_lock(root):
        tmp = root / "lease.tmp"
        tmp.write_bytes(encode(dict(end=min(DRAIN, now() + 420))))
        tmp.replace(root / "lease.json")


def start() -> dict:
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(0.30)
    require(torch.cuda.mem_get_info()[0] >= 2 * 2**30, "VRAM")
    data = read("schedule.json")
    require(sha(data) == json.loads(read("inputs.json"))["plan"], "schedule")
    return json.loads(data)


def original(j: int) -> tuple:
    return f"parent/{j}.pt", FULL[j - 1]


def previous(prefix: str, j: int, arm: str, t: int) -> tuple:
    if t == 0:
        return original(j)
    obj = fetch(f"{prefix}/{j}/{arm}/{t:03}", True)
    require(obj and obj["t"] == t and obj["j"] == j and obj["arm"] == arm, "cursor")
    return tuple(obj["model"])


def batch(
    pool: Any,
    rev: str,
    prefix: str,
    j: int,
    arm: str,
    t: int,
    plans: list,
    shuffle: int,
    probe: bool,
    source: tuple | None = None,
    live: tuple | None = None,
) -> tuple:
    import torch

    from land_model import optimize, restore, snapshot

    guard(True)
    lease(rev)
    then = now()
    key = f"{prefix}/{j}/{arm}/{t + 1:03}"
    path, h = source or previous(prefix, j, arm, t)
    prior = fetch(key, True)
    if prior:
        require(
            prior["parent"] == h
            and prior["plans"] == plans
            and prior["shuffle"] == shuffle
            and prior["arm"] == arm
            and sha(read(prior["model"][0])) == prior["model"][1],
            "resume",
        )
        return prior, None
    raw = read(path)
    require(sha(raw) == h, "source")
    net, opt, c = live or restore(raw, j, arm, t)
    require(c["cursor"] == 4096 + 16 * t, "batch")
    tasks = [(p, arm, ((path, h),), True, probe) for p in plans]
    results = list(pool.map(game.play, tasks, timeout=340))
    games = [g for g, _ in results]
    require(
        [g["spec"] for g in games] == plans and all(g["replay_verified"] for g in games),
        "trajectory",
    )
    groups = [unpack(b) for _, b in results]
    guard()
    require(torch.cuda.mem_get_info()[0] >= 1.5 * 2**30, "VRAM")
    report = optimize(net, opt, groups, shuffle)
    require(
        report["n"] == sum(g["choices"] for g in games)
        and report["steps"] == 2 * math.ceil(report["n"] / 128),
        "PPO budget",
    )
    if arm == "A":
        require(not net.memory.weight.any(), "A changed")
    data = snapshot(net, opt, c, report, h, arm, shuffle)
    dest = "models/" + sha(data) + ".pt"
    digest = pair(dest, data)
    require(sha(read(dest)) == digest, "dual model")
    info = dict(
        t=t + 1,
        j=j,
        arm=arm,
        parent=h,
        model=[dest, digest],
        plans=plans,
        games=games,
        shuffle=shuffle,
        report=report,
        seconds=now() - then,
    )
    commit(key, info)
    result = fetch(key)
    require(result["model"] == info["model"], "commit")
    return result, (net, opt, unpack(data)) if probe else None


def train_order() -> list:
    return [
        (j, arm, t)
        for j, arms in enumerate(["ACB", "CBA", "BAC"], 1)
        for t in range(128)
        for arm in arms
    ]


def group(pool: Any, rev: str, root: str, p: list, locked: dict, probe: bool) -> None:
    guard(True)
    lease(rev)
    jobs = {}
    for plan in p:
        for arm in ARMS:
            key = f"{root}/{plan['index']:04}/{arm}"
            if not fetch(key, True):
                jobs[key] = pool.submit(
                    game.play,
                    (
                        plan,
                        arm,
                        tuple(tuple(x) if isinstance(x, list) else x for x in locked[arm]),
                        False,
                        probe,
                    ),
                )
    for key, f in jobs.items():
        g, _ = f.result(timeout=340)
        commit(key, g)
    for plan in p:
        games = [fetch(f"{root}/{plan['index']:04}/{arm}") for arm in ARMS]
        group_check(games)
        require(
            all(
                g["spec"] == plan and g["weights"] == locked[g["arm"]] and g["replay_verified"]
                for g in games
            ),
            "locked",
        )


def study(rev: str) -> None:
    schedule = start()
    plans = schedule["plans"]
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        for i, (j, arm, t) in enumerate(train_order(), 1):
            if now() >= STOP:
                return
            batch(
                pool,
                rev,
                "train",
                j,
                arm,
                t,
                plans[f"TRAIN{j}"][16 * t : 16 * t + 16],
                schedule["shuffle"][str(j)][t],
                False,
            )
            print("train", i, j, arm, t + 1, round(now()), flush=True)
        locked: dict = {"N0": ["N0"]}
        for a in ARMS[1:]:
            locked[a] = [list(previous("train", j, a, 128)) for j in (1, 2, 3)]
        pair("locked.json", encode(locked))
        for b in ("DEV", "A", "B", "C", "D", "HELD", "E6"):
            for i in range(0, len(plans[b]), 8):
                if now() >= STOP:
                    return
                group(pool, rev, "eval/" + b, plans[b][i : i + 8], locked, False)
                print("eval", b, i + 8, round(now()), flush=True)
            pair(f"complete/{b}.json", encode(dict(n=len(plans[b]), models=locked)))


def qualify(rev: str, mode: str) -> None:
    from land_review import identity

    data = start()
    parts = data["parts"]
    root = "engineering/" + rev
    pair(root + "/identity.json", encode(identity()))
    print("identity pass", flush=True)
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        if mode == "pilot":
            jobs = [
                (case(parts, "PROBETRAIN", 1, rev, i), "B", (original(1),), True, True)
                for i in range(16)
            ]
            results = list(pool.map(game.play, jobs, timeout=300))
            require(len({g["worker"] for g, _ in results}) == WORKERS, "workers")
            pair(root + "/pilot.json", encode([g for g, _ in results]))
            print("pilot", len(results), flush=True)
            return
        for j, a in enumerate(ARMS[1:], 1):
            plans = [case(parts, "PROBETRAIN", j, "ALL", i) for i in range(32)]
            seeds = [int(seed("PROBETRAIN", j, "ALL", 16 * k, "shuffle")[:15], 16) for k in [0, 1]]
            first, live = batch(
                pool, rev, root + "/continuous", j, a, 0, plans[:16], seeds[0], True
            )
            result, _ = batch(
                pool, rev, root + "/continuous", j, a, 1, plans[16:], seeds[1], True, live=live
            )
            source = tuple(first["model"])
            require(sha((DIRS[1] / source[0]).read_bytes()) == source[1], "F cold")
            cold, _ = batch(
                pool, rev, root + "/restored", j, a, 1, plans[16:], seeds[1], True, source
            )
            for g, h in zip(result["games"], cold["games"], strict=True):
                equal(
                    {k: v for k, v in g.items() if k not in ("worker", "seconds")},
                    {k: v for k, v in h.items() if k not in ("worker", "seconds")},
                )
            equal(result["report"], cold["report"])
            equal(unpack(read(result["model"][0])), unpack(read(cold["model"][0])))
            print("equivalent", a, flush=True)
        locked: dict = {
            "N0": ["N0"],
            **{a: [list(original(j)) for j in [1, 2, 3]] for a in ARMS[1:]},
        }
        for domain in ("DEV", "RANDOM", "E6"):
            p = [case(parts, "PROBE" + domain, 0, "ALL", i) for i in range(4)]
            prefix = root + "/test/" + domain
            group(pool, rev, prefix, p, locked, True)
            for i in range(4):
                games = [fetch(f"{prefix}/{i:04}/{a}") for a in ARMS]
                require(
                    all(
                        g["focal_ids"] == games[0]["focal_ids"]
                        and g["state_hash"] == games[0]["state_hash"]
                        for g in games
                    ),
                    "initial paired actions",
                )
            print("paired", domain, flush=True)
        pair(root + "/pass.json", encode(dict(training=144, paired=48, recovery=ARMS[1:])))
