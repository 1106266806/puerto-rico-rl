"""Seal only when process trees and every independent ticket are accounted for."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import control
import psutil
from loop import start
from network import restore

from land_ops import (
    ARMS,
    DIRS,
    END,
    encode,
    fetch,
    git,
    guard,
    native,
    pair,
    read,
    require,
    sha,
)
from land_review import equal


def cold() -> None:
    start()
    state = {}
    locks = json.loads(read("locked.json"))
    for a in ARMS[1:]:
        for j, (path, h) in enumerate(locks[a], 1):
            key = f"train/{j}/{a}/128"
            g = fetch(key)
            raw = read(path)
            require(g["model"] == [path, h] and sha(raw) == h, "model")
            net, opt, c = restore(raw, j, a, 128)
            equal(net.state_dict(), c["model"])
            equal(opt.state_dict(), c["optimizer"])
            state[a + str(j)] = dict(
                bytes=len(raw),
                sha=h,
                cursor=c["cursor"],
                choices=c["choices"],
                steps=c["steps"],
                econ_steps=c["steps"] - c["econ_start"],
                parent=c["parent"],
            )
    pair("checks/cold.json", encode(state))


def archive(rev: str) -> None:
    guard()
    control.check_exit(rev)
    require(json.loads(read("complete/all.json")) == {"train": 49152, "eval": 200704}, "incomplete")
    require(
        json.loads(read("checks/training.json")) == {"games": 49152, "batches": 3072}, "training"
    )
    for panel, n in (("FIX", 71680), ("REP", 129024)):
        proof = json.loads(read("checks/" + panel + ".json"))
        seal = json.loads(read("sealed/" + panel + ".json"))
        require(proof["count"] == seal["count"] == n and proof["blocks"] == seal["blocks"], "audit")
    d, f = DIRS
    with native.exclusive(d / "controller.lock"), native.exclusive(d / "science.lock"):
        cold()
        files: dict = {}
        for root in DIRS:
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix in (".lock", ".lck", ".part"):
                    continue
                k = path.relative_to(root).as_posix()
                if (
                    k in files
                    or k.startswith(("auditjobs/", "supervision/", "delivery/"))
                    or k in ("sealed/manifest.json", "sealed/complete.json")
                ):
                    continue
                if len(files) % 500 == 0:
                    guard()
                raw = read(k)
                files[k] = [len(raw), sha(raw)]
        for prefix, count in (("train/", 3072), ("eval/FIX/", 71680), ("eval/REP/", 129024)):
            require(
                sum(k.startswith(prefix) and k.endswith(".ref") for k in files) == count, prefix
            )
        for p in d.glob("ops/*/plan.json"):
            plan = json.loads(read(p.relative_to(d).as_posix()))
            if plan["phase"] == "PRODUCTION":
                require(
                    all(sha(Path(k).read_bytes()) == v for k, v in plan["protected_files"].items()),
                    "frozen",
                )
        for panel in ("FIX", "REP"):
            for block in sorted(d.glob(f"blocks/{panel}/*/*.json")):
                k = block.relative_to(d).as_posix()
                obj = json.loads(read(k))
                ticket = json.loads(read(k.replace("blocks/", "checks/eval/")))
                require(
                    ticket["seal"] == files[k][1]
                    and obj["hashes"] == [files[name + ".ref"][1] for name in obj["ids"]],
                    "receipt drift",
                )
        h = pair("sealed/manifest.json", encode(files))
        require(h == sha(read("sealed/manifest.json")), "seal")
        result = dict(
            manifest=h,
            count=len(files),
            size=sum(v[0] for v in files.values()),
            end=END,
            commit=git("rev-parse", "HEAD"),
            rev=rev,
        )
        pair("sealed/complete.json", encode(result))
        print(result, flush=True)


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    archive(sys.argv[1])
