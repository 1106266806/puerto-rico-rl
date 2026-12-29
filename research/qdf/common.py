"""Frozen identities and ordered schedule for the 2026-12-29 QDF table."""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import sys

for key in (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[key] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/mix1219"))
# ruff: noqa: E402
import cup as cup

from members_native import encode as encode
from members_native import exclusive as exclusive
from members_native import once as once
from n09_random_evolver_audit import strategy
from r40_plan import ROOTS as ROOTS

ID = "PR_QDF_TABLE_01"
WIN = "QDF_1229_1212"
BASE = ID + "/" + WIN
OUT = [r / BASE for r in ROOTS]
Q = Path("F:/puertorico/runs/qmix1228/repo/reports/evidence")
DF = Path("F:/puertorico/runs/df1227/repo/reports/evidence/df324")
ABC = Path("F:/puertorico/runs/abc10-diff01/repo/reports/evidence/abc_diff01")
L = "PR_PUBLIC_LAND_SCALE_01/LAND_EXT_1218_1517_S"
E = "PR_C10_ECONOMY_01/ECO_1225_2058"
R = "PR_C10_DF_REP_01/DF_1227_0019_R84"
MODELS = ["Q", "D0", "F0", "C10", "B10"]
X = ["C10", "E6", "Random", "B10", "E"]
START = time.mktime((2026, 12, 29, 12, 12, 50, 0, 0, -1))
STOP = START + 19800
END = START + 21600
Row = dict[str, Any]


def check(ok: bool, msg: str) -> None:
    if not ok:
        raise ValueError(msg)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def dual(name: str, roots: list[Path] = OUT) -> bytes:
    a, b = [r / name for r in roots]
    raw = b.read_bytes()
    check(not a.samefile(b) and raw == a.read_bytes(), name)
    return raw


def put(name: str, raw: bytes) -> str:
    for root in reversed(OUT):
        once(root / name, raw)
    check(raw == dual(name), name)
    return sha(raw)


def save(name: str, v: Any) -> str:
    return put(name, encode(v))


def read(name: str) -> Any:
    return json.loads(dual(name))


def exists(name: str) -> bool:
    return all((r / name).is_file() for r in OUT)


def disks() -> Row:
    return {k: shutil.disk_usage(k + ":/").free for k in "CDF"}


def diskcheck() -> None:
    check(
        all(v > lim * 2**30 for v, lim in zip(disks().values(), [15, 30, 15], strict=True)), "disk"
    )


def hist() -> tuple[set[int], Row]:
    seeds: set[int] = set()
    evidence: Row = {}
    for src in [
        L,
        E,
        R[:-4],
        R,
        Q / "qmix1228/plan.json",
        Q / "qmix200/plan.json",
        ABC / "plan.json",
    ]:
        raw = (
            dual(src + "/schedule.json", ROOTS)
            if isinstance(src, str)
            else Path(str(src)).read_bytes()
        )
        data = json.loads(raw)
        used: list[int] = []

        def walk(v: Any, used: list[int] = used) -> None:
            if isinstance(v, dict):
                for k, x in v.items():
                    if k == "seed":
                        used.append(int(x))
                    elif isinstance(x, (dict, list)):
                        walk(x)
            if isinstance(v, list):
                for x in v:
                    walk(x)

        walk(data)
        check(len(used) > 0, str(src))
        seeds.update(used)
        evidence[str(src)] = dict(sha=sha(raw), entries=len(used), unique=len(set(used)))
    return seeds, evidence


def make(eng: bool, used: set[int]) -> list[list[Row]]:
    domain = ID + ("/engineering/v1" if eng else "/formal/v1")
    orders = ["Q D0 F0 X", "Q X F0 D0", "Q D0 X F0", "Q F0 X D0", "Q F0 D0 X", "Q X D0 F0"]
    sizes = [
        [43, 43, 43, 43, 42, 42],
        [22, 22, 21, 21, 21, 21],
        [21, 21, 22, 22, 21, 21],
        [21, 21, 21, 21, 22, 22],
        [21, 21, 21, 21, 22, 22],
    ]
    tables = []
    for g, guest in enumerate(X):
        group = "G" + str(g + 1)
        seq = [o for o, n in zip(orders, sizes[g], strict=True) for _ in range(n)]
        blocks = []
        for b, order in enumerate(seq[:1] if eng else seq):
            block = []
            for s in range(2 if eng and g else 4):
                prefix = f"{domain}|{group}|{b}|{s}|"
                streams: Row = {}
                for k in ("deck", "rand", "evo"):
                    count = 0
                    while True:
                        val = sha((prefix + k + "|" + str(count)).encode())
                        if k == "evo":
                            break
                        seed = int(val[:15], 16)
                        if seed not in used and (
                            k != "deck" or random.Random(seed).randrange(4) == b % 4
                        ):
                            used.add(seed)
                            break
                        count += 1
                    streams[k] = val if k == "evo" else int(val[:15], 16)
                    streams[k + "_count"] = count
                labels = order.split()
                norm = labels[-s:] + labels[:-s]
                seats = [guest if m == "X" else m for m in norm]
                x = seats.index(guest)
                ns = streams["evo"]
                row = 6 if g == 1 else strategy(ns, x) if g == 4 else None
                stream = int(sha(f"battle-evolver:{ns}:{x}".encode())[:6], 16) if row else None
                block.append(
                    dict(
                        uid=("test-" if eng else "") + f"{group}-{b:03}-{s}",
                        group=group,
                        b=b,
                        seat=s,
                        seats=seats,
                        norm=norm,
                        governor=b % 4,
                        order=order,
                        seed=streams["deck"],
                        random_seed=streams["rand"],
                        namespace=ns,
                        streams=streams,
                        guest=guest,
                        x=x,
                        row=row,
                        evo_seed=stream,
                    )
                )
            blocks.append(block)
        blocks.sort(key=lambda a: sha(f"{domain}|{group}|{a[0]['b']}|order|0".encode()))
        rows = [p for block in blocks for p in block]
        if not eng:
            for name in [*MODELS[:3], guest]:
                for rel in [0, 1]:
                    check(
                        Counter((p["seats"].index(name) - rel * p["governor"]) % 4 for p in rows)
                        == dict.fromkeys(range(4), len(rows) // 4),
                        "seat",
                    )
        tables.append(rows)
    batches = [
        sum([rows[i * n : i * n + n] for rows, n in zip(tables, [4, 2, 2, 2, 2], strict=True)], [])
        for i in range(1 if eng else 256)
    ]
    flat = sum(batches, [])
    check(
        all(len(batch) == 12 for batch in batches)
        and len(set(p["uid"] for p in flat)) == len(flat),
        "batch",
    )
    if not eng:
        check(len({(p["group"], p["b"]) for p in flat}) == 768, "blocks")
        check(sorted(Counter(tuple(p["norm"]) for p in flat).values()) == [128] * 24, "permutation")
    return batches


def schedule() -> Row:
    used, history = hist()
    old = len(used)
    formal = make(False, used)
    eng = make(True, used)
    check(len(used) == old + 6168, "streams")
    return dict(history=history, excluded=old, formal=formal, engineering=eng[0])


def assets() -> Row:
    refs = [Q / "land317", Q / "economy323", DF / "sealed"]
    files: Row = {}
    info: Row = {}
    for src, ref, labels in zip(
        [L, E, R], refs, [["B10", "C10"], ["Q", "D", "F"], []], strict=True
    ):
        manifest = dual(src + "/sealed/manifest.json", ROOTS)
        check(
            sha(manifest) == json.loads((ref / "complete.json").read_bytes())["manifest"],
            "manifest " + src,
        )
        files[src + "/sealed/manifest.json"] = [len(manifest), sha(manifest)]
        items = json.loads(manifest)

        def item(k: str, src: str = src, items: Row = items) -> Any:
            raw = dual(src + "/" + k, ROOTS)
            files[src + "/" + k] = [len(raw), sha(raw)]
            check(items[k] == files[src + "/" + k], k)
            return json.loads(raw) if k.endswith(".json") else sha(raw)

        if src == R:
            fix = item("sealed/FIX.json")["locks"]
            parent = item("parents.json")
            for k in ["D0", "F0", "P", "B10"]:
                val = info["C10" if k == "P" else k]
                check(parent[k] == val and (k == "B10" or val == fix[k]), "R84 " + k)
            continue
        lock = item("locked.json")
        check(
            files[src + "/locked.json"][1]
            == (
                "6bd226bf75a986fd3589e170342fa0ef637043abf682a59e4780c774494cee03"
                if src == L
                else "92e219bc014f3f8c313d89e4e35a3f0f252c9da67752b01ec76436503fbfddd3"
            ),
            "lock",
        )
        if src == E:
            check(lock["P"] == info["C10"] == item("parents.json")["P"], "P")
        for label in labels:
            info[label + "0" if label in ("D", "F") else label] = lock[label]
            for name, digest in lock[label]:
                check(item(name) == digest, "sha")
    check(len({v for x in info.values() for _, v in x}) == 15, "members")
    return dict(files=files, models=info)


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    s = schedule()
    print(s["history"], s["excluded"], sha(encode(s)), flush=True)
    print(sha(encode(assets())))
