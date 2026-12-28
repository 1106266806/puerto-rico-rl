"""Independent engineering openings with full historical exclusion."""

import json
from typing import Any

from inputs import ECO, SRC

from land_ops import case, encode, old, pair, read, require, sha

DOMAINS = ["MIX"] + ["RANDOM", "HELD", "E6", "MIX"] * 2


def freeze() -> None:
    used: set[Any] = set()

    def collect(v: Any) -> None:
        if isinstance(v, dict):
            for k, r in v.items():
                if k in ("seed", "sampling_seed", "namespace", "random_seed") and isinstance(
                    r, (int, str)
                ):
                    used.add(r)
                else:
                    collect(r)
        elif isinstance(v, list):
            for t in v:
                collect(t)

    for k in ["inputs/schedule.json", "FCT/plan.json", "Rep/plan.json", "Rep/plan02.json"]:
        collect(json.loads(old(k)))
    for k in ("PR_EVOLVER_R40_MEMBERS_01", "PR_PUBLIC_LAND_01/LAND_20261218_0352", SRC, ECO):
        collect(json.loads(old("schedule.json", k)))
    for i in range(160):
        for purpose in ("deck", "random", "joint", "jointR", "pool", "jointpool"):
            digest = sha(f"PR_MIX_1219_V1/cup/{i}/{purpose}".encode())
            used.add(digest if purpose in ("pool", "jointpool") else int(digest[:15], 16))

    from puerto_rico.core.engine import new_game
    from puerto_rico.core.replay import state_hash

    data = json.loads(read("schedule.json"))
    collect(data)
    for group in data["shuffle"].values():
        used.update(group)
    openings = {p["opening"] for group in data["plans"].values() for p in group}
    groups = []
    for j, d in enumerate(DOMAINS):
        group = []
        for i in range(j * 6, j * 6 + 6):
            p = case(data["parts"], "REP", "PROBE" + d, 0, "SPEED84", i)
            p["opening"] = state_hash(new_game(seed=p["seed"]))
            require(p["opening"] not in openings, "duplicate opening")
            openings.add(p["opening"])
            for k in ("seed", "sampling_seed", "namespace", "random_seed"):
                if p[k] is not None:
                    require(p[k] not in used, "seed collision")
                    used.add(p[k])
            group.append(p)
        groups.append(group)
    pair("perf/scenarios.json", encode(groups))
    pair(
        "perf/protocol.json",
        encode(
            dict(
                scenarios=sha(encode(groups)),
                locks=sha(read("locked.json")),
                science=sha(read("schedule.json")),
                tiers=[7, 9, 12],
                batches=9,
                games_per_batch=54,
                repair=162,
                weights=[8, 4, 1, 1],
                tie=0.05,
                cap=1620,
                trigger="p03 recovery",
                blind=True,
            )
        ),
    )


if __name__ == "__main__":
    freeze()
