"""Require completed original review, exact registration, and nine independent parent chains."""

from __future__ import annotations

import json
from pathlib import Path

import land_ops as o
from land_ops import encode, pair, read, require, sha
from scale_source import LOCK, REG, SOURCE, source


def schedule_check() -> int:
    reg = json.loads(read("registration.json"))
    require(sha(read("registration.json")) == REG and reg["ids"][1] == [o.ID, o.WIN], "registered")
    for name, h in reg["protocol"].items():
        require(sha((Path("reports") / name).read_bytes()) == h, name)
    raw = read("schedule.json")
    require(sha(raw) == reg["new_schedule"], "schedule")
    schedule = json.loads(raw)
    count = 0
    for b, cases in schedule["plans"].items():
        if b.startswith("PROBE"):
            continue
        j = int(b[-1]) if b.startswith("TRAIN") else 0
        domain = "TRAIN" if j else "RANDOM" if b in list("ABCD") else b
        size = 4096 if j else {"DEV": 256, "E6": 512, "HELD": 1024}.get(b, 2048)
        require(len(cases) == size, "budget")
        for i, p in enumerate(cases):
            require(
                p == o.case(schedule["parts"], domain, j, b if domain == "RANDOM" else "ALL", i),
                "regenerate",
            )
            if j and i % 16 == 0:
                require(
                    schedule["shuffle"][str(j)][i // 16]
                    == int(o.seed("TRAIN", j, "ALL", i, "shuffle")[:15], 16),
                    "shuffle",
                )
            count += 1
    require(count == 22272, "count")
    return count


def check() -> None:
    o.guard(True)
    schedule_check()
    study, win = json.loads(read("registration.json"))["ids"][0]

    def prior(k: str) -> bytes:
        return o.old(k, study + "/" + win)

    sealed = json.loads(prior("sealed/complete.json"))
    require(
        sealed["window"] == win
        and sealed["receipts"] == 21849
        and sealed["registration"] == REG
        and sealed["locked"] == LOCK,
        "precedence",
    )
    require(
        sha(prior("sealed/manifest.json")) == sealed["manifest"]
        and sha(prior("analysis/result.json")) == sealed["result"],
        "seal",
    )
    require(json.loads(prior("proof/ready.json"))["count"] == 9984, "complete")
    require(sha(source("locked.json")) == LOCK, "identity")
    locks = json.loads(source("locked.json"))
    for a in "ACB":
        for j, (name, h) in enumerate(locks[a], 1):
            data = source(name)
            require(sha(data) == h and prior(name) == data, "dual inputs")
            c = o.unpack(data)
            require((c["cursor"], c["arm"], c["rep"]) == (6144, a, j), "chain")
            pair(name, data)
    pair("parents.json", source("locked.json"))
    for k in json.loads(source("sealed/manifest.json")):
        if k.startswith("cold/"):
            pair(k, source(k))
    pair(
        "inputs.json",
        encode(dict(rules=o.rules(), parent=LOCK, source=SOURCE, previous=sealed["manifest"])),
    )
