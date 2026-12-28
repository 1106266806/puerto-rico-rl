"""Additional G1 only, with unique seeds even across mirrored seats."""

from __future__ import annotations

import itertools
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import psutil
import run

OLD = run.OUT
NEW = OLD.parent / "PR_QMIX_1228_G1_200"
BASE = run.ROOT / "reports/evidence/qmix1228"
DEST = run.ROOT / "reports/evidence/qmix200"
SCRIPT = Path(__file__).resolve()
original_load = run.load


def schedule() -> list[dict[str, Any]]:
    prior = (BASE / "plan.json").read_bytes()
    run.check(
        run.h(prior) == "19fb6825a0222f52c3657119bdeedef80ffa42c6ec08e11b8b42d58cf04f65e4", "prior"
    )
    old = json.loads(prior)
    used = {p[k] for p in old for k in ("seed", "random_seed")}
    used.update(v for p in old for v in p["streams"].values())
    pairs = list(itertools.permutations(range(4), 2)) * 8 + [(0, 2), (2, 1), (1, 3), (3, 0)]
    random.Random(NEW.name).shuffle(pairs)
    out = []
    for i, (a, b) in enumerate(pairs):
        for leg in range(2):
            seats = [""] * 4
            seats[a], seats[b] = "A10", "B10"
            q, c = [j for j, x in enumerate(seats) if not x][:: 1 - 2 * leg]
            seats[q], seats[c] = "Q", "C10"
            uid = f"X-{i:02}-{leg}"
            key = f"{NEW.name}/{uid}"
            seed, rnd = [
                (1 << 61) + int(run.h(f"{key}/{k}".encode())[:15], 16) for k in ("deck", "rand")
            ]
            run.check(seed != rnd and not {seed, rnd} & used, "duplicate")
            used.update((seed, rnd))
            out.append(
                dict(
                    uid=uid,
                    group=1,
                    i=i,
                    leg=leg,
                    seed=seed,
                    random_seed=rnd,
                    seats=seats,
                    namespace=run.h(key.encode()),
                    expected={},
                    streams={},
                )
            )
    run.check(len(out) == len({p["seed"] for p in out}) == 200, "budget")
    for x in ("Q", "C10", "A10", "B10"):
        run.check(Counter(p["seats"].index(x) for p in out) == dict.fromkeys(range(4), 50), "seat")
    return out


def verified() -> dict[str, Any]:
    meta = original_load()
    run.check(run.encode(meta) == (BASE / "assets.json").read_bytes(), "model mismatch")
    return meta


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    run.check(
        run.h(run.SELF.read_bytes()) == json.loads((BASE / "freeze.json").read_bytes())["script"],
        "original",
    )
    run.SELF = SCRIPT
    run.OUT = NEW
    run.plans = schedule
    run.load = verified
    if sys.argv[1] == "child":
        if sys.argv[2] == "audit":
            import extra_stats

            extra_stats.audit()
        else:
            run.worker(sys.argv[2])
    else:
        run.control(sys.argv[1])
