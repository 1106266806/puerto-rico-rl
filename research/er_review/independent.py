"""Read compact tables only. Independent cross-fitting by fold intersection and full key."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "er"))
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict

import base as b
import numpy as np


def rows(k):
    p = b.F / "tables" / (k + ".csv" + ("" if k == "games" else ".gz"))
    with (
        p.open("rt", encoding="utf-8-sig", newline="")
        if k == "games"
        else gzip.open(p, "rt", encoding="utf8", newline="")
    ) as f:
        yield from csv.DictReader(f)


def verify_folds():
    v = list(rows("folds"))
    res = [-1] * 2048
    for seat in range(4):
        ix = [int(r["index"]) for r in v if int(r["seat"]) == seat]
        for pos, i in enumerate(
            sorted(ix, key=lambda i: hashlib.sha256(f"ER01|{i:04d}".encode()).digest())
        ):
            res[i] = pos % 4
    b.ck(
        bytes(res) == b.dual("folds.bin")
        and all(int(r["fold"]) == res[int(r["index"])] for r in v),
        "folds",
    )
    return res


def close_enough(x, y):
    if abs(float(x) - float(y)) > 1e-10:
        raise ValueError((x, y))


def fixed_bootstrap(groups, seed):
    gen = np.random.PCG64(seed)
    rng = np.random.Generator(gen)
    total = 0
    count = 0
    for group in sorted(groups):
        a = np.asarray([x[1] for x in sorted(groups[group])])
        n = len(a)
        count += n
        total = total + np.vstack(
            [np.bincount(rng.integers(n, size=n), minlength=n) @ a for q in range(10000)]
        )
    return np.percentile(total / count, [2.5, 97.5], axis=0, method="linear").T


def check():
    meta = b.get("tables/results.json")
    folds = verify_folds()
    games = {}
    for r in rows("games"):
        a, i = r["arm"], int(r["index"])
        board = json.loads(r["board"])
        j = int(r["seat"])
        keys = [(v[0], v[4]) for v in board]
        me = keys[j]
        v = [
            int(me == max(keys)) / keys.count(max(keys)),
            1 + sum(k > me for k in keys),
            int(me == min(keys)),
            0,
        ]
        v[3] = (4 * me[0] - sum(w[0] for w in keys)) / 3
        v.extend(board[j][:4])
        for k, x in zip("share rank last margin total chips face bonus".split(), v, strict=True):
            close_enough(x, r[k])
        b.ck((i, a) not in games, "duplicate game")
        games[i, a] = np.array(v)
    b.ck(len(games) == 18432, "games")
    for a in b.ORDER:
        np.testing.assert_allclose(
            np.mean([games[i, a] for i in range(2048)], 0), meta["scores"][a], rtol=0, atol=1e-10
        )
    seats = b.get("plans.json")
    pairs = defaultdict(list)
    for i, p in enumerate(seats):
        pairs[p["seat"]].append(
            (i, np.hstack([games[i, x] - games[i, y] for x, y in ("QZ", "ZP", "QP")]))
        )
    np.testing.assert_allclose(fixed_bootstrap(pairs, 27302), meta["intervals"], rtol=0, atol=1e-10)
    print("score and paired intervals", flush=True)
    by = defaultdict(Counter)
    for row in rows("building"):
        c = by[row["arm"] + "/" + row["asset"]]
        c["games"] += 1
        for x, y in zip(
            "options eligible chosen_first bought first cost rd active hits".split(),
            "opportunities eligible chosen_first bought first_purchase cost round active hits".split(),
            strict=True,
        ):
            c[x] += int(row[y] or 0)
        c["ever"] += int(bool(row["first_staff"]))
        c["known"] += int(bool(row["hits"]))
    b.ck(dict(by) == meta["buildings"], "building counts")
    lookup = {}
    for r in rows("features"):
        if r["arm"] in "PZQ":
            lookup[r["index"], r["arm"], r["action"]] = tuple(json.loads(r["X"]))

    def idof(r):
        return r["index"], r["arm"], r["action"]

    def codes(row):
        return row["asset"], row["target"], *idof(row)

    stats = defaultdict(lambda: np.zeros((4, 2)))
    labels = {}
    for r in rows("labels"):
        i = int(r["index"])
        y = float(r["value"])
        f = folds[i]
        x = lookup[idof(r)]
        k = codes(r)
        b.ck(k not in labels, "duplicate target")
        labels[k] = y
        for n in (0, 1, 3, 5):
            z = stats[k[:2], x[:n]]
            z[f, 0] += 1
            z[f, 1] += y
    main = defaultdict(list)
    counts = Counter()
    sums = defaultdict(lambda: np.zeros(3))
    for r in rows("oof"):
        i = int(r["index"])
        j = int(r["seat"])
        f = int(r["fold"])
        b.ck(folds[i] == f and seats[i]["seat"] == j, "fold")
        k = codes(r)
        x = lookup[idof(r)]
        y = labels.pop(k)
        close_enough(y, r["observed"])
        pred = []
        for n in (0, 1, 3, 5):
            total, val = np.delete(stats[k[:2], x[:n]], f, axis=0).sum(0)
            if n == 0:
                p = val / total
            else:
                p = (20 * p + val) / (20 + total)
                method = "ABC"[len(pred)]
                close_enough(p, r[method])
                close_enough(total == 0, int(r["back_" + method]))
                pred.append(p)
        loss = np.abs(np.array(pred) - y)
        if k[1] in ["occupied", "mayor", "paid_next", "paid_last", "paid_end"]:
            loss = loss**2
        group = k[0], k[1], r["arm"]
        counts[group] += 1
        sums[group] += loss
        if group == ("first_big", "mayor", "Q"):
            for sub in ["Q"] + ([] if x[2] == 1 and x[3] == 0 else ["Q_nonmechanical"]):
                main[sub].append((f, j, i, loss[1] - loss[2], int(y)))
    for k in labels:
        z = stats[k[:2], ()]
        b.ck(z[:, 0].sum() == z[folds[int(k[2])], 0], "missing prediction")
    for r in rows("errors"):
        grp = r["asset"], r["target"], r["arm"]
        if grp[2] == "Q_nonmechanical":
            continue
        close_enough(counts[grp], r["rows"])
        for m, val in zip("ABC", sums[grp] / counts[grp], strict=True):
            close_enough(val, r[m])
    for sub, z in main.items():
        groups = defaultdict(list)
        for f, j, i, v, _y in z:
            groups[f, j].append((i, [v]))
        q = meta["main"][sub]
        close_enough(len(z), q["n"])
        close_enough(sum(v[-1] for v in z), q["yes"])
        close_enough(sum(v[3] for v in z) / len(z), q["delta"])
        np.testing.assert_allclose(fixed_bootstrap(groups, 27301)[0], q["ci"], atol=1e-10, rtol=0)
    b.save(
        "review/independent.json",
        dict(
            games=len(games),
            buildings=len(by),
            predictions=sum(counts.values()),
            missing=len(labels),
            fold_hash=b.FOLD,
            intervals=True,
            tolerance=1e-10,
        ),
    )
    print("independent validation passed", flush=True)


if __name__ == "__main__":
    check()
