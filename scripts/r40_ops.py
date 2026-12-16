"""R40 Windows job supervision and immutable dual-store primitives."""

import json
import math
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil
from experiment_ops.core import io as extended
from experiment_ops.native import Job

from r40_plan import ROOTS, RUN, require, sha
from scripts import training_process_safety as proc
from scripts.night_recovery import exclusive

DIRS = [r / RUN for r in ROOTS]


def boundary(t: str) -> float:
    return datetime.fromisoformat("2026-12-17T" + t + ":00+08:00").timestamp()


DISPATCH, DRAIN, HARD = map(boundary, ["07:45", "07:55", "08:00"])
START = time.monotonic()
ORIGIN = float(os.environ.get("R40_ORIGIN", time.time() - START))


def now() -> float:
    return max(time.time(), ORIGIN + time.monotonic())


def guard(seconds: float = 0) -> None:
    require(now() + seconds < DRAIN and (not seconds or now() < DISPATCH), "stop dispatch")
    require(psutil.virtual_memory().available >= 6 * 2**30, "RAM reserve")
    for disk, g in zip("CDF", (15, 30, 15), strict=True):
        require(shutil.disk_usage(disk + ":/").free >= g * 2**30, "disk " + disk)


def encode(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def once(path: Path, data: bytes) -> None:
    path = extended(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        temp = path.with_name(uuid.uuid4().hex + ".part")
        with temp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            temp.rename(path)
        except FileExistsError:
            pass
    require(path.read_bytes() == data, "conflicting file " + str(path))


def pair(name: str, data: bytes) -> str:
    for r in reversed(DIRS):
        once(r / name, data)
    require(not extended(DIRS[0] / name).samefile(extended(DIRS[1] / name)), "linked files")
    return sha(data)


def read(name: str) -> bytes:
    a, b = [extended(r / name) for r in DIRS]
    data = b.read_bytes()
    require(a.read_bytes() == data and not a.samefile(b), "dual " + name)
    return data


@contextmanager
def lease_lock(folder: Path) -> Iterator[None]:
    """Serialize only the short lease read/replace section, never extend the deadline."""
    from scripts.night_recovery import RecoveryBlocked

    until = time.monotonic() + 0.5
    while True:
        try:
            with exclusive(folder / "lease.lck"):
                yield
                return
        except RecoveryBlocked:
            if time.monotonic() >= until:
                raise
            time.sleep(0.002)


def lease_end(path: Path) -> float:
    with lease_lock(path.parent):
        return float(json.loads(path.read_bytes())["end"])


def supervise(
    command: list[str], folder: Path, stop: float, limit: float, watch: bool = False
) -> int:
    folder.mkdir(parents=True, exist_ok=False)
    job = Job()
    start = now()
    deadline = min(stop, start + limit)
    peak = 0
    minimum = 2**63
    seen: dict = {}
    child = None
    try:
        with (folder / "stdout.log").open("xb") as out, (folder / "stderr.log").open("xb") as err:
            child = subprocess.Popen(
                command, stdout=out, stderr=err, stdin=subprocess.DEVNULL, creationflags=0x08000004
            )
            identity = proc.identity(child.pid)
            require(identity is not None, "native identity")
            once(
                folder / "launch.json",
                encode(
                    dict(command=command, identity=str(identity), start=start, deadline=deadline)
                ),
            )
            job.resume(child)
            while child.poll() is None:
                stamp = now()
                require(stamp < deadline, "native timeout")
                if watch and (folder.parent / "lease.json").exists():
                    require(
                        stamp < lease_end(folder.parent / "lease.json"),
                        "unit timeout",
                    )
                rss = 0
                for pid in job.pids():
                    try:
                        p = psutil.Process(pid)
                        rss += p.memory_info().rss
                        seen[pid] = p.create_time()
                    except psutil.NoSuchProcess:
                        pass
                peak = max(rss, peak)
                minimum = min(minimum, psutil.virtual_memory().available)
                time.sleep(0.1)
            return child.returncode
    finally:
        if child and child.poll() is None:
            child.kill()
        job.close()
        if child:
            child.wait(timeout=3)
        once(
            folder / "closed.json",
            encode(
                dict(
                    empty=True,
                    exit_code=child.returncode if child else None,
                    population=seen,
                    peak=peak,
                    min_free=minimum,
                    elapsed=now() - start,
                    launch_gib=6 + math.ceil(peak / 2**28) / 4,
                )
            ),
        )


def launch() -> None:
    mode, rev = sys.argv[1:3]
    require(mode in ("measure", "qualify", "production", "inner") and rev.isalnum(), "command")
    if mode == "inner":
        mode = sys.argv[3]
        folder = DIRS[0] / "ops" / rev
        with exclusive(DIRS[0] / "science.lock"):
            sys.exit(
                supervise(
                    [sys.executable, "-u", "scripts/r40_driver.py", mode, rev],
                    folder / "driver",
                    DRAIN,
                    {"measure": 480, "qualify": 2680, "production": 36000}[mode],
                    True,
                )
            )
    os.environ.update(
        R40_ORIGIN=str(ORIGIN),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        CUBLAS_WORKSPACE_CONFIG=":4096:8",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    guard(480)
    with exclusive(DIRS[0] / "controller.lock"):
        folder = DIRS[0] / "ops" / rev
        code = supervise(
            [sys.executable, "-u", __file__, "inner", rev, mode],
            folder / "observer",
            HARD,
            {"measure": 500, "qualify": 2700, "production": 36100}[mode],
        )
        for p in folder.rglob("*"):
            if p.is_file():
                pair(str(p.relative_to(DIRS[0])), p.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    launch()
