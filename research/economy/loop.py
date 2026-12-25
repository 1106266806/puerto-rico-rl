"""One serialized GPU optimizer, independent immutable game and update receipts."""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import actor as game
import budget
from inputs import SRC

from land_ops import (
    ARMS,
    DIRS,
    DRAIN,
    STOP,
    WORKERS,
    commit,
    encode,
    fetch,
    guard,
    native,
    now,
    old,
    pair,
    read,
    require,
    seed,
    sha,
    unpack,
)
from land_review import equal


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


def previous(prefix: str, j: int, arm: str, t: int) -> tuple:
    if t == 0:
        return tuple(json.loads(read("parents.json"))["P"][j - 1])
    obj = fetch(f"{prefix}/{j}/{arm}/{t:03}", True)
    require(obj and (obj["j"], obj["arm"], obj["t"]) == (j, arm, t), "position")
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
    from network import optimize, restore, snapshot

    guard(True)
    lease(rev)
    then = now()
    key = f"{prefix}/{j}/{arm}/{t + 1:03}"
    path, h = source or previous(prefix, j, arm, t)
    prior = fetch(key, True)
    if prior:
        require(
            (prior["t"], prior["j"], prior["arm"]) == (t + 1, j, arm)
            and prior["parent"] == h
            and prior["plans"] == plans
            and prior["shuffle"] == shuffle
            and prior["arm"] == arm
            and sha(read(prior["model"][0])) == prior["model"][1],
            "resume",
        )
        return prior, None
    raw = (
        old(path, SRC) if h in [x[1] for x in json.loads(read("parents.json"))["P"]] else read(path)
    )
    require(sha(raw) == h, "source")
    net, opt, c = live or restore(raw, j, arm, t)
    require(c["cursor"] == 10240 + 16 * t, "batch")
    tasks = [(p, arm, ((path, h),), True, probe) for p in plans]
    if probe:
        futures = [
            budget.submit(pool, f"{key}/{p['index']:04}", arg, rev)
            for p, arg in zip(plans, tasks, strict=True)
        ]
        results = [f.result(timeout=340) for f in futures]
    else:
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
    if arm == "Z":
        require(not net.entity.weight.any() and not net.option.weight.any(), "Z changed")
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
    return [(j, a, t) for a in ARMS[1:] for j in range(1, 4) for t in range(128)]


def eval_batch(
    pool: Any, rev: str, root: str, plans: list, locks: dict, probe: bool, limit: int = 56
) -> int:
    guard(True)
    lease(rev)
    jobs: dict = {}
    for p in plans:
        for label in locks:
            k = f"{root}/{p['index']:04}/{label}"
            w = locks[label]
            receipt = fetch(k, True)
            if receipt is not None:
                validate(receipt, p, label, w)
                continue
            if len(jobs) >= limit:
                continue
            guard(True)
            weights = tuple(tuple(v) if isinstance(v, list) else v for v in w)
            arg = (p, label, weights, False, probe)
            jobs[k] = (
                budget.submit(pool, k, arg, rev) if probe else pool.submit(game.play, arg),
                p,
                label,
            )
    for k, (f, p, label) in jobs.items():
        g = eval_result(f.result(timeout=340))
        validate(g, p, label, locks[label])
        commit(k, g)
    if limit == 56:
        for p in plans:
            games = [fetch(f"{root}/{p['index']:04}/{a}") for a in locks]
            for a, g in zip(locks, games, strict=True):
                validate(g, p, a, locks[a])
                require(
                    g["rows"] == games[0]["rows"] and g["streams"] == games[0]["streams"], "streams"
                )
    return len(jobs)


def validate(g: dict, p: dict, a: str, w: list) -> None:
    from land_ops import RULES

    require(
        g["spec"] == p
        and g["rules"] == RULES
        and g["arm"] == a
        and encode(g["weights"]) == encode(w)
        and g["replay_verified"],
        "game",
    )


def freeze(prefix: str, t: int) -> dict:
    result = {"P": json.loads(read("parents.json"))["P"]}
    for a in ARMS[1:]:
        result[a] = []
        for j in range(1, 4):
            path, h = previous(prefix, j, a, t)
            raw = read(path)
            require(sha(raw) == h, "endpoint")
            from network import restore

            _, _, c = restore(raw, j, a, t)
            require(
                (c["arm"], c["rep"], c["cursor"], c["land"]) == (a, j, 10240 + t * 16, "C"),
                "identity",
            )
            result[a].append([path, h])
    return result


def pilot(rev: str) -> None:
    data = start()
    parents = json.loads(read("parents.json"))
    from network import restore

    for j, (path, h) in enumerate(parents["P"], 1):
        for a in ARMS[1:]:
            raw = old(path, SRC)
            require(sha(raw) == h, "parent digest")
            restore(raw, j, a, 0)
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        for first, last in [(0, 1), (1, 9), (9, 18)]:
            lease(rev)
            jobs = {}
            for i in range(first, last):
                p = data["plans"]["PROBEMIX"][i + 24]
                arm = ARMS[i % 9]
                k = f"{budget.ROOT}/resource/{i:04}"
                arg = (p, arm, tuple(map(tuple, parents["P"])), False, True)
                jobs[k] = (budget.submit(pool, k, arg, rev), p, arm)
            for k, (f, p, a) in jobs.items():
                g = eval_result(f.result(timeout=320))
                validate(g, p, a, parents["P"])
                budget.verified(k)
            print("resource", last, flush=True)
    pair(f"engineering/{rev}/pilot.json", encode(budget.report()))


