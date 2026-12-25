"""Validate only the specified C10/B10 archive. Register nonoverlapping streams."""

import gzip
import json
from pathlib import Path
from typing import Any

import land_ops as o
from land_ops import encode, old, pair, read, require, sha
from r40_plan import profiles

SRC = "PR_PUBLIC_LAND_SCALE_01/LAND_EXT_1218_1517_S"


def parents() -> dict:
    import torch

    from land_model import Branch, restore

    torch.cuda.set_per_process_memory_fraction(0.30)
    require(torch.cuda.mem_get_info()[0] >= 2**31, "gpu")
    evidence = Path("reports/evidence/land317")
    seal = json.loads((evidence / "complete.json").read_bytes())
    cold = json.loads((evidence / "cold.json").read_bytes())
    raw = old("sealed/manifest.json", SRC)
    require(sha(raw) == seal["manifest"], "manifest")
    files = json.loads(raw)

    def item(name: str) -> bytes:
        a, b = [p / SRC / name for p in o.ROOTS]
        x = b.read_bytes()
        require(a.read_bytes() == x and not a.samefile(b) and files[name] == [len(x), sha(x)], name)
        return x

    data = item("locked.json")
    require(sha(data) == seal["locked"] and data == (evidence / "locked.json").read_bytes(), "lock")
    result: dict = {}
    for a in "CB":
        for j, (name, h) in enumerate(json.loads(data)[a + "10"], 1):

            def receipt(t: int, j: int = j, a: str = a) -> dict:
                key = f"train/{j}/{a}/{t:03}"
                ref = json.loads(item(key + ".ref"))
                require(ref["key"] == key and ref["window"] == seal["window"], "ref")
                obj = item("objects/" + ref["sha"] + ".gz")
                require(sha(obj) == ref["sha"], "object")
                g = json.loads(gzip.decompress(obj))
                require((g["j"], g["arm"], g["t"]) == (j, a, t), "chain")
                return g

            r = receipt(256)
            raw = item(name)
            c = o.unpack(raw)
            require(
                sha(raw) == h
                and r["model"] == [name, h]
                and c["parent"] == r["parent"] == receipt(255)["model"][1],
                "parent",
            )
            require(
                cold[f"{j}{a}10"]
                == dict(hash=h, steps=c["steps"], cursor=10240, choices=c["choices"])
                and (c["rep"], c["arm"], c["cursor"]) == (j, a, 10240),
                "cold",
            )
            if a == "C":
                require(c["steps"] == [18916, 19294, 16968][j - 1], "step")
                restore(raw, j, a, 384)
            else:
                net = Branch()
                net.load_state_dict(c["model"], strict=True)
                net.eval()
            result.setdefault("P" if a == "C" else "B10", []).append([name, h])
    return result


def setup() -> None:
    o.guard(True)
    parents_info = parents()
    parts = profiles()
    table = old("inputs/evolver_model/sheets.json", "EXPERT_POOL_P0P1_01")
    require(
        table == (o.ASSETS / "model/sheets.json").read_bytes()
        and sha(table) == "38f5f9a38e7f3ac0668b81beaaffafbf3af1320587fb6420923737b6a111fe48"
        and len(set(parts["hashes"])) == 2000,
        "pool",
    )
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
    for k in ("PR_EVOLVER_R40_MEMBERS_01", "PR_PUBLIC_LAND_01/LAND_20261218_0352", SRC):
        collect(json.loads(old("schedule.json", k)))
    for i in range(160):
        for purpose in ("deck", "random", "joint", "jointR", "pool", "jointpool"):
            digest = sha(f"PR_MIX_1219_V1/cup/{i}/{purpose}".encode())
            used.add(digest if purpose in ("pool", "jointpool") else int(digest[:15], 16))
    plans: dict = {}
    shuffle: dict = {}
    for prefix in ("", "PROBE"):
        for b, n in [
            ("TRAIN", 2048),
            ("DEV", 2048),
            *((b, 2048) for b in "ABCD"),
            ("HELD", 4096),
            ("E6", 1024),
            ("MIX", 1024),
        ]:
            if prefix and b in ("B", "C", "D"):
                continue
            for j in [1, 2, 3] if b == "TRAIN" else [0]:
                domain = prefix + ("RANDOM" if b in list("ABCD") else b)
                key = prefix + b + (str(j) if j else "")
                label = b if b in list("ABCD") else "ALL"
                plans[key] = [
                    o.case(parts, domain, j, label, i) for i in range(96 if prefix else n)
                ]
                if j:
                    shuffle[key] = [
                        int(o.seed(domain, j, label, i, "shuffle")[:15], 16)
                        for i in range(0, len(plans[key]), 16)
                    ]
    for group in plans.values():
        for p in group:
            for k in ("seed", "sampling_seed", "namespace", "random_seed"):
                if p[k] is not None:
                    require(p[k] not in used, "collision")
                    used.add(p[k])
    for seeds in shuffle.values():
        for x in seeds:
            require(x not in used, "shuffle")
            used.add(x)
    pair("parents.json", encode(parents_info))
    digest = pair("schedule.json", encode(dict(parts=parts, plans=plans, shuffle=shuffle)))
    pair(
        "inputs.json",
        encode(
            dict(
                plan=digest,
                rules=o.rules(),
                parents=sha(read("parents.json")),
                pool=sha(table),
                source=SRC,
                protocol=sha(Path("reports/report322_C10_ECONOMY_DESIGN.md").read_bytes()),
                bootstrap=list(range(32201, 32206)),
                budget=[1152, 180, 64, 140],
                order=o.ARMS,
            )
        ),
    )
    print(digest, sum(map(len, plans.values())))


if __name__ == "__main__":
    setup()
