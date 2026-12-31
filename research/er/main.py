import math
import subprocess
import time

import base as b
import driver as d
from audit import compare
from experiment_ops.memory import PoolMonitor


def data(name):
    z = d.ref(name)
    v = [b.json.loads(x) for x in b.gzip.decompress(b.dual(name + "/data.gz")).splitlines()]
    b.ck(len(v) == z["count"], "size")
    return v


class Selector:
    def __init__(self, u):
        self.u = u
        self.m = None
        self.w = 0
        self.action = None
        self.q = {}
        for w in d.tiers:
            name = f"qual/{u}/{w}"
            if d.exists(name + "/ok"):
                z = b.get(name + "/ok")
                self.q[w] = [z["wall"], z["peak"]]
        for p in (b.D / f"work/{u}").glob("*/ok"):
            self.note(b.get(p.relative_to(b.D).as_posix()))
        self.seq = []
        for w, (t, _p) in self.q.items():
            if not self.seq or t < self.q[self.seq[-1]][0]:
                self.seq.append(w)
        b.ck(self.seq, "credentials")

    def note(self, r):
        q = self.q[r["w"]]
        q[1] = max(q[1], r["peak"])

    def tick(self):
        if self.m:
            nxt = next((w for w in self.seq if w > self.w), None)
            self.action = self.m.observe(
                time.monotonic(),
                b.psutil.virtual_memory().available,
                extra_bytes=0,
                upgrade_bytes=math.ceil(self.q[nxt][1] * b.G) if nxt else None,
            )

    def choose(self, A):
        ok = [w for w in self.seq if A >= d.floor(w, self.q[w][1])]
        if not ok:
            return 0
        if not self.w:
            return max(ok)
        if self.action and self.action.action == "down":
            return max((w for w in ok if w < self.w), default=min(ok))
        if self.action and self.action.action == "up":
            up = self.action.candidates[0]
            if up in ok:
                return up
            self.m = None
        if self.action and self.action.action in ("stop", "pause"):
            return 0
        return max((w for w in ok if w <= self.w), default=min(ok))

    def fire(self, name, start):
        if d.exists(name + "/ok"):
            r = d.ref(name)
            b.ck(r["group"] == self.u and r["start"] == start, "resume")
            return
        begin = d.now()
        while True:
            series = d.cold(self)
            w = self.choose(min(min(series) / b.G, d.avail()))
            if w:
                break
            if d.now() - begin > 600:
                print("blocked", self.q, d.avail(), flush=True)
                begin = d.now()
            time.sleep(20)
        if w != self.w or not self.m:
            self.w = w
            self.m = PoolMonitor(w, tuple(self.seq), time.monotonic())
            self.action = None
        r = d.one(name, self.u, start, w, series=series, mon=self, need=d.floor(w, self.q[w][1]))
        self.note(r)
        b.save(name + "/elapsed", dict(seconds=d.now() - begin))


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def freeze():
    b.ck(
        not git("status", "--porcelain")
        and git("branch", "--show-current") == "experiment/econ-realize-01",
        "git",
    )
    b.ck(
        b.sha(b.dual("folds.bin")) == b.FOLD
        and b.sha(b.dual("source.json")) == b.get("definition.json")["index"],
        "freeze",
    )
    b.rules()
    for u in range(3):
        for w in d.tiers:
            if d.exists(f"qual/{u}/{w}/ok"):
                b.ck(d.ref(f"qual/{u}/{w}") == d.ref(f"qual/{u}/1"), "qualification")
    b.save(
        "freeze.json",
        dict(
            commit=git("rev-parse", "HEAD"),
            proof=b.sha(b.dual("admit.json")),
            definition=b.sha(b.dual("definition.json")),
            window=b.sha(b.dual("window.json")),
        ),
    )


def formal():
    freeze()
    for u in range(3):
        pool = Selector(u)
        for t in range(64):
            pool.fire(f"work/{u}/{t:02}", 32 * t)
        b.save(
            f"complete/{u}",
            dict(n=6144, hashes=[d.ref(f"work/{u}/{t:02}")["sha"] for t in range(64)]),
        )
    for u in range(3):
        pool = Selector(u)
        for t in (0, 16, 32, 48):
            name = f"audit/{u}/{t:02}"
            pool.fire(name, 32 * t)
            for r, v in zip(data(f"work/{u}/{t:02}"), data(name), strict=True):
                compare(r, v)
            b.save(name + "/verified", dict(n=96))
    b.save("extracted.json", dict(work=18432, audit=1152))


if __name__ == "__main__":
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with b.controller_lock(b.D):
        formal()
        if not d.exists("tables.json"):
            while min(d.cold()) / b.G < max(
                6, 4 + math.ceil(b.get("analysis_probe.json")["peak"] * 4) / 4
            ):
                time.sleep(20)
            b.save("stats_job.json", d.supervise("aggregate", "stats", limit=3000))
