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


ECO = "PR_C10_ECONOMY_01/ECO_1225_2058"


def source_chain(run: str, locks: dict, base: dict) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from land_review import equal

    seal = json.loads(old("sealed/complete.json", run))
    raw = old("sealed/manifest.json", run)
    require(sha(raw) == seal["manifest"], "seal")
    if run == ECO:
        require(
            sha(raw) == "e9eabf8844b24492e605ee6478a14fe39d8b4427d58d03b5d7952994efd070a8", "Q seal"
        )
    files = json.loads(raw)

    def item(n):
        b = old(n, run)
        require(files[n] == [len(b), sha(b)], n)
        return b

    if run == ECO:
        for n, h in zip(
            ["locked", "parents", "nomination"],
            [
                "92e219bc014f3f8c313d89e4e35a3f0f252c9da67752b01ec76436503fbfddd3",
                "3f600120283006fcaa8e66121fb0e1e303a4d1ae566719b5c39873cb3c601e23",
                "d6e4339ac160162b8ebfab772d01e546b403c65f36b93341f7a30ab648b78412",
            ],
            strict=True,
        ):
            require(sha(item(n + ".json")) == h, n)
        require(json.loads(item("parents.json")) == base, "lineage")
        require(json.loads(item("ops/p03/observer/closed.json"))["empty"], "exit")
    end = 128 if run == ECO else 256

    def chain(args):
        a, j = args
        prev = base["P"][j - 1][1] if run == ECO else None
        for t in range(1, end + 1):
            o.guard()
            key = f"train/{j}/{a}/{t:03}"
            ref = json.loads(item(key + ".ref"))
            require(ref["key"] == key and ref["window"] == seal["window"], key)
            g = json.loads(gzip.decompress(item("objects/" + ref["sha"] + ".gz")))
            require(
                (g["j"], g["arm"], g["t"]) == (j, a, t) and (not prev or g["parent"] == prev), key
            )
            path, prev = g["model"]
            require(
                files[path][1] == prev
                and sha(item(path)) == prev
                and all(x["rules"] == o.RULES for x in g["games"]),
                path,
            )
        require(locks[a if run == ECO else a + "10"][j - 1] == [path, prev], "end")
        return [a, j, prev]

    with ThreadPoolExecutor(2) as pool:
        proofs = list(
            pool.map(chain, [(a, j) for a in ("ZTDF" if run == ECO else "CB") for j in range(1, 4)])
        )
    if run == ECO:
        from network import Economic

        for a, j, _h in proofs:
            c = o.unpack(item(locks[a][j - 1][0]))
            require(
                c["land"] == "C" and c["arm"] == a and c["cursor"] == 12288 and c["rep"] == j,
                "cold",
            )
            net = Economic()
            net.load_state_dict(c["model"], strict=True)
            equal(net.state_dict(), c["model"])
    pair(f"chain/{end}.json", encode(proofs))


def setup() -> None:
    o.guard(True)
    parents_info = parents()
    parts = profiles()
    locks = json.loads(old("locked.json", ECO))
    source_chain(SRC, json.loads(old("locked.json", SRC)), parents_info)
    source_chain(ECO, locks, parents_info)
    for a in "ZTDF":
        parents_info[a + "0"] = locks[a]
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
    for k in ("PR_EVOLVER_R40_MEMBERS_01", "PR_PUBLIC_LAND_01/LAND_20261218_0352", SRC, ECO):
        collect(json.loads(old("schedule.json", k)))
    for i in range(160):
        for purpose in ("deck", "random", "joint", "jointR", "pool", "jointpool"):
            digest = sha(f"PR_MIX_1219_V1/cup/{i}/{purpose}".encode())
            used.add(digest if purpose in ("pool", "jointpool") else int(digest[:15], 16))
    plans: dict = {}
    shuffle: dict = {}
    from puerto_rico.core.engine import new_game
    from puerto_rico.core.replay import state_hash

    for prefix in ("", "PROBE"):
        for panel in ("FIX", "R1", "R2", "REP"):
            training = panel in ("R1", "R2")
            for b, n in ({"TRAIN": 2048} if training else o.SIZES).items():
                if prefix and b in ("B", "C", "D"):
                    continue
                for j in [1, 2, 3] if training else [0]:
                    key = prefix + panel + (str(j) if j else b)
                    label = b if b in list("ABCD") else "ALL"
                    domain = prefix + ("RANDOM" if label != "ALL" else b)
                    plans[key] = [
                        o.case(parts, panel, domain, j, label, i)
                        for i in range(96 if prefix else n)
                    ]
                    for p in plans[key]:
                        p["opening"] = state_hash(new_game(seed=p["seed"]))
                    if j:
                        shuffle[key] = [
                            int(o.seed(panel, domain, j, label, i, "shuffle")[:15], 16)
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
                protocol=sha(Path("docs/c10-df-replication.md").read_bytes()),
                bootstrap=[3250000 + 100 * p + i for p in (1, 2) for i in range(1, 5)],
                budget=[1152, 80, 144, 64, 160],
                order=o.ARMS,
            )
        ),
    )
    print(digest, sum(map(len, plans.values())))


if __name__ == "__main__":
    setup()
