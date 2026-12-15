"""Collect new whole-table demonstrations, one CPU simulation owner per table."""

import argparse
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_core as core
import sprint_experts as experts
from n09_random_evolver import require
from n09_random_evolver_audit import strategy
from sprint_core import store

FILES = ["scripts/sprint_data.py", "scripts/sprint_experts.py"]


def unit(plan: dict) -> dict:
    core.guard(seconds=45)
    return experts.play(plan)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "worker count")
    core.setup()
    start = time.monotonic()
    schedule = core.schedule()
    core.freeze(
        "data", FILES, dict(ui=core.pilot.UX_COMMIT, assets=experts.init(), schedule=schedule)
    )
    plans = schedule["experts"]
    hashes = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=experts.init) as pool:
        for j in range(0, len(plans), args.workers * 2):
            core.guard(seconds=60)
            work = []
            for plan in plans[j : j + args.workers * 2]:
                path = f"experts/{plan['index']:04d}"
                game = store.record(path)
                work.append((plan, path, game, None if game else pool.submit(unit, plan)))
            for plan, path, game, future in work:
                if game is None:
                    game = store.record(path, future.result(timeout=265))
                expected = {str(i): strategy(plan["namespace"], i) for i in range(4)}
                require(
                    game["replay_verified"] and game["spec"] == plan and game["rows"] == expected,
                    "source mismatch",
                )
                hashes.append(game["state_hash"])
            print(
                "expert games",
                len(hashes),
                "seconds",
                round(time.monotonic() - start, 1),
                flush=True,
            )
    require(len(set(hashes)) == len(plans), "repeated terminal state")
    store.record("experts/done", dict(states=hashes))


if __name__ == "__main__":
    main()
