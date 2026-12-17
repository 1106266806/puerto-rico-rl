"""One Windows job tree. Publish to F then D, resume by immutable receipt."""

from __future__ import annotations

import gzip
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any

import psutil

import members_game as mg
import members_ops as o
from members_ops import DIRS, DUO, MAIN, STAGES, encode, guard, now, pair, read, require, sha
from members_pool import intro, workers

COUNT = int(os.environ.get("MEMBER_WORKERS", "3"))
require(1 <= COUNT <= 7, "concurrency")


def path(key: str) -> str:
    return "games/" + key + ".gz"


def publish(key: str, g: dict, interrupt: bool = False) -> None:
    data = gzip.compress(encode(g), compresslevel=2, mtime=0)
    obj = "objects/" + sha(data) + ".gz"
    digest = pair(obj, data)
    ref = encode(dict(id=key, window=o.WIN, sha=digest, at=now()))
    if interrupt:
        o.base.once(DIRS[1] / (path(key) + ".ref"), ref)
        sys.exit(73)
    pair(path(key) + ".ref", ref)


def fetch(key: str, repair: bool = False) -> dict:
    name = path(key) + ".ref"
    if repair and not (DIRS[0] / name).exists():
        raw = (DIRS[1] / name).read_bytes()
        r = json.loads(raw)
        require(
            r["id"] == key
            and r["window"] == o.WIN
            and r["at"] < o.DRAIN
            and sha(read("objects/" + r["sha"] + ".gz")) == r["sha"],
            "orphan",
        )
        pair(name, raw)
    ref = json.loads(read(name))
    raw = read("objects/" + ref["sha"] + ".gz")
    require(
        ref["id"] == key
        and ref["window"] == o.WIN
        and ref["at"] < o.DRAIN
        and sha(raw) == ref["sha"],
        "receipt",
    )
    return json.loads(gzip.decompress(raw))


def key_for(b: str, arm: str, i: int) -> str:
    return f"{b}/{arm}/{i:04}"


def checked(key: str, fix: bool = False) -> dict:
    b, a, i = key.split("/")
    g = fetch(key, fix)
    require(g["arm"] == a and g["spec"] == o.case(b, int(i)) and g["replay_verified"], key)
    return g


def inspect_pair(b: str, i: int, arms: list) -> None:
    games = [checked(key_for(b, a, i)) for a in arms]
    require(
        all(
            g["spec"] == games[0]["spec"]
            and g["rows"] == games[0]["rows"]
            and g["streams"] == games[0]["streams"]
            for g in games
        ),
        "pair",
    )
    n, single = games[3], games[2]
    for x, y in zip(n["choices"], single["choices"], strict=False):
        require(x[:3] == y[:3] and x[-1] == y[-1] and x[3][2] == y[4], "prefix")
        if x[4] != y[4]:
            break
    else:
        require(
            n["trace"] == single["trace"] and n["state_hash"] == single["state_hash"], "matched end"
        )


def cold_job(key: str) -> str:
    mg.cold(checked(key))
    return key


def wave(pool: Any, jobs: list, probe: bool) -> None:
    guard(True)
    fs = {pool.submit(mg.run, (o.case(b, i), a, probe)): key_for(b, a, i) for b, a, i in jobs}
    for f in as_completed(fs, timeout=360):
        g = f.result()
        guard()
        key = fs[f]
        publish(key, g)
        checked(key)


def verify_cold(keys: list) -> None:
    with ProcessPoolExecutor(1, initializer=mg.init) as pool:
        require(list(pool.map(cold_job, keys, timeout=300)) == keys, "cold coverage")


def probe(rev: str) -> None:
    b = "PROBE" + rev
    jobs = [(b, a, i) for a in MAIN + DUO for i in range(4)] + [
        (b + "E6", "N", i) for i in range(4)
    ]
    used = sum(
        json.loads(p.read_bytes())["reserved"] for p in (DIRS[0] / "probe").glob("*/reserve.json")
    )
    require(used + len(jobs) <= 128, "probe cap")
    pair(f"probe/{rev}/reserve.json", encode(dict(reserved=len(jobs))))
    with workers(COUNT) as pool:
        loads = list(pool.map(intro, range(COUNT), timeout=120))
        pair(f"probe/{rev}/warm.json", encode(loads))
        for j in range(0, len(jobs), 8):
            wave(pool, jobs[j : j + 8], True)
            print("probe", j + 8, flush=True)
    for i in range(4):
        inspect_pair(b, i, MAIN + DUO)
    committed = checked(key_for(b, "L3", 0))
    require(mg.audit(committed) == committed["metrics"], "recovered game")
    verify_cold([key_for(*j) for j in jobs])
    pair(f"probe/{rev}/pass.json", encode(dict(count=len(jobs), cold=True, workers=COUNT)))


