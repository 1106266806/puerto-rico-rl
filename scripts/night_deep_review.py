"""Independent post-study checks. No game choices feed back into any policy."""

from __future__ import annotations

import gzip
import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from n09_random_evolver_audit import strategy
from night40_review import replay
from r40_ops import (
    DIRS,
    DISPATCH,
    DRAIN,
    HARD,
    encode,
    exclusive,
    guard,
    lease_lock,
    now,
    pair,
    read,
    supervise,
)
from r40_plan import ELITE, require, sha


def fetch(name: str) -> dict:
    ref = json.loads(read(name + ".ref"))
    raw = read("objects/" + ref["sha"] + ".gz")
    require(sha(raw) == ref["sha"] and ref["at"] < ref["end"], "object")
    return json.loads(gzip.decompress(raw))


def bootstrap() -> None:
    import numpy as np

    result = json.loads(read("Rep/result.json"))
    plan = json.loads(read("Rep/plan02.json"))
    rng = np.random.default_rng(2026121704)
    draws: Any = np.zeros((20000, 2), dtype=np.int64)
    for j, c in enumerate("ABCD"):
        guard(240)
        rows = []
        for i, p in enumerate(plan[c]):
            a, b = [fetch(f"Rep/study/{c}/{k}/{i:04}") for k in ("N", "Elite")]
            require(
                a["spec"] == b["spec"] == p
                and a["streams"] == b["streams"]
                and p["seat"] == i % 4
                and a["rows"]
                == b["rows"]
                == {str(s): strategy(p["namespace"], s) for s in range(4) if s != i % 4},
                "match",
            )
            rows.append(
                [
                    12 // len(g["ranking_groups"][0]) if i % 4 in g["ranking_groups"][0] else 0
                    for g in (a, b)
                ]
            )
        for k, name in enumerate(("N", "Elite")):
            require(sum(x[k] for x in rows) == result["batches"][j][name]["units"], "share")
        for s in range(4):
            v = np.asarray(rows[s::4])
            idx = rng.integers(128, size=(20000, 128))
            for k in (0, 1):
                draws[:, k] += v[idx, k].sum(1)
    for key, data in (("ci", draws[:, 0] - draws[:, 1]), ("share_ci", draws[:, 0])):
        require(
            np.allclose(
                np.quantile(data / (2048 * 12), [0.025, 0.975]), result[key], rtol=0, atol=1e-12
            ),
            "paired interval",
        )
    print("Replication counts and intervals verified", flush=True)
    named = {}
    for r in (6, 1973, 1996, 1910):
        for kind, n in (("full", 256), ("direct", 384)):
            guard(240)
            label = kind + str(r)
            cases: Counter = Counter()
            points = 0.0
            for i, p in enumerate(plan[label]):
                g = fetch(f"Rep/study/{label}/{i:04}")
                require(p == g["spec"], "plan")
                seat = i % 4
                target = p["target"]
                for s in range(4):
                    if s == seat:
                        continue
                    row = r if kind == "full" or s == target else strategy(p["namespace"], s)
                    require(g["rows"][str(s)] == row, "named assignment")
                cases[(seat, target)] += 1
                t = g["ranking_groups"]
                if target is None:
                    points += int(seat in t[0]) / len(t[0])
                else:
                    order = {a: j for j, group in enumerate(t) for a in group}
                    points += (
                        1
                        if order[seat] < order[target]
                        else 0.5
                        if order[seat] == order[target]
                        else 0
                    )
            require(
                len(cases) == (4 if kind == "full" else 12) and len(set(cases.values())) == 1,
                "seats",
            )
            named[label] = json.loads(read("Rep/" + label + ".json"))
            require(abs(named[label]["metric"] - points / n) < 1e-12, "named metric")
    pair("Rep/verified.json", encode(dict(named=named, paired=result)))
    print("Named seats and outcomes verified", flush=True)


bundle: Any = None


def init() -> None:
    global bundle
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    folder = DIRS[1] / "N_research"
    sys.path.insert(0, str(folder))
    import night_ensemble

    require(Path(night_ensemble.__file__).samefile(folder / "night_ensemble.py"), "bundle")
    bundle = night_ensemble.NightEnsemble(folder)


