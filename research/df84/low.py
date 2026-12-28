"""Requalify a resource-recovery tier using the frozen continuous F2 reference."""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import psutil
from memory import GIB, startup_bytes

from land_ops import (
    DIRS,
    HARD,
    WORKERS,
    encode,
    fetch,
    guard,
    native,
    now,
    pair,
    read,
    require,
    sha,
    unpack,
)


def slots(rev: str) -> dict:
    return {
        f"engineering/repairs/{rev}/2/F2/002/{i:04}": ("train", "R2PROBETRAIN2", i, "F2")
        for i in range(16, 32)
    }


def init(rev: str) -> None:
    import actor
    import budget

    budget.SLOTS.update(slots(rev))
    actor.init()


def run(rev: str) -> None:
    import budget
    import loop

    from land_review import equal

    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with native.exclusive(DIRS[0] / "science.lock"):
        loop.start()
        budget.SLOTS.update(slots(rev))
        before = fetch("engineering/qualification/continuous/2/F2/001")
        target = fetch("engineering/qualification/continuous/2/F2/002")
        require(target["parent"] == before["model"][1], "reference")
        with ProcessPoolExecutor(WORKERS, initializer=init, initargs=(rev,)) as pool:
            fresh, _ = loop.batch(
                pool,
                rev,
                "engineering/repairs/" + rev,
                2,
                "F2",
                1,
                target["plans"],
                target["shuffle"],
                True,
                tuple(before["model"]),
            )
            for a, b in zip(target["games"], fresh["games"], strict=True):
                equal(
                    {k: v for k, v in a.items() if k not in ("worker", "seconds")},
                    {k: v for k, v in b.items() if k not in ("worker", "seconds")},
                )
            equal(target["report"], fresh["report"])
            equal(unpack(read(target["model"][0])), unpack(read(fresh["model"][0])))
            for k in slots(rev):
                budget.verified(k)
            pair(
                f"engineering/repairs/{rev}/equal.json",
                encode(dict(model=fresh["model"], verified=16, workers=WORKERS)),
            )


def launch(rev: str) -> None:
    guard(True)
    require(WORKERS in (1, 3, 7) and rev.isalnum(), "tier")
    with native.exclusive(DIRS[0] / "controller.lock"):
        root = DIRS[0] / "engineering/repairs"
        used = len(list(root.glob("*/registration.json"))) * 16
        require(used + 16 <= 160 and not (root / rev).exists(), "repair cap")
        require(json.loads(read("recovery/p03-diagnosis.json"))["confirmed"] == 2889, "cause")
        est = {3: 6 * GIB, 1: 5 * GIB, 7: 8195346432}[WORKERS]
        floor = startup_bytes(est, workers=WORKERS)
        samples = []
        for i in range(11):
            samples.append(psutil.virtual_memory().available)
            require(samples[-1] >= floor, "insufficient")
            if i < 10:
                time.sleep(1)
        pair(
            f"engineering/repairs/{rev}/registration.json",
            encode(
                dict(
                    cause="p03 RAM protection F2 member 2 batch 74",
                    evidence=sha(read("ops/p03/observer/stderr.log")),
                    original=sha(read("ops/p03/driver/closed.json")),
                    diff=sha(open(__file__, "rb").read()),
                    reference="q01 continuous F2/2/002",
                    change="reduced process count on cold restart",
                    reserved=list(slots(rev)),
                    workers=WORKERS,
                    remaining=160 - used - 16,
                    prior=1394,
                    samples=samples,
                    at=now(),
                )
            ),
        )
        f = root / rev / "job"
        code = native.supervise([sys.executable, __file__, "run", rev], f, HARD, 410)
        for p in f.iterdir():
            pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
        stats = json.loads(read(f"engineering/repairs/{rev}/job/closed.json"))
        print(
            code, stats["empty"], stats["peak"], stats["min_free"], stats["launch_gib"], flush=True
        )
        require(
            code == 0
            and stats["empty"]
            and json.loads(read(f"engineering/repairs/{rev}/equal.json"))["verified"] == 16,
            "qualification",
        )


if __name__ == "__main__":
    (launch if sys.argv[1] == "launch" else run)(sys.argv[2])
