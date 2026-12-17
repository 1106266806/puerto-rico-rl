"""Independent score session. No production access without the reviewed land result."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import random
from pathlib import Path
from typing import Any

ID = "PR_PUBLIC_SCORE_01"
MODES = ["F", "Z", "V"]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def schedule(parts: dict, previous: list) -> dict:
    used = set()

    def scan(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ["namespace", "seed", "sampling_seed"]:
                    used.add(v)
                else:
                    scan(v)
        elif isinstance(x, list):
            for item in x:
                scan(item)

    scan(previous)

    def case(d: str, j: int, b: str, i: int) -> dict:
        def h(k: str) -> str:
            return sha(f"{ID}/{d}/{j}/{b}/{i}/{i % 4}/{k}".encode())

        split = {"TRAIN": "train", "DEV": "dev", "HELD": "test"}.get(d)
        rows = (
            [random.Random(h(f"row{n}")).choice(parts[split]) for n in (1, 2, 3)]
            if split
            else [6] * 3
            if d == "E6"
            else None
        )
        g = dict(
            seed=int(h("game")[:15], 16),
            sampling_seed=int(h("policy")[:15], 16),
            namespace=h("opponents"),
            domain=d,
            batch=b,
            index=i,
            seat=i % 4,
            lineup=rows,
            rep=j,
        )
        if d == "TRAIN" and i % 16 == 0:
            g["shuffle"] = int(h("shuffle")[:15], 16)
        for k in ("namespace", "seed", "sampling_seed"):
            if g[k] in used:
                raise ValueError("overlap")
            used.add(g[k])
        return g

    plans = {f"TRAIN{j}": [case("TRAIN", j, "ALL", i) for i in range(2048)] for j in [1, 2, 3]}
    for b in "ABCD":
        plans[b] = [case("RANDOM", 0, b, i) for i in range(2048)]
    for d, n in [("DEV", 256), ("HELD", 1024), ("E6", 512)]:
        plans[d] = [case(d, 0, "ALL", i) for i in range(n)]
    return plans


def roots() -> list:
    from r40_plan import ROOTS

    window = os.environ["SCORE_WINDOW"]
    if not window.replace("_", "").isalnum() or window == os.environ["LAND_WINDOW"]:
        raise ValueError("window")
    return [p / ID / window for p in ROOTS]


def score_read(name: str) -> bytes:
    if Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("path")
    a, b = [p / name for p in roots()]
    data = b.read_bytes()
    if a.samefile(b) or data != a.read_bytes():
        raise ValueError("dual")
    return data


def put(name: str, raw: bytes) -> str:
    from members_native import once

    for p in reversed(roots()):
        once(p / name, raw)
    if score_read(name) != raw:
        raise ValueError("dual bytes")
    return sha(raw)


def parent_map() -> dict:
    return json.loads(score_read("parent.json"))


def lock() -> None:
    from land_ops import DIRS, HARD, STOP, encode, guard, old, read

    guard(True)
    conclusion = json.loads(read("analysis/complete.json"))
    if not all((DIRS[0] / f"complete/{b}.json").exists() for b in ["DEV", *"ABCD", "HELD", "E6"]):
        raise ValueError("unfinished")
    result = conclusion["parent"]
    if not conclusion["tests"] or result != ("B" if all(conclusion["tests"].values()) else "N0"):
        raise ValueError("parent gate")
    frozen = json.loads(read("locked.json"))
    data = json.loads(read("schedule.json"))
    previous = [data, json.loads(old("schedule.json", "PR_EVOLVER_R40_MEMBERS_01"))]
    previous.extend(
        json.loads(old(k))
        for k in ["inputs/schedule.json", "FCT/plan.json", "Rep/plan.json", "Rep/plan02.json"]
    )
    plans = schedule(data["parts"], previous)
    members = []
    for j in range(1, 4):
        if result == "N0":
            from land_ops import FULL

            path, h = f"parent/{j}.pt", FULL[j - 1]
        else:
            path, h = frozen["B"][j - 1]
        raw = read(path)
        if sha(raw) != h:
            raise ValueError("parent mismatch")
        target = f"initial/{j}.pt"
        members.append([target, put(target, raw)])
    put(
        "parent.json",
        encode(
            dict(
                parent=result,
                members=members,
                stop=STOP,
                hard=HARD,
                plan=put("schedule.json", encode(plans)),
                review=sha(read("analysis/complete.json")),
            )
        ),
    )


def publish(key: str, value: dict) -> None:
    from land_ops import encode, guard

    guard()
    raw = gzip.compress(encode(value), mtime=0)
    h = sha(raw)
    put("objects/" + h + ".gz", raw)
    put(key + ".ref", encode(dict(key=key, sha=h, window=os.environ["SCORE_WINDOW"])))


def fetch(key: str) -> Any:
    name = key + ".ref"
    if not any((p / name).exists() for p in roots()):
        return None
    proof = json.loads(score_read(name))
    data = score_read("objects/" + proof["sha"] + ".gz")
    if (
        proof["key"] != key
        or proof["window"] != os.environ["SCORE_WINDOW"]
        or sha(data) != proof["sha"]
    ):
        raise ValueError("receipt")
    return json.loads(gzip.decompress(data))
