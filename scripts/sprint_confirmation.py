"""Independent replication for P256 versus its frozen starting checkpoint."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import sprint_benchmark as pool
import sprint_core as core
import sprint_crosscheck as cross
import sprint_eval as ev
import sprint_play as play
import sprint_stats as stats
from full_evolver_audit import audit
from n09_random_evolver import ROOT, require
from sprint_core import store

KEY = "ppo_replication"
PATH = "scripts/sprint_confirmation.py"
FILES = pool.FILES + [PATH, "prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md"]
SEED = 20270101
ARM = "P256"


def task(item: tuple) -> dict:
    core.guard(seconds=60)
    p, policy = item
    obj = store.record(f"{KEY}/{p['index']:04d}")
    if obj is None:
        obj = json.loads(json.dumps(play.evaluate(item), allow_nan=False))
    ev.check(obj, p, policy)
    if policy["sha"] not in play._models:
        play._models[policy["sha"]] = play.model_for(policy)
    with play.features(policy["features"]):
        result = audit(obj, p, policy["sha"], ARM, {ARM: play._models[policy["sha"]]})
    require(result["hash"] == obj["state_hash"], "checkpoint replay")
    obj["counts"] = result["counts"]
    return obj


def run(workers: int) -> None:
    core.setup()
    core.guard(seconds=60)
    plans = pool.plans()
    prev = store.record(pool.KEY + "/S/done")
    require(prev and prev["policy"] == pool.identity("S"), "reference not finished")
    candidate = ev.identity(ARM, "dev")
    challenger = store.record("ablate/P256/done")["policy"]
    require(candidate == challenger == store.record("selection")["policies"][ARM], "P256 identity")
    require(prev["policy"]["sha"] == store.record("audit/ppo")["parent"]["sha"], "parent identity")
    code = core.freeze(
        KEY, FILES, dict(seed=SEED, plans=plans, reference=prev["policy"], challenger=candidate)
    )
    cases = []
    start = time.monotonic()
    with ProcessPoolExecutor(max_workers=workers, initializer=play.init) as workers_pool:
        for i in range(0, len(plans), workers * 2):
            core.guard(seconds=65)
            batch = plans[i : i + 2 * workers]
            iterator = workers_pool.map(task, [(p, candidate) for p in batch], timeout=520)
            for p, g in zip(batch, iterator, strict=True):
                ev.check(g, p, candidate)
                ref = prev["games"][p["index"]]
                pool.check(ref, p, prev["policy"])
                require(g["rows"] == ref["rows"], "opponent mismatch")
                game = store.record(f"{KEY}/{p['index']:04d}", g)
                cases.append(dict(spec=p, S=ref, P256=cross.compact(game)))
            print(
                "P256 verified",
                len(cases),
                "/",
                pool.N,
                "seconds",
                round(time.monotonic() - start),
                flush=True,
            )
    require(len(cases) == pool.N and ev.identity(ARM, "dev") == candidate, "completeness")
    core.guard(seconds=20)
    results = stats.compare(cases, [(ARM, "S")], SEED)
    store.record(
        KEY + "/done",
        dict(
            results=results,
            code=code,
            seed=SEED,
            reference=prev["policy"],
            challenger=candidate,
            games=[c[ARM] for c in cases],
        ),
    )
    print("independent confirmation", results["comparisons"], flush=True)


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
                env=dict(os.environ, PR_PPO_REVIEW=core.RUN),
                creationflags=0x00000004,
            )
            job.resume(proc)
            while proc.poll() is None:
                if time.time() >= core.END or time.monotonic() >= stop:
                    raise TimeoutError("confirmation cutoff")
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
                        command=["confirmation", *sys.argv[1:]],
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
    if os.environ.pop("PR_PPO_REVIEW", None) == core.RUN:
        run(count)
    else:
        launch()
