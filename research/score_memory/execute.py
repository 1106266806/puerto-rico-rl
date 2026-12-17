"""Inner score workload. Caller must qualify and supervise a separate child window."""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from session import MODES, fetch, parent_map, publish, put, score_read, sha


def order() -> list:
    return [(j, a, t) for j in (1, 2, 3) for t in range(128) for a in ("VZ" if j == 2 else "ZV")]


def apply_batch(
    pool: Any, plans: list, mode: str, j: int, t: int, source: list, land: bool
) -> list:
    import torch
    from game_score import play
    from network import resume, save

    from land_model import optimize
    from land_ops import guard, pack, require, unpack

    key = f"train/{j}/{mode}/{t + 1:03}"
    prior = fetch(key)
    if prior:
        require(
            prior["plans"] == plans
            and prior["parent"] == source
            and sha(score_read(prior["model"][0])) == prior["model"][1],
            "cursor",
        )
        return prior["model"]
    guard(True)
    raw = score_read(source[0])
    require(sha(raw) == source[1], "weights")
    c = unpack(raw)
    net, opt = resume(c, land, mode, j, t)
    samples = list(
        pool.map(play, [(p, mode, (tuple(source),), True, False) for p in plans], timeout=340)
    )
    games = [g for g, _ in samples]
    require(
        [g["spec"] for g in games] == plans and all(g["replay_verified"] for g in games), "batch"
    )
    guard()
    require(torch.cuda.mem_get_info()[0] > 1.5 * 2**30, "VRAM")
    report = optimize(net, opt, [unpack(x) for _, x in samples], plans[0]["shuffle"])
    require(report["steps"] == 2 * math.ceil(report["n"] / 128), "steps")
    new = pack(save(net, opt, c, report, mode, source[1], plans[0]["shuffle"]))
    path = "models/" + sha(new) + ".pt"
    dest = [path, put(path, new)]
    publish(key, dict(plans=plans, model=dest, parent=source, games=games, report=report))
    return dest


def study() -> None:
    import torch
    from game_score import init, play

    from land_ops import HARD, STOP, encode, guard, read, require

    proof = json.loads(score_read("qualified.json"))
    lock = parent_map()
    require(
        proof["window"] == sha(score_read("parent.json"))
        and proof["recovery"]
        and proof["native"]
        and proof["self_review"]
        and proof["engineering"] <= 196,
        "qualification",
    )
    require(
        lock["stop"] == STOP
        and lock["hard"] == HARD
        and lock["review"] == sha(read("analysis/complete.json")),
        "window",
    )
    raw = score_read("schedule.json")
    require(sha(raw) == lock["plan"], "schedule")
    plans = json.loads(raw)
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(0.30)
    models = {a: list(lock["members"]) for a in MODES}
    with ProcessPoolExecutor(proof["workers"], initializer=init) as pool:
        for j, a, t in order():
            models[a][j - 1] = apply_batch(
                pool,
                plans[f"TRAIN{j}"][16 * t : 16 * t + 16],
                a,
                j,
                t,
                models[a][j - 1],
                lock["parent"] == "B",
            )
        put("locked.json", encode(models))
        for b in ["DEV", *"ABCD", "HELD", "E6"]:
            for k in range(0, len(plans[b]), 8):
                guard(True)
                tasks = {}
                for p in plans[b][k : k + 8]:
                    for a in MODES:
                        key = f"eval/{b}/{p['index']:04}/{a}"
                        if not fetch(key):
                            tasks[key] = pool.submit(
                                play, (p, a, tuple(map(tuple, models[a])), False, False)
                            )
                for key, f in tasks.items():
                    publish(key, f.result(timeout=340)[0])
                for p in plans[b][k : k + 8]:
                    group = [fetch(f"eval/{b}/{p['index']:04}/{a}") for a in MODES]
                    for a, g in zip(MODES, group, strict=True):
                        require(
                            g["spec"] == p
                            and g["arm"] == a
                            and g["weights"] == models[a]
                            and g["rows"] == group[0]["rows"]
                            and g["streams"] == group[0]["streams"]
                            and g["replay_verified"],
                            "paired",
                        )
            put(f"complete/{b}.json", encode(dict(groups=len(plans[b]))))
