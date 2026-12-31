import gzip
import hashlib
import importlib
import json
import os
import runpy
import shutil
import sys
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT / "src"), str(ROOT)])
os.environ.update(
    CUDA_VISIBLE_DEVICES="",
    OMP_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",
    NUMEXPR_NUM_THREADS="1",
    PYTHONDONTWRITEBYTECODE="1",
)
import psutil
from experiment_ops.native import Job as Job
from experiment_ops.native import controller_lock

ID = "PR_ECON_REALIZE_01/ER_1231_120343"
SOURCE = "PR_C10_ECONOMY_01/ECO_1225_2058"
DISKS = [Path("D:/PuertoRicoArtifacts"), Path("F:/PuertoRicoArtifactBackup")]
D, F = [p / ID for p in DISKS]
OLD = [p / SOURCE for p in DISKS]
T = datetime.fromisoformat("2026-12-31T12:03:43.046+08:00").timestamp()
STOP, DRAIN, KILL, REPORT, SEAL, END = [T + 36000 - 60 * i for i in (45, 30, 20, 10, 5, 0)]
G = 2**30
GROUPS = ["PZQ", "TDF", "MVW"]
ORDER = "PZTDQFMVW"
RULE = "cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0"
PLAN = "eb4b53523f61378a935b38038008cf82c6ce7f8ce7a3448f00d6fd3cc1bc9f95"
MAN = "e9eabf8844b24492e605ee6478a14fe39d8b4427d58d03b5d7952994efd070a8"
FOLD = "79159fc5e1f6956015c32dd94f39c9c0cb2b8e340ae0f7435e10de94c30fb331"


