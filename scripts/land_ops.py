"""Window-specific data lives off-tree. Never launch a previous job."""

from __future__ import annotations

import gzip
import io
import json
import os
import random
import runpy
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

import members_native as native
from n09_random_evolver import UX
from r40_plan import ASSETS, ROOTS, profiles, require, sha

ID = "PR_PUBLIC_LAND_01"
WIN = os.environ["LAND_WINDOW"]
require(WIN.isalnum() or WIN.replace("_", "").isalnum(), "window")
DIRS = [p / ID / WIN for p in ROOTS]
native.DIRS = DIRS
pair, read, encode, now = native.pair, native.read, native.encode, native.now
WINDOW = json.loads(read("window.json"))
require(WINDOW["window"] == WIN, "ID")
native.ORIGIN = max(WINDOW["origin"], time.time() - time.monotonic())
STOP, DRAIN, HARD, SEAL, END = [datetime.fromisoformat(v).timestamp() for v in WINDOW["times"]]
ROOT = Path(__file__).resolve().parents[1]
WORKERS = WINDOW["workers"]
ARMS = ["N0", "A", "C", "B"]
FULL = [
    "1e18a75dd40b3611eb46a5b63d7a6ee9a4bc605ca3a672242b63030aa31c780d",
    "60bbd1bc2181fc86ed7cf5c77674062e35098f95fd3b7178451af05f1a34536e",
    "ea848997ddaae4222b93f50067a664d42807303d69933e04f1a0e92428d4e0ce",
]
RULES = "cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0"
SCHEMA = "land-v1-basic-4p-v2-3-2"
os.environ.update(
    CUBLAS_WORKSPACE_CONFIG=":4096:8",
    OMP_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",
    NUMEXPR_NUM_THREADS="1",
    PYTHONDONTWRITEBYTECODE="1",
    PYTHONUTF8="1",
)


def guard(dispatch: bool = False) -> None:
    require(now() < (STOP if dispatch else DRAIN), "deadline")
    require(psutil.virtual_memory().available >= 6 * 2**30, "RAM")
    for drive, g in zip("CDF", [15, 30, 15], strict=True):
        require(shutil.disk_usage(drive + ":/").free >= g * 2**30, drive)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], timeout=60, text=True).strip()


def rules() -> dict:
    ref = Path(WINDOW["rules"])
    checker = runpy.run_path(str(ref / "scripts/check_training_rules.py"))
    require(checker["verify"](ref, ROOT) == RULES, "rule digest")
    names = checker["inventory"](ROOT)
    require(len(names) == 18, "inventory")
    import importlib

    for name in names:
        key = name[4:-3].replace("/", ".").removesuffix(".__init__")
        mod = importlib.import_module(key)
        require(Path(str(mod.__file__)).samefile(ROOT / name), key)
    return names


def old(name: str, run: str = "PR_EVOLVER_R40_01") -> bytes:
    a, b = [p / run / name for p in ROOTS]
    raw = a.read_bytes()
    require(not a.samefile(b) and raw == b.read_bytes(), name)
    return raw


def seed(domain: str, j: int, b: str, i: int, purpose: str) -> str:
    return sha(f"{ID}/{domain}/{j}/{b}/{i}/{i % 4}/{purpose}".encode())


def case(parts: dict, domain: str, j: int, b: str, i: int) -> dict:
    def h(k: str) -> str:
        return seed(domain, j, b, i, k)

    pool = domain.removeprefix("PROBE")
    lineup = None
    if pool in ["TRAIN", "DEV", "HELD"]:
        split = dict(TRAIN="train", DEV="dev", HELD="test")[pool]
        lineup = [random.Random(h(f"row{k}")).choice(parts[split]) for k in (1, 2, 3)]
    elif pool == "E6":
        lineup = [6] * 3
    else:
        require(pool == "RANDOM", "domain")
    return dict(
        domain=domain,
        rep=j,
        batch=b,
        index=i,
        seat=i % 4,
        seed=int(h("game")[:15], 16),
        sampling_seed=int(h("policy")[:15], 16),
        namespace=h("opponents"),
        lineup=lineup,
    )


def schedule(parts: dict) -> dict:
    out = {f"TRAIN{j}": [case(parts, "TRAIN", j, "ALL", i) for i in range(2048)] for j in (1, 2, 3)}
    for b in "ABCD":
        out[b] = [case(parts, "RANDOM", 0, b, i) for i in range(2048)]
    for domain, n in [("DEV", 256), ("HELD", 1024), ("E6", 512)]:
        out[domain] = [case(parts, domain, 0, "ALL", i) for i in range(n)]
    return out


def parent(j: int) -> bytes:
    ref = json.loads(old(f"FCT/study/L{j}/step128.ref"))
    raw = old("objects/" + ref["sha"] + ".gz")
    require(sha(raw) == ref["sha"], "object")
    info = json.loads(gzip.decompress(raw))
    path, h = info["model"]
    data = old(path)
    require(
        info["rep"] == j and h == FULL[j - 1] == sha(data) and len(data) == 2323835, "checkpoint"
    )
    return data


