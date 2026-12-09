"""Resource-bounded operational restart of the exact frozen Builder experiment."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from itertools import islice
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiment_ops.core import copy_verified, publish, sha  # noqa: E402
from experiment_ops.native import Job, controller_lock  # noqa: E402

import run_n08y_builder as study  # noqa: E402
from scripts.training_process_safety import identity  # noqa: E402

SOURCE = "053c632"


def frozen_source() -> str:
    pinned = subprocess.check_output(
        ["git", "rev-parse", SOURCE + "^{commit}"], cwd=study.ROOT, text=True
    ).strip()
    scientific_paths = (
        "scripts/n08y_builder_heads.py",
        "scripts/run_n08y_builder.py",
        "scripts/summarize_n08y_builder.py",
        "src",
        "experiment_ops",
        "reports/report284_N08_Y_BUILDER_SCORING_DESIGN.md",
    )
    subprocess.run(
        ["git", "diff", "--exit-code", pinned, "--", *scientific_paths],
        cwd=study.ROOT,
        check=True,
    )
    return pinned


def recycled_pool(
    split: str,
    assets: Path,
    end: float,
    commit: str,
    workers: int,
    frozen_heads: dict[str, str],
) -> None:
    count = new_games = 0
    cases = []
    tables = study.MAIN_TABLES if split == "train" else study.TABLES
    indices = range(study.TRAIN_COUNT if split == "train" else study.CONFIRM_COUNT)
    total = len(tables) * len(indices) * 4
    for index in indices:
        for table in tables:
            for seat in range(4):
                path = study.case_path(split, table, index, seat)
                previous = study.read_case(path)
                if previous is None:
                    cases.append((split, table, index, seat))
                    continue
                if previous["commit"] != commit or previous["spec"] != study.spec_for(
                    split, table, index, seat
                ):
                    raise ValueError(f"resumed case conflicts with frozen schedule: {path}")
                count += 1
    print(f"{split} resumed {count}/{total} cases", flush=True)

    remaining = iter(cases)
    while batch := list(islice(remaining, 12 * workers)):
        study.resources()
        if time.time() + 285 >= end:
            raise TimeoutError("window no longer fits a bounded case and exit")
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=study.setup_worker,
            initargs=(assets, end, commit, frozen_heads),
        ) as pool:
            for offset in range(0, len(batch), workers):
                study.resources()
                if time.time() + 285 >= end:
                    raise TimeoutError("window no longer fits a bounded case and exit")
                rss = sum(p.memory_info().rss for p in study.psutil.Process().children())
                if rss >= 6 * 2**30:
                    # Leave later windows unsubmitted until these worker heaps exit.
                    remaining = iter(batch[offset:] + list(remaining))
                    break
                for item in pool.map(study.worker_case, batch[offset : offset + workers]):
                    count += 1
                    new_games += item["games"]
                if count % 25 < workers or count == total:
                    print(f"{split} {count}/{total} cases, {new_games} new games", flush=True)


def live_identities(processes: set[tuple[int, int]]) -> list[int]:
    survivors = []
    for pid, ticks in sorted(processes):
        item = identity(pid)
        if item is not None and item.created_ticks == ticks:
            survivors.append(pid)
    return survivors


def supervise(until: float) -> None:
    started = time.time()
    monotonic_end = time.monotonic() + until - started
    relative = Path("restart") / str(int(started * 1000))
    directory = study.BACKUP / study.RUN / relative
    directory.mkdir(parents=True, exist_ok=False)
    job = Job()
    processes: set[tuple[int, int]] = set()
    error = None
    child = None
    try:
        with (directory / "output.log").open("xb") as output:
            child = subprocess.Popen(
                [sys.executable, "-u", __file__, *sys.argv[1:], "--inside-job"],
                cwd=study.ROOT,
                env={
                    **os.environ,
                    "PYTHONUTF8": "1",
                    "OMP_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                },
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=0x08000004,
            )
            job.resume(child)
            while child.poll() is None:
                for pid in job.pids():
                    item = identity(pid)
                    if item is not None:
                        processes.add((pid, item.created_ticks))
                if time.time() >= until or time.monotonic() >= monotonic_end:
                    raise TimeoutError("native cutoff")
                time.sleep(0.5)
    except BaseException as exc:
        error = repr(exc)
        raise
    finally:
        job.close()
        if child is not None:
            child.wait(timeout=5)
        first_snapshot = survivors = live_identities(processes)
        settle = min(time.monotonic() + 5, monotonic_end)
        while survivors and time.monotonic() < settle:
            time.sleep(0.1)
            survivors = live_identities(processes)
        finish = {
            "cutoff": until,
            "started": started,
            "finished": time.time(),
            "exit_code": None if child is None else child.returncode,
            "error": error,
            "output_sha256": sha(directory / "output.log"),
            "processes": sorted(processes),
            "first_snapshot_survivors": first_snapshot,
            "survivors": survivors,
        }
        publish(directory / "exit.json", finish)
        for name in ("output.log", "exit.json"):
            copy_verified(directory / name, study.PRIMARY / study.RUN / relative / name)
        if survivors:
            raise RuntimeError(f"unexpected Job survivors: {survivors}")
        print(json.dumps(finish), flush=True)
    if child.returncode:
        raise SystemExit(child.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--inside-job", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    stop = datetime.fromisoformat(args.until)
    if stop.utcoffset() is None:
        parser.error("--until requires timezone offset")
    if args.inside_job:
        study.sources = frozen_source
        study.run_pool = recycled_pool
        study.torch.set_num_threads(1)
        study.run_experiment(stop.timestamp(), args.workers, False)
    else:
        with controller_lock(study.BACKUP / study.RUN):
            supervise(stop.timestamp())


if __name__ == "__main__":
    main()
