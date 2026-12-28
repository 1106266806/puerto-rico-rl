"""Lightweight R40 job and lock primitives derived from r40_ops and night_recovery."""

import json
import os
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
from scripts import training_process_safety as proc

from r40_plan import require, sha


class RecoveryBlocked(RuntimeError):
    pass


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    """OS lock survives neither process death nor PID reuse; file is never unlinked."""
    if sys.platform != "win32":
        raise RuntimeError("native night supervision requires Windows")
    import msvcrt

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RecoveryBlocked("another supervisor owns this night") from error
        try:
            if not stream.read(1):
                stream.write(b"0")
                stream.flush()
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


DIRS: list[Path] = []


def boundary(t: str) -> float:
    return datetime.fromisoformat("2026-12-17T" + t + ":00+08:00").timestamp()


START = time.monotonic()
ORIGIN = float(os.environ.get("R40_ORIGIN", time.time() - START))


def now() -> float:
    return max(time.time(), ORIGIN + time.monotonic())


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
                require(minimum >= 4 * 2**30, "RAM protection")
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
                    launch_gib=__import__("memory").startup_bytes(
                        peak, workers=int(os.environ.get("DF_COUNT", "7"))
                    )
                    / 2**30,
                )
            ),
        )
