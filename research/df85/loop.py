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
    FIX,
    SIZES,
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
        mark(rev, key, "dispatched", [key + f"/{p['index']:04}" for p in plans])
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
    if arm[0] == "Z":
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
    if not probe:
        pending = [
            f"{root}/{p['index']:04}/{a}"
            for p in plans
            for a in locks
            if not any((r / f"{root}/{p['index']:04}/{a}.ref").exists() for r in DIRS)
        ]
        if pending:
            mark(rev, root[5:] + f"/{plans[0]['index']:04}", "dispatched", pending)
    for p in plans:
        for label in locks:
            k = f"{root}/{p['index']:04}/{label}"
            w = locks[label]
            receipt = fetch(k, True)
            if receipt is not None:
                validate(receipt, p, label, w)
                continue
            require(not root.startswith("eval/FIX"), "sealed panel")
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
                (c["label"], c["rep"], c["cursor"], c["land"]) == (a, j, 10240 + t * 16, "C"),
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
            if first and boundary(rev, f"pilot/{first}"):
                return
            lease(rev)
            jobs = {}
            for i in range(first, last):
                if budget.present(f"{budget.ROOT}/resource/{i:04}", "verified"):
                    continue
                p = data["plans"]["PROBEREPMIX"][i + 24]
                arm = ARMS[i % 9]
                k = f"{budget.ROOT}/resource/{i:04}"
                arg = (p, arm, tuple(map(tuple, parents["P"])), False, True)
                jobs[k] = (budget.submit(pool, k, arg, rev), p, arm)
            for k, (f, p, a) in jobs.items():
                g = eval_result(f.result(timeout=320))
                validate(g, p, a, parents["P"])
                budget.verified(k)
            print("resource", last, flush=True)
            if last == 9 and not any((p / "engineering/pause-demo.json").exists() for p in DIRS):
                pair("engineering/pause-demo.json", encode(dict(rev=rev)))
                pair(f"pause/{rev}/request.json", encode(dict(wait=1, reason="pilot")))
    pair(f"engineering/{rev}/pilot.json", encode(budget.report()))


def qualify(rev: str) -> None:
    plans = start()["plans"]
    root = budget.ROOT
    with ProcessPoolExecutor(WORKERS, initializer=game.init) as pool:
        for j in (1, 2, 3):
            for a in ARMS[1:]:
                panel = "R" + a[-1]
                cases = plans[f"PROBE{panel}{j}"]
                seeds = [
                    int(seed(panel, "PROBETRAIN", j, "ALL", 16 * k, "shuffle")[:15], 16)
                    for k in (0, 1)
                ]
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
        retrained = freeze(root + "/continuous", 2)
        pair("engineering/locks.json", encode(retrained))
        for panel, locks in (("FIX", fixed()), ("REP", retrained)):
            for b in ("A", "HELD", "E6", "MIX"):
                subset = plans[f"PROBE{panel}{b}"][16:20]
                base = root + "/" + panel + "/" + b
                missing = sum(
                    fetch(f"{base}/{p['index']:04}/{a}", True) is None
                    for p in subset
                    for a in locks
                )
                require(
                    eval_batch(pool, rev, base, subset, locks, True, 5) == min(5, missing),
                    "partial",
                )
                require(
                    eval_batch(pool, rev, base, subset, locks, True) == max(0, missing - 5),
                    "resume",
                )
                require(eval_batch(pool, rev, base, subset, locks, True) == 0, "duplicate")
                for k in budget.SLOTS:
                    if k.startswith(base + "/"):
                        budget.verified(k)
                print(panel, b, flush=True)
        pair(f"engineering/{rev}/ledger.json", encode(budget.gate()))
        pair(f"engineering/{rev}/pass.json", encode(dict(training=1152, evaluation=224)))


def fixed() -> dict:
    parents = json.loads(read("parents.json"))
    return {a: parents[a] for a in FIX}


def boundary(rev: str, position: str) -> bool:
    import adapt

    name = f"pause/{rev}/request.json"
    if (DIRS[0] / name).exists():
        req = json.loads(read(name))
    elif now() >= STOP:
        req = dict(wait=0, reason="deadline")
    elif position.startswith("FIX/") or (
        position.startswith("train/") and (DIRS[0] / (position + ".ref")).exists()
    ):
        # Recheck every receipt. This path may never submit a new game.
        if adapt.psutil.virtual_memory().available >= max(
            4.5 * 2**30, 4 * 2**30 + max(0, 776208384 - adapt.rss())
        ):
            return False
        req = dict(wait=0, reason="audit pressure")
    elif (decision := adapt.train()) != "keep":
        req = dict(wait=0, reason=decision)
    else:
        return False
    pair(f"pause/{rev}/drained.json", encode(dict(position=position, request=req, at=now())))
    print("drained", position, flush=True)
    return True


def mark(rev: str, unit: str, status: str, ids: list) -> None:
    pair(f"attempts/{rev}/{unit}/{status}.json", encode(dict(at=now(), ids=ids)))


