"""Replay with the historical policy in the loop, without changing frozen outcomes."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_core as core
import sprint_eval as ev
import sprint_play as play
from n09_random_evolver import ROOT, require
from sprint_core import store

PATH = "scripts/sprint_repeat_nine.py"
KEY = "determinism_nine"
FILES = ev.FILES + [PATH, "prompts/prompt246_HISTORICAL_DETERMINISM.md"]
FIELDS = (
    "spec",
    "rows",
    "arm",
    "weights",
    "actions",
    "scores",
    "ranking_groups",
    "state_hash",
    "rank",
    "win",
)


def compare(old: dict, current: dict) -> dict:
    for k in FIELDS:
        require(old[k] == current[k], "historical repeat mismatch: " + k)
    return dict(hash=old["state_hash"], actions=len(old["actions"]))


def repeat(item: tuple) -> dict:
    plan, policy = item
    core.guard(seconds=50)
    game = play.evaluate(item)
    old = store.record(f"blind/N/{plan['index']:04d}")
    ev.check(old, plan, policy)
    ev.check(game, plan, policy)
    return compare(old, json.loads(json.dumps(game, allow_nan=False)))


def run(workers: int) -> None:
    core.setup()
    plans = core.schedule()["blind"]
    prior = store.record("audit/blind/N")
    policy = ev.identity("N", "blind")
    require(prior["policy"] == policy and prior["n"] == len(plans) == 256, "prior identity")
    code = core.freeze(KEY, FILES, dict(policy=policy, plans=plans, hashes=prior["hashes"]))
    rows = []
    with ProcessPoolExecutor(max_workers=workers, initializer=play.init, initargs=(True,)) as pool:
        for i in range(0, len(plans), 2 * workers):
            core.guard(seconds=60)
            batch = plans[i : i + 2 * workers]
            for p, r in zip(
                batch, pool.map(repeat, [(p, policy) for p in batch], timeout=285), strict=True
            ):
                require(r["hash"] == prior["hashes"][p["index"]], "hash alignment")
                rows.append(store.record(f"{KEY}/{p['index']:04d}", r))
            print("reproduced", len(rows), "/", len(plans), flush=True)
    require(len(rows) == 256 and store.record("audit/blind/N") == prior, "replay safety")
    out = dict(
        n=len(rows),
        code=code,
        policy=policy,
        semantic_actions=sum(r["actions"] for r in rows),
        fields=list(FIELDS),
        new_trials=0,
    )
    store.record(KEY + "/done", out)
    print(out, flush=True)


def launch() -> None:
    from experiment_ops.native import Job, controller_lock

    core.guard(seconds=60)
    core.pilot.source(ROOT, list(dict.fromkeys(core.FILES + FILES)))
    core.setup()
    label = KEY
    with controller_lock(store.ROOTS[1] / core.RUN / "control" / label):
        start = time.time()
        stop = time.monotonic() + core.END - start
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", PATH, *sys.argv[1:]],
                cwd=ROOT,
                env=dict(os.environ, PR_NINE_REVIEW=core.RUN),
                creationflags=0x00000004,
            )
            job.resume(proc)
            while proc.poll() is None:
                if time.time() >= core.END or time.monotonic() >= stop:
                    raise TimeoutError("repeat cutoff")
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
                        command=["repeat_nine", *sys.argv[1:]],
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
    parser.add_argument("--workers", type=int, default=8)
    count = parser.parse_args().workers
    require(1 <= count <= 12, "workers")
    if os.environ.pop("PR_NINE_REVIEW", None) == core.RUN:
        run(count)
    else:
        launch()
