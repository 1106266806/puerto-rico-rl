"""Bounded Windows command trees using the existing native job implementation."""

from __future__ import annotations

import math
import os
import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from scripts import training_process_safety as native
from scripts.f35_maintenance import JobScope, _process_handle
from scripts.training_runtime_safety import ProcessIdentity, _publication_path, publish_once


def run_tree(
    command: Sequence[str],
    cwd: Path,
    directory: Path,
    deadline: float,
    environment: Mapping[str, str] | None = None,
) -> int:
    """Kill and verify the entire private job, including children left by a dead parent.

    The caller supplies an absolute work cutoff, before the hard cutoff. An outer
    job owns the supervisor itself; closing either owner's handle kills its tree.
    Commands are argv vectors, never shell strings, and cannot request stdin.
    """
    if not math.isfinite(deadline):
        raise ValueError("finite absolute deadline required")
    remaining = deadline - time.time()
    if remaining <= 0:
        raise TimeoutError("command cutoff reached")
    monotonic_end = time.monotonic() + remaining
    io_directory = _publication_path(directory)
    io_directory.mkdir(parents=True, exist_ok=False)
    job = JobScope()
    child: subprocess.Popen[bytes] | None = None
    identity: ProcessIdentity | None = None
    try:
        with (io_directory / "stdout.log").open("xb") as stdout:
            with (io_directory / "stderr.log").open("xb") as stderr:
                child = subprocess.Popen(
                    list(command),
                    cwd=cwd,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout,
                    stderr=stderr,
                    env={**os.environ, "PYTHONUTF8": "1", **(environment or {})},
                    creationflags=subprocess.CREATE_NO_WINDOW | 4,
                )
                ticks = native._ticks(native._kernel(), _process_handle(child))
                if ticks is None:
                    raise RuntimeError("child creation identity unavailable")
                identity = ProcessIdentity(child.pid, ticks)
                publish_once(
                    directory / "launch.json",
                    {
                        "pid": child.pid,
                        "created_ticks": ticks,
                        "deadline": deadline,
                        "command": list(command),
                    },
                )
                if time.time() >= deadline or time.monotonic() >= monotonic_end:
                    raise TimeoutError("command cutoff reached before resume")
                job.assign_and_resume(child)
                while child.poll() is None:
                    if time.time() >= deadline or time.monotonic() >= monotonic_end:
                        raise TimeoutError("command exceeded frozen cutoff")
                    time.sleep(0.02)
                return int(child.returncode)
    finally:
        # Even failure before assignment must not leave a suspended child behind.
        try:
            if child is not None and child.poll() is None:
                child.kill()
        finally:
            job.close(deadline + 1)
        if child is not None:
            child.wait(timeout=1)
        if identity is not None and native.identity(identity.pid) == identity:
            raise RuntimeError("direct process still alive after job closure")
        publish_once(directory / "closed.json", {"all_job_processes_exited": True})
