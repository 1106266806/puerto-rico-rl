"""REP only. One process pool and a permanent checked cursor per live session."""

import json
import os
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import actor
import bench
import control
import psutil
from adapt import Watch
from inputs import SRC
from loop import NoDispatch, eval_batch, lease, mark
from memory import GIB, startup_bytes

from land_ops import (
    ARMS,
    DIRS,
    SIZES,
    STOP,
    encode,
    fetch,
    guard,
    now,
    old,
    pair,
    read,
    require,
    sha,
)

TIERS: tuple[int, ...] = (1, 3, 5, 7, 9, 12)


def qualified() -> dict:
    bench.scenarios()
    global TIERS
    from extra import qualify

    evidence = qualify()
    TIERS = (1, 3, 5, 7, 9, 12) if evidence["accepted"] else (1, 3, 7, 9, 12)
    peaks = {n: 0 for n in TIERS}
    peaks[1] = evidence["single"]
    if 5 in TIERS:
        peaks[5] = evidence["five"]
    total = 0
    times = []
    for rev, (n, js) in bench.RUNS.items():
        control.check_exit(rev)
        q = json.loads(read(f"perf/{rev}/status.json"))
        require(
            q["ok"] and q["ledger"]["verified"] == 54 * len(js) and not q["ledger"]["failed"],
            "ledger",
        )
        for j in js:
            require(
                read(f"perf/{rev}/hashes/{j}.json") == read(f"perf/bench7/hashes/{j}.json"),
                "equivalence",
            )
        total += q["ledger"]["verified"]
        peaks[n] = max(peaks[n], q["peak"])
        if n != 3:
            times.append(q["weighted_seconds"])
    require(
        total == 1620 and all(x * 0.95 > y for x, y in zip(times[:-1], times[1:], strict=True)),
        "order",
    )
    for name, group in bench.locks().items():
        for j, (p, h) in enumerate(group, 1):
            if name == "P":
                require(sha(old(p, SRC)) == h, "baseline")
            else:
                require(
                    fetch(f"train/{j}/{name}/128")["model"] == [p, h] and sha(read(p)) == h,
                    "endpoint",
                )
    for path in (DIRS[0] / "ops").glob("rep84*/pools/*/close.json"):
        s = json.loads(read(path.relative_to(DIRS[0]).as_posix()))
        if s["workers"] == 3 and not s.get("bounded"):
            require(s["empty"], "legacy exit")
            continue
        peaks[s["workers"]] = max(peaks[s["workers"]], s["peak"])
    return peaks


def delta(n: int, peaks: dict) -> int | None:
    if n == 12:
        return None
    if n in (1, 5):
        name = "spare1" if n == 1 else "fiveM"
        prior = json.loads(read(f"extra/{name}/timing.json"))["rows"][-1]["mem"]
        return max(0, peaks[TIERS[TIERS.index(n) + 1]] - prior)
    src = "safe3" if n == 3 else f"bench{n}"
    prior = json.loads(read(f"perf/{src}/timing.json"))["rows"][-1]["mem"]
    # Includes controller overhead and the full observed next-tier peak through exit.
    return max(0, peaks[TIERS[TIERS.index(n) + 1]] - prior)


def select(peaks: dict, cap: int, available: int) -> int:
    return next(
        (
            n
            for n in reversed(TIERS)
            if n <= cap and available >= startup_bytes(peaks[n], workers=n)
        ),
        0,
    )


def pause(rev: str, unit: str) -> bool:
    key = f"pause/{rev}/request.json"
    if (DIRS[0] / key).exists():
        req = json.loads(read(key))
    elif now() >= STOP:
        req = dict(wait=0, reason="deadline")
    else:
        return False
    pair(f"pause/{rev}/drained.json", encode(dict(position=unit, request=req, at=now())))
    print("drained", unit, flush=True)
    return True


def work(plans: dict, models: dict) -> list:
    units = []
    require(list(models) == ARMS, "order")
    for b, n in SIZES.items():
        cases = plans["REP" + b]
        require(len(cases) == n, "size")
        for i in range(0, n, 6):
            group = cases[i : i + 6]
            ids = [f"eval/REP/{b}/{p['index']:04}/{a}" for p in group for a in models]
            units.append((f"REP/{b}/{i:04}", b, i, group, ids))
    require(sum(len(t[-1]) for t in units) == 129024, "plan")
    return units


def block(rev: str, pool: Any, m: dict, u: tuple, seals: list, missing: list) -> None:
    unit, b, i, group, ids = u
    if missing:
        mark(rev, unit, "reserved", missing)
    count = eval_batch(pool, rev, "eval/REP/" + b, group, m, False)
    require(count == len(missing), "dispatch")
    hashes = [sha(read(k + ".ref")) for k in ids]
    seals.append(pair("blocks/" + unit + ".json", encode(dict(ids=ids, hashes=hashes))))
    if count:
        mark(rev, unit, "verified", missing)
        print("REP", b, i + len(group), count, int(now()), flush=True)


def missing_ids(ids: list) -> list:
    return [k for k in ids if not any((d / (k + ".ref")).exists() for d in DIRS)]


