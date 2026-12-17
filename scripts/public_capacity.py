"""Preproduction concurrency revision, q01 scientific qualification unchanged."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import psutil

import land_ops as o
import land_run as runner
from land_ops import DIRS, encode, git, guard, native, pair, read, require, sha

N = 7


def qualify(rev: str) -> None:
    from concurrent.futures import ProcessPoolExecutor

    import land_train as t
    from land_review import equal

    data = t.start()
    root = "engineering/" + rev
    with ProcessPoolExecutor(N, initializer=t.game.init) as pool:
        for j, a in [(1, "A"), (3, "B")]:
            plans = [o.case(data["parts"], "PROBETRAIN", j, "ALL", i) for i in range(16)]
            seed = int(o.seed("PROBETRAIN", j, "ALL", 0, "shuffle")[:15], 16)
            result, _ = t.batch(pool, rev, root, j, a, 0, plans, seed, True)
            old = o.fetch(f"engineering/q01/continuous/{j}/{a}/001")
            equal(old["report"], result["report"])
            equal(o.unpack(read(old["model"][0])), o.unpack(read(result["model"][0])))
            for x, y in zip(old["games"], result["games"], strict=True):
                equal(
                    {k: v for k, v in x.items() if k not in ("worker", "seconds")},
                    {k: v for k, v in y.items() if k not in ("worker", "seconds")},
                )
            require(len({g["worker"] for g in result["games"]}) == N, "workers")
            print("matched", j, a, flush=True)
    pair(root + "/pass.json", encode(dict(count=32, workers=N, matched=True)))


def launch(mode: str, rev: str) -> None:
    require(mode in ("capacity", "task") and rev.isalnum() and Path.cwd() == o.ROOT, "mode")
    guard(True)
    with native.exclusive(DIRS[0] / "controller.lock"):
        root = DIRS[0] / "ops" / rev
        require(not root.exists(), "revision")
        original = runner.check_exit("q01")
        prod = mode == "task"
        plan = runner.recovery(rev, prod)
        require(
            plan["protected_files"] == json.loads(read("ops/q01/plan.json"))["protected_files"],
            "inherited gate",
        )
        require(
            json.loads(read("review.json"))["identity"]
            == sha(read("engineering/q01/identity.json"))
            and json.loads(read("engineering/q01/pass.json"))["training"] == 144
            and json.loads(read("engineering/q01/faults.json"))["timeout"],
            "self review",
        )
        o.prepare()
        digest = sha(Path(__file__).read_bytes())
        if prod:
            floor = runner.check_exit("capacity01")
            prior = json.loads(read("ops/capacity01/freeze.json"))
            require(
                prior["revision"] == digest
                and json.loads(read("engineering/capacity01/pass.json"))
                == dict(count=32, workers=N, matched=True),
                "capacity",
            )
            path = "scripts/public_capacity.py"
            require(git("hash-object", path) == git("rev-parse", "HEAD:" + path), "commit")
        else:
            floor = 9.0
            used = sum(
                json.loads(p.read_bytes())["games"]
                for p in (DIRS[0] / "engineering").glob("*/reserved.json")
            )
            require(used + 32 <= 256, "cap")
            pair(f"engineering/{rev}/reserved.json", encode(dict(games=32)))
        free = psutil.virtual_memory().available / 2**30
        require(free >= floor, "RAM")
        pair(
            f"ops/{rev}/freeze.json",
            encode(
                dict(
                    mode=mode,
                    workers=N,
                    revision=digest,
                    prior="q01",
                    prior_floor=original,
                    reason="available RAM below eight-worker threshold",
                    floor=floor,
                    available=free,
                    window=sha(read("window.json")),
                    inputs=sha(read("inputs.json")),
                    plan=sha(read(f"ops/{rev}/plan.json")),
                    commit=plan["baseline_commit"],
                )
            ),
        )
        try:
            code = native.supervise(
                [sys.executable, "-u", __file__, "observer", rev, mode],
                root / "observer",
                o.HARD,
                36000,
            )
        finally:
            for p in root.rglob("*"):
                if p.is_file():
                    pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    role, revision = sys.argv[1:3]
    if role == "launch":
        launch(*sys.argv[2:])
    elif role == "observer":
        sys.exit(
            native.supervise(
                [sys.executable, "-u", __file__, sys.argv[3], revision],
                DIRS[0] / "ops" / revision / "driver",
                o.DRAIN,
                36000,
                True,
            )
        )
    else:
        with native.exclusive(DIRS[0] / "science.lock"):
            o.WORKERS = N
            if role == "capacity":
                runner.fault_test(revision)
                qualify(revision)
            else:
                require(role == "task", "role")
                from land_train import study

                study(revision)
