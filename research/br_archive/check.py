"""Audit frozen BR outputs via independent integer contrast counts and dual hashes."""

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "br"))
import numpy as np

from land_ops import DIRS, ROOT, get, native, psutil, read, require, save, sha

out = ROOT / "reports/evidence/br326"


def rows(k):
    return list(csv.DictReader(read("delivery/" + k + ".csv").decode("utf-8-sig").splitlines()))


def audit():
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    d = defaultdict(dict)
    for r in rows("games"):
        key = int(r["seed"]) - 1, int(r["seat"]), int(r["index"]) // 4
        a = r["model"] + r["table"]
        require(a not in d[key], "duplicate")
        d[key][a] = round(12 * float(r["share"]))
    require(len(d) == 768, "full pairs")
    names = ["Q", "C", "difference", "GQ", "GC", "SQ", "SC"]
    vals = []
    for k in sorted(d):
        v = d[k]
        q = v["SQ"] - v["GQ"]
        c = v["SC"] - v["GC"]
        vals.append(
            [
                q,
                c,
                q - c,
                v["GQ"] - v["OQ"],
                v["GC"] - v["OC"],
                v["SQ"] - v["OQ"],
                v["SC"] - v["OC"],
            ]
        )
    data = np.array(vals, dtype=np.int64)
    rng = np.random.Generator(np.random.PCG64(27201))
    dist = []
    for _ in range(200):
        seed = rng.integers(0, 3, 300).reshape(100, 3, 1, 1)
        picks = rng.integers(0, 64, 76800).reshape(100, 3, 4, 64)
        flat = (256 * seed + 64 * np.arange(4).reshape(1, 1, 4, 1) + picks).reshape(100, 768)
        dist.extend(np.bincount(ix, minlength=768) @ data for ix in flat)
    ordered = np.sort(np.array(dist), axis=0) / 9216

    def pct(p):
        i, r = divmod(19999 * p, 1000)
        return (ordered[i] * (1000 - r) + ordered[i + 1] * r) / 1000

    ref = get("delivery/results.json")
    for i, k in enumerate(names):
        np.testing.assert_allclose([pct(25)[i], pct(975)[i]], ref[k]["ci"], rtol=0, atol=1e-12)
        np.testing.assert_allclose(
            data[:, i].reshape(3, 256).sum(1) / 3072, ref[k]["seeds"], rtol=0, atol=1e-12
        )
    files = {}
    for p in DIRS[0].rglob("*"):
        if not p.is_file() or p.name == "controller.lock":
            continue
        name = p.relative_to(DIRS[0]).as_posix()
        if name.startswith("archive/") or name in {
            "delivery/curves.svg",
            "delivery/training_games.csv",
        }:
            continue
        files[name] = sha(read(name))
    require(
        not [
            p
            for p in DIRS[1].rglob("*")
            if p.is_file() and not (DIRS[0] / p.relative_to(DIRS[1])).exists()
        ],
        "orphan",
    )
    quotas = {}
    for stage in ("check", "compare", "recover", "fault", "train", "eval"):
        ks = [p[:-4] for p in files if p.startswith(stage + "/") and p.endswith(".ref")]
        n = sum(get(k + ".done")["count"] for k in ks)
        m = [get(k + ".ok") for k in ks]
        require(all(z["empty"] for z in m), "exit")
        quotas[stage] = dict(
            units=len(ks),
            games=n,
            peak=max(z["peak"] for z in m),
            low=min(z["low"] for z in m),
            workers=Counter(get(k + ".sent")["workers"] for k in ks),
        )
        for k in ks:
            require(get(k + ".ref")["sha"] == files[k + ".gz"], "hash")
            if stage in ("train", "eval"):
                z = get(k + (".retry.cold" if k == "train/1/G/013" else ".cold"))
                require(
                    min(z["samples"]) >= z["threshold"] * 2**30 and len(z["samples"]) == 11, "cold"
                )
    require([v["games"] for v in quotas.values()] == [160, 120, 288, 96, 3072, 4608], "quota")
    proof = dict(
        files=len(files),
        manifest=save("archive/index.json", files),
        quotas=quotas,
        verified_bootstraps=20000,
        review=get("audit/end.json"),
        freeze=get("repair/02/freeze.json"),
        locks=get("locked.json"),
    )
    print(quotas, len(files), flush=True)
    save("archive/proof.json", proof)
    for name in [
        "archive/proof.json",
        "delivery/summary.csv",
        "delivery/curves.csv",
        "delivery/behavior.csv",
        "delivery/results.json",
    ]:
        (out / Path(name).name).write_bytes(read(name))
    for a in "GS":
        for j in range(1, 4):
            v = [float(r["share"]) for r in rows("curves") if int(r["seed"]) == j and r["arm"] == a]
            print(a, j, mean(v[:8]), mean(v[-8:]))
    for r in rows("behavior"):
        if r["model"] in "GS" and (r["table"] == "Q" or r["status"] == "all"):
            print(
                r["model"],
                r["table"],
                r["status"],
                [
                    round(100 * float(r[x]) / float(r[y]), 2)
                    for x, y in [
                        ("craftsman_pick", "craftsman_eligible"),
                        ("trader_pick", "trader_eligible"),
                        ("builder_pick", "builder_eligible"),
                        ("captain_pick", "captain_eligible"),
                        ("kept", "storage"),
                        ("alone", "sales"),
                        ("conversion", "sales"),
                        ("big_active", "big_owned"),
                        ("last_alloc", "n"),
                        ("end_free", "n"),
                    ]
                ],
            )


if __name__ == "__main__":
    with native.exclusive(DIRS[0] / "controller.lock"):
        audit()