class Recent:
    """Independent history across one-block pools of the same qualified tier."""

    def __init__(self) -> None:
        import threading
        from collections import deque

        self.data: Any = deque(maxlen=145)
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()

    def sample(self) -> None:
        while now() < STOP:
            self.data.append((time.monotonic(), psutil.virtual_memory().available))
            time.sleep(1)

    def ready(self, start: float, d: int | None) -> bool:
        require(self.thread.is_alive() or now() >= STOP, "sample")
        stamp = time.monotonic()
        if d is None or stamp - start < 300:
            return False
        last = stamp
        for t, value in reversed(list(self.data)):
            if last - t > 2 or value < 5 * GIB + d:
                return False
            if stamp - t >= 120:
                return True
            last = t
        return False


def run(rev: str) -> None:
    peaks = qualified()
    raw = read("schedule.json")
    require(sha(raw) == json.loads(read("inputs.json"))["plan"], "schedule")
    models = bench.locks()
    units = work(json.loads(raw)["plans"], models)
    seals: list = []
    for u in units:
        if pause(rev, u[0]):
            return
        if missing_ids(u[-1]):
            break
        require(psutil.virtual_memory().available >= int(4.5 * GIB), "verify memory")
        block(rev, NoDispatch(), models, u, seals, [])
    print("verified-prefix", len(seals), flush=True)
    serial = 0
    short_started = None
    short_n = 0
    recent = Recent()
    cap = 12
    waiting = time.monotonic()
    while len(seals) < len(units):
        u = units[len(seals)]
        if pause(rev, u[0]):
            return
        guard(True)
        lease(rev)
        samples = []
        for i in range(11):
            samples.append(psutil.virtual_memory().available)
            if i < 10:
                time.sleep(1)
        gpu = int(
            subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                timeout=10,
            ).splitlines()[0]
        )
        samples.append(psutil.virtual_memory().available)
        if short_started is not None and recent.ready(short_started, delta(short_n, peaks)):
            cap = TIERS[TIERS.index(short_n) + 1]
            short_started = None
        n = select(peaks, cap, min(samples))
        if not n or gpu < 2048:
            print(
                "waiting",
                int(time.monotonic() - waiting),
                min(samples),
                gpu,
                cap,
                peaks,
                flush=True,
            )
            time.sleep(20)
            continue
        serial += 1
        folder = f"ops/{rev}/pools/{serial}"
        begin = len(seals)
        proof = dict(
            at=now(),
            workers=n,
            peaks=peaks,
            cold=startup_bytes(peaks[n], workers=n),
            samples=samples,
            cursor=begin,
            gpu=gpu,
            delta=delta(n, peaks),
        )
        pair(folder + "/open.json", encode(proof))
        print("pool", n, begin, int(now()), flush=True)
        os.environ["DF_COUNT"] = str(n)
        if n >= 7 or n != short_n:
            short_started = None
        if n < 7 and short_started is None:
            short_n = n
            short_started = time.monotonic()
        watcher = Watch(n, TIERS, peaks[n], None)
        action = "keep"
        try:
            with ProcessPoolExecutor(n, initializer=actor.init) as pool:
                while len(seals) < len(units):
                    u = units[len(seals)]
                    if pause(rev, u[0]):
                        return
                    action = watcher.decision()
                    if action != "keep":
                        break
                    guard(True)
                    missing = missing_ids(u[-1])
                    block(rev, pool, models, u, seals, missing)
                    if len(seals) == begin + 1:
                        pair(
                            folder + "/first.json",
                            encode(dict(at=now(), seal=seals[-1], unit=u[0], count=len(missing))),
                        )
                        watcher.delta = proof["delta"]
                        if n < 7:
                            action = watcher.decision()
                            if action == "keep":
                                action = "recycle"
                            break
        finally:
            watcher.end.set()
            watcher.thread.join(3)
            require(
                not watcher.thread.is_alive() and not psutil.Process().children(recursive=True),
                "tree",
            )
            if n < 7 and len(seals) > begin:
                require(len(seals) == begin + 1, "short")
            peaks[n] = max(peaks[n], watcher.high)
            pair(
                folder + "/close.json",
                encode(
                    dict(
                        at=now(),
                        workers=n,
                        peak=peaks[n],
                        bounded=n < 7,
                        units=len(seals) - begin,
                        cursor=len(seals),
                        action=action,
                        empty=True,
                    )
                ),
            )
        if len(seals) == len(units):
            break
        if n < 7 and action == "recycle":
            require(len(seals) == begin + 1, "short lifetime")
            cap = n
            continue
        short_started = None
        require(action in ("down", "up"), "stop")
        cap = TIERS[max(0, TIERS.index(n) - 1)] if action == "down" else TIERS[TIERS.index(n) + 1]
        if len(seals) == begin:
            time.sleep(20)
        waiting = time.monotonic()
    pair("sealed/REP.json", encode(dict(blocks=seals, locks=models, count=129024)))
    pair("complete/all.json", encode(dict(train=49152, eval=200704)))
