"""Post-lock ablation family, reusing the identical test tables and baseline receipts."""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_analysis as analysis
import sprint_core as core
import sprint_eval as ev
import sprint_play as play
import sprint_stats as stats
from full_evolver_audit import audit
from n09_random_evolver import require
from sprint_core import store

FILES = analysis.FILES + [
    "scripts/sprint_followup.py",
    "scripts/sprint_crosscheck.py",
    "prompts/prompt239_LOCKED_METHOD_ABLATIONS.md",
]
GROUP = ["Plain", "Public", "Repeat", "Elite", "P64", "P256", "Pair", "Distill"]
PAIRS = [("Plain", "B"), ("Public", "Plain"), ("Repeat", "Public"), ("Elite", "Public")] + [
    (a, "Elite") for a in GROUP[4:]
]


def task(item: tuple) -> dict:
    plan, spec = item
    arm = spec["arm"]
    name = f"ablate/{arm}/{plan['index']:04d}"
    game = store.record(name)
    if game is None:
        game = json.loads(json.dumps(play.evaluate(item), allow_nan=False))
    ev.check(game, plan, spec)
    if spec["sha"] not in play._models:
        play._models[spec["sha"]] = play.model_for(spec)
    with play.features(spec["features"]):
        result = audit(game, plan, spec["sha"], arm, {arm: play._models[spec["sha"]]})
    require(result["hash"] == game["state_hash"], "hash")
    game["counts"] = result["counts"]
    return game


def compact(game: dict) -> dict:
    return {
        name: game[name]
        for name in (
            "spec",
            "arm",
            "weights",
            "scores",
            "rank",
            "win",
            "ranking_groups",
            "state_hash",
            "counts",
            "rows",
            "replay_verified",
        )
    }


def validate(games: list, spec: dict, plans: list) -> None:
    require(len(games) == len(plans) == 256, "unbalanced")
    require(
        [p["index"] for p in plans] == list(range(256))
        and all(len({p[key] for p in plans}) == 256 for key in ("seed", "namespace")),
        "repeated trial",
    )
    for g, p in zip(games, plans, strict=True):
        ev.check(g, p, spec)


def run() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--workers", type=int, default=8)
    n = args.parse_args().workers
    require(n in range(1, 13), "worker count")
    core.setup()
    core.guard(seconds=60)
    start = time.monotonic()
    lock = store.record("selection")
    require(lock and store.record("result"), "primary results first")
    require(store.record("screen")["winner"]["arm"] == "Elite", "pre-registered parent")
    chosen = lock["winner"]["arm"]
    require(chosen in GROUP and set(lock["arms"]) == set(GROUP + ["B"]), "ablation group")
    schedule = core.schedule()["blind"]
    configs = {name: ev.identity(name, "dev") for name in ["B"] + GROUP}
    require(configs == lock["policies"], "locked weights")
    core.freeze(
        "ablation", FILES, dict(policies=configs, chosen=chosen, schedule=schedule, contrasts=PAIRS)
    )
    cases = [dict(spec=p) for p in schedule]
    with ProcessPoolExecutor(max_workers=n, initializer=play.init) as pool:
        for arm, spec in configs.items():
            root = f"ablate/{arm}"
            saved = store.record(root + "/done")
            if arm in ("B", chosen):
                original = "B" if arm == "B" else "S"
                earlier = store.record(f"audit/blind/{original}")
                require(dict(earlier["policy"], arm=arm) == spec, "reused identity")
                games = [dict(compact(g), arm=arm) for g in earlier["games"]]
            elif saved:
                games = []
                for p in schedule:
                    g = store.record(f"{root}/{p['index']:04d}")
                    games.append(compact(g))
                require(games == saved["games"], "resumed receipt")
            else:
                games = []
                for j in range(0, len(schedule), 3 * n):
                    core.guard(seconds=65)
                    batch = schedule[j : j + 3 * n]
                    for p, g in zip(
                        batch, pool.map(task, [(p, spec) for p in batch], timeout=330), strict=True
                    ):
                        ev.check(g, p, spec)
                        games.append(compact(store.record(f"{root}/{p['index']:04d}", g)))
                    print(arm, len(games), "seconds", round(time.monotonic() - start), flush=True)
            validate(games, spec, schedule)
            store.record(
                root + "/done", dict(policy=spec, games=games, reused=arm in ("B", chosen))
            )
            for case, game in zip(cases, games, strict=True):
                case[arm] = game
    require(store.record("selection") == lock, "lock changed")
    results = stats.compare(cases, PAIRS, 20261228)
    store.record(
        "ablate/done", dict(results=results, policies=configs, chosen=chosen, seed=20261228)
    )
    print(
        "ablation verified",
        json.dumps({k: round(v["rank"], 4) for k, v in results["arms"].items()}),
        flush=True,
    )


if __name__ == "__main__":
    run()
