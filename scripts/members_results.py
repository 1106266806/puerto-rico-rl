"""Open only verified, complete stages. Recompute estimates with separate paired draws."""

from __future__ import annotations

import json
from array import array
from collections import Counter, defaultdict
from typing import Any

from members_ops import DIRS, DUO, MAIN, STAGES, encode, guard, pair, read, require
from members_run import checked, inspect_pair, key_for


def intervals(x: Any, seed: int, reps: int = 60000) -> dict:
    import numpy as np

    # All arms occupy the same row. Repeat the bootstrap using frequency counts.
    def calculate(other: bool) -> Any:
        rng = np.random.Generator(np.random.PCG64(seed))
        totals: Any = np.zeros((reps, x.shape[1]), dtype=np.int64)
        for start in range(0, len(x), 512):
            for seat in range(4):
                layer = x[start + seat : start + 512 : 4]
                for j in range(0, reps, 2000):
                    k = min(2000, reps - j)
                    ids = rng.integers(128, size=(k, 128))
                    if other:
                        freq = np.bincount(
                            (ids + 128 * np.arange(k)[:, None]).ravel(), minlength=k * 128
                        ).reshape(k, 128)
                        totals[j : j + k] += freq @ layer
                    else:
                        for i in range(x.shape[1]):
                            totals[j : j + k, i] += layer[:, i][ids].sum(1)
        return totals

    draws = calculate(False)
    require(np.array_equal(draws, calculate(True)), "paired draws")
    arms = MAIN + DUO if x.shape[1] == 7 else MAIN

    def estimate(v: Any, r: Any) -> dict:
        qs = [0.025, 0.975] if seed == 2026121708 else [0.025, 0.975, 1 / 120, 119 / 120]
        a = np.quantile(r, qs) / (12 * len(x))
        b = np.percentile(r / (12 * len(x)), np.array(qs) * 100)
        require(np.allclose(a, b, rtol=0, atol=1e-12), "intervals")
        return dict(mean=float(v.mean() / 12), ci=a[:2].tolist(), adj=a[2:].tolist())

    out = {a: estimate(x[:, i], draws[:, i]) for i, a in enumerate(arms)}
    for i, a in enumerate(arms):
        if (i < 3 and len(arms) == 4) or i >= 4:
            out["N-" + a] = estimate(x[:, 3] - x[:, i], draws[:, 3] - draws[:, i])
    if seed == 2026121706:
        best = [out["N-" + a] for a in arms[:3]]
        out["N-best"] = dict(
            mean=min(d["mean"] for d in best),
            adj=[min(d["adj"][i] for d in best) for i in range(2)],
        )
    return out


def stage(index: int) -> dict:
    import numpy as np

    batches, new = STAGES[index]
    arms = MAIN + DUO if index == 1 else MAIN
    proof = json.loads(read(f"stage{index}.json"))
    require(
        proof["arms"] == new
        and proof["groups"] == len(batches) * 512
        and len(proof["cold"]) == 4 * len(new),
        "stage",
    )
    records: dict = defaultdict(lambda: defaultdict(Counter))
    latency: dict = defaultdict(lambda: array("Q"))
    duration: dict = defaultdict(list)
    first: Counter = Counter()
    votes: dict = defaultdict(Counter)
    outcomes: Counter = Counter()
    examples: dict = {}
    rows = []
    for b in batches:
        for i in range(512):
            if i % 64 == 0:
                guard()
            inspect_pair(b, i, arms)
            games = {a: checked(key_for(b, a, i)) for a in arms}
            row = []
            for a, g in games.items():
                m = g["metrics"]
                seat = i % 4
                rivals = [v for k, v in g["scores"].items() if int(k) != seat]
                require(
                    g["scores"][str(seat)] == m["face"] + m["large"] + m["shipping"] == m["score"]
                    and m["best_gap"] == m["score"] - max(rivals),
                    "points",
                )
                rank = next(j for j, t in enumerate(g["ranking_groups"]) if seat in t)
                units = 12 // len(g["ranking_groups"][0]) if rank == 0 else 0
                require(
                    units == m["units"]
                    and m["rank"] == 1 + sum(map(len, g["ranking_groups"][:rank])),
                    "ranks",
                )
                row.append(units)
                for group in [
                    "overall",
                    b,
                    f"seat{seat}",
                    "indigo" if m["relative"] < 2 else "corn",
                ]:
                    r = records[a][group]
                    r.update(m)
                    r.update(n=1, choices=len(g["choices"]), forwards=g["forwards"])
                latency[a].extend(x[5] for x in g["choices"])
                duration[a].append(g["seconds"])
            rows.append(row)
            n, l3 = games["N"], games["L3"]
            for _, kind, micro, picks, move, _, _ in n["choices"]:
                label = kind + ("/micro" if micro else "")
                for k in ["all", label]:
                    t = votes[k]
                    t["n"] += 1
                    t[str(len(set(picks)))] += 1
                    t["outside"] += int(move not in picks)
                    t["vsL3"] += int(move != picks[2])
            where = next(
                (
                    x[1] + ("/micro" if x[2] else "")
                    for x, y in zip(n["choices"], l3["choices"], strict=False)
                    if x[4] != y[4]
                ),
                "identical",
            )
            first[where] += 1
            direction = "gain" if row[3] > row[2] else "loss" if row[3] < row[2] else "same"
            outcomes[direction] += 1
            outcomes["net_units"] += row[3] - row[2]
            if direction != "same":
                examples.setdefault(
                    direction, dict(batch=b, index=i, first=where, N=n["metrics"], L3=l3["metrics"])
                )
        print("verified", index, b, flush=True)
    summary = {}
    for a in arms:

        def average(t: Counter) -> dict:
            return dict(
                n=t["n"],
                share=t["units"] / (12 * t["n"]),
                **{k: v / t["n"] for k, v in t.items() if k not in ("units", "n", "relative")},
            )

        groups = {g: average(t) for g, t in records[a].items()}
        summary[a] = dict(
            groups=groups,
            decisions=len(latency[a]),
            forwards=records[a]["overall"]["forwards"],
            ms=(np.percentile(latency[a], [50, 95]) / 1e6).tolist(),
            game_seconds=np.percentile(duration[a], [50, 95]).tolist(),
            passes=sum(groups[b]["share"] >= 0.4 for b in batches),
            worst=min(batches, key=lambda b: groups[b]["share"]),
        )
    estimates = intervals(np.asarray(rows, dtype=np.int64), 2026121706 + index)
    for a in arms:
        require(
            abs(estimates[a]["mean"] - summary[a]["groups"]["overall"]["share"]) < 1e-12, "estimate"
        )
    return dict(
        summary=summary,
        intervals=estimates,
        first=first,
        votes=votes,
        outcomes=outcomes,
        examples=examples,
    )


def reveal() -> None:
    from members_ops import STOP, now

    require(now() >= STOP or (DIRS[0] / "stage2.json").exists(), "locked")
    for i in range(3):
        if not (DIRS[0] / f"stage{i}.json").exists():
            break
        pair(f"results/{i}.json", encode(stage(i)))