def prepare() -> None:
    guard(True)
    previous = "PR_EVOLVER_R40_MEMBERS_01"
    for f in ["ops/p01/driver", "ops/p01/observer", "finish/seal01"]:
        witness = json.loads(old(f + "/closed.json", previous))
        require(witness["empty"] and witness["exit_code"] == 0, "previous")
        for pid, created in witness["population"].items():
            try:
                require(
                    abs(psutil.Process(int(pid)).create_time() - created) > 0.001, "previous pid"
                )
            except psutil.NoSuchProcess:
                pass
    inventory = rules()
    bundle = old("N_research.zip")
    require(
        len(bundle) == 2107369
        and sha(bundle) == "6174618c025e7d0f2daf47443b81ac4d9a26e916aa995c2907202b39f6df5ba0",
        "zip",
    )

    def lf(raw: bytes) -> bytes:
        return raw.replace(b"\r\n", b"\n")

    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        hashes = json.loads(z.read("sha256.json"))
        for name, h in hashes.items():
            raw = z.read(name)
            require(sha(raw) == h and Path(name).name == name, name)
            if name.endswith(".py"):
                require(lf(raw) == lf((Path("scripts") / name).read_bytes()), name)
            pair("cold/" + name, raw)
        for j, (path, h) in enumerate(json.loads(z.read("N.json"))["members"], 1):
            raw = old(path)
            require(
                h == hashes[f"L{j}.pt"] == sha(raw)
                and len(raw) == 767395
                and path == f"FCT/study/L{j}/inference.pt",
                "member",
            )
            pair(f"parent/{j}.pt", parent(j))
    raw = old("inputs/manifest.json")
    require(
        sha(raw) == "bcdf0650f888bbac60441534c2da3b5b3574c8d80b115688fdb00a3bc80a255e", "manifest"
    )
    files = json.loads(raw)["files"]
    for name, h in files.items():
        path = (
            ASSETS / name
            if "/" in name
            else UX / "src/puerto_rico/server" / name
            if name.startswith("battle_")
            else Path("src/puerto_rico/bots/expert_pool/assets.py")
            if name == "assets.py"
            else Path("scripts") / name
            if name.endswith(".py")
            else Path("docs" if name.startswith("evolver") else "reports") / name
        )
        data = old(("inputs/assets/" if "/" in name else "inputs/") + name)
        require(sha(data) == h and lf(data) == lf(path.read_bytes()), name)
    parts = profiles()
    original = old("inputs/schedule.json")
    require(
        sha(original) == "aa16fe61d4e7ed68970371674f84c0e8e44152356986193541707ef869e01397"
        and json.loads(original)["parts"] == json.loads(encode(parts)),
        "split",
    )
    used = set()

    def collect(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("seed", "namespace", "sampling_seed"):
                    used.add(v)
                else:
                    collect(v)
        elif isinstance(x, list):
            for t in x:
                collect(t)

    for path in ["inputs/schedule.json", "FCT/plan.json", "Rep/plan.json", "Rep/plan02.json"]:
        collect(json.loads(old(path)))
    collect(json.loads(old("schedule.json", previous)))
    plans = schedule(parts)
    for values in plans.values():
        for p in values:
            for k in ["seed", "namespace", "sampling_seed"]:
                require(p[k] not in used, "domain overlap")
                used.add(p[k])
    shuffles = {
        str(j): [int(seed("TRAIN", j, "ALL", 16 * t, "shuffle")[:15], 16) for t in range(128)]
        for j in [1, 2, 3]
    }
    pair(
        "inputs.json",
        encode(
            dict(
                rules=inventory,
                assets=files,
                parents=FULL,
                package=hashes,
                plan=pair(
                    "schedule.json", encode(dict(parts=parts, plans=plans, shuffle=shuffles))
                ),
            )
        ),
    )
    print(
        "validated", len(inventory), len(parts["hashes"]), sum(map(len, plans.values())), flush=True
    )


def pack(obj: Any) -> bytes:
    import torch

    f = io.BytesIO()
    torch.save(obj, f)
    return f.getvalue()


def unpack(data: bytes) -> Any:
    import torch

    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=True)


def commit(key: str, g: dict, interrupt: bool = False) -> None:
    guard()
    data = gzip.compress(encode(g), compresslevel=1, mtime=0)
    digest = pair("objects/" + sha(data) + ".gz", data)
    ref = encode(dict(key=key, sha=digest, window=WIN, at=now()))
    if interrupt:
        native.once(DIRS[1] / (key + ".ref"), ref)
        sys.exit(73)
    pair(key + ".ref", ref)


def fetch(key: str, fix: bool = False) -> Any:
    name = key + ".ref"
    a, b = [r / name for r in DIRS]
    if not a.exists() and not b.exists():
        return None
    raw = b.read_bytes() if fix and not a.exists() else read(name)
    r = json.loads(raw)
    data = read("objects/" + r["sha"] + ".gz")
    require(
        r["window"] == WIN and r["at"] < DRAIN and r["key"] == key and sha(data) == r["sha"],
        "receipt",
    )
    g = json.loads(gzip.decompress(data))
    if not a.exists():
        pair(name, raw)
    return g
