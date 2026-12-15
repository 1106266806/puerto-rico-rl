"""Locked policy vs a fourth randomly sampled Evolver in 1024 independent scenarios."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_core as core
import sprint_crosscheck as cross
import sprint_eval as ev
import sprint_experts as teachers
import sprint_play as play
import sprint_stats as stats
from full_evolver_audit import audit
from n09_random_evolver import ROOT, require
from n09_random_evolver_audit import strategy
from sprint_core import store

N = 1024
SEED = 20261230
KEY = "teacher_replacement"
PATH = "scripts/sprint_benchmark.py"
FILES = cross.FILES + [
    "scripts/sprint_calibrate.py",
    "scripts/sprint_arena.py",
    "scripts/sprint_preference.py",
    "scripts/sprint_extra.py",
    PATH,
    "prompts/prompt242_RANDOM_TEACHER_REPLACEMENT.md",
]


def plans() -> list:
    import sprint_calibrate as cal

    cases = [core.prev.spec(core.RUN, KEY, i) for i in range(N)]
    old = core.prev.Expanded()
    others = [p for _, _, p in old.sources] + sum(old.plans().values(), [])
    others += sum(core.schedule().values(), []) + sum(cal.arena.extra.plans().values(), [])
    others += cal.arena.plans() + cal.preference.plans() + cal.plans()
    for field in ("seed", "namespace"):
        items = {p[field] for p in cases}
        require(
            len(items) == N and items.isdisjoint(p[field] for p in others), "duplicate " + field
        )
    require([p["seat"] for p in cases] == [i % 4 for i in range(N)], "seat balance")
    return cases


def identity(arm: str) -> dict:
    if arm == "E":
        return dict(arm=arm, sha=core.pilot.receipt(store.ROOTS, "manifest")["assets"])
    require(arm == "S", "unexpected arm")
    return ev.identity("S", "blind")


def check(game: dict, plan: dict, policy: dict) -> None:
    ev.check(game, plan, policy)
    stats._check_game(game, policy["arm"], plan, game["rows"])
    require(
        game["replacement_row"] == strategy(plan["namespace"], plan["seat"]), "removed teacher row"
    )


def task(item: tuple) -> dict:
    core.guard(seconds=60)
    p, policy = item
    arm = policy["arm"]
    name = f"{KEY}/{arm}/{p['index']:04d}"
    game = store.record(name)
    if game is None:
        if arm == "E":
            game = teachers.play(p)
            require(
                game["rows"].pop(str(p["seat"])) == strategy(p["namespace"], p["seat"]),
                "teacher row",
            )
            game.update(arm=arm, weights=policy["sha"], counts={})
        else:
            game = play.evaluate(item)
        game["replacement_row"] = strategy(p["namespace"], p["seat"])
        game = json.loads(json.dumps(game, allow_nan=False))
    check(game, p, policy)
    if arm == "S":
        if policy["sha"] not in play._models:
            play._models[policy["sha"]] = play.model_for(policy)
        with play.features(policy["features"]):
            data = audit(game, p, policy["sha"], arm, {arm: play._models[policy["sha"]]})
        require(data["hash"] == game["state_hash"], "replay")
        game["counts"] = data["counts"]
    return game


def evaluate(arm: str, workers: int, policies: dict, schedule: list) -> None:
    policy = policies[arm]
    games = []
    start = time.monotonic()
    with ProcessPoolExecutor(
        max_workers=workers, initializer=teachers.init if arm == "E" else play.init
    ) as pool:
        for i in range(0, N, 2 * workers):
            core.guard(seconds=70)
            batch = schedule[i : i + 2 * workers]
            pending = pool.map(task, [(p, policy) for p in batch], timeout=535)
            for p, g in zip(batch, pending, strict=True):
                check(g, p, policy)
                r = store.record(f"{KEY}/{arm}/{p['index']:04d}", g)
                games.append(dict(cross.compact(r), replacement_row=r["replacement_row"]))
            print(
                "independent",
                arm,
                len(games),
                "/",
                N,
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    require(len(games) == N and identity(arm) == policy, "closure")
    store.record(f"{KEY}/{arm}/done", dict(games=games, policy=policy))


def compare(cases: list) -> dict:
    import numpy as np

    res = stats.compare(cases, [("S", "E")], SEED)
    gains = np.asarray([c["S"]["win"] - c["E"]["win"] for c in stats._ordered(cases, ["E", "S"])])
    n = len(cases) // 4
    rng = random.Random(SEED)
    offsets = np.repeat(np.arange(4) * n, n)
    boot = []
    for _ in range(100):
        idx = np.fromiter((rng.randrange(n) for _ in range(len(cases) * 200)), dtype=int).reshape(
            200, -1
        )
        boot.extend(gains[idx + offsets].mean(axis=1))
    row = res["comparisons"]["S_vs_E"]
    require(abs(row["first_gain"] - float(gains.mean())) < 1e-10, "share check")
    row["first_ci_descriptive"] = np.quantile(boot, [0.025, 0.975], method="linear").tolist()
    return res


def verify(schedule: list, policies: dict) -> list:
    cases = [dict(spec=p) for p in schedule]
    for arm, policy in policies.items():
        obj = store.record(f"{KEY}/{arm}/done")
        require(obj and obj["policy"] == policy, "incomplete " + arm)
        for c, g in zip(cases, obj["games"], strict=True):
            check(g, c["spec"], policy)
            c[arm] = g
    return cases


def run(arm: str, workers: int) -> None:
    core.setup()
    core.guard(seconds=65)
    schedule = plans()
    policies = {a: identity(a) for a in ("S", "E")}
    require(teachers.init() == policies["E"]["sha"], "asset identity")
    code = core.freeze(
        KEY, FILES, dict(policies=policies, plans=schedule, seed=SEED, ui=core.pilot.UX_COMMIT)
    )
    if arm != "compare":
        evaluate(arm, workers, policies, schedule)
        return
    cases = verify(schedule, policies)
    results = compare(cases)
    store.record(KEY + "/done", dict(code=code, policies=policies, results=results, seed=SEED))
    print("replacement test", json.dumps(results["comparisons"]), flush=True)


def launch(arm: str) -> None:
    from experiment_ops.native import Job, controller_lock

    core.guard(seconds=60)
    core.pilot.source(ROOT, list(dict.fromkeys(core.FILES + FILES)))
    core.setup()
    label = "replacement_" + arm
    with controller_lock(store.ROOTS[1] / core.RUN / "control" / label):
        start = time.time()
        stop = time.monotonic() + core.END - start
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", PATH, *sys.argv[1:]],
                cwd=ROOT,
                env=dict(os.environ, PR_TEACHER_JOB=core.RUN),
                creationflags=0x00000004,
            )
            job.resume(proc)
            while proc.poll() is None:
                if time.time() >= core.END or time.monotonic() >= stop:
                    raise TimeoutError("teacher external cutoff")
                time.sleep(0.25)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            job.close()
            if proc is not None:
                code = proc.wait(timeout=5)
                store.record(
                    f"control/{label}/{int(start * 1000)}",
                    dict(
                        command=["benchmark", *sys.argv[1:]],
                        started=start,
                        finished=time.time(),
                        exit_code=code,
                        closed=True,
                    ),
                )
                print(label, "exit", code, "seconds", round(time.time() - start), flush=True)
        raise SystemExit(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["S", "E", "compare"])
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "workers")
    if os.environ.pop("PR_TEACHER_JOB", None) == core.RUN:
        run(args.arm, args.workers)
    else:
        launch(args.arm)
