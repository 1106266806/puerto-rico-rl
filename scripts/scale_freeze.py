"""Register both studies before reading any outcomes. Source window is read-only."""

import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import land_ops as o
from land_ops import encode, old, read, require, sha

SID = "PR_PUBLIC_LAND_SCALE_01"
MAN = "7d3993d106e9bf77f2d1fa1dae191e1ba290bac5fe6086fe2f288530d075e152"
PLAN = "d12fb66e10cdc2ca37f6a41d541d0453e66ff9d7aceb79a1baa95bd399ebc66e"
LOCK = "582f9375159f888d7ab1d24a70c577db01ee9ae45cafbbd5e21d3b24973490ca"


def register(t0: str, window: str) -> None:
    require(o.WIN == "LAND_20261218_0352" and window.isidentifier() and window != o.WIN, "source")
    start = datetime.fromisoformat(t0)
    end = start + timedelta(hours=36)
    require(start.timestamp() <= time.time() < end.timestamp() - 2700, "clock")
    require(
        sha(read("sealed/manifest.json")) == MAN
        and sha(read("schedule.json")) == PLAN
        and sha(read("locked.json")) == LOCK,
        "inputs",
    )
    prev = json.loads(read("schedule.json"))
    parts = o.profiles()
    require(json.loads(encode(parts)) == prev["parts"], "parts")
    used: set[Any] = set()

    def collect(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("seed", "sampling_seed", "namespace"):
                    used.add(v)
                else:
                    collect(v)
        if isinstance(x, list):
            for v in x:
                collect(v)

    collect(prev)
    for key in ("inputs/schedule.json", "FCT/plan.json", "Rep/plan.json", "Rep/plan02.json"):
        collect(json.loads(old(key)))
    collect(json.loads(old("schedule.json", "PR_EVOLVER_R40_MEMBERS_01")))
    origin = time.time() - time.monotonic()
    ids = [(o.ID, window + "_R"), (SID, window + "_S")]
    design = dict(
        base=o.git("rev-parse", "HEAD"),
        old=MAN,
        plan=PLAN,
        locked=LOCK,
        ids=ids,
        arms=["N0", "A6", "C6", "B6", "A10", "C10", "B10"],
        protocol={
            p.name: sha(p.read_bytes())
            for p in Path("reports").glob("report31[25]_PUBLIC_LAND*.md")
        },
        endpoints=[6144, 10240],
        batches=256,
        rep_order=["ACB", "CBA", "BAC"],
        bootstrap=[60000, 2026121811, 2026121812, 2026121813, 480],
        engineering=[64, 432, 84, 60],
        budget=[21849, 36864, 69888],
    )
    require(len(design["protocol"]) == 2, "protocol")
    o.ID = SID
    plans = o.schedule(parts)
    for j in range(1, 4):
        plans[f"TRAIN{j}"].extend(o.case(parts, "TRAIN", j, "ALL", i) for i in range(2048, 4096))
    for domain in ("TRAIN", "RANDOM", "DEV", "HELD", "E6"):
        for j in [1, 2, 3] if domain == "TRAIN" else [0]:
            plans[f"PROBE{domain}{j}"] = [
                o.case(parts, "PROBE" + domain, j, "ALL", i) for i in range(96)
            ]
    for group in plans.values():
        for p in group:
            for k in ("seed", "namespace", "sampling_seed"):
                require(p[k] not in used, "collision")
                used.add(p[k])
    shuffles = {
        str(j): [int(o.seed("TRAIN", j, "ALL", 16 * t, "shuffle")[:15], 16) for t in range(256)]
        for j in range(1, 4)
    }
    data = encode(dict(plans=plans, shuffle=shuffles, parts=parts))
    design["new_schedule"] = sha(data)
    for study, w in ids:
        o.native.DIRS = [p / study / w for p in o.ROOTS]
        config = dict(
            window=w,
            start=t0,
            origin=origin,
            workers=7,
            rules=o.WINDOW["rules"],
            times=[(end - timedelta(minutes=n)).isoformat() for n in (45, 30, 20, 5, 0)],
        )
        o.pair("window.json", encode(config))
        o.pair("registration.json", encode(design))
        if study == SID:
            o.pair("schedule.json", data)
        print(w, sha(read("registration.json")), config["times"])


if __name__ == "__main__":
    register(*sys.argv[1:])
