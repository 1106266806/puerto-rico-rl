# ruff: noqa: E402, I001, F401
import os
import sys
import io
import json
import random
import gzip
import runpy
import shutil
import time
import math
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend(str(ROOT / p) for p in ("scripts", "src", "research/economy", ""))
os.environ.update(
    CUBLAS_WORKSPACE_CONFIG=":4096:8",
    OMP_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",
    NUMEXPR_NUM_THREADS="1",
    PYTHONDONTWRITEBYTECODE="1",
)
import members_native as native
from r40_plan import ROOTS, ASSETS, require, sha, profiles
import psutil

ID = "PR_BR_PILOT_01"
WIN = "BR_1231_024552"
DIRS = native.DIRS = [p / ID / WIN for p in ROOTS]
pair, read, encode, now = native.pair, native.read, native.encode, native.now
T = datetime.fromisoformat("2026-12-31T02:45:52.120+08:00").timestamp()
STOP, DRAIN, HARD, SEAL, END = [T + 36000 - 60 * i for i in (45, 30, 20, 5, 0)]
L = "PR_PUBLIC_LAND_SCALE_01/LAND_EXT_1218_1517_S"
E = "PR_C10_ECONOMY_01/ECO_1225_2058"
ARMS = ["C", "Q"]
FULL: list[str] = []
SCHEMA = "land-v1-basic-4p-v2-3-2"
G = 2**30


def dual(path):
    a, b = [p / path for p in ROOTS]
    data = b.read_bytes()
    require(not a.samefile(b) and sha(data) == sha(a.read_bytes()), path)
    return data


def raw(h):
    for base in [ID + "/" + WIN, L, E]:
        p = base + "/models/" + h + ".pt"
        if (ROOTS[1] / p).exists():
            d = dual(p)
            require(sha(d) == h, "weight")
            return d
    raise FileNotFoundError(h)


def save(k, x):
    return pair(k, encode(x))


def get(k):
    return json.loads(read(k))


def guard(dispatch=False):
    require(now() < (STOP if dispatch else DRAIN), "time")
    require(psutil.virtual_memory().available / G >= (4.5 if dispatch else 4), "ram")
    for d, v in zip("CDF", [15, 30, 15], strict=True):
        require(shutil.disk_usage(d + ":/").free >= v * G, d)


def rules():
    import importlib

    ref = Path("F:/CodexWorktrees/battle-ux-hacienda-v2/puertorico")
    mod = runpy.run_path(str(ref / "scripts/check_training_rules.py"))
    h = mod["verify"](ref, ROOT)
    require(h == "cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0", "rules")
    paths = mod["inventory"](ROOT)
    require(len(paths) == 18, "18")
    for p in paths:
        key = p[4:-3].replace("/", ".").removesuffix(".__init__")
        require(Path(str(importlib.import_module(key).__file__)).samefile(ROOT / p), key)
    return h


def pack(x):
    import torch

    f = io.BytesIO()
    torch.save(x, f)
    return f.getvalue()


def unpack(x):
    import torch

    return torch.load(io.BytesIO(x), map_location="cpu", weights_only=True)


def inputs():
    import torch
    from land_model import Branch, restore
    from network import Economic

    torch.set_num_threads(1)
    result = dict(rules=rules(), train=profiles()["train"], chains={})
    for b, a, n in [(L, "C", 256), (E, "Q", 128)]:
        lock = json.loads(dual(b + "/locked.json"))["C10" if a == "C" else a]
        parents = json.loads(dual(b + "/parents.json"))["C" if a == "C" else "P"]
        if a == "Q":
            require([p[1] for p in parents] == result["C"], "C parents")
        result[a] = [h for p, h in lock]
        for j, (p, h) in enumerate(lock, 1):
            chain = []
            for i in range(n, 0, -1):
                data = dual(b + "/" + p)
                require(sha(data) == h, "chain")
                c = unpack(data)
                require(
                    c["rep"] == j
                    and c["arm"] == a
                    and c["cursor"] == (6144 if a == "C" else 10240) + 16 * i
                    and c["complete_games"],
                    "identity",
                )
                if i == n:
                    net = Branch() if a == "C" else Economic()
                    net.load_state_dict(c["model"])
                    require(all(torch.isfinite(x).all() for x in net.parameters()), "finite")
                    if a == "Q":
                        require(c["land"] == "C" and c["schema"] == "economic-v1", "Q")
                    else:
                        if j == 1:
                            require(c["steps"] == 18916, "steps")
                        restore(data, j, "C", 384)
                chain.append(h)
                h = c["parent"]
                p = "models/" + h + ".pt"
            require(h == parents[j - 1][1], "parent")
            require(sha(dual(L + "/" + parents[j - 1][0])) == h, "parent bytes")
            result["chains"][a + str(j)] = chain
            print(a, j, len(chain), flush=True)
    save("inputs.json", result)


if __name__ == "__main__":
    with native.exclusive(DIRS[0] / "controller.lock"):
        guard(True)
        save(
            "window.json",
            dict(
                window=WIN,
                start=T,
                times=[STOP, DRAIN, HARD, SEAL, END],
                origin=time.time() - time.monotonic(),
                budget=[160, 288, 120, 192],
            ),
        )
        sys.modules["land_ops"] = sys.modules[__name__]
        inputs()
