"""Isolated paired throughput and restart proofs. No score summaries."""

import json
import statistics
import threading
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import actor
import psutil
from adapt import Watch, rss
from loop import eval_result, lease, validate
from memory import GIB
from scenarios import DOMAINS

from land_ops import (
    ARMS,
    DIRS,
    WORKERS,
    commit,
    encode,
    fetch,
    guard,
    now,
    pair,
    read,
    require,
    sha,
)

RUNS = {
    "safe3": (3, [0]),
    "bench7": (7, list(range(9))),
    "bench9": (9, list(range(9))),
    "bench12": (12, list(range(9))),
    "again3": (3, [2]),
    "proof3": (3, [3]),
}


def locks() -> dict:
    q = json.loads(read("locked.json"))
    return {a: q[a] for a in ARMS}


def scenarios() -> list:
    p = json.loads(read("perf/protocol.json"))
    raw = read("perf/scenarios.json")
    require(
        sha(raw) == p["scenarios"]
        and sha(read("locked.json")) == p["locks"]
        and sha(read("schedule.json")) == p["science"],
        "identity",
    )
    return json.loads(raw)


def slots(rev: str) -> dict:
    groups = scenarios()
    return {
        f"perf/games/{rev}/{j}/{p['index']:04}/{a}": (p, a)
        for j in RUNS[rev][1]
        for p in groups[j]
        for a in ARMS
    }


def event(k: str, state: str, **kw: Any) -> None:
    pair(k + "/" + state + ".json", encode(dict(id=k, **kw)))


def work(k: str, arg: tuple) -> tuple:
    event(k, "entered", at=now())
    try:
        v = actor.play(arg)
        event(k, "completed", at=now(), digest=sha(encode(v[0])))
        return v
    except Exception as e:
        event(k, "failed", reason=str(e)[:200])
        raise


def norm(g: dict) -> str:
    return sha(encode({k: v for k, v in g.items() if k not in ("worker", "seconds")}))


def sample(done: threading.Event, trace: list) -> None:
    psutil.cpu_percent()
    while not done.wait(0.5):
        try:
            speed = psutil.cpu_freq()
            trace.append(
                [
                    now(),
                    psutil.cpu_percent(),
                    psutil.virtual_memory().available,
                    rss(),
                    speed.current if speed else None,
                ]
            )
        except Exception:
            trace.append([now(), None, None, None, None])


def init() -> None:
    actor.init()


def report(rev: str) -> dict:
    keys = slots(rev)
    counts = {}
    for state in ["reserved", "dispatched", "entered", "completed", "verified", "failed"]:
        counts[state] = sum((DIRS[0] / (k + "/" + state + ".json")).exists() for k in keys)
    counts["undispatched"] = len(keys) - counts["dispatched"]
    return counts


def run(rev: str) -> None:
    require(WORKERS == RUNS[rev][0], "workers")
    allowed = slots(rev)
    identity = locks()
    groups = scenarios()
    plan = json.loads(read("perf/" + rev + "/registration.json"))
    require(list(allowed) == plan["ids"], "map")
    done = threading.Event()
    trace: list = []
    t = threading.Thread(target=sample, args=(done, trace), daemon=True)
    t.start()
    rows = []
    watcher = Watch(WORKERS, (WORKERS,), plan["estimate"], None)
    begin = now()
    with ProcessPoolExecutor(WORKERS, initializer=init) as pool:
        for j in RUNS[rev][1]:
            guard(True)
            require(
                not (DIRS[0] / f"pause/{rev}/request.json").exists()
                and watcher.decision() == "keep",
                "drain",
            )
            lease(rev)
            t0 = now()
            jobs = {}
            root = f"perf/games/{rev}/{j}"
            for p in groups[j]:
                for a, w in identity.items():
                    k = f"{root}/{p['index']:04}/{a}"
                    arg = (p, a, tuple(map(tuple, w)), False, False)
                    require(
                        allowed[k] == (p, a)
                        and not any((d / (k + "/dispatched.json")).exists() for d in DIRS),
                        "duplicate",
                    )
                    event(k, "reserved", token=sha(encode(arg)))
                    event(k, "dispatched", at=now())
                    jobs[k] = pool.submit(work, k, arg)
            queued = now()
            wait = write = 0.0
            first = 0.0
            for k, f in jobs.items():
                p, a = allowed[k]
                tick = now()
                v = eval_result(f.result(timeout=340))
                if not first:
                    first = now()
                wait += now() - tick
                validate(v, p, a, identity[a])
                tick = now()
                commit(k, v)
                write += now() - tick
            hashes = {}
            for p in groups[j]:
                anchor = None
                for a in identity:
                    k = f"{root}/{p['index']:04}/{a}"
                    g = fetch(k)
                    validate(g, p, a, identity[a])
                    require(
                        sha(encode(g)) == json.loads(read(k + "/completed.json"))["digest"],
                        "commit",
                    )
                    if anchor is None:
                        anchor = (g["rows"], g["streams"])
                    require(anchor == (g["rows"], g["streams"]), "paired")
                    hashes[k.split(rev + "/")[1]] = norm(g)
                    event(k, "verified", ref=sha(read(k + ".ref")))
            pair(f"perf/{rev}/hashes/{j}.json", encode(hashes))
            dt = now() - t0
            rows.append(
                dict(
                    j=j,
                    domain=DOMAINS[j],
                    wall=dt,
                    queue=queued - t0,
                    wait=wait,
                    write=write,
                    first=first - t0,
                    mem=rss(),
                    at=now(),
                )
            )
            print(rev, j, round(dt, 2), flush=True)
        finish = now()
        max_worker = max(p.memory_info().rss for p in psutil.Process().children(recursive=True))
    watcher.end.set()
    watcher.thread.join(3)
    done.set()
    t.join(3)
    require(
        not psutil.Process().children(recursive=True)
        and trace
        and all(x[1] is not None for x in trace),
        "sampling",
    )
    pair(f"perf/{rev}/trace.json", encode(trace))
    pair(
        f"perf/{rev}/timing.json",
        encode(
            dict(
                rows=rows,
                max_worker=max_worker,
                begin=begin,
                finish=finish,
                cpu=statistics.mean(x[1] for x in trace),
                cpu_peak=max(x[1] for x in trace),
            )
        ),
    )


