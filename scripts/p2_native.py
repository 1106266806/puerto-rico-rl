"""P2 window budgets and native command scope; historical engineering helpers stay frozen."""

from __future__ import annotations

import math
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, sha
from experiment_ops.native import Job, register

from scripts import training_process_safety as process


class WindowBudget:
    """One absolute/monotonic budget for a window or command, including resource waits."""

    def __init__(self, absolute: float, maximum: float | None = None) -> None:
        remaining = absolute - time.time()
        if not math.isfinite(absolute) or (
            maximum is not None and (not math.isfinite(maximum) or maximum <= 0)
        ):
            raise ValueError("invalid P2 window budget")
        self.absolute = absolute
        self.monotonic_end = time.monotonic() + (
            remaining if maximum is None else min(remaining, maximum)
        )
        self.check()

    def check(self) -> None:
        if time.time() >= self.absolute or time.monotonic() >= self.monotonic_end:
            raise TimeoutError("P2 absolute or monotonic budget exhausted")


def run(
    command: list[str], cwd: Path, root: Path, cutoff: float, maximum: float = 900
) -> dict[str, Any]:
    """Same suspended-create/Job-close protocol, with a P2 command/window budget."""
    lease = WindowBudget(cutoff, maximum)
    directory = root / ("command_" + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    register(root)
    job = Job()
    child = None
    population = {}
    code, error = None, None
    env = {k: v for k, v in os.environ.items() if k != "OPS_REGISTER_ROOT"}
    env.update(
        PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    try:
        with (
            (directory / "stdout.log").open("xb") as out,
            (directory / "stderr.log").open("xb") as err,
        ):
            child = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=0x08000004,
            )
            identity = process.identity(child.pid)
            if identity is None:
                raise Refused("suspended P2 child identity unavailable")
            publish(
                directory / "launch.json",
                {
                    "pid": child.pid,
                    "created_ticks": str(identity.created_ticks),
                    "command": command,
                    "cutoff": cutoff,
                    "maximum": maximum,
                },
            )
            job.resume(child)
            while True:
                for pid in job.pids():
                    item = process.identity(pid)
                    if item is not None:
                        key = (item.pid, item.created_ticks)
                        if key not in population:
                            row = {"pid": item.pid, "created_ticks": str(item.created_ticks)}
                            publish(root / "native" / f"{item.pid}_{item.created_ticks}.json", row)
                            population[key] = row
                if child.poll() is not None:
                    code = int(child.returncode)
                    break
                lease.check()
                time.sleep(0.01)
    except BaseException as exc:
        error = exc
    finally:
        if child is not None and child.poll() is None:
            child.kill()
        job.close()
        if child is not None:
            child.wait(timeout=3)
        publish(
            directory / "closed.json",
            {
                "all_job_processes_exited": True,
                "exit_code": code,
                "error": repr(error) if error else None,
                "population": list(population.values()),
            },
        )
    result = {
        "directory": str(directory),
        "exit_code": code,
        "closed_sha256": sha(directory / "closed.json"),
        "stdout_sha256": sha(directory / "stdout.log"),
        "stderr_sha256": sha(directory / "stderr.log"),
    }
    if error:
        raise Refused(f"bounded P2 command failed: {directory}: {error}") from error
    return result
