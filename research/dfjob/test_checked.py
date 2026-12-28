import subprocess
import sys
import time
from unittest.mock import patch

import pytest
from checked_job import Base, Job, Refused


def test_transient() -> None:
    with patch.object(
        Base, "pids", side_effect=[Refused("incomplete native Job population"), [12, 21]]
    ) as query:
        assert Job.__new__(Job).pids() == [12, 21] and query.call_count == 2


def test_stale() -> None:
    with patch.object(
        Base, "pids", side_effect=Refused("incomplete native Job population")
    ) as query:
        with pytest.raises(Refused):
            Job.__new__(Job).pids()
        assert query.call_count <= 4


def test_unknown() -> None:
    with patch.object(Base, "pids", side_effect=Refused("other")) as query:
        with pytest.raises(Refused):
            Job.__new__(Job).pids()
        assert query.call_count == 1


def test_native_churn() -> None:
    job = Job()
    try:
        for _ in range(4):
            workers = []
            for _child in range(5):
                p = subprocess.Popen(
                    [sys.executable, "-c", "import time;time.sleep(.08)"], creationflags=0x08000004
                )
                job.resume(p)
                workers.append(p)
            end = time.monotonic() + 8
            while any(p.poll() is None for p in workers):
                assert time.monotonic() < end
                job.pids()
            assert all(p.wait() == 0 for p in workers)
        end = time.monotonic() + 3
        while job.pids():
            assert time.monotonic() < end
            time.sleep(0.01)
        assert not job.pids()
    finally:
        job.close()
