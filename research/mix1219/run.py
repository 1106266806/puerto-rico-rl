"""One bounded controller: independent native stop, per-game receipts, complete block analysis."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import cup as c
import psutil
from experiment_ops.native import controller_lock

from members_native import supervise
from n09_random_evolver_audit import strategy

WORKERS = 7
BLOCKS = 40
END = datetime.fromisoformat("2026-12-19T23:27:39+08:00").timestamp()
DRAIN = END - 50
STARTED = datetime.fromisoformat("2026-12-19T22:58:11+08:00").timestamp()
DOC = "reports/report319_MIXED_CUP_DESIGN.md"
ME = Path(__file__).resolve()


def budget() -> None:
    c.check(c.now() < DRAIN, "dispatch expired")
    c.check(psutil.virtual_memory().available >= 6 * 2**30, "RAM")
    for drive, limit in zip("CDF", (15, 30, 15), strict=True):
        c.check(psutil.disk_usage(drive + ":/").free >= limit * 2**30, "disk " + drive)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, timeout=15).strip()


def schedule() -> list[list[dict[str, Any]]]:
    blocks = [[p for i in range(4 * b, 4 * b + 4) for p in c.plans(i)] for b in range(BLOCKS)]
    c.check(len({p["uid"] for z in blocks for p in z}) == 80 * BLOCKS, "duplicates")
    c.check(len({p["seed"] for z in blocks for p in z}) == 8 * BLOCKS, "opener collision")
    for z in blocks:
        for p in z:
            rows = [strategy(p["namespace"], j) for j, x in enumerate(p["seats"]) if x == "E"]
            c.check(len(set(rows)) == len(rows), "duplicate opponent")
    return blocks


def manifest() -> dict[str, Any]:
    files = [
        ME,
        c.ROOT / "research/mix1219/cup.py",
        c.ROOT / DOC,
        c.ROOT / "reports/evidence/land317/locked.json",
    ]
    return dict(
        id=c.ID,
        workers=WORKERS,
        first=STARTED,
        stop=DRAIN,
        end=END,
        hashes={str(f.relative_to(c.ROOT)): c.h(f.read_bytes()) for f in files},
        plan=c.h(c.encode(schedule())),
        python=sys.version,
        exe=sys.executable,
    )


def readrow(d: Path, p: dict[str, Any], digest: str) -> dict[str, Any]:
    import gzip

    raw = (d / (p["uid"] + ".json.gz")).read_bytes()
    c.check(c.h(raw) == digest, "receipt checksum")
    row: dict[str, Any] = json.loads(gzip.decompress(raw))
    c.check(row["spec"] == p and row["verified"], "wrong match")
    return row


def runset(pool: ProcessPoolExecutor, folder: Path, plans: list[dict[str, Any]]) -> float:
    started = time.monotonic()
    budget()
    c.once(folder / "dispatch.json", c.encode(plans))
    futures = {pool.submit(c.task, p): p for p in plans}
    records = {}
    for future in as_completed(futures, timeout=min(185, END - c.now() - 6)):
        p = futures[future]
        row = future.result()
        c.check(row["spec"] == p and row["verified"], "wrong game")
        records[p["uid"]] = c.save(folder, row)
        c.check(psutil.virtual_memory().available > 6 * 2**30, "RAM")
    for p in plans:
        readrow(folder, p, records[p["uid"]])
    elapsed = time.monotonic() - started
    c.once(folder / "commit.json", c.encode(dict(hashes=records, seconds=elapsed, at=c.now())))
    print("verified", folder.name, len(records), round(elapsed, 2), flush=True)
    return elapsed


def execute(name: str, folder: Path) -> None:
    budget()
    mode = "probe" if name.startswith("probe") else "cup"
    with ProcessPoolExecutor(max_workers=WORKERS, initializer=c.init) as pool:
        if mode == "probe":
            cases = [
                c.plans(i, "qual-" + name)[j]
                for i, j in enumerate([0, 5, 10, 15, 16, 17, 18, 19, 8, 9, 10, 11, 13, 14])
            ]
            runset(pool, folder / "trial", cases)
            sample = cases[0]
            rec = json.loads((folder / "trial/commit.json").read_bytes())
            orig = readrow(folder / "trial", sample, rec["hashes"][sample["uid"]])
            try:
                readrow(folder / "trial", sample, "fail")
            except ValueError:
                pass
            else:
                raise AssertionError("tamper negative test")
            replay = pool.submit(c.task, sample).result(timeout=50)
            c.check(
                all(
                    v == replay[k]
                    for k, v in orig.items()
                    if k != "seconds" and k not in ("rows", "streams")
                )
                and c.encode(orig["rows"]) == c.encode(replay["rows"])
                and c.encode(orig["streams"]) == c.encode(replay["streams"]),
                "cold repeat",
            )
            c.once(folder / "checked.json", c.encode(dict(negative=True, repeat=True, played=15)))
            return
        durations: list[float] = []
        for num, plans in enumerate(schedule()):
            # Decision uses time only. Never inspect results to determine sample size.
            sec = max([25.0, *durations[-3:]])
            if c.now() + sec * 1.30 + 6 > DRAIN:
                break
            duration = runset(pool, folder / f"set{num:02d}", plans)
            durations.append(duration)
        c.once(
            folder / "done.json",
            c.encode(
                dict(
                    blocks=len(durations),
                    total=80 * len(durations),
                    completed=c.now(),
                    durations=durations,
                )
            ),
        )


def launch(name: str, probe: str) -> None:
    budget()
    c.check(name.isalnum() and (name.startswith("probe") or name == "cup"), "name")
    root = c.OUT / name
    with controller_lock(c.OUT):
        c.check(not root.exists(), "attempt already exists")
        record = manifest()
        threshold = 9.0
        if name == "cup":
            proof = c.OUT / probe
            prior = json.loads((proof / "manifest.json").read_bytes())["config"]
            c.check(prior == record and (proof / "checked.json").exists(), "different probe")
            audit = json.loads((proof / "job/closed.json").read_bytes())
            c.check(audit["empty"] and audit["exit_code"] == 0, "probe audit")
            threshold = max(9.0, audit["launch_gib"])
            c.check(
                not git(
                    "status",
                    "--porcelain",
                    "--",
                    "src",
                    "scripts",
                    "research",
                    "experiment_ops",
                    DOC,
                ),
                "unfrozen code",
            )
        free = psutil.virtual_memory().available / 2**30
        c.check(free >= threshold, "launch RAM")
        c.once(
            root / "manifest.json",
            c.encode(
                dict(
                    config=record,
                    ref=git("rev-parse", "HEAD"),
                    start=c.now(),
                    free=free,
                    threshold=threshold,
                    probe=probe,
                )
            ),
        )
        limit = 120 if name.startswith("probe") else math.ceil(END - c.now())
        command = [sys.executable, "-B", "-u", "-X", "utf8", str(ME), "work", name]
        rc = supervise(command, root / "job", END, limit)
        print(name, "exit", rc, (root / "job/closed.json").read_text(), flush=True)
        if rc:
            print((root / "job/stderr.log").read_text()[-2400:])
        sys.exit(rc)


if __name__ == "__main__":
    if sys.argv[1] == "work":
        execute(sys.argv[2], c.OUT / sys.argv[2])
    else:
        launch(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
