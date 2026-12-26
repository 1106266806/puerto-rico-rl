"""Verify streams and reference contracts independently from schedule creation."""

import hashlib
import importlib
import itertools
import json
import random
import sys
from pathlib import Path

from land_ops import ARMS, FIX, ROOT, encode, git, guard, pair, read, require, sha
from n09_random_evolver_audit import strategy


def verify() -> None:
    manifest = json.loads(read("inputs.json"))
    require(
        manifest["plan"] == sha(read("schedule.json"))
        and manifest["parents"] == sha(read("parents.json")),
        "input",
    )
    data = json.loads(read("schedule.json"))
    sizes = {k: len(data["parts"][k]) for k in ("train", "dev", "test")}
    require(list(sizes.values()) == [1200, 400, 400], "partitions")
    require(len(set(sum([data["parts"][k] for k in sizes], []))) == 2000, "unique rows")
    checked = 0
    digests = {}
    for name, group in data["plans"].items():
        guard()
        streams = []
        for i, v in enumerate(group):
            panel, domain, j, b = v["panel"], v["domain"], v["rep"], v["batch"]
            seat = i % 4
            key = f"PR_C10_DF_REP_01/{panel}/{domain}/{j}/{b}/{i}/{seat}/"

            def h(p, key=key):
                return hashlib.sha256((key + p).encode("utf8")).hexdigest()

            pool = domain.removeprefix("PROBE")
            require(
                v["seat"] == seat
                and v["index"] == i
                and v["namespace"] == h("opponents")
                and v["seed"] == int(h("game")[:15], 16)
                and v["sampling_seed"] == int(h("policy")[:15], 16),
                "seed",
            )
            if pool == "TRAIN" and not i % 16:
                require(data["shuffle"][name][i // 16] == int(h("shuffle")[:15], 16), "shuffle")
            initial = []
            for k in range(1, 4):
                a = (seat + k) % 4
                natural = strategy(v["namespace"], a)
                if pool == "RANDOM":
                    require(v["lineup"] is None, "random")
                    row = natural
                elif pool == "E6":
                    row = 6
                elif pool == "MIX":
                    require(v["random_seed"] == int(h("random")[:15], 16), "random player")
                    row = list(itertools.permutations(("B10", "Evolver", "Random")))[(i // 4) % 6][
                        k - 1
                    ]
                    if row == "Evolver":
                        row = random.Random(h("row" + str(k))).choice(data["parts"]["test"])
                else:
                    row = random.Random(h("row" + str(k))).choice(
                        data["parts"]["train" if pool == "TRAIN" else "test"]
                    )
                if pool != "RANDOM":
                    require(row == v["lineup"][k - 1], "lineup")
                initial.append([a, row, natural])
            streams.append([v["opening"], initial])
            checked += 1
        digests[name] = sha(encode(streams))
    require(checked == 42304, "inventory")
    require(
        not git(
            "diff",
            "3a9369e3f8826a0b1ea510479906458a549f6443",
            "--",
            "research/economy",
            "scripts",
            "src",
        ),
        "baseline",
    )
    locations = {}
    for name in [
        "features",
        "actor",
        "metrics",
        "network",
        "inputs",
        "land_ops",
        "r40_game",
        "land_model",
        "full_evolver_policy",
        "sprint_features",
        "members_native",
    ]:
        mod = importlib.import_module(name)
        path = Path(str(mod.__file__)).resolve().relative_to(ROOT.resolve()).as_posix()
        require(
            path
            == (
                "research/economy/"
                if name == "features"
                else "research/df/"
                if name in ("actor", "metrics", "network", "inputs", "land_ops")
                else "scripts/"
            )
            + name
            + ".py",
            "import path",
        )
        locations[path] = sha((ROOT / path).read_bytes())
    pair(
        "checks/streams.json",
        encode(
            dict(
                schedule=manifest["plan"],
                initial=digests,
                rows=sizes,
                python=sys.version,
                imports=locations,
                panels=[FIX, ARMS],
            )
        ),
    )
    print(checked, sizes, len(digests))


if __name__ == "__main__":
    verify()
