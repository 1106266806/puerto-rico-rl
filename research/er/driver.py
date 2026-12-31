import json
import math
import subprocess
import sys
import time

import base as b
from experiment_ops.core import Refused

budget = {"work": 18432, "qual": 1152, "drill": 576, "repair": 576, "audit": 1152}
tiers = [1, 3, 5, 7]


def floor(w, p=0):
    return max(5 + w, 4 + math.ceil(p * 4) / 4)


class CheckedJob(b.Job):
    def pids(self):
        end = time.monotonic() + 0.045
        while True:
            try:
                return super().pids()
            except Refused as e:
                if str(e) != "incomplete native Job population" or time.monotonic() >= end:
                    raise
                b.ck(avail() >= 4 and now() < b.KILL, "protect")
                time.sleep(0.001)


def avail():
    return b.psutil.virtual_memory().available / b.G


origin = b.get("window.json")["origin"]


def now():
    return max(time.time(), origin + time.monotonic())


def guard():
    b.guard()
    b.ck(now() < b.STOP and not (b.D / "pause").exists(), "pause/time")


def supervise(name, argv, monitor=None, limit=650):
    guard()
    job = CheckedJob()
    pids = set()
    peak = 0
    low = avail()
    rc = None
    start = now()
    try:
        log = b.D / ("jobs/" + name + "-" + str(int(start * 1000)) + ".log")
        log.parent.mkdir(exist_ok=True, parents=True)
        err = log.open("xb")
        child = subprocess.Popen(
            [sys.executable, "-B", "research/er/pool.py", argv],
            stderr=err,
            stdout=err,
            creationflags=0x08004004,
        )
        job.resume(child)
        while True:
            ram = avail()
            low = min(low, ram)
            b.ck(ram >= 4 and now() < b.KILL, "hard")
            pop = job.pids()
            pids.update(pop)
            if monitor:
                monitor.tick()
            rss = b.psutil.Process().memory_info().rss
            for pid in pop:
                try:
                    rss += b.psutil.Process(pid).memory_info().rss
                except b.psutil.NoSuchProcess:
                    pass
            peak = max(peak, rss / b.G)
            if now() - start > limit:
                b.ck(argv == "deadline" and len(pop) >= 2, "timeout")
                break
            rc = child.poll()
            if rc is not None and not pop:
                break
            time.sleep(0.07)
    finally:
        job.close()
        if "err" in locals():
            err.close()
        if "child" in locals():
            child.wait(10)
        m = dict(pids=sorted(pids), peak=peak, low=low, start=start, rc=rc, exit=now(), empty=True)
        b.save(f"jobs/{name}-{int(start * 1000)}.json", m)
    b.ck(
        rc == (73 if name == "repair/partial2" else None if argv == "deadline" else 0), ("exit", rc)
    )
    return m


def cold(monitor=None):
    series = []
    for i in range(11):
        if i:
            time.sleep(1)
        b.ck(now() < b.STOP, "stop")
        if monitor:
            monitor.tick()
        series.append(b.psutil.virtual_memory().available)
    return series


def exists(k):
    return (b.D / k).exists() or (b.F / k).exists()


def ref(name):
    r = b.get(name + "/ref")
    b.ck(b.sha(b.dual(name + "/data.gz")) == r["sha"], "receipt")
    return r


def one(name, u, start, w, n=96, series=None, mon=None, need=0):
    if exists(name + "/ok"):
        ref(name)
        return b.get(name + "/ok")
    section = name.split("/")[0]
    guard()
    if series is None:
        series = cold()
    b.ck(min(min(series) / b.G, avail()) >= max(floor(w), need), "cold")
    reserved = list((b.D / section).rglob("reserve"))
    total = sum(json.loads(p.read_bytes())["count"] for p in reserved)
    b.ck(total + n <= budget[section] and not exists(name + "/reserve"), "budget")
    b.save(name + "/reserve", dict(count=n, group=u, start=start, w=w, samples=series))
    print("sent", b.datetime.now(), name, w, flush=True)
    try:
        m = supervise(name, json.dumps([name, u, start, w, n]), mon)
        if name == "repair/partial2":
            r = (b.F / name / "ref").read_bytes()
            b.ck(b.sha(b.dual(name + "/data.gz")) == json.loads(r)["sha"], "partial")
            b.put(name + "/ref", r)
        r = ref(name)
        b.ck(r["group"] == u and r["start"] == start and r["count"] == n, "id")
        for flag in ["enter", "done"]:
            files = sorted(p.name for p in (b.F / name / flag).iterdir())
            b.ck(len(files) == n, "count")
            b.save(name + "/" + flag + ".json", files)
        m.update(sha=r["sha"], w=w, count=n, wall=now() - m["start"] + 10, cold=min(series) / b.G)
        b.save(name + "/ok", m)
        print("ok", name, round(m["wall"], 2), round(m["peak"], 2), round(m["low"], 2), flush=True)
        return m
    except Exception as e:
        b.save(
            name + "/failed",
            dict(
                error=str(e),
                entered=len(list((b.F / name / "enter").glob("*"))),
                done=len(list((b.F / name / "done").glob("*"))),
            ),
        )
        raise


def qualify():
    for u, start in enumerate([0, 1024, 2016]):
        prev = 0
        for w in tiers:
            name = f"qual/{u}/{w}"
            if exists(name + "/ok"):
                m = b.get(name + "/ok")
            else:
                series = cold()
                need = max(floor(w), 4.5 + prev + (0.5 if w == 1 else 1))
                if min(series) / b.G < need:
                    print("skip", u, w, need, flush=True)
                    break
                m = one(name, u, start, w, series=series, need=need)
            b.ck(m["sha"] == b.get(f"qual/{u}/1/ok")["sha"], "determinism")
            prev = m["peak"]


def drill():
    if not exists("tree.json"):
        b.save("tree.json", supervise("timeout", "deadline", limit=3))
    one("repair/partial2", 0, 0, 1, 3)
    one("drill/clean", 0, 0, 1, 3)
    b.ck(ref("repair/partial2") == ref("drill/clean"), "restore")
    for k in ("missing", "damage"):
        b.once(b.F / "negative" / k, b"123")
        if k == "damage":
            b.once(b.D / "negative" / k, b"124")
        try:
            b.dual("negative/" + k)
        except (OSError, ValueError):
            pass
        else:
            raise ValueError("negative")


def entry():
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with b.controller_lock(b.D):
        if sys.argv[1] == "repair":
            one("repair/" + sys.argv[2], 0, 0, 1, 3)
        elif sys.argv[1] == "drill":
            drill()
        elif sys.argv[1] == "qual":
            qualify()


if __name__ == "__main__":
    entry()