def qualify(rev: str) -> None:
    plans = start()["plans"]
    root = budget.ROOT
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        for j in (1, 2, 3):
            cases = plans[f"PROBETRAIN{j}"]
            seeds = [int(seed("PROBETRAIN", j, "ALL", 16 * k, "shuffle")[:15], 16) for k in (0, 1)]
            for a in ARMS[1:]:
                prefix = root + "/continuous"
                first, live = batch(pool, rev, prefix, j, a, 0, cases[:16], seeds[0], True)
                if live is None and fetch(f"{prefix}/{j}/{a}/002", True) is None:
                    live = reconstruct(first, prefix)
                if live is None:
                    require(fetch(f"{prefix}/{j}/{a}/002") is not None, "no live continuation")
                second, _ = batch(
                    pool, rev, prefix, j, a, 1, cases[16:32], seeds[1], True, live=live
                )
                src = tuple(first["model"])
                require(sha((DIRS[1] / src[0]).read_bytes()) == src[1], "F cold")
                cold, _ = batch(
                    pool, rev, root + "/restored", j, a, 1, cases[16:32], seeds[1], True, src
                )
                for one, two in zip(second["games"], cold["games"], strict=True):
                    equal(
                        {k: v for k, v in one.items() if k not in ("worker", "seconds")},
                        {k: v for k, v in two.items() if k not in ("worker", "seconds")},
                    )
                equal(second["report"], cold["report"])
                equal(unpack(read(second["model"][0])), unpack(read(cold["model"][0])))
                for k in budget.SLOTS:
                    if k.startswith((prefix + f"/{j}/{a}/", root + f"/restored/{j}/{a}/")):
                        budget.verified(k)
                print("equivalent", j, a, flush=True)
        locks = freeze(root + "/continuous", 2)
        pair("engineering/locks.json", encode(locks))
        for b in ("DEV", "A", "HELD", "E6", "MIX"):
            subset = plans[f"PROBE{b}"][16:20]
            base = root + "/nine/" + b
            missing = sum(
                fetch(f"{base}/{p['index']:04}/{a}", True) is None for p in subset for a in locks
            )
            require(
                eval_batch(pool, rev, base, subset, locks, True, 5) == min(5, missing), "partial"
            )
            require(
                eval_batch(pool, rev, base, subset, locks, True) == max(0, missing - 5), "resume"
            )
            require(eval_batch(pool, rev, base, subset, locks, True) == 0, "duplicate")
            for k in budget.SLOTS:
                if k.startswith(base + "/"):
                    budget.verified(k)
            print("nine", b, flush=True)
        pair(f"engineering/{rev}/ledger.json", encode(budget.gate()))
        pair(f"engineering/{rev}/pass.json", encode(dict(training=1152, evaluation=180)))


def study(rev: str) -> None:
    data = start()
    plans = data["plans"]
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        for n, (j, a, t) in enumerate(train_order(), 1):
            if now() >= STOP:
                return
            batch(
                pool,
                rev,
                "train",
                j,
                a,
                t,
                plans[f"TRAIN{j}"][16 * t : 16 * (t + 1)],
                data["shuffle"][f"TRAIN{j}"][t],
                False,
            )
            print("train", n, j, a, t + 1, round(now()), flush=True)
        locks = freeze("train", 128)
        pair("locked.json", encode(locks))
        from decision import nominate

        for b in ("DEV", *"ABCD", "HELD", "E6", "MIX"):
            for i in range(0, len(plans[b]), 6):
                if now() >= STOP:
                    return
                n = eval_batch(pool, rev, "eval/" + b, plans[b][i : i + 6], locks, False)
                print("eval", b, min(i + 6, len(plans[b])), n, round(now()), flush=True)
            pair(f"complete/{b}.json", encode(dict(n=len(plans[b]), models=locks)))
            if b == "DEV":
                lease(rev)
                selected = nominate(locks)
                if not selected:
                    pair("complete/all.json", encode(dict(train=49152, eval=18432)))
                    return
                locks = {a: locks[a] for a in selected}
        pair("complete/all.json", encode(dict(train=49152, eval=18432 + 14336 * len(locks))))


def reconstruct(first: dict, prefix: str) -> tuple:
    """Replay saved gradients from the parent only in scratch memory to recover a live pair."""
    from network import optimize, restore, snapshot

    j, a = first["j"], first["arm"]
    path, h = previous(prefix, j, a, 0)
    raw = (
        old(path, SRC) if h in [x[1] for x in json.loads(read("parents.json"))["P"]] else read(path)
    )
    require(sha(raw) == h == first["parent"], "reconstruct parent")
    net, opt, c = restore(raw, j, a, 0)
    groups = []
    for p in first["plans"]:
        arg = (p, a, ((path, h),), True, True)
        key = f"{prefix}/{j}/{a}/001/{p['index']:04}"
        _, buf = budget.load(key, sha(encode(arg)))
        groups.append(unpack(buf))
    report = optimize(net, opt, groups, first["shuffle"])
    result = unpack(snapshot(net, opt, c, report, h, a, first["shuffle"]))
    equal(result, unpack(read(first["model"][0])))
    return net, opt, result


def eval_result(result: tuple) -> dict:
    g, trajectory = result
    require(isinstance(g, dict) and trajectory == b"", "evaluation must not carry optimizer data")
    return g
