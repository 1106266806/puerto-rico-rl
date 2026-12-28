"""Measure scope-specific headroom and latch safe changes until the batch commits."""

import json
import threading
import time

import psutil
from memory import PoolMonitor

from land_ops import DIRS, STOP, WORKERS, now, read, require


def peak(n: int) -> int:
    vals = []
    if n == 7:
        vals.append(json.loads(read("ops/p03/observer/closed.json"))["peak"])
    for path in (DIRS[0] / "engineering/repairs").glob("*/equal.json"):
        q = json.loads(read(path.relative_to(DIRS[0]).as_posix()))
        if q["workers"] != n:
            continue
        e = json.loads(read(f"engineering/repairs/{path.parent.name}/job/closed.json"))
        require(e["empty"] and e["exit_code"] == 0 and q["verified"] == 16, "qualification")
        vals.append(e["peak"])
    for f in (DIRS[0] / "ops").glob("r84*/freeze.json"):
        if json.loads(read(f.relative_to(DIRS[0]).as_posix()))["workers"] != n:
            continue
        p = f.parent / "observer/closed.json"
        if p.exists():
            vals.append(json.loads(read(p.relative_to(DIRS[0]).as_posix()))["peak"])
    return max(vals)


def rss() -> int:
    p = psutil.Process()
    total = p.memory_info().rss
    for child in p.children(recursive=True):
        try:
            total += child.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    return total


class Watch:
    def __init__(self, n: int, tiers: tuple, measured: int, delta: int | None):
        self.p = PoolMonitor(n, tiers, time.monotonic())
        self.high = measured
        self.delta = delta
        self.action = "keep"
        self.lock = threading.Lock()
        self.sample()
        self.end = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def sample(self) -> str:
        with self.lock:
            size = rss()
            self.high = max(self.high, size)
            self.action = self.p.observe(
                time.monotonic(),
                psutil.virtual_memory().available,
                extra_bytes=max(0, self.high - size),
                upgrade_bytes=self.delta,
            ).action
            return self.action

    def run(self) -> None:
        while now() < STOP and not self.end.is_set():
            time.sleep(1)
            self.sample()

    def decision(self) -> str:
        require(self.thread.is_alive() or now() >= STOP, "monitor")
        return self.sample()


watch: Watch | None = None


def train() -> str:
    global watch
    if watch is None:
        tiers = (1, 3) if WORKERS != 7 else (1, 3, 7)
        d = None if WORKERS != 1 else json.loads(read("recovery/tiers.json"))["delta"]
        watch = Watch(WORKERS, tiers, peak(WORKERS), d)
    return watch.decision()