def study(rev: str) -> None:
    plan = json.loads(read("schedule.json"))
    require(sha(read("schedule.json")) == json.loads(read("inputs.json"))["schedule"], "schedule")
    with o.base.exclusive(DIRS[0] / "study.lock"):
        for n, (batches, arms) in enumerate(STAGES):
            with workers(COUNT) as pool:
                pair(
                    f"ops/{rev}/warm{n}.json",
                    encode(list(pool.map(intro, range(COUNT), timeout=150))),
                )
                for b in batches:
                    for j in range(0, 512, 8):
                        if now() >= o.STOP:
                            return
                        jobs = []
                        for i in range(j, j + 8):
                            require(plan[b][i] == o.case(b, i), "frozen")
                            for a in arms:
                                key = key_for(b, a, i)
                                if any((r / (path(key) + ".ref")).exists() for r in DIRS):
                                    checked(key, True)
                                else:
                                    jobs.append((b, a, i))
                        if jobs:
                            wave(pool, jobs, False)
                        for i in range(j, j + 8):
                            inspect_pair(b, i, MAIN + DUO if n == 1 else MAIN)
                        print(
                            n,
                            b,
                            j + 8,
                            round(now() - o.START),
                            round(psutil.virtual_memory().available / 2**30, 2),
                            flush=True,
                        )
            keys = [key_for(batches[0], a, i) for a in arms for i in range(4)]
            verify_cold(keys)
            pair(f"stage{n}.json", encode(dict(groups=512 * len(batches), arms=arms, cold=keys)))


def faults(rev: str) -> None:
    root = DIRS[0] / "ops" / rev
    cmd = [sys.executable, o.SCRIPT]
    try:
        o.supervise(cmd + ["hang", rev], root / "timeout", o.DRAIN, 4)
    except Exception as exc:
        require("native timeout" in str(exc), "cutoff")
    else:
        raise ValueError("missing cutoff")
    info = json.loads((root / "timeout/closed.json").read_bytes())
    require(info["empty"] and info["exit_code"] != 0, "exit")
    require(
        o.supervise(cmd + ["interrupt", rev], root / "fault", o.DRAIN, 45) == 73, "interruption"
    )
    for role in ("diagnose", "repair", "validate", "restore"):
        require(o.supervise(cmd + [role, rev], root / role, o.DRAIN, 40) == 0, role)
    pair(f"probe/{rev}/faults.json", encode(dict(timeout=True, interrupt=True, restored=True)))


def execute(role: str, rev: str) -> None:
    root = DIRS[0] / "ops" / rev
    key = "fault/" + rev
    if role == "hang":
        time.sleep(90)
    elif role == "interrupt":
        publish(key, dict(v=42), True)
    elif role == "diagnose":
        require(not (DIRS[0] / (path(key) + ".ref")).exists(), "premature")
        try:
            fetch(key)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("missing accepted")
    elif role in ("repair", "restore", "validate"):
        require(fetch(key, role == "repair") == dict(v=42), "restore")
    elif role == "probe":
        o.prepare()
        faults(rev)
        probe(rev)
    elif role == "task":
        study(rev)
    elif role == "observer":
        sys.exit(
            o.supervise(
                [sys.executable, o.SCRIPT, sys.argv[3], rev], root / "driver", o.DRAIN, 20000
            )
        )
    else:
        raise ValueError(role)


def launch(mode: str, rev: str, q: str) -> None:
    guard(True)
    with o.base.exclusive(DIRS[0] / "controller.lock"):
        production = mode == "task"
        require(mode in ("probe", "task") and rev.isalnum(), "command")
        plan = o.recovery(rev, production)
        pair(f"ops/{rev}/workers.json", encode(dict(games=COUNT, neural=1)))
        if production:
            o.prepare()
            require(
                json.loads(read(f"probe/{q}/pass.json"))["count"] == 32
                and json.loads(read(f"probe/{q}/faults.json"))["restored"],
                "gate",
            )
            require(json.loads(read(f"probe/{q}/pass.json"))["workers"] == COUNT, "tested peak")
            first = json.loads(read(f"ops/{q}/plan.json"))
            require(first["protected_files"] == plan["protected_files"], "tested sources")
            floor = 9.0 if COUNT == 1 else 6.0
            for layer in ("observer", "driver"):
                data = json.loads(read(f"ops/{q}/{layer}/closed.json"))
                require(data["empty"] and data["exit_code"] == 0, "probe exit")
                floor = max(floor, data["launch_gib"])
            require(psutil.virtual_memory().available >= floor * 2**30, "launch reserve")
            pair(
                f"ops/{rev}/freeze.json",
                encode(
                    dict(
                        floor=floor,
                        workers=COUNT,
                        neural_workers=1,
                        probe=q,
                        commit=plan["baseline_commit"],
                        inputs=sha(read("inputs.json")),
                        window=sha(read("window.json")),
                        source=plan["protected_files"],
                    )
                ),
            )
        folder = DIRS[0] / "ops" / rev
        try:
            code = o.supervise(
                [sys.executable, o.SCRIPT, "observer", rev, mode],
                folder / "observer",
                o.HARD,
                20100,
            )
        finally:
            for p in folder.rglob("*"):
                if p.is_file():
                    pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    if sys.argv[1] == "launch":
        launch(*sys.argv[2:])
    else:
        execute(*sys.argv[1:3])
