"""Immutable PROBE slots. First dispatch consumes a slot."""

from __future__ import annotations

import gzip
import json
from typing import Any

import actor

import land_ops as o
from land_ops import DIRS, encode, pair, read, require, sha

ROOT = "engineering/qualification"
CAPS = {"train": 1152, "FIX": 80, "REP": 144, "resource": 64}
STATES = ("reserved", "dispatched", "entered", "completed", "verified", "failed")


def inventory() -> dict:
    ids = {}
    for j in (1, 2, 3):
        for a in o.ARMS[1:]:
            for mode, t in (("continuous", 1), ("continuous", 2), ("restored", 2)):
                for i in range(16 * (t - 1), 16 * t):
                    ids[f"{ROOT}/{mode}/{j}/{a}/{t:03}/{i:04}"] = (
                        "train",
                        f"R{a[-1]}PROBETRAIN{j}",
                        i,
                        a,
                    )
    for panel, names in (("FIX", o.FIX), ("REP", o.ARMS)):
        for b in ("A", "HELD", "E6", "MIX"):
            for i in range(16, 20):
                for a in names:
                    ids[f"{ROOT}/{panel}/{b}/{i:04}/{a}"] = (
                        panel,
                        panel + "PROBE" + ("RANDOM" if b == "A" else b) + "0",
                        i,
                        a,
                    )
    for i in range(64):
        ids[f"{ROOT}/resource/{i:04}"] = ("resource", "REPPROBEMIX0", i + 24, o.ARMS[i % 9])
    require({k: sum(v[0] == k for v in ids.values()) for k in CAPS} == CAPS, "slot caps")
    return ids


SLOTS = inventory()


def marker(k: str, state: str) -> str:
    require(k in SLOTS and state in STATES, "slot")
    return "ledger/" + k + "/" + state + ".json"


def present(k: str, state: str) -> bool:
    f = marker(k, state)
    if not any((p / f).exists() for p in DIRS):
        return False
    require(json.loads(read(f))["key"] == k, "event")
    return True


def event(k: str, state: str, **kw: Any) -> None:
    pair(marker(k, state), encode(dict(key=k, **kw)))


def reserve(k: str, arg: tuple) -> str:
    p, a, weights, sample, probe = arg
    kind, domain, i, label = SLOTS[k]
    require(
        probe
        and sample == (kind == "train")
        and p["panel"] + p["domain"] + str(p["rep"]) == domain
        and p["index"] == i
        and label == a,
        "mapping",
    )
    token = sha(encode(arg))
    event(k, "reserved", token=token)
    return token


def load(k: str, token: str) -> tuple:
    info = json.loads(read(marker(k, "completed")))
    data = read("ledger/" + k + "/payload.gz")
    require(info["token"] == token and sha(data) == info["digest"], "payload")
    g, b = decode_payload(data)
    return json.loads(g), b


def worker(k: str, arg: tuple, rev: str) -> tuple:
    o.guard(True)
    token = reserve(k, arg)
    if present(k, "failed"):
        raise ValueError("failed attempt retained " + k)
    if present(k, "completed"):
        return load(k, token)
    payload = "ledger/" + k + "/payload.gz"
    if present(k, "dispatched") and all((r / payload).exists() for r in DIRS):
        raw = read(payload)
        encoded, _ = decode_payload(raw)
        game = json.loads(encoded)
        require(
            json.loads(read(marker(k, "dispatched")))["token"] == token
            and game["spec"] == arg[0]
            and game["arm"] == arg[1]
            and encode(game["weights"]) == encode(arg[2])
            and game["replay_verified"],
            "orphan",
        )
        event(k, "completed", token=token, digest=sha(raw))
        return load(k, token)
    require(
        not present(k, "entered")
        and not present(k, "failed")
        and json.loads(read(marker(k, "dispatched")))["rev"] == rev,
        "spent or unresolved slot " + k,
    )
    event(k, "entered", rev=rev, at=o.now(), token=token)
    try:
        result = actor.play(arg)
        raw = gzip.compress(o.pack((encode(result[0]), result[1])), compresslevel=1, mtime=0)
        digest = pair("ledger/" + k + "/payload.gz", raw)
        event(k, "completed", token=token, digest=digest)
    except Exception as e:
        event(k, "failed", error=type(e).__name__, rev=rev)
        raise
    return result


def submit(pool: Any, k: str, arg: tuple, rev: str) -> Any:
    o.guard(True)
    token = reserve(k, arg)
    if not present(k, "dispatched"):
        event(k, "dispatched", rev=rev, at=o.now(), token=token)
    future = pool.submit(worker, k, arg, rev)
    pair(f"engineering/{rev}/queue/{k}.json", encode(dict(slot=k, token=sha(encode(arg)))))
    return future


def verified(k: str) -> None:
    require(present(k, "completed") and not present(k, "failed"), "unverified")
    event(k, "verified", receipt=sha(read(marker(k, "completed"))))


def report() -> dict:
    state = {kind: dict.fromkeys(STATES, 0) for kind in CAPS}
    for k, (kind, *_) in SLOTS.items():
        row = state[kind]
        active = {s for s in STATES if present(k, s)}
        require(
            ("dispatched" not in active or "reserved" in active)
            and ("completed" not in active or "dispatched" in active)
            and ("verified" not in active or "completed" in active),
            "order",
        )
        for s in active:
            row[s] += 1
    for kind, row in state.items():
        row.update(
            undispatched=CAPS[kind] - row["dispatched"],
            unreserved=CAPS[kind] - row["reserved"],
            reserved_not_dispatched=row["reserved"] - row["dispatched"],
            completed_not_verified=row["completed"] - row["verified"],
            pending=row["dispatched"] - row["completed"] - row["failed"],
        )
    return dict(
        buckets=state,
        repair_cap=160,
        total_cap=1600,
    )


def gate() -> dict:
    r = report()
    for b, row in r["buckets"].items():
        require(
            row["verified"] == (18 if b == "resource" else CAPS[b]) and row["failed"] == 0,
            "not qualified",
        )
    return r


def decode_payload(raw: bytes) -> tuple:
    import torch

    with torch.serialization.safe_globals([bytes]):
        g, b = o.unpack(gzip.decompress(raw))
    require(type(g) is bytes and type(b) is bytes, "payload types")
    return g, b
