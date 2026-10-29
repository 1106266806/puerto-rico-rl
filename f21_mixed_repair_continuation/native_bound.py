"""Bounded complete Job re-observation; partial lists are never accepted.

See Microsoft's JOBOBJECT_BASIC_PROCESS_ID_LIST documentation. The production
failure did not retain counters, so no specific transient race is asserted.
"""

from __future__ import annotations

import ctypes
import os
import struct
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from experiment_ops import native
from experiment_ops.core import Deadline, Refused, publish, sha
from experiment_ops.native import register
from scripts import training_process_safety as process


class CompleteJob(native.Job):
    """Keep inherited private ownership, kill-on-close and exact complete counts."""

    def __init__(self) -> None:
        super().__init__()
        self.query_observations: list[dict[str, Any]] = []

    def pids(self) -> list[int]:
        stop = time.monotonic() + 0.25
        for _ in range(40):
            data = ctypes.create_string_buffer(8 + 8 * 65536)
            if not self.kernel.QueryInformationJobObject(self.handle, 3, data, len(data), None):
                raise ctypes.WinError(ctypes.get_last_error())
            assigned, count = struct.unpack_from("II", data.raw)
            if assigned > 65536 or count > 65536:
                raise Refused("incomplete native Job population exceeds bounded capacity")
            if assigned == count:
                pids = [int(x) for x in struct.unpack_from(f"{count}Q", data.raw, 8)]
                if len(set(pids)) != count or any(x <= 0 for x in pids):
                    raise Refused("incomplete/duplicate native Job population")
                return pids
            self.query_observations.append(
                {
                    "at": time.time(),
                    "assigned": assigned,
                    "returned": count,
                    "accepted": False,
                }
            )
            if time.monotonic() >= stop:
                break
            time.sleep(0.005)
        raise Refused("incomplete native Job population after bounded re-query")


def run(
    command: list[str], cwd: Path, root: Path, cutoff: float, maximum: float = 900
) -> dict[str, Any]:
    """Same suspended-child ownership and complete closure as the inherited runner."""
    lease = Deadline(cutoff, maximum)
    directory = root / ("command_" + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    register(root)
    job = CompleteJob()
    child: subprocess.Popen[bytes] | None = None
    population: dict[tuple[int, int], dict[str, Any]] = {}
    code: int | None = None
    error: BaseException | None = None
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
            item = process.identity(child.pid)
            if item is None:
                raise Refused("suspended child identity unavailable")
            publish(
                directory / "launch.json",
                {
                    "pid": child.pid,
                    "created_ticks": str(item.created_ticks),
                    "command": command,
                    "cutoff": cutoff,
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
                "incomplete_observations_rejected": job.query_observations,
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
        raise Refused(f"bounded command failed: {directory}: {error}") from error
    return result
