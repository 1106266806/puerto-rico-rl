"""Audit actual Evolver decisions from recorded public histories, without a new rollout."""

from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor

import r40_game as rg
from n09_random_evolver_audit import strategy
from night_deep_review import fetch
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.env import PuertoRicoEnv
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
from r40_plan import ASSETS, require


class ReplayEnv(PuertoRicoEnv):
    def _metadata(self) -> dict:
        return {}


def inspect_one(key: str) -> dict:
    from full_evolver_policy import micro_ids

    g = fetch(key)
    plan = g["spec"]
    seat = plan["seat"]
    ns = plan["namespace"]
    other = tuple(j for j in range(4) if j != seat)
    pool = rg.ui.EvolverPolicyState(ASSETS, other, ns)
    env = ReplayEnv()
    env.reset(seed=plan["seed"])
    _, adapter = rg.loader._load_modules(ASSETS.resolve())
    for j in other:
        seed = rg.ui._policy_seed(ns, j)
        require(g["streams"][str(j)] == seed, "stream")
        if plan["lineup"] is None:
            require(g["rows"][str(j)] == strategy(ns, j), "natural row")
        else:
            row = plan["lineup"][(j - seat) % 4 - 1]
            require(g["rows"][str(j)] == row, "assigned row")
            bot = adapter.EvolverPolicy(ASSETS / "model", seed=seed, row=row)
            for _ in range(4):
                bot.engine.rnd()
            rg.loader._attach_transport_compatibility(bot, adapter.GOODS)
            pool._policies[j] = bot
    n = 0
    for raw in g["actions"]:
        a = action_from_dict(raw)
        env.action_mask()
        for move in micro_ids(env._micro, a):
            observed = pool.apply(rg.ui.make_frame(env, other))
            if env.agent_selection != seat:
                require(observed == move, f"opponent move {key} at {n}")
                n += 1
            else:
                require(observed is None, "opponent visibility")
            env.step(move)
        require(env._last_action == a, "semantic action")
    require(
        env.terminated and state_hash(env.state) == g["state_hash"] and n == g["expert_actions"],
        "terminal",
    )
    return dict(key=key, n=n, terminal=g["state_hash"])


def order() -> list:
    # Rotate through every row and seat, then cover all random paired arms.
    tasks = []
    for i in range(0, 256, 4):
        for r in (6, 1973, 1996, 1910):
            for j in range(4):
                tasks.append(f"Rep/study/full{r}/{i + j:04}")
    for i in range(512):
        for b in "ABCD":
            for name in ("N", "Elite"):
                tasks.append(f"Rep/study/{b}/{name}/{i:04}")
        if i < 384:
            for r in (6, 1973, 1996, 1910):
                tasks.append(f"Rep/study/direct{r}/{i:04}")
    require(len(tasks) == len(set(tasks)) == 6656, "coverage")
    return tasks


def run(rev: str) -> None:
    import json

    import psutil

    with exclusive(DIRS[0] / "science.lock"):
        require(json.loads(read("ops/deep01/observer/closed.json"))["empty"], "review active")
        require(psutil.virtual_memory().available >= 15.25 * 2**30, "peak reserve")
        tasks = order()
        folder = DIRS[0] / "ops" / rev
        pair("review/opponents/order.json", encode(tasks))
        with ProcessPoolExecutor(8, initializer=rg.init) as pool:
            for i in range(0, len(tasks), 8):
                if now() >= DISPATCH:
                    break
                guard(240)
                path = f"review/opponents/{i:04}.json"
                if (DIRS[0] / path).exists():
                    require(
                        [v["key"] for v in json.loads(read(path))] == tasks[i : i + 8], "resume"
                    )
                    continue
                tmp = folder / "next.tmp"
                tmp.write_bytes(encode(dict(end=now() + 240)))
                with lease_lock(folder):
                    os.replace(tmp, folder / "lease.json")
                data = list(pool.map(inspect_one, tasks[i : i + 8], timeout=235))
                pair(path, encode(data))
                if i % 64 == 0:
                    print(i + 8, len(tasks), data[-1]["key"], flush=True)
        print("closed", now(), flush=True)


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
    require(phase == "review" and rev.startswith("rival") and rev.isalnum(), "mode")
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