def estimate(n: int) -> int:
    if n == 3:
        return 6 * GIB
    prior = {7: "safe3", 9: "bench7", 12: "bench9"}[n]
    e = json.loads(read(f"ops/{prior}/observer/closed.json"))
    info = json.loads(read(f"perf/{prior}/timing.json"))
    require(e["empty"] and e["exit_code"] == 0, "previous")
    return int(e["peak"] + (n - RUNS[prior][0]) * info["max_worker"] * 1.20 + GIB // 4)


def register(rev: str) -> None:
    require(not any((r / "eval/REP").exists() for r in DIRS), "formal started")
    require(json.loads(read("checks/training.json")) == dict(batches=3072, games=49152), "train")
    require(len(RUNS) == 6 and sum(len(v[1]) * 54 for v in RUNS.values()) == 1620, "cap")
    for name in RUNS:
        if name == rev:
            break
        if (DIRS[0] / f"perf/{name}/registration.json").exists():
            require(json.loads(read(f"perf/{name}/status.json"))["ok"], "prior eligibility")
    require(not any((r / f"perf/{rev}/registration.json").exists() for r in DIRS), "no duplicate")
    pair(
        f"perf/{rev}/registration.json",
        encode(
            dict(
                ids=list(slots(rev)),
                estimate=estimate(WORKERS),
                workers=WORKERS,
                at=now(),
                protocol=sha(read("perf/protocol.json")),
            )
        ),
    )


def grade(rev: str) -> dict:
    n, batches = RUNS[rev]
    summary = report(rev)
    total = len(batches) * 54
    require(
        all(
            summary[k] == total
            for k in ("reserved", "dispatched", "entered", "completed", "verified")
        )
        and summary["failed"] == 0,
        "ledger",
    )
    for j in batches:
        hashes = read(f"perf/{rev}/hashes/{j}.json")
        require(len(json.loads(hashes)) == 54, "hash count")
        for other in RUNS:
            if other == rev:
                continue
            f = f"perf/{other}/hashes/{j}.json"
            if (DIRS[0] / f).exists():
                require(read(f) == hashes, "non equivalent")
    e = json.loads(read(f"ops/{rev}/observer/closed.json"))
    timing = json.loads(read(f"perf/{rev}/timing.json"))
    rows = timing["rows"]
    require(
        e["empty"]
        and e["exit_code"] == 0
        and rows
        and min(e["min_free"], min(x[2] for x in json.loads(read(f"perf/{rev}/trace.json"))))
        >= 4.5 * GIB,
        "resources",
    )
    from memory import startup_bytes

    status = dict(
        ok=True,
        workers=n,
        ledger=summary,
        peak=e["peak"],
        minimum=e["min_free"],
        cold=startup_bytes(e["peak"], workers=n),
        elapsed=e["elapsed"],
        load=timing["begin"] - json.loads(read(f"ops/{rev}/observer/launch.json"))["start"],
        first=rows[0]["first"],
        cpu=timing["cpu"],
        cpu_peak=timing["cpu_peak"],
    )
    if len(rows) == 9:
        warm, *steady = rows
        duration = sum(x["wall"] for x in steady)
        rounds = [
            sum(x["wall"] * w for x, w in zip(steady[i : i + 4], [8, 4, 1, 1], strict=True)) / 14
            for i in [0, 4]
        ]
        status.update(
            gph=432 * 3600 / duration,
            weighted_seconds=statistics.mean(rounds) * 129024 / 54,
            rounds=rounds,
            domains={
                d: 108 * 3600 / sum(x["wall"] for x in steady if x["domain"] == d)
                for d in DOMAINS[1:5]
            },
            write=sum(x["write"] for x in steady),
            wait=sum(x["wait"] for x in steady),
            growth=steady[-1]["mem"] - steady[0]["mem"],
        )
    pair(f"perf/{rev}/status.json", encode(status))
    return status
