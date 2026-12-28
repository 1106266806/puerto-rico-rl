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
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

import members_native as native
from r40_plan import ASSETS as ASSETS
from r40_plan import ROOTS, require, sha

ID = "PR_C10_DF_REP_01"
WIN = os.environ["DF_WINDOW"]
require(WIN.isalnum() or WIN.replace("_", "").isalnum(), "window")
DIRS = [p / ID / WIN for p in ROOTS]
native.DIRS = DIRS
pair, read, encode, now = native.pair, native.read, native.encode, native.now
WINDOW = json.loads(read("window.json"))
require(WINDOW["window"] == WIN, "ID")
native.ORIGIN = max(WINDOW["origin"], time.time() - time.monotonic())
STOP, DRAIN, HARD, SEAL, END = [datetime.fromisoformat(v).timestamp() for v in WINDOW["times"]]
ROOT = Path(__file__).resolve().parents[2]
require(WIN == "DF_1227_0019_R84" and WINDOW["parent"] == "DF_1227_0019", "successor")
WORKERS = int(os.environ.get("DF_COUNT", "7"))


def inherited(name, raw):
    a, b = [d.parent / WINDOW["parent"] / name for d in DIRS]
    return a.read_bytes() == raw == b.read_bytes() and not a.samefile(b)


ARMS = ["P", *[a + str(i) for i in (1, 2) for a in "ZTDF"]]
FIX = ["P", *[a + "0" for a in "ZTDF"]]
SIZES = dict(A=2048, B=2048, C=2048, D=2048, HELD=4096, E6=1024, MIX=1024)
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
    require(psutil.virtual_memory().available >= 4 * 2**30, "RAM")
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


def seed(panel: str, domain: str, j: int, b: str, i: int, purpose: str) -> str:
    return sha(f"{ID}/{panel}/{domain}/{j}/{b}/{i}/{i % 4}/{purpose}".encode())


def case(parts: dict, panel: str, domain: str, j: int, b: str, i: int) -> dict:
    def h(k: str) -> str:
        return seed(panel, domain, j, b, i, k)

    pool = domain.removeprefix("PROBE")
    lineup = None
    if pool in ["TRAIN", "DEV", "HELD"]:
        split = dict(TRAIN="train", DEV="dev", HELD="test")[pool]
        lineup = [random.Random(h(f"row{k}")).choice(parts[split]) for k in (1, 2, 3)]
    elif pool == "MIX":
        import itertools

        seats = list(itertools.permutations(["B10", "Evolver", "Random"]))[(i // 4) % 6]
        lineup = [
            random.Random(h(f"row{k}")).choice(parts["test"]) if v == "Evolver" else v
            for k, v in enumerate(seats, 1)
        ]
    elif pool == "E6":
        lineup = [6] * 3
    else:
        require(pool == "RANDOM", "domain")
    return dict(
        panel=panel,
        domain=domain,
        rep=j,
        batch=b,
        index=i,
        seat=i % 4,
        seed=int(h("game")[:15], 16),
        sampling_seed=int(h("policy")[:15], 16),
        namespace=h("opponents"),
        lineup=lineup,
        random_seed=int(h("random")[:15], 16) if pool == "MIX" else None,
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
        (
            r["window"] == WIN
            and r["at"] < DRAIN
            or r["window"] == WINDOW["parent"]
            and r["at"] < DRAIN - 43200
            and inherited(name, raw)
        )
        and r["key"] == key
        and sha(data) == r["sha"],
        "receipt",
    )
    g = json.loads(gzip.decompress(data))
    if not a.exists():
        pair(name, raw)
    return g
