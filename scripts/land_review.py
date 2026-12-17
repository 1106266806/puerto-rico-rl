"""Independent engineering checks. Oracle is called only on isolated probe games."""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from typing import Any

import numpy as np

from land_memory import NAMES, Memory, T, projection
from land_ops import ARMS, DIRS, ID, read, require, unpack


def oracle(st: Any, mem: Memory) -> None:
    require(
        mem.u == Counter(p.value for p in st.plantation_deck)
        and mem.d == Counter(p.value for p in st.plantation_discard)
        and mem.i
        == Counter(
            t.kind.value for p in st.players for t in p.plantations if t.kind.value != "quarry"
        ),
        "test oracle",
    )


def equal(a: Any, b: Any) -> None:
    import torch

    if isinstance(a, torch.Tensor):
        require(torch.equal(a.cpu(), b.cpu()), "tensor mismatch")
    elif isinstance(a, dict):
        require(a.keys() == b.keys(), "keys")
        for k, v in a.items():
            equal(v, b[k])
    elif isinstance(a, (list, tuple)):
        for x, y in zip(a, b, strict=True):
            equal(x, y)
    else:
        require(a == b, "value mismatch")


def synthetic() -> None:
    from copy import deepcopy

    def frame(seq: int, market: list, events: tuple = (), on: bool = False) -> tuple:
        return ("basic-4p-v2", seq, on, tuple(market), events)

    corn = NAMES.index("corn") + 5
    samples = []
    for kind in ["corn", "indigo"]:
        m = Memory(frame(0, [kind] * 5))
        require(m.u.total() == 41, "start")
        first = frame(1, list(NAMES), ((1, "role_chosen", "", False, "settler"),))
        m.update(first)
        m.update(first)
        require(m.d.total() == 5 and m.u.total() == 36, "first")
        samples.append(m)
    require(
        np.array_equal(samples[0].features("C"), samples[1].features("C"))
        and np.allclose([m.features("B")[corn, 2] for m in samples], [2 / 36, 7 / 36])
        and np.isclose(samples[0].features("C")[corn, 2], 7 / 41),
        "B/C",
    )
    a = deepcopy(samples[0])
    a.update(frame(2, list(NAMES), ((2, "role_chosen", "", False, "builder"),)))
    require(a.d == samples[0].d, "not settler")
    a.update(frame(3, list(NAMES), ((3, "role_chosen", "", False, "settler"),), True))
    a.update(frame(4, list(NAMES), ((4, "plantation_taken", "corn", False, ""),), True))
    a.update(frame(5, list(NAMES), ((5, "plantation_taken", "quarry", False, ""),), True))
    a.update(frame(6, list(NAMES), ((6, "plantation_taken", "indigo", True, ""),)))
    require(
        a.i["corn"] == 3 and a.i["indigo"] == 3 and a.d.total() == 9 and samples[0].d.total() == 5,
        "last",
    )
    b = deepcopy(a)
    b.u = Counter(corn=1)
    b.d = Counter(indigo=1)
    b.i = Counter(T) - b.u - b.d - Counter(b.market)
    b.verify()
    b.update(frame(7, ["corn", "indigo"], ((7, "role_chosen", "", False, "settler"),)))
    require(b.shuffles == 1 and b.u.total() == 5 and b.d.total() == 0, "cross")
    b.u = Counter()
    b.i = Counter(T) - Counter(b.market)
    b.verify()
    b.update(frame(8, ["indigo"], ((8, "plantation_taken", "corn", True, ""),), True))
    b.update(frame(9, [], ((9, "plantation_taken", "indigo", True, ""),)))
    require(not b.features("C").any() and not b.features("B").any(), "exhausted")
    b.d = Counter(coffee=1)
    b.i["coffee"] -= 1
    require(b.features("B")[5 + NAMES.index("coffee"), 2] == 1, "empty deck")
    b.update(frame(10, [], ((10, "plantation_taken", "coffee", False, ""),), True))
    require(b.shuffles == 2, "hacienda")
    try:
        b.update(frame(12, []))
    except ValueError:
        return
    raise ValueError("gap accepted")