def ck(b, k):
    if not b:
        raise ValueError(str(k))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def enc(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def dual(k, roots=(D, F)):
    a, b = [p / k for p in roots]
    data = b.read_bytes()
    ck(not a.samefile(b) and data == a.read_bytes(), k)
    return data


def once(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        tmp = p.with_suffix("." + str(time.time_ns()) + ".part")
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.rename(p)
    ck(p.read_bytes() == data, p)


def put(k, data):
    for p in (F, D):
        once(p / k, data)
    return sha(dual(k))


def save(k, x):
    return put(k, enc(x))


def get(k):
    return json.loads(dual(k))


def guard():
    ck(time.time() < STOP and psutil.virtual_memory().available >= 4.5 * G, "admission")
    for d, m in zip("CDF", [15, 30, 15], strict=True):
        ck(shutil.disk_usage(d + ":/").free / G > m + 1, d)


def rules():
    ref = Path("F:/CodexWorktrees/battle-ux-hacienda-v2/puertorico")
    c = runpy.run_path(str(ref / "scripts/check_training_rules.py"))
    ck(c["verify"](ref, ROOT) == RULE, "rules")
    paths = c["inventory"](ROOT)
    ck(len(paths) == 18 and paths == json.loads(dual("inputs.json", OLD))["rules"], "imports")
    for p in paths:
        name = p[4:-3].replace("/", ".").removesuffix(".__init__")
        ck(Path(str(importlib.import_module(name).__file__)).samefile(ROOT / p), name)
    return paths


def foldmap(plans):
    x = bytearray(2048)
    for s in range(4):
        ix = sorted(
            (i for i, p in enumerate(plans) if p["seat"] == s),
            key=lambda i: (sha(f"ER01|{i:04}".encode()), i),
        )
        ck(len(ix) == 512, s)
        for j, i in enumerate(ix):
            x[i] = j % 4
    ck(sha(x) == FOLD, "fold")
    return bytes(x)


def inputs():
    guard()
    manifest = dual("sealed/manifest.json", OLD)
    ck(sha(manifest) == MAN, "manifest")
    m = json.loads(manifest)

    def load(k):
        b = dual(k, OLD)
        ck([len(b), sha(b)] == m[k], k)
        return b

    def obj(k):
        return json.loads(load(k))

    done = json.loads(dual("sealed/complete.json", OLD))
    ck(done["window"] == "ECO_1225_2058" and done["manifest"] == MAN, "seal")
    w = obj("window.json")
    info = obj("inputs.json")
    ck(
        w["rules"] == "F:/CodexWorktrees/battle-ux-hacienda-v2/puertorico"
        and w["window"] == done["window"],
        "rules path",
    )
    rules()
    ck(
        sha(load("schedule.json")) == PLAN == info["plan"]
        and sha(load("parents.json")) == info["parents"],
        "schedule",
    )
    plans = obj("schedule.json")["plans"]["DEV"]
    folds = foldmap(plans)
    ck(len(set(x["seed"] for x in plans)) == len(plans) == 2048, "seeds")
    locks = obj("locked.json")
    ck(
        obj("complete/DEV.json") == dict(n=2048, models=locks)
        and obj("parents.json")["P"] == locks["P"]
        and "".join(info["order"]) == ORDER,
        "lock",
    )
    for a in ORDER:
        ck(len(locks[a]) == 3, a)
        for path, h in locks[a]:
            data = dual(info["source"] + "/" + path, DISKS) if a == "P" else load(path)
            ck(sha(data) == h, h)
    index = {}
    for i, p in enumerate(plans):
        if i % 32 == 0:
            check = obj(f"checks/eval/DEV/{i:04}.json")
            ck(len(check["refs"]) == 288 and len(check["rows"]) == 32, "block")
        ck(p["index"] == i and p["domain"] == "DEV", i)
        for j, a in enumerate(ORDER):
            key = f"eval/DEV/{i:04}/{a}"
            ref = load(key + ".ref")
            r = json.loads(ref)
            ck(
                r["key"] == key
                and r["window"] == done["window"]
                and check["refs"][i % 32 * 9 + j] == sha(ref),
                key,
            )
            h = r["sha"]
            data = load("objects/" + h + ".gz")
            ck(h == sha(data), "object")
            g = json.loads(gzip.decompress(data))
            ck(
                g["spec"] == p
                and g["arm"] == a
                and g["weights"] == locks[a]
                and g["rules"] == RULE
                and g["actions"]
                and g["replay_verified"],
                key,
            )
            for k in range(1, 4):
                s = (p["seat"] + k) % 4
                ck(
                    g["rows"][str(s)] == p["lineup"][k - 1]
                    and g["streams"][str(s)]
                    == int(sha(f"battle-evolver:{p['namespace']}:{s}".encode())[:6], 16),
                    "streams",
                )
            index[f"{i:04}{a}"] = [h, check["rows"][i % 32][j]]
        if i % 256 == 255:
            print(i + 1, flush=True)
    put("folds.bin", folds)
    save("plans.json", plans)
    save("source.json", index)
    save(
        "definition.json",
        dict(
            sha=sha((ROOT / "docs/economy-realization-diagnostic.md").read_bytes()),
            manifest=MAN,
            plan=PLAN,
            fold=FOLD,
            locks=locks,
            index=sha(enc(index)),
            folds=[sha(enc([i for i, b in enumerate(folds) if b == k])) for k in range(4)],
            order=GROUPS,
            budget=[18432, 1152, 576, 576, 1152],
            bootstrap=[27301, 27302],
            threshold=[300, 40, 0.005, 0.05, 3, 100, 20],
            features=[
                "round",
                "cost",
                "pressure",
                "mayor",
                "own",
                "potential",
                "role",
                "quarry",
                "ship",
                "rich",
                "rivals",
            ],
        ),
    )


@lru_cache(1)
def index():
    return get("source.json")


def game(i, a):
    h, row = index()[f"{i:04}{a}"]
    b = (OLD[1] / "objects" / (h + ".gz")).read_bytes()
    ck(sha(b) == h, h)
    return json.loads(gzip.decompress(b)), row


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    D.mkdir(parents=True, exist_ok=True)
    with controller_lock(D):
        if not (D / "window.json").exists():
            save(
                "window.json",
                dict(
                    id=ID,
                    times=[T, STOP, DRAIN, KILL, REPORT, SEAL, END],
                    origin=time.time() - time.monotonic(),
                ),
            )
        inputs()
