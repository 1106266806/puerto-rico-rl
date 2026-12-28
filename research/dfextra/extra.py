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

RUNS = {"spare1": (1, [9]), "fiveH": (5, [2]), "fiveE": (5, [3]), "fiveM": (5, [0])}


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
    groups = json.loads(raw)
    groups.append([p for j in (2, 3, 0) for p in groups[j][:2]])
    return groups


def slots(rev: str) -> dict:
    groups = scenarios()
    return {
        f"extra/games/{rev}/{j}/{p['index']:04}/{a}": (p, a)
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
    plan = json.loads(read("extra/" + rev + "/registration.json"))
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
            root = f"extra/games/{rev}/{j}"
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
                    src = p["index"] // 6
                    ref = {0: "safe3", 2: "again3", 3: "proof3"}[src]
                    prior = fetch(f"perf/games/{ref}/{src}/{p['index']:04}/{a}")
                    require(norm(g) == norm(prior), "trajectory equivalence")
                    event(k, "verified", ref=sha(read(k + ".ref")))
            pair(f"extra/{rev}/hashes/{j}.json", encode(hashes))
            dt = now() - t0
            rows.append(
                dict(
                    j=j,
                    domain=DOMAINS[j] if j != 9 else "repair",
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
    pair(f"extra/{rev}/trace.json", encode(trace))
    pair(
        f"extra/{rev}/timing.json",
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


def previous_ids() -> list:
    keys = []
    for f in (DIRS[0] / "engineering/repairs").glob("*/registration.json"):
        keys.extend(json.loads(read(f.relative_to(DIRS[0]).as_posix()))["reserved"])
    require(
        len(set(keys)) == len(keys) == 64
        and all(
            read("ledger/" + k + "/dispatched.json") and read("ledger/" + k + "/verified.json")
            for k in keys
        ),
        "initial repair ledger",
    )
    return keys


def design() -> dict:
    q = {k: list(slots(k)) for k in RUNS}
    old = previous_ids()
    require(
        len(set(old + q["spare1"])) == 118 <= 160
        and len(set(k for name in RUNS if name != "spare1" for k in q[name])) == 162,
        "caps",
    )
    log = read("ops/rep8402/driver/stdout.log")
    failures = [x for x in log.decode().splitlines() if x.startswith("waiting ")][:6]
    require(
        len(failures) == 6 and all(int(x.split()[2]) < 8 * GIB for x in failures), "actual outage"
    )
    return dict(
        old=old,
        ids=q,
        cause="observed <8 GiB with no qualified tier",
        failures=failures,
        original=sha(log),
        source=sha(read("perf/scenarios.json")),
        locks=sha(read("locked.json")),
        repair_limit=160,
        after_repair=42,
        five_cap=162,
        metric="sum observer elapsed + 10s cold per batch, >=5% faster, equal replay hashes",
        reference=["again3", "proof3", "safe3"],
        change="one batch then full release, 1 and 5 separately",
    )


def register(rev: str) -> None:
    p = design()
    pair("extra/design.json", encode(p))
    require(not any((d / "extra" / rev / "registration.json").exists() for d in DIRS), "unique")
    pair(
        f"extra/{rev}/registration.json",
        encode(
            dict(
                at=now(),
                ids=p["ids"][rev],
                workers=WORKERS,
                estimate=estimate(WORKERS),
                account="repair" if WORKERS == 1 else "five-only",
                digest=sha(encode(p)),
            )
        ),
    )


def estimate(n: int) -> int:
    return {1: 3217035264, 5: 6 * GIB}[n]


def grade(rev: str) -> dict:
    from memory import startup_bytes

    r = report(rev)
    e = json.loads(read(f"ops/{rev}/observer/closed.json"))
    require(
        r["verified"] == r["completed"] == r["dispatched"] == r["entered"] == 54
        and r["failed"] == 0
        and e["empty"]
        and e["exit_code"] == 0
        and e["min_free"] >= 4.5 * GIB
        and e["elapsed"] < 340,
        "evidence",
    )
    o = dict(
        counts=r,
        peak=e["peak"],
        cold=startup_bytes(e["peak"], workers=WORKERS),
        minimum=e["min_free"],
        elapsed=e["elapsed"],
        workers=WORKERS,
    )
    pair(f"extra/{rev}/ok.json", encode(o))
    return o


def qualify() -> dict:
    plan = design()
    require(encode(plan) == read("extra/design.json"), "unchanged")
    stats = {k: json.loads(read(f"extra/{k}/ok.json")) for k in RUNS}
    for k in RUNS:
        require(
            stats[k]["counts"]["verified"] == 54
            and plan["ids"][k] == json.loads(read(f"extra/{k}/registration.json"))["ids"],
            "result",
        )
    before = sum(
        json.loads(read(f"perf/{k}/status.json"))["elapsed"] + 10 for k in plan["reference"]
    )
    after = sum(stats[k]["elapsed"] + 10 for k in ("fiveH", "fiveE", "fiveM"))
    return dict(
        accepted=after <= before * 0.95,
        faster=1 - after / before,
        before=before,
        after=after,
        single=stats["spare1"]["peak"],
        five=max(stats[k]["peak"] for k in ("fiveH", "fiveE", "fiveM")),
    )
