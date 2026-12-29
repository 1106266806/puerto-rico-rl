"""Single dispatch controller, guarded cold pools with one 12-game unit per lifetime."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

import psutil
from common import (
    END,
    ID,
    MODELS,
    OUT,
    ROOT,
    START,
    STOP,
    WIN,
    Row,
    assets,
    check,
    diskcheck,
    disks,
    dual,
    encode,
    exclusive,
    exists,
    put,
    read,
    save,
    schedule,
    sha,
)
from experiment_ops.memory import (
    GIB,
    Peak,
    PoolConfig,
    PoolMonitor,
    running_action,
    select_pool,
    startup_bytes,
)
from experiment_ops.native import Job

ME = Path(__file__).resolve()
TIERS = (1, 3, 5, 7, 9)
SOURCES = ["research/qdf/" + f + ".py" for f in ("common", "control", "table", "review")] + [
    "prompts/prompt270_QDF_TABLE_HANDOFF.md",
    "research/mix1219/cup.py",
    "experiment_ops/native.py",
    "experiment_ops/memory.py",
    "scripts/r40_game.py",
    "scripts/land_memory.py",
    "scripts/sprint_features.py",
    "scripts/full_evolver_policy.py",
    "research/economy/actor.py",
    "research/economy/features.py",
    "research/economy/network.py",
    "research/land_scale/land_ops.py",
    "research/land_scale/actor.py",
]


def source() -> Row:
    return {k: sha((ROOT / k).read_bytes()) for k in SOURCES}


def clock() -> float:
    return max(time.time(), START_MONO + time.monotonic())


START_MONO = time.time() - time.monotonic()


def free() -> int:
    n = psutil.virtual_memory().available
    check(type(n) is int and n > 0, "sensor")
    return int(n)


def spawn(job: Job, *args: str) -> subprocess.Popen[bytes]:
    p = subprocess.Popen(
        [sys.executable, "-B", "-u", str(ME), *args],
        creationflags=4 | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
    )
    try:
        job.resume(p)
    except BaseException:
        p.kill()
        raise
    return p


def register() -> None:
    import table

    diskcheck()
    a = assets()
    identity = table.install(a, True)
    plan = schedule()
    protocol = (ROOT / SOURCES[4]).read_bytes()
    put("protocol.md", protocol)
    files = {
        "assets.json": a,
        "identity.json": identity,
        "schedule.json": plan,
        "window.json": dict(
            id=ID,
            window=WIN,
            timezone="Asia/Shanghai",
            start=START,
            stop=STOP,
            drain=STOP + 180,
            review_end=END - 300,
            seal=END - 120,
            exit=END,
            formal=3072,
            qualify=60,
            other=36,
            tiers=TIERS,
            threads=1,
            lifetime=1,
            ram=[6, 8, 10, 12, 12],
            reserve=4,
            disk=disks(),
            source=source(),
            protocol=sha(protocol),
            heartbeat="1d34a7d3-3233-4639-bee1-8ce92fc607b0",
        ),
    }
    hashes = {k: save(k, v) for k, v in files.items()}
    save("inputs.json", hashes)
    print("registered", hashes, flush=True)


def unit(root: str, uid: str) -> str:
    return root + "/units/" + uid


def fetch(root: str, p: Row) -> Row:
    name = unit(root, p["uid"])
    rc = read(name + ".json")
    raw = dual(name + ".gz")
    check(
        rc["uid"] == p["uid"] and rc["sha"] == sha(raw) and rc["spec"] == sha(encode(p)), "receipt"
    )
    return dict(json.loads(gzip.decompress(raw)))


def commit(root: str, p: Row, record: Row, interrupt: bool = False) -> None:
    name = unit(root, p["uid"])
    raw = gzip.compress(encode(record), compresslevel=2, mtime=0)
    digest = put(name + ".gz", raw)
    if interrupt:
        raise InterruptedError("injected before receipt")
    save(
        name + ".json",
        dict(uid=p["uid"], sha=digest, spec=sha(encode(p)), terminal=record["terminal"]),
    )
    check(fetch(root, p) == record, "readback")


def worker(path: str, slot: int) -> None:
    import table

    batch = read(path + "/lease.json")
    root, kind = batch["root"], batch["kind"]
    audit = kind == "audit"
    engineering = root.startswith("qual") or root == "fault"
    if not audit:
        identity = table.install(read("assets.json"), engineering)
        check(identity == read("identity.json"), "loaded identity")
    else:
        import review
    save(path + f"/ready/{slot}", dict(pid=os.getpid(), ts=clock()))
    while not exists(path + "/go"):
        if clock() > batch["until"] or exists(path + "/drain"):
            return
        time.sleep(0.05)
    for p in batch["plans"]:
        uid = p["uid"]
        if (
            clock() >= batch["until"]
            or exists(path + "/drain")
            or running_action(free(), extra_bytes=batch["increment"]) != "run"
        ):
            return
        if exists(unit(root, uid) + ".json"):
            continue
        ticket = OUT[1] / path / "tickets" / uid
        try:
            with ticket.open("xb") as f:
                f.write(str(slot).encode())
        except FileExistsError:
            continue
        save(path + "/sent/" + uid, dict(pid=os.getpid(), slot=slot, ts=clock()))
        try:
            if not audit:
                result = table.game(p)
                result["identity"] = batch["identity"]
            else:
                original = fetch(batch["input"], p)
                check(original["identity"] == batch["identity"], "weights")
                result = review.audit(original, p)
            save(path + "/completed/" + uid, dict(terminal=result["terminal"], ts=clock()))
            commit(root, p, result, interrupt=root == "fault")
            save(path + "/verified/" + uid, dict(ts=clock()))
        except BaseException as err:
            save(path + "/failed/" + uid, dict(error=repr(err), trace=traceback.format_exc()))
            raise
    if engineering and not audit:
        save(path + f"/coverage/{slot}", dict(identity["coverage"]))


def checks() -> None:
    for n in TIERS:
        cfg = PoolConfig(n, 1)
        peak = n * 700 * 1024**2
        limit = startup_bytes(peak, workers=n)
        check(
            select_pool("test", [cfg], [Peak("test", n, peak, 1)], limit - 1).choice is None,
            "boundary",
        )
        check(
            select_pool("test", [cfg], [Peak("test", n, peak, 1)], limit).choice == cfg, "boundary"
        )
        mon = PoolMonitor(n, TIERS, 0, 1)
        check(
            mon.claim_unit(1, 15 * GIB, extra_bytes=0).action == "keep"
            and mon.claim_unit(2, 15 * GIB, extra_bytes=0).action == "recycle",
            "lifetime",
        )
    for a, b in zip(TIERS[:-1], TIERS[1:], strict=True):
        mon = PoolMonitor(a, (a, b), 0, 1)
        for i in range(302):
            action = mon.observe(i, 16 * GIB, extra_bytes=0, upgrade_bytes=GIB)
            if i < 300:
                check(action.action == "keep", "early upgrade")
        check(action.action == "up", "upgrade")
        mon = PoolMonitor(b, (a, b), 0, 1)
        check(
            mon.observe(1, int(4.4 * GIB), extra_bytes=0, upgrade_bytes=None).action == "down",
            "down",
        )
    check(running_action(None, extra_bytes=0) == "stop", "fail closed")
    check(running_action(5 * GIB, extra_bytes=2 * GIB) == "drain", "increment")
    check(running_action(5 * GIB, extra_bytes=0) == "run", "resident")
    check(not exists("absent-test"), "missing")
    try:
        dual("absent-test")
    except FileNotFoundError:
        pass
    else:
        raise ValueError("missing")
    print("thresholds, lifetime, upgrades, pressure, missing input OK")


class Controller:
    def __init__(self) -> None:
        self.prev = 0.0
        self.stable = 0.0
        self.lastswitch = 0.0
        self.current = 0
        self.cap = 9
        self.inc = 0
        self.low = 0.0
        self.history = [
            json.loads(f.read_bytes()) for f in sorted((OUT[1] / "pools").glob("*/exit.json"))
        ]
        self.identity = sha(dual("identity.json"))
        self.plans = read("schedule.json")
        self.verify_inputs()

    def verify_inputs(self) -> None:
        for k, v in read("inputs.json").items():
            check(sha(dual(k)) == v, k)
        check(
            source() == read("window.json")["source"]
            and sha(dual("protocol.md")) == read("window.json")["protocol"],
            "implementation",
        )
        check(assets() == read("assets.json") and schedule() == self.plans, "inputs")

    def sample(self) -> int:
        n = free()
        now = time.monotonic()
        if not self.stable or now - self.prev > 2 or n < 5 * GIB + self.inc:
            self.stable = now
        self.prev = now
        self.low = (self.low or now) if n < 5 * GIB else 0.0
        return int(n)

    def cold(self) -> int:
        diskcheck()
        vals = []
        for _ in range(10):
            vals.append(self.sample())
            time.sleep(1)
        vals.append(self.sample())
        return min(vals)

    def select(self, kind: str, available: int, waiting: int) -> int:
        history = [
            v
            for v in self.history
            if v["kind"] == kind and v["complete"] and v["root"].startswith("qual")
        ]
        best = sorted(history, key=lambda v: v["seconds"])
        tiers = sorted({v["n"] for v in best})
        check(bool(tiers) and tiers[0] == 1, "missing fallback")
        delay = time.monotonic() - self.lastswitch
        allowed = self.cap
        if self.cap < max(tiers) and delay >= 300 and time.monotonic() - self.stable >= 120:
            allowed = min(n for n in tiers if n > self.cap)
        order = [PoolConfig(v["n"], 1) for v in best if v["n"] <= allowed]
        peaks = [Peak(kind, v["n"], v["peak"], 1) for v in self.history if v["kind"] == kind]
        decision = select_pool(kind, order, peaks, available, waiting_seconds=waiting)
        if not decision.choice:
            print(
                "WAIT",
                kind,
                waiting,
                available,
                decision,
                psutil.Process().memory_info().rss,
                disks(),
                flush=True,
            )
            return 0
        n = decision.choice.workers
        if self.current and n < self.current:
            self.cap = n
        if self.cap < 9 and n > self.cap:
            self.cap = n
        if self.current != n:
            self.stable = self.lastswitch = time.monotonic()
            self.current = n
        self.inc = max(v["peak"] for v in self.history if v["kind"] == kind)
        return int(n)

    def pool(
        self,
        kind: str,
        root: str,
        n: int,
        plans: list[Row],
        minimum: int,
        idx: int = 0,
        origin: str = "formal",
    ) -> Row:
        path = "pools/" + str(time.time_ns())
        (OUT[1] / path / "tickets").mkdir(parents=True)
        prior = [v for v in self.history if v["kind"] == kind and v["n"] == n]
        prior_peak = max([1] + [v["peak"] for v in prior])
        increment = max([GIB // 4] + [v["growth"] for v in prior])
        until = STOP if kind == "play" else END - 300
        remaining = [p for p in plans if not exists(unit(root, p["uid"]) + ".json")]
        check(
            0 < len(remaining) <= 12 and len({p["uid"] for p in remaining}) == len(remaining),
            "lease",
        )
        lease = dict(
            kind=kind,
            root=root,
            n=n,
            plans=remaining,
            input=origin,
            identity=self.identity,
            until=until,
            increment=increment,
            idx=idx,
        )
        save(path + "/lease.json", lease)
        if min(minimum, free()) < startup_bytes(prior_peak, workers=n):
            save(path + "/withheld.json", dict(time=clock()))
            return dict(draining=True, complete=False)
        job = Job()
        start = time.monotonic()
        procs = []
        peak = 0
        peak_worker = 0
        low = minimum
        ready = 0
        draining = False
        launched = False
        monitor = PoolMonitor(n, TIERS, start, 1)
        controller = psutil.Process()
        try:
            for i in range(n):
                procs.append(spawn(job, "worker", path, str(i)))
            while any(proc.poll() is None for proc in procs):
                now = time.monotonic()
                mem = self.sample()
                low = min(low, mem)
                workers = []
                for pid in job.pids():
                    try:
                        workers.append(psutil.Process(pid).memory_info().rss)
                    except psutil.NoSuchProcess:
                        pass
                rss = (
                    controller.memory_info().rss
                    + psutil.Process(os.getppid()).memory_info().rss
                    + sum(workers)
                )
                peak = max(peak, rss)
                peak_worker = max(peak_worker, max(workers or [0]))
                check(mem >= 4 * GIB and now - start < 480, "pool protection")
                if (
                    not launched
                    and not draining
                    and len(list((OUT[1] / path / "ready").glob("[0-9]"))) == n
                ):
                    ready = rss
                    if (
                        monitor.claim_unit(now, mem, extra_bytes=increment).action == "keep"
                        and clock() < until
                    ):
                        save(path + "/go", dict(ts=clock(), free=mem))
                        launched = True
                    else:
                        draining = True
                if not draining and (
                    clock() >= until
                    or (launched and running_action(mem, extra_bytes=increment) != "run")
                    or (self.low and now - self.low >= 5 and n > 1)
                ):
                    draining = True
                if draining and not exists(path + "/drain"):
                    save(path + "/drain", dict(ts=clock()))
                time.sleep(0.083)
        finally:
            job.close()
        codes = [proc.wait(timeout=4) for proc in procs]
        seconds = time.monotonic() - start
        sent = len(list((OUT[1] / path / "sent").glob("*")))
        complete = all(exists(unit(root, p["uid"]) + ".json") for p in plans)
        result = dict(
            path=path,
            kind=kind,
            root=root,
            n=n,
            idx=idx,
            seconds=seconds,
            peak=peak,
            worker=peak_worker,
            ready=ready,
            growth=max(0, peak - ready) if ready else 0,
            low=low,
            cold=minimum,
            exit=codes,
            empty=True,
            sent=sent,
            complete=complete,
            draining=draining,
            disks=disks(),
            end=clock(),
            controller=controller.memory_info().rss,
        )
        save(path + "/exit.json", result)
        self.history.append(result)
        print(
            root,
            idx,
            n,
            sent,
            round(seconds, 2),
            round(peak / GIB, 2),
            round(low / GIB, 2),
            time.strftime("%T".replace("%T", "%H:%M:%S")),
            flush=True,
        )
        if root != "fault":
            check(not any(codes) and (complete or draining), "pool exit " + path)
        return result

    def qualify(self) -> None:
        checks()
        tests = self.plans["engineering"]
        if not exists("drills.json"):
            for mode in ["clock", "pressure"]:
                j = Job()
                try:
                    proc = spawn(j, "idle")
                    deadline = time.monotonic() + 0.6
                    while (
                        time.monotonic() < deadline
                        and running_action(3 * GIB if mode == "pressure" else free(), extra_bytes=0)
                        == "run"
                    ):
                        time.sleep(0.05)
                finally:
                    j.close()
                check(proc.wait(timeout=3) != 0, "job exit")
            fault = self.pool("play", "fault", 1, tests[:1], self.cold())
            check(not fault["complete"] and any(fault["exit"]), "injection")
            p = tests[0]
            name = unit("fault", p["uid"])
            raw = dual(name + ".gz")
            record = json.loads(gzip.decompress(raw))
            import table

            table.validate(record, p)
            commit("fault", p, record)
            check(exists(name + ".json") and fetch("fault", p) == record, "resume")
            save(
                "drills.json",
                dict(
                    schema=2,
                    fault=fault["path"],
                    injected=1,
                    recovered=1,
                    extra_dispatch=1,
                    skipped=1,
                    clock=True,
                    pressure=True,
                ),
            )
        for kind in ("play", "audit"):
            for n in TIERS:
                root = f"qual-{kind}-{n}"
                if any(v["complete"] and v["root"] == root for v in self.history):
                    continue
                if kind == "audit" and n > 3:
                    continue
                if (
                    kind == "play"
                    and sum(v["sent"] for v in self.history if v["root"].startswith("qual-play"))
                    + 12
                    > 60
                ):
                    raise ValueError("qual budget")
                minimum = self.cold()
                while minimum < startup_bytes(1, workers=n) and n == 1:
                    print("qualification waiting", minimum, flush=True)
                    time.sleep(30)
                    minimum = self.cold()
                if minimum < startup_bytes(1, workers=n):
                    break
                v = self.pool(kind, root, n, tests, minimum, origin="qual-play-1")
                check(v["complete"], "qualification")
                for p in tests:
                    check(fetch(root, p) == fetch("qual-" + kind + "-1", p), "equivalence")
                if kind == "play":
                    stats: dict[str, int] = {}
                    for slot in range(n):
                        for key, value in read(v["path"] + f"/coverage/{slot}").items():
                            stats[key] = stats.get(key, 0) + value
                    check(
                        all(
                            stats.get(k, 0) > 0
                            for k in [
                                *MODELS,
                                "parity",
                                "single",
                                "skip",
                                "micro",
                                "seat0",
                                "seat1",
                                "seat2",
                                "seat3",
                            ]
                        ),
                        "coverage",
                    )
                    save(root + "/coverage.json", stats)
        check(fetch("fault", tests[0]) == fetch("qual-play-1", tests[0]), "determinism")
        save("qualified.json", self.history)

    def production(self, kind: str) -> None:
        check(exists("qualified.json"), "unqualified")
        frozen = read("freeze.json")
        check(
            frozen["source"] == source()
            and frozen["inputs"] == sha(dual("inputs.json"))
            and frozen["qualification"] == sha(dual("qualified.json")),
            "freeze",
        )
        self.current = 0
        self.cap = 9
        root = "formal" if kind == "play" else "review"
        if kind == "audit":
            check(exists("formal/seal.json"), "incomplete")
        for idx, batch in enumerate(self.plans["formal"]):
            if exists(root + f"/batch/{idx}.json"):
                for p in batch:
                    fetch(root, p)
                continue
            start = time.monotonic()
            while not all(exists(unit(root, p["uid"]) + ".json") for p in batch):
                check(clock() < (STOP if kind == "play" else END - 300), "time")
                minimum = self.cold()
                n = self.select(kind, minimum, int(time.monotonic() - start))
                if not n:
                    time.sleep(20)
                    continue
                if kind == "play":
                    previous = sum(v["sent"] for v in self.history if v["root"] == "formal")
                    check(
                        previous + sum(not exists(unit(root, p["uid"]) + ".json") for p in batch)
                        <= 3072,
                        "budget",
                    )
                v = self.pool(kind, root, n, batch, minimum, idx)
                if v["draining"]:
                    self.cap = max(
                        1,
                        max(
                            [1]
                            + [
                                z["n"]
                                for z in self.history
                                if z["kind"] == kind and z["n"] < n and z["complete"]
                            ]
                        ),
                    )
                    self.stable = self.lastswitch = time.monotonic()
            save(
                root + f"/batch/{idx}.json",
                {p["uid"]: read(unit(root, p["uid"]) + ".json")["sha"] for p in batch},
            )
        seal = {uid: v for i in range(256) for uid, v in read(root + f"/batch/{i}.json").items()}
        check(len(seal) == 3072, "seal")
        save(root + "/seal.json", seal)


def driver(mode: str) -> None:
    with exclusive(OUT[1] / "controller.lock"):
        if mode == "register":
            register()
        elif mode == "freeze":
            state = Controller()
            check(not subprocess.check_output(["git", "status", "--porcelain"]), "dirty tree")
            save(
                "freeze.json",
                dict(
                    commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                    source=source(),
                    inputs=sha(dual("inputs.json")),
                    qualification=sha(dual("qualified.json")),
                    time=clock(),
                ),
            )
        else:
            state = Controller()
            if mode == "qualify":
                state.qualify()
            elif mode == "formal":
                state.production("play")
                state.production("audit")
                state.verify_inputs()
            else:
                raise ValueError(mode)


def supervise(mode: str) -> None:
    check(clock() < END - 120, "expired")
    job = Job()
    start = clock()
    low = free()
    try:
        child = spawn(job, "driver", mode)
        while child.poll() is None:
            val = free()
            low = min(low, val)
            if val < 4 * GIB or clock() >= END - 100:
                break
            time.sleep(0.09)
    finally:
        job.close()
    code = child.wait(timeout=5)
    with exclusive(OUT[1] / "controller.lock"):
        save(
            "supervision/" + str(time.time_ns()) + ".json",
            dict(
                mode=mode,
                start=start,
                end=clock(),
                exit=code,
                empty=True,
                lock_reacquired=True,
                low=low,
                disks=disks(),
            ),
        )
    check(code == 0, "controller")


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    mode = sys.argv[1]
    if mode == "idle":
        time.sleep(60)
    elif mode == "worker":
        worker(sys.argv[2], int(sys.argv[3]))
    elif mode == "driver":
        driver(sys.argv[2])
    elif mode == "test":
        checks()
    else:
        supervise(mode)