def recover(g: dict, net: Any) -> tuple:
    import torch

    from full_evolver_policy import encode as features
    from full_evolver_policy import legal_ids, micro_ids
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv
    from sprint_features import augment

    class Env(PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    env = Env()
    p = g["spec"]
    env.reset(seed=p["seed"])
    gen = torch.Generator().manual_seed(p["sampling_seed"])
    trace = []
    choices = 0
    with torch.inference_mode():
        for raw in g["actions"]:
            a = action_from_dict(raw)
            env.action_mask()
            for action_id in micro_ids(env._micro, a):
                if env.agent_selection == p["seat"]:
                    mask = env.action_mask()
                    ids = legal_ids(mask)
                    move = ids[0]
                    if len(ids) > 1:
                        choices += 1
                        if net is None:
                            move = bundle.act_env(env)
                        else:
                            data = augment(
                                env.state,
                                env._micro,
                                mask,
                                ids,
                                features(env.state, env._micro, mask, ids),
                            )
                            logits, _ = net(*[torch.from_numpy(x[None]) for x in data])
                            move = ids[
                                int(torch.multinomial(logits.softmax(1), 1, generator=gen).item())
                            ]
                    require(move == action_id, "policy mismatch")
                    trace.append(move)
                env.step(action_id)
            require(env._last_action == a, "engine")
    require(
        trace == g["focal_ids"] and env.terminated and state_hash(env.state) == g["state_hash"],
        "replay",
    )
    if net is not None:
        require(choices == g["choices"], "online count")
    return len(trace), choices


def verify(arg: tuple) -> dict:
    from full_evolver_policy import Policy
    from r40_session import unpack

    label, start, width = arg
    net = None
    if label.startswith(("science/", "FCT/study/L")) and label[-1].isdigit():
        step = fetch(f"{label}/step{start:03}")
        parent = step["parent"]
        raw = read("inputs/elite.pt" if parent == ELITE else f"models/{parent}.pt")
        require(sha(raw) == parent, "prefix")
        net = Policy().eval()
        net.load_state_dict(unpack(raw)["model"], strict=True)
        games = step["games"]
        require(all(g["weights"] == parent for g in games), "sampling model")
    else:
        games = [fetch(f"{label}/{i:04}") for i in range(start, start + width)]
    counts = []
    for g in games:
        guard()
        if label.endswith("/Elite"):
            replay(g, False)
            counts.append((0, 0))
        else:
            counts.append(recover(g, net))
    return dict(
        label=label,
        start=start,
        n=len(games),
        actions=sum(v[0] for v in counts),
        choices=sum(v[1] for v in counts),
        terminal=sha(encode([g["state_hash"] for g in games])),
    )


def run(rev: str) -> None:
    import psutil

    with exclusive(DIRS[0] / "science.lock"):
        guard(240)
        require(json.loads(read("ops/repprod01/observer/closed.json"))["empty"], "active")
        require(psutil.virtual_memory().available > 15.25 * 2**30, "RAM")
        bootstrap()
        jobs: list[tuple] = []
        for prefix, names in (("Rep/study", ["N", "Elite"]), ("FCT/study", ["N"])):
            for name in names:
                for c in "ABCD":
                    jobs.extend((f"{prefix}/{c}/{name}", i, 8) for i in range(0, 512, 8))
        for r in (6, 1973, 1996, 1910):
            for kind, n in (("full", 256), ("direct", 384)):
                jobs.extend((f"Rep/study/{kind}{r}", i, 8) for i in range(0, n, 8))
        for prefix in ("FCT/study/L", "science/C", "science/A"):
            for r in (1, 2, 3):
                jobs.extend((prefix + str(r), j, 16) for j in range(1, 129))
        folder = DIRS[0] / "ops" / rev
        total = 0
        with ProcessPoolExecutor(8, initializer=init) as pool:
            for i in range(0, len(jobs), 8):
                if now() >= DISPATCH:
                    break
                guard(240)
                path = f"review/deep/{i:04}.json"
                if (DIRS[0] / path).exists():
                    data = json.loads(read(path))
                else:
                    tmp = folder / "next.tmp"
                    tmp.write_bytes(encode(dict(end=now() + 240)))
                    with lease_lock(folder):
                        os.replace(tmp, folder / "lease.json")
                    data = list(pool.map(verify, jobs[i : i + 8], timeout=235))
                    pair(path, encode(data))
                total += sum(v["n"] for v in data)
                if i % 64 == 0:
                    print(i, len(jobs), total, data[-1]["label"], flush=True)
        print("reviewed", total, flush=True)


def main() -> None:
    from r40_ops import ORIGIN

    phase, rev = sys.argv[1:3]
    folder = DIRS[0] / "ops" / rev
    if phase == "work":
        run(rev)
        return
    if phase == "observer":
        sys.exit(
            supervise(
                [sys.executable, "-u", __file__, "work", rev], folder / "driver", DRAIN, 7200, True
            )
        )
    require(phase == "review" and rev.startswith("deep") and rev.isalnum(), "mode")
    os.environ.update(
        R40_ORIGIN=str(ORIGIN),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    with exclusive(DIRS[0] / "controller.lock"):
        code = supervise(
            [sys.executable, "-u", __file__, "observer", rev], folder / "observer", HARD, 7210
        )
        for path in folder.rglob("*"):
            if path.is_file():
                pair(path.relative_to(DIRS[0]).as_posix(), path.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    main()