def plans(schedule: dict) -> int:
    parts = schedule["parts"]
    count = 0
    for key, group in schedule["plans"].items():
        for i, p in enumerate(group):
            domain = (
                "TRAIN" if key.startswith("TRAIN") else "RANDOM" if key in list("ABCD") else key
            )
            j = int(key[-1]) if domain == "TRAIN" else 0
            batch = key if domain == "RANDOM" else "ALL"
            prefix = f"{ID}/{domain}/{j}/{batch}/{i}/{i % 4}/"

            def digest(label: str, prefix: str = prefix) -> str:
                return hashlib.sha256((prefix + label).encode()).hexdigest()

            require(
                p["index"] == i
                and p["seat"] == i % 4
                and p["seed"] == int(digest("game")[:15], 16)
                and p["sampling_seed"] == int(digest("policy")[:15], 16)
                and p["namespace"] == digest("opponents"),
                "hash",
            )
            split = {"TRAIN": "train", "DEV": "dev", "HELD": "test"}.get(domain)
            expected = (
                [random.Random(digest("row" + str(k))).choice(parts[split]) for k in [1, 2, 3]]
                if split
                else [6] * 3
                if domain == "E6"
                else None
            )
            require(p["lineup"] == expected, "rows")
            if j and i % 16 == 0:
                require(
                    schedule["shuffle"][str(j)][i // 16] == int(digest("shuffle")[:15], 16),
                    "shuffle",
                )
            count += 1
    require(count == 16128, "size")
    return count


def identity() -> dict:
    from copy import deepcopy

    import torch

    from full_evolver_policy import legal_ids
    from land_model import restore
    from land_stats import check_synthetic
    from night_ensemble import NightEnsemble
    from puerto_rico.rl.env import PuertoRicoEnv

    synthetic()
    check_synthetic()
    n = plans(json.loads(read("schedule.json")))
    nets = NightEnsemble(DIRS[1] / "cold")
    diffs = []
    counts = []
    for j, native in enumerate(nets.members, 1):
        raw = read(f"parent/{j}.pt")
        c = unpack(raw)
        equal(native.net.state_dict(), c["model"])
        counts.append([j, c["cursor"], c["steps"], c["choices"]])
        env = PuertoRicoEnv()
        env.reset(seed=812 + j)
        mask = env.action_mask()
        ids = legal_ids(mask)
        state = env.state
        mem = Memory(projection(state, 0))
        oracle(state, mem)
        data = native.inputs(state, env._micro, mask)
        hidden = deepcopy(state)
        hidden.plantation_deck.reverse()
        hidden.plantation_discard.reverse()
        hidden.rng.seed(812)
        for player in hidden.players:
            if player.seat != env.agent_selection:
                player.secret_vp += 44
        require(
            projection(hidden, 0) == projection(state, 0)
            and all(
                np.array_equal(x, y)
                for x, y in zip(data, native.inputs(hidden, env._micro, mask), strict=True)
            ),
            "leak",
        )
        for arm in ARMS[1:]:
            net, opt, _ = restore(raw, j, arm, 0)
            require(net.memory.weight.numel() == 256 and not net.memory.weight.any(), "initial")
            equal(opt.state_dict()["state"], c["optimizer"]["state"])
            x = [torch.from_numpy(t[None]) for t in data]
            z = torch.from_numpy(mem.features(arm)[None]) if arm != "A" else torch.zeros(1, 14, 4)
            for device in ("cuda", "cpu"):
                with torch.inference_mode():
                    a = native.net.to(device).eval()(*[t.to(device) for t in x])
                    b = net.to(device).eval()(*[t.to(device) for t in x], z.to(device))
                    error = max(float((v - w).abs().max()) for v, w in zip(a, b, strict=True))
                    require(
                        error <= 1e-6 and int(a[0].argmax()) == int(b[0].argmax()) < len(ids),
                        "identity",
                    )
                    diffs.append(error)
    return dict(
        tests=[
            "public-only",
            "zero-projection",
            "reshuffle",
            "AdamW RNG",
            "same parent",
            "paired scenarios",
            "bootstrap",
        ],
        scenarios=n,
        errors=diffs,
        counts=counts,
    )


def group_check(games: list) -> None:
    require([g["arm"] for g in games] == ARMS, "arms")
    for g in games:
        require(all(g[k] == games[0][k] for k in ["spec", "rows", "streams", "rules"]), "pair")
        s = g["spec"]["seat"]
        groups = g["ranking_groups"]
        require(g["win"] == (1 / len(groups[0]) if s in groups[0] else 0), "share")
