"""R40 single controller."""

import os
import sys
import time
from pathlib import Path
from typing import Any

import r40_game as rg
from r40_ops import DIRS, encode, guard, now, pair, read
from r40_plan import ASSETS, BASE, ELITE, ROOTS, RUN, WINDOW, require, schedule, sha


def warm(i: int) -> int:
    from sprint_inference import SprintPolicy

    net = SprintPolicy(ROOTS[1] / BASE, ELITE)
    require(net.enhanced, "features")
    plans = schedule()["plans"]["probe"]
    for p in plans:
        rg.opponents(p, tuple(j for j in range(4) if j != p["seat"]))
    time.sleep(3)
    return os.getpid()


def measure() -> None:
    import torch

    from sprint_features import VERSION
    from sprint_inference import SprintPolicy

    guard(480)
    require(torch.cuda.mem_get_info()[0] >= 2 * 2**30, "GPU")
    net = SprintPolicy(ROOTS[1] / BASE, ELITE)
    require(net.enhanced and torch.count_nonzero(net.net.value.weight) == 0, "value")
    model = net.net.requires_grad_(True).cuda()
    opt = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)
    for p in model.parameters():
        p.grad = torch.zeros_like(p)
    opt.step()
    torch.cuda.synchronize()
    print(VERSION, torch.cuda.mem_get_info(), flush=True)
    if sys.argv[2] != "m01":
        from concurrent.futures import ProcessPoolExecutor

        import psutil

        require(psutil.virtual_memory().available > (6 + 1.75 * 8) * 2**30, "projected peak")
        with ProcessPoolExecutor(8, initializer=rg.init) as pool:
            print("workers", list(pool.map(warm, range(8))), flush=True)
        return
    rg.init()
    from sprint_extra import TABLES

    require(TABLES["T_S"] == ("Strategic",) * 3, "reference")
    plans = schedule()
    for p in plans["plans"]["probe"]:
        others = tuple(i for i in range(4) if i != p["seat"])
        rg.opponents(p, others)
    print("verified model and opponent init", flush=True)
    time.sleep(1)


def prepare() -> dict:

    import psutil
    import torch

    from r40_plan import UX
    from scripts.night_recovery import digest
    from sprint_inference import SprintPolicy

    guard(480)
    require(psutil.virtual_memory().available >= 15 * 2**30, "launch RAM")
    require(torch.cuda.mem_get_info()[0] >= 2 * 2**30, "GPU admission")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(0.30)
    require(not (ROOTS[0] / BASE).samefile(ROOTS[1] / BASE), "linked Elite")
    for r in ROOTS:
        require(digest(r / BASE) == ELITE and (r / BASE).stat().st_size == 765475, "Elite")
    pair("inputs/elite.pt", (ROOTS[0] / BASE).read_bytes())
    net = SprintPolicy(DIRS[1] / "inputs/elite.pt", ELITE)
    require(
        net.enhanced
        and sum(p.numel() for p in net.net.parameters()) == 186562
        and torch.count_nonzero(net.net.value.weight) == 0,
        "origin",
    )
    files = {}
    for p in ASSETS.rglob("*"):
        if p.is_file():
            files[p.relative_to(ASSETS).as_posix()] = pair(
                "inputs/assets/" + p.relative_to(ASSETS).as_posix(), p.read_bytes()
            )
    for m in ("assets", "policy"):
        p = UX / "src/puerto_rico/server" / ("battle_evolver_" + m + ".py")
        files[p.name] = pair("inputs/" + p.name, p.read_bytes())
    for p in [
        Path("src/puerto_rico/bots/expert_pool/assets.py"),
        Path("scripts/sprint_features.py"),
        Path("scripts/full_evolver_policy.py"),
        Path("scripts/sprint_inference.py"),
        Path("docs/evolver-random40-night-handoff.md"),
        *Path("reports").glob("report305*"),
    ]:
        files[p.name] = pair("inputs/" + p.name, p.read_bytes())
    plans = schedule()
    manifest = dict(
        protocol=RUN,
        window=WINDOW,
        files=files,
        elite=ELITE,
        plan=pair("inputs/schedule.json", encode(plans)),
        branch="codex/next-generation-ai",
        bootstrap=2026121701,
        threads=1,
        workers=8,
        chat="01a27f4c-45ff-7100-a7d7-29a7d0c39a04",
        automation="530a1967-5d54-43cd-998b-dc34d715345a",
    )
    pair("inputs/manifest.json", encode(manifest))
    require(sha(read("inputs/schedule.json")) == manifest["plan"], "schedule")
    return plans


def equivalent(a: Any, b: Any) -> None:
    import torch

    if isinstance(a, torch.Tensor):
        require(torch.equal(a, b), "tensor mismatch")
    elif isinstance(a, dict):
        require(a.keys() == b.keys(), "keys")
        for k, v in a.items():
            equivalent(v, b[k])
    elif isinstance(a, (list, tuple)):
        for x, y in zip(a, b, strict=True):
            equivalent(x, y)
    else:
        require(a == b, "restore mismatch")


def qualify(s: Any) -> None:
    import torch

    from r40_audit import check
    from r40_session import load, unpack
    from r40_stats import confirm

    plans = s.plan["plans"]
    base = ("inputs/elite.pt", ELITE)
    s.evaluate("probe", plans["probe"], base)
    s.evaluate("strategic", [dict(p, opponents=["Strategic"] * 3) for p in plans["mock"][:4]], base)
    for i in range(8):
        g = load(s.prefix + f"/probe/{i:04}")
        require(check(g, base)["steps"] > 0, "hidden")
    for i, label in enumerate(("warm", "bonus"), 4):
        _, a = s.train(label, plans[label], i, i == 5)
        _, b = s.train(label + "_cold", plans[label], i, i == 5, True)
        x, y = [unpack(read(p[0])) for p in (a, b)]
        equivalent(x, y)
        equivalent(
            load(s.prefix + "/" + label + "/step002")["games"],
            load(s.prefix + "/" + label + "_cold/step002")["games"],
        )
        equivalent(
            load(s.prefix + "/" + label + "/step002")["report"],
            load(s.prefix + "/" + label + "_cold/step002")["report"],
        )
        print("cold verified", label, flush=True)
    for name in ["mock1", "mock2"]:
        s.evaluate(name, plans["mock"], base, True)
    groups = [
        [load(s.prefix + f"/{name}/{i:04}") for i in range(8)] * 64 for name in ("mock1", "mock2")
    ]
    require(confirm([groups] * 4)["ci"] == [0, 0], "mock paired")
    require(s.count == 124, "qualification count")
    pair(
        s.prefix + "/verified.json",
        encode(dict(count=s.count, device=torch.cuda.get_device_name(), time=now())),
    )
    print("QUALIFIED", s.count, flush=True)


def execute(mode: str, rev: str) -> None:
    from concurrent.futures import ProcessPoolExecutor

    from r40_freeze import freeze
    from r40_session import Session

    if mode == "production":
        freeze(rev)
    plans = prepare()
    with ProcessPoolExecutor(8, initializer=rg.init) as pool:
        if mode == "qualify":
            qualify(Session(pool, rev, "engineering/" + rev, plans))
        else:
            from r40_science import run

            require(mode == "production", "mode")
            run(Session(pool, rev, "science", plans))


if __name__ == "__main__":
    mode, rev = sys.argv[1:3]
    if mode == "measure":
        measure()
    else:
        execute(mode, rev)
