"""Independent high-budget chain validation."""

import csv
import io
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from research.land_audit.verify import verify_game

from land_ops import DIRS, encode, fetch, guard, pair, read, require, sha


def order() -> list:
    return [
        (rep, a, k)
        for rep, s in enumerate(("ACB", "CBA", "BAC"), 1)
        for k in range(1, 257)
        for a in s
    ]


def verify_train(data: dict, limit: int) -> int:
    base = json.loads(read("parents.json"))
    parents = {(j, a): base[a][j - 1] for j in range(1, 4) for a in "ACB"}
    done = 0
    for j, arm, k in order()[:limit]:
        guard()
        key = f"train/{j}/{arm}/{k:03}"
        if not (DIRS[0] / (key + ".ref")).exists():
            break
        g = fetch(key)
        expected = data["plans"][f"TRAIN{j}"][16 * (k - 1) : 16 * k]
        weight = parents[j, arm]
        require(
            g["plans"] == expected
            and g["parent"] == weight[1]
            and (g["t"], g["arm"], g["j"]) == (k, arm, j)
            and g["shuffle"] == data["shuffle"][str(j)][k - 1],
            "chain",
        )
        require(sha(read(g["model"][0])) == g["model"][1], "weight bytes")
        ticket = f"independent/{key}.json"
        proof = encode(dict(ref=sha(read(key + ".ref")), verifier=sha(Path(__file__).read_bytes())))
        if (DIRS[0] / ticket).exists():
            require(read(ticket) == proof, "stale verification")
        else:
            for game, p in zip(g["games"], expected, strict=True):
                verify_game(game, p, arm, [weight])
            n = sum(game["choices"] for game in g["games"])
            require(
                g["report"]["n"] == n and g["report"]["steps"] == 2 * math.ceil(n / 128), "updates"
            )
            pair(ticket, proof)
        parents[j, arm] = g["model"]
        done += 1
        if done % 64 == 0:
            print("verified", done, flush=True)
    return done


def curves(limit: int) -> tuple:
    points = []
    by: dict = defaultdict(list)
    for j, a, t in order()[:limit]:
        key = f"train/{j}/{a}/{t:03}"
        if not (DIRS[0] / (key + ".ref")).exists():
            break
        info = fetch(key)
        r = info["report"]
        games = info["games"]
        row = dict(
            rep=j,
            arm=a,
            batch=t,
            episodes=16 * t,
            at=json.loads(read(key + ".ref"))["at"],
            seconds=info["seconds"],
            choices=r["n"],
            updates=r["steps"],
            changed=r["changed"],
            **r["metric_means"],
        )
        for k in ("reward", "rank", "win", "shuffles"):
            row[k] = statistics.mean(g[k] for g in games)
        points.append(row)
        by[f"{j}{a}"].append(row)
    summary = {}
    for key, vals in by.items():

        def avg(rows: list) -> dict:
            return {
                k: statistics.mean(x[k] for x in rows)
                for k in (
                    "loss",
                    "entropy",
                    "approx_kl",
                    "value_mse",
                    "clip_fraction",
                    "changed",
                    "reward",
                    "rank",
                    "win",
                )
            }

        summary[key] = dict(
            batches=len(vals),
            steps=sum(x["updates"] for x in vals),
            choices=sum(x["choices"] for x in vals),
            seconds=sum(x["seconds"] for x in vals),
            first=avg(vals[:16]),
            last=avg(vals[-16:]),
        )
    raw = io.StringIO()
    if points:
        writer = csv.DictWriter(raw, fieldnames=list(points[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    elapsed = points[-1]["at"] - points[0]["at"] + points[0]["seconds"] if points else 0.0
    return dict(
        n=len(points),
        chains=summary,
        seconds=elapsed,
        games_hour=len(points) * 57600 / elapsed if elapsed else 0,
    ), raw.getvalue().encode()


if __name__ == "__main__":
    n = verify_train(json.loads(read("schedule.json")), 2304)
    print("reviewed", n, flush=True)
    if n == 2304 and (DIRS[0] / "locked.json").exists():
        locked = json.loads(read("locked.json"))
        original = json.loads(read("parents.json"))
        require(locked["N0"] == ["N0"], "N0")
        for a in "ACB":
            require(
                locked[a + "6"] == original[a]
                and locked[a + "10"] == [fetch(f"train/{j}/{a}/256")["model"] for j in range(1, 4)],
                "endpoints",
            )
        data, raw = curves(n)
        pair("analysis/training.csv", raw)
        pair("analysis/training.json", encode(data))
