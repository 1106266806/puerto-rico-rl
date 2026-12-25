"""Post-lock independent audit. Never release trial results before dual seal."""

from __future__ import annotations

import json
import sys

import numpy as np
import psutil
from decision import infer, row
from verify import verify_game

from land_ops import ARMS, DIRS, WIN, encode, fetch, guard, native, pair, read, require, sha


def pick(x: np.ndarray) -> list:
    a = x.sum(axis=0)
    eligible = []
    for i in range(2, 9):
        refs = [0, 1] + {3: [2], 8: [7]}.get(i, [])
        lead = a[i, 0] - max(a[j, 0] for j in refs)
        if lead * 100 < 12 * len(x):
            continue
        if (a[i, 2] - min(a[:2, 2])) * 100 > len(x) * 5 or (a[i, 3] - min(a[:2, 3])) * 100 > len(
            x
        ) * 2:
            continue
        eligible.append((-lead, a[i, 2], -a[i, 4], i, refs))
    if not eligible:
        return []
    *_, i, refs = min(eligible)
    return [ARMS[k] for k in [0, 1, i, *refs[2:]]]


def audit() -> None:
    schedule = json.loads(read("schedule.json"))
    locks = json.loads(read("locked.json"))
    for a in ARMS[1:]:
        for j in (1, 2, 3):
            require(fetch(f"train/{j}/{a}/128")["model"] == locks[a][j - 1], "model")
    require(locks["P"] == json.loads(read("parents.json"))["P"], "P")
    names = ARMS
    total = 0
    for b in ["DEV", *"ABCD", "HELD", "E6", "MIX"]:
        if not names:
            break
        plans = schedule["plans"][b]
        for i in range(0, len(plans), 32):
            guard()
            ticket = f"checks/eval/{b}/{i:04}.json"
            keys = [f"eval/{b}/{p['index']:04}/{a}" for p in plans[i : i + 32] for a in names]
            if not (DIRS[0] / (keys[-1] + ".ref")).is_file():
                print("audited", total, flush=True)
                return
            refs = [sha(read(k + ".ref")) for k in keys]
            if (DIRS[0] / ticket).exists():
                require(json.loads(read(ticket))["refs"] == refs, "block")
            else:
                rows = []
                for p in plans[i : i + 32]:
                    metrics = []
                    for a in names:
                        g = fetch(f"eval/{b}/{p['index']:04}/{a}")
                        z = verify_game(g, p, a, locks[a])
                        require(z == row(g), "recorded score")
                        metrics.append(z)
                    rows.append(metrics)
                pair(ticket, encode(dict(refs=refs, rows=rows)))
            total += len(keys)
        print("audited", b, total, flush=True)
        if b == "DEV":
            if not (DIRS[0] / "nomination.json").exists():
                return
            nom = json.loads(read("nomination.json"))
            names = pick(matrix(b, len(plans)))
            require(
                names == nom["selected"]
                and nom["endpoints"] == locks
                and nom["schedule"] == sha(read("schedule.json")),
                "nomination",
            )
    require(json.loads(read("complete/all.json")) == dict(train=49152, eval=total), "complete")
    pair("checks/evaluation.json", encode(dict(eval=total, selected=names)))


def matrix(b: str, n: int) -> np.ndarray:
    return np.concatenate(
        [
            np.array(json.loads(read(f"checks/eval/{b}/{i:04}.json"))["rows"])
            for i in range(0, n, 32)
        ]
    )


def seal(rev: str) -> None:
    from control import check_exit

    check_exit(rev)
    require(json.loads(read("checks/training.json"))["games"] == 49152, "training proof")
    count = json.loads(read("checks/evaluation.json"))["eval"]
    files: dict = {}
    d, f = DIRS
    with native.exclusive(d / "controller.lock"), native.exclusive(d / "science.lock"):
        for root in DIRS:
            for p in root.rglob("*"):
                if not p.is_file() or p.suffix in (".lock", ".lck", ".part"):
                    continue
                k = p.relative_to(root).as_posix()
                if k in files or k.startswith(
                    ("auditjobs/", "delivery/", "sealed/", "supervision/")
                ):
                    continue
                if len(files) % 500 == 0:
                    guard()
                data = read(k)
                files[k] = [len(data), sha(data)]
        for name, n in (("train/", 3072), ("eval/", count)):
            require(sum(k.startswith(name) and k.endswith(".ref") for k in files) == n, "receipts")
        h = pair("sealed/manifest.json", encode(files))
        require(sha(read("sealed/manifest.json")) == h, "seal")
        result = dict(
            window=WIN,
            manifest=h,
            n=len(files),
            size=sum(x[0] for x in files.values()),
            eval=count,
            train=49152,
            rev=rev,
        )
        pair("sealed/complete.json", encode(result))
        print(result, flush=True)


def judge(x: np.ndarray, d: str, names: list, r: dict) -> None:
    if d == "DEV":
        return
    rates = x.mean(0)
    z = names[2]
    checks = {}
    for j, a in enumerate(names):
        if j == 2:
            continue
        label = z + "-" + a
        if d == "RANDOM":
            checks[label] = bool(
                (x[:, 2, 0] - x[:, j, 0]).mean() / 12 >= (0.01 if j == 3 else 0.02)
                and r[label]["adjusted"][0] > 0
            )
            if j < 2:
                checks["safety" + label] = bool(
                    rates[2, 2] - rates[j, 2] <= 0.05 and rates[2, 3] - rates[j, 3] <= 0.02
                )
        elif j < 2:
            checks[label] = bool(r[label]["lower"] >= (-0.03 if d == "HELD" else -0.06))
    if d == "RANDOM":
        for b, pos in enumerate("ABCD"):
            for n in (512, 2048):
                checks[pos + str(n)] = bool(x[2048 * b : 2048 * b + n, 2, 0].mean() / 12 >= 0.4)
        checks["overall"] = bool(r[z]["ci"][0][0] > 0.4)
    require(checks == r["gates"], "adjudication")


def analyze() -> None:
    require(
        sha(read("sealed/manifest.json")) == json.loads(read("sealed/complete.json"))["manifest"],
        "seal",
    )
    selected = json.loads(read("checks/evaluation.json"))["selected"]
    results = {}
    for d, n in zip(
        ("DEV", "RANDOM", "HELD", "E6", "MIX"), (2048, 8192, 4096, 1024, 1024), strict=True
    ):
        guard()
        names = ARMS if d == "DEV" else selected
        if not names:
            break
        x = matrix(d, n) if d != "RANDOM" else np.concatenate([matrix(b, 2048) for b in "ABCD"])
        require(x.shape == (n, len(names), 5), "matrix")
        r = infer(x, names, d)
        judge(x, d, names, r)
        results[d] = r
        print("verified", d, flush=True)
    pair(
        "delivery/results.json",
        encode(
            dict(
                results=results,
                selected=selected,
                passed=bool(selected and all(all(r["gates"].values()) for r in results.values())),
            )
        ),
    )


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "audit":
        audit()
    if sys.argv[1] == "seal":
        seal(sys.argv[2])
    if sys.argv[1] == "analyze":
        analyze()
