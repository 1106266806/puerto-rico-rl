"""Read-only inheritance, including the original receipt clock."""

import gzip
import json
from typing import Any

import psutil

import land_ops as o
from land_ops import encode, guard, pair, read, require, sha
from scale_freeze import LOCK, MAN, PLAN

SOURCE = "LAND_20261218_0352"
OLD = [r / "PR_PUBLIC_LAND_01" / SOURCE for r in o.ROOTS]
BLOCKS = ["DEV", *"ABCD", "HELD", "E6"]
REG = "be09bc6e2cb22e36598dd77660f40d54e9bdbb9fb2bb7eb51d5a73176e751ad9"


def source(name: str) -> bytes:
    a, b = [p / name for p in OLD]
    raw = b.read_bytes()
    require(not a.samefile(b) and a.stat().st_size == len(raw) and a.read_bytes() == raw, name)
    return raw


END = o.datetime.fromisoformat(json.loads(source("window.json"))["times"][1]).timestamp()


def decode(key: str, raw: bytes, reader: Any, window: str, until: float) -> dict:
    r = json.loads(raw)
    require(r["key"] == key and r["window"] == window and r["at"] < until, "receipt")
    data = reader("objects/" + r["sha"] + ".gz")
    require(sha(data) == r["sha"], "object")
    return json.loads(gzip.decompress(data))


def inherited(key: str) -> dict:
    return decode(key, source(key + ".ref"), source, SOURCE, END)


def validate() -> None:
    guard(True)
    require(sha(read("registration.json")) == REG, "registration")
    for name, h in [("sealed/manifest.json", MAN), ("schedule.json", PLAN), ("locked.json", LOCK)]:
        require(sha(source(name)) == h, name)
    for name, code in [("ops/p01/driver", 1), ("ops/p01/observer", 1), ("finish01", 0)]:
        x = json.loads(source(name + "/closed.json"))
        require(x["empty"] and x["exit_code"] == code, "exit")
        for pid, birth in x["population"].items():
            try:
                require(abs(psutil.Process(int(pid)).create_time() - birth) > 0.001, "old process")
            except psutil.NoSuchProcess:
                pass
    manifest = json.loads(source("sealed/manifest.json"))
    require(len(manifest) == 45705, "count")
    sizes = {}
    for i, (name, h) in enumerate(manifest.items()):
        if i % 1000 == 0:
            guard()
        raw = source(name)
        require(sha(raw) == h, name)
        sizes[name] = len(raw)
    pair("sizes.json", encode(sizes))
    plans = json.loads(source("schedule.json"))["plans"]
    locked = json.loads(source("locked.json"))
    for j in range(1, 4):
        for arm in "ACB":
            prev = o.FULL[j - 1]
            for t in range(1, 129):
                g = inherited(f"train/{j}/{arm}/{t:03}")
                require(
                    (g["arm"], g["j"], g["t"], g["parent"]) == (arm, j, t, prev)
                    and g["plans"] == plans[f"TRAIN{j}"][16 * (t - 1) : 16 * t],
                    "chain",
                )
                name, prev = g["model"]
                require(manifest[name] == prev, "model")
            require(locked[arm][j - 1] == [name, prev], "endpoint")
            pair(name, source(name))
    n = 0
    for b in BLOCKS:
        for i, p in enumerate(plans[b]):
            for arm in o.ARMS:
                key = f"eval/{b}/{i:04}/{arm}"
                if key + ".ref" in manifest:
                    g = inherited(key)
                    require(
                        g["weights"] == locked[arm]
                        and g["arm"] == arm
                        and g["spec"] == p
                        and g["replay_verified"],
                        "prior",
                    )
                    n += 1
                else:
                    require(n == 18087, "gap")
    require(
        n == 18087 and sum(k.startswith("eval/") and k.endswith(".ref") for k in manifest) == n,
        "prior count",
    )
    for k in manifest:
        if k.startswith("cold/"):
            pair(k, source(k))
    pair("locked.json", source("locked.json"))
    pair("schedule.json", source("schedule.json"))
    pair("source.json", encode(dict(count=n, manifest=MAN, sizes=sha(read("sizes.json")))))
    print("valid", n, len(sizes), flush=True)


if __name__ == "__main__":
    validate()
