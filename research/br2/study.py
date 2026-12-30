# ruff: noqa: E402, I001
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "br"))
import subprocess
import threading
from contextlib import contextmanager
from typing import Any

from control import avail, floor, paused, run
from experiment_ops.memory import PoolMonitor

from land_ops import (
    DIRS,
    E,
    G,
    L,
    dual,
    get,
    guard,
    json,
    math,
    native,
    now,
    psutil,
    raw,
    read,
    require,
    rules,
    save,
    sha,
    time,
)
from unit import exists, fetch, schedule


class Resource:
    def __init__(self, stage):
        self.stage = stage
        self.q = {int(w): m for w, m in get("tiers.json")[stage].items()}
        self.w = 0
        self.monitor: Any = None
        self.action: Any = None
        for p in (DIRS[0] / stage).rglob("*.ok"):
            self.note(get(p.relative_to(DIRS[0]).as_posix()))

    def note(self, m):
        w = get(m["key"] + (".retry.sent" if m["key"] == "train/1/G/013" else ".sent"))["workers"]
        q = self.q[w]
        q["peak"] = max(q["peak"], m["peak"])
        q["floor"] = floor(w, q["peak"])

    def picks(self):
        keep: list[int] = []
        for w, m in sorted(self.q.items()):
            if not keep or m["seconds"] < self.q[keep[-1]]["seconds"]:
                keep.append(w)
        return tuple(keep)

    def choose(self, A):
        available = [w for w in self.picks() if A >= self.q[w]["floor"]]
        if not available:
            return 0
        if not self.w:
            return max(available)
        action = self.action.action if self.action else "keep"
        if action in ("pause", "stop"):
            return 0
        if action == "down":
            lower = [v for v in available if v < self.w]
            if lower:
                return max(lower)
            return min(available)
        if action == "up":
            higher = self.action.candidates[0]
            if higher in available:
                return higher
            self.monitor = None
        return max([w for w in available if w <= self.w], default=min(available))

    def select(self):
        start = now()
        while not paused():
            samples = []
            for i in range(11):
                if i:
                    time.sleep(1)
                if paused():
                    raise SystemExit("boundary")
                if self.monitor:
                    self.observe()
                samples.append(psutil.virtual_memory().available)
            self.samples = samples
            w = self.choose(min(samples) / G)
            if w:
                if w != self.w or self.monitor is None:
                    self.monitor = PoolMonitor(w, self.picks(), time.monotonic())
                    self.action = None
                self.w = w
                guard(True)
                if avail() >= self.q[w]["floor"]:
                    return w
            if now() - start >= 600:
                print("pressure diagnostic", avail(), self.q, flush=True)
                start = now()
            time.sleep(30)
        raise SystemExit("boundary")

    def observe(self):
        tiers = self.picks()
        higher = next((v for v in tiers if v > self.w), None)
        cost = math.ceil(self.q[higher]["peak"] * G) if higher else None
        self.action = self.monitor.observe(
            time.monotonic(), psutil.virtual_memory().available, extra_bytes=0, upgrade_bytes=cost
        )

    @contextmanager
    def sampling(self):
        stop = threading.Event()
        errors = []

        def monitor():
            try:
                while not stop.wait(0.5):
                    self.observe()
            except Exception as e:
                errors.append(e)

        self.observe()
        th = threading.Thread(target=monitor)
        th.start()
        try:
            yield
        finally:
            stop.set()
            th.join()
            if errors:
                raise errors[0]

    def submit(self, key, spec):
        if exists(key + ".ref"):
            v = fetch(key)
            require(v["spec"] == spec, "chain")
            return v
        w = self.select()
        save(
            key + (".retry.cold" if key == "train/1/G/013" else ".cold"),
            dict(
                samples=self.samples,
                workers=w,
                threshold=self.q[w]["floor"],
                peak=self.q[w]["peak"],
            ),
        )
        with self.sampling():
            require(avail() >= self.q[w]["floor"] and not paused(), "cold")
            v = run(key, spec, w)
        self.note(get(key + ".ok"))
        return v


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def identity():
    require(
        git("branch", "--show-current") == "experiment/br-pilot-01"
        and not git("status", "--porcelain"),
        "tree",
    )
    require(get("continuous.json")["equal"] == get("recovery.json")["cold"] == 9, "recovery")
    names = [
        "window",
        "inputs",
        "schedule",
        "protocol",
        "tiers",
        "recovery",
        "tree",
        "gate",
        "historical",
    ]
    require(
        sha(read("schedule.json")) == get("protocol.json")["schedule"]
        and sha(read("inputs.json")) == get("protocol.json")["inputs"],
        "plan",
    )
    require(schedule() == get("schedule.json"), "schedule")
    for a, b in [("C", L), ("Q", E)]:
        hs = get("inputs.json")[a]
        require(
            hs == [h for _, h in json.loads(dual(b + "/locked.json"))["C10" if a == "C" else a]],
            "lock",
        )
        for h in hs:
            raw(h)
    return dict(
        commit=git("rev-parse", "HEAD"),
        rules=rules(),
        files={k: sha(read(k + ".json")) for k in names},
    )


def study():
    meta = identity()
    old = get("freeze.json")
    require(
        old["commit"] == "07a9a89a37c2974104dcb696297015deae1cb3fb"
        and old["files"] == meta["files"]
        and old["rules"] == meta["rules"],
        "inherited",
    )
    require(
        not git(
            "diff",
            old["commit"],
            "HEAD",
            "--",
            "research/br",
            "scripts",
            "src",
            "experiment_ops",
            "research/economy",
        ),
        "dependencies",
    )
    save(
        "repair/02/freeze.json",
        dict(meta=meta, gate=sha(read("repair/02/ok.json")), parent=sha(read("freeze.json"))),
    )
    original = get("inputs.json")["C"][0]
    ends = {}
    train = Resource("train")
    for j in range(1, 4):
        ends[str(j)] = {"O": original}
        for a in "GS":
            h = original
            for t in range(32):
                key = f"train/{j}/{a}/{t + 1:03}"
                v = train.submit(key, ["train", j, t, a, h])
                require(
                    v["report"]["n"] == sum(g["choices"] for g in v["games"])
                    and len(v["games"]) == 16,
                    "train",
                )
                h = v["model"]
            ends[str(j)][a] = h
    require(len({v[a] for v in ends.values() for a in "GS"}) == 6, "endpoints")
    save("locked.json", ends)
    ev = Resource("eval")
    for j in range(1, 4):
        hs = [ends[str(j)][a] for a in "OGS"]
        for t in range(64):
            v = ev.submit(f"eval/{j}/{t:03}", ["eval", j, t, "E", hs])
            require(len(v["games"]) == 24, "eval")
    save("complete.json", dict(train=3072, eval=4608, locked=sha(read("locked.json"))))


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        study()
