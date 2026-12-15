"""Continue the same registered experiment at normal CPU priority after Prompt230."""

import argparse
import os
import sys

import psutil

import scale_full_audit
import scale_full_evolver as scale
from n09_random_evolver import ROOT, require, source
from scale_full_games import Comparison, jobs, store

FILES = [
    "scripts/scale_full_normal.py",
    "scripts/scale_full_audit.py",
    "scripts/full_evolver_audit.py",
    "prompts/prompt230_FULL_TRANSFORMER_CPU_RELEASE.md",
]


def prepare(gpu: bool) -> None:
    proc = psutil.Process()
    if proc.nice() != psutil.NORMAL_PRIORITY_CLASS:
        proc.nice(psutil.NORMAL_PRIORITY_CLASS)
    require(proc.nice() == psutil.NORMAL_PRIORITY_CLASS, "normal priority")
    # Preserve the exact floating point and random sampling path inside a game.
    os.environ.update(
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        CUBLAS_WORKSPACE_CONFIG=":4096:8",
    )
    if not gpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
    store.RUN = scale.RUN
    store.protect()
    print("normal priority; no experiment CPU quota", proc.pid, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("games", "verify"))
    args = parser.parse_args()
    prepare(args.stage == "games")
    sys.path.insert(0, str(ROOT))
    if args.stage == "games":
        import final_noon_settler as old

        old.archive()
    from experiment_ops.native import controller_lock

    with controller_lock(store.ROOTS[1] / scale.RUN):
        code = source(ROOT, FILES + scale.train.FILES + scale.FILES + jobs.EXTRA + Comparison.files)
        if args.stage == "games":
            if not store.record("cpu_release"):
                schedule = store.record("schedule")
                require(schedule and schedule["schedule"] == Comparison().plans(), "schedule")
                steps = 0
                games = 0
                for j in range(32):
                    if not store.record(f"ppo/step{j + 1:02d}"):
                        break
                    steps += 1
                for i in range(128):
                    if not store.record(f"ppo/game{i:02d}rollout"):
                        break
                    games += 1
                require(4 * steps <= games <= 4 * steps + 4, "resume point")
                store.record(
                    "cpu_release",
                    dict(code=code, previous=schedule["code"], steps=steps, games=games),
                )
                print("resuming", steps, "batches", games, "games", flush=True)
            jobs.launch(old, Comparison())
        else:
            require(store.record("cpu_release") is not None, "run history")
            scale_full_audit.verify()


if __name__ == "__main__":
    main()