def evaluate(pool: Any, rev: str, panel: str, plans: dict, locks: dict) -> bool:
    require(list(locks) == (FIX if panel == "FIX" else ARMS), "order")
    sealed = []
    for b, n in SIZES.items():
        cases = plans[panel + b]
        require(len(cases) == n, "size")
        for i in range(0, n, 6):
            unit = f"{panel}/{b}/{i:04}"
            if boundary(rev, unit):
                return False
            group = cases[i : i + 6]
            ids = [f"eval/{panel}/{b}/{p['index']:04}/{a}" for p in group for a in locks]
            missing = [k for k in ids if not (DIRS[0] / (k + ".ref")).exists()]
            require(not missing or panel != "FIX", "absent sealed FIX")
            if missing:
                mark(rev, unit, "reserved", missing)
            count = eval_batch(pool, rev, "eval/" + panel + "/" + b, group, locks, False)
            hashes = [sha(read(k + ".ref")) for k in ids]
            digest = pair("blocks/" + unit + ".json", encode(dict(ids=ids, hashes=hashes)))
            sealed.append(digest)
            if count:
                mark(rev, unit, "verified", missing)
                print(panel, b, i + len(group), count, int(now()), flush=True)
    pair(
        f"sealed/{panel}.json",
        encode(dict(blocks=sealed, locks=locks, count=sum(SIZES.values()) * len(locks))),
    )
    return True


class NoDispatch:
    def submit(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("read-only phase")

    map = submit


def study(rev: str) -> None:
    import time

    import adapt
    import psutil
    import torch
    from memory import startup_bytes

    data = start()
    plans = data["plans"]
    audit = NoDispatch()
    if not evaluate(audit, rev, "FIX", plans, fixed()):
        return
    order = train_order()
    cursor = 0

    def one(pool: Any, n: int, fresh: bool) -> None:
        j, a, t = order[n]
        unit = f"train/{j}/{a}/{t + 1:03}"
        key = "R" + a[-1] + str(j)
        ids = [unit + f"/{i:04}" for i in range(16 * t, 16 * t + 16)]
        if fresh:
            mark(rev, unit, "reserved", ids)
        batch(
            pool,
            rev,
            "train",
            j,
            a,
            t,
            plans[key][16 * t : 16 * (t + 1)],
            data["shuffle"][key][t],
            False,
        )
        if fresh:
            mark(rev, unit, "verified", ids)
            print("train", n + 1, j, a, t + 1, int(now()), flush=True)

    for n, (j, a, t) in enumerate(order):
        unit = f"train/{j}/{a}/{t + 1:03}"
        if not (DIRS[0] / (unit + ".ref")).exists():
            break
        if boundary(rev, unit):
            return
        one(audit, n, False)
        cursor += 1
    require(
        cursor >= 2889
        and all(
            not (d / f"train/{j}/{a}/{t + 1:03}.ref").exists()
            for j, a, t in order[cursor:]
            for d in DIRS
        ),
        "prefix",
    )
    print("verified-prefix", cursor, flush=True)
    cap = 7
    serial = 0
    peaks = {n: adapt.peak(n) for n in (1, 3, 7)}
    waiting = time.monotonic()
    while cursor < len(order):
        j, a, t = order[cursor]
        unit = f"train/{j}/{a}/{t + 1:03}"
        if (DIRS[0] / f"pause/{rev}/request.json").exists() or now() >= STOP:
            boundary(rev, unit)
            return
        lease(rev)
        samples = []
        for i in range(11):
            samples.append(psutil.virtual_memory().available)
            if i < 10:
                time.sleep(1)
        # Already resident verifier memory is part of this same tree.
        live = adapt.rss()
        choice = next(
            (
                n
                for n in (7, 3, 1)
                if n <= cap and min(samples) >= startup_bytes(peaks[n], workers=n)
            ),
            0,
        )
        if not choice or torch.cuda.mem_get_info()[0] < 1.5 * 2**30:
            print("waiting", int(time.monotonic() - waiting), min(samples), live, cap, flush=True)
            time.sleep(20)
            continue
        serial += 1
        tiers = (1, 3, 7)
        delta = json.loads(read("recovery/tiers.json"))["delta"] if choice == 1 else None
        watcher = adapt.Watch(choice, tiers, peaks[choice], None)
        pair(
            f"ops/{rev}/pools/{serial}/open.json",
            encode(
                dict(
                    at=now(),
                    workers=choice,
                    peak=peaks[choice],
                    samples=samples,
                    resident=live,
                    cursor=cursor,
                )
            ),
        )
        start_at = cursor
        action = "keep"
        with ProcessPoolExecutor(choice, initializer=game.init) as pool:
            while cursor < len(order):
                j, a, t = order[cursor]
                unit = f"train/{j}/{a}/{t + 1:03}"
                if (DIRS[0] / f"pause/{rev}/request.json").exists() or now() >= STOP:
                    boundary(rev, unit)
                    return
                action = watcher.decision()
                if action != "keep" or torch.cuda.mem_get_info()[0] < 1.5 * 2**30:
                    break
                one(pool, cursor, True)
                cursor += 1
                watcher.delta = delta
        watcher.end.set()
        watcher.thread.join(3)
        require(
            not watcher.thread.is_alive() and not psutil.Process().children(recursive=True),
            "pool release",
        )
        peaks[choice] = max(peaks[choice], watcher.high)
        pair(
            f"ops/{rev}/pools/{serial}/close.json",
            encode(dict(at=now(), workers=choice, action=action, high=watcher.high, cursor=cursor)),
        )
        if cursor == len(order):
            break
        cap = (3 if choice == 7 else 1) if action == "down" else (3 if action == "up" else choice)
        if cursor == start_at:
            time.sleep(20)
        waiting = time.monotonic()
    locks = freeze("train", 128)
    pair("locked.json", encode(locks))
    if boundary(rev, "REP/A/0000"):
        return
    raise RuntimeError("REP requires separate qualification")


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
