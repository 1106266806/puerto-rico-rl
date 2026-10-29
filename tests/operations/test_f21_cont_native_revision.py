"""Reject partial native lists; bounded re-observation must become exactly complete."""

from __future__ import annotations

import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from experiment_ops.core import Refused
from f21_mixed_repair_continuation import control, native_bound
from scripts.training_process_safety import identity


class Query:
    def __init__(self, rows: list[tuple[int, int, list[int]]]) -> None:
        self.rows = rows
        self.calls = 0

    def QueryInformationJobObject(
        self, handle: Any, kind: Any, data: Any, size: Any, returned: Any
    ) -> int:
        a, n, pids = self.rows[min(self.calls, len(self.rows) - 1)]
        self.calls += 1
        struct.pack_into("II", data, 0, a, n)
        if n <= 65536:
            struct.pack_into(f"{n}Q", data, 8, *pids)
        return 1


def fake(rows: list[tuple[int, int, list[int]]]) -> Any:
    job = native_bound.CompleteJob.__new__(native_bound.CompleteJob)
    job.kernel = Query(rows)
    job.handle = None
    job.query_observations = []
    return job


def test_transient_partial_list_requires_new_complete_observation() -> None:
    job = fake([(3, 2, [101, 102]), (2, 2, [101, 102])])
    assert job.pids() == [101, 102]
    assert job.kernel.calls == 2


def test_persistent_partial_never_proves_complete() -> None:
    job = fake([(3, 2, [101, 102])])
    start = time.monotonic()
    with pytest.raises(Refused, match="incomplete"):
        job.pids()
    assert time.monotonic() - start < 1


def test_over_capacity_never_accepted() -> None:
    with pytest.raises(Refused):
        fake([(65537, 1, [101])]).pids()


def test_duplicate_process_ids_do_not_prove_complete() -> None:
    with pytest.raises(Refused):
        fake([(2, 2, [101, 101])]).pids()


@pytest.mark.parametrize("minimum", [0, 4, 7, 8, 60, 64])
def test_resume_starts_at_first_unfinished_barrier(minimum: int) -> None:
    counts = {f"s{r}{a}": minimum for r in range(3) for a in ("C", "M")}
    assert control.resume_barrier(counts) == (minimum // 4 + 1) * 4


def test_resume_rejects_missing_path_or_unfair_lead() -> None:
    with pytest.raises(Refused):
        control.resume_barrier({"s0C": 8})
    counts = {f"s{r}{a}": 4 for r in range(3) for a in ("C", "M")}
    counts["s0C"] = 12
    with pytest.raises(Refused):
        control.resume_barrier(counts)


def test_real_private_job_and_child_exit(tmp_path: Path) -> None:
    job = native_bound.CompleteJob()
    child = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-B", "-c", "import time;time.sleep(.2)"],
        creationflags=0x08000004,
    )
    item = identity(child.pid)
    assert item is not None
    try:
        job.resume(child)
        assert child.pid in job.pids()
        child.wait(timeout=5)
    finally:
        job.close()
        child.wait(timeout=3)
    now = identity(item.pid)
    assert now is None or now.created_ticks != item.created_ticks


def test_actual_native_deadline_reclaims_child(tmp_path: Path) -> None:
    root = tmp_path / "timeout"
    with pytest.raises(Refused, match="bounded command failed"):
        native_bound.run(
            [sys.executable, "-X", "utf8", "-B", "-c", "import time;time.sleep(60)"],
            Path.cwd(),
            root,
            time.time() + 0.3,
            0.3,
        )
    from experiment_ops.core import read

    assert read(next(root.glob("command_*")) / "closed.json")["all_job_processes_exited"]
