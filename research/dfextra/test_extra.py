"""Exercise the final owner with real processes, synthetic blocks and a deterministic RAM trace."""

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import finalrun as f
import pytest
from memory import GIB


@pytest.mark.parametrize(
    "available,want", [(5, 0), (6, 1), (7, 1), (10, 5), (8, 3), (12, 9), (14, 9), (15, 12)]
)
def test_choice(available: int, want: int) -> None:
    assert (
        f.select(
            {1: 2 * GIB, 3: 3 * GIB, 5: 5 * GIB, 7: 7 * GIB, 9: 8 * GIB, 12: int(10.39 * GIB)},
            12,
            available * GIB,
        )
        == want
    )


def test_handoff(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(f, "Recent", lambda: SimpleNamespace(ready=lambda *args: len(pids) >= 2))
    records: dict[str, bytes] = {}
    counts: list[int] = []
    pids: list[int] = []
    monkeypatch.setenv("DF_COUNT", "1")
    monkeypatch.setattr(f, "DIRS", [tmp_path])
    monkeypatch.setattr(
        f,
        "qualified",
        lambda: {1: 2 * GIB, 3: 3 * GIB, 5: 5 * GIB, 7: 7 * GIB, 9: 8 * GIB, 12: int(10.39 * GIB)},
    )
    monkeypatch.setattr(f, "read", lambda k: b'{"plans":{},"plan":"test"}')
    monkeypatch.setattr(f, "sha", lambda raw: "test")
    monkeypatch.setattr(f.bench, "locks", lambda: {})
    monkeypatch.setattr(f, "work", lambda *args: [(str(i), [str(i)]) for i in range(5)])
    monkeypatch.setattr(f, "lease", lambda r: None)
    monkeypatch.setattr(f, "delta", lambda *args: 1)
    monkeypatch.setattr(
        f, "time", SimpleNamespace(sleep=lambda x: None, monotonic=f.time.monotonic)
    )
    monkeypatch.setattr(f, "subprocess", SimpleNamespace(check_output=lambda *args, **kw: b"4000"))
    monkeypatch.setattr(f, "pair", lambda k, b: records.setdefault(k, b))
    monkeypatch.setattr(f.actor, "init", os.getpid)
    monkeypatch.setattr(
        f,
        "psutil",
        SimpleNamespace(
            Process=f.psutil.Process,
            pid_exists=f.psutil.pid_exists,
            virtual_memory=lambda: SimpleNamespace(
                available=(5 if not counts else 7 if len(pids) < 2 else 16) * GIB
            ),
        ),
    )

    def select(peaks: dict, cap: int, a: int) -> int:
        counts.append(cap)
        return original(peaks, cap, a)

    original = f.select
    monkeypatch.setattr(f, "select", select)

    class Watch:
        def __init__(self, n: int, *args: Any):
            self.high = 0
            self.end = SimpleNamespace(set=lambda: None)
            self.thread = SimpleNamespace(join=lambda t: None, is_alive=lambda: False)
            self.delta = None

        def decision(self) -> str:
            if self.delta is None:
                return "keep"
            return ["keep", "keep", "keep", "keep"][len(pids) - 1]

    monkeypatch.setattr(f, "Watch", Watch)

    def block(r: str, pool: Any, m: dict, u: tuple, s: list, miss: list) -> None:
        assert not any(f.psutil.pid_exists(p) for p in pids)
        pids.append(pool.submit(os.getpid).result(timeout=20))
        assert u[0] == str(len(s))
        s.append(u[0])

    monkeypatch.setattr(f, "block", block)
    f.run("synthetic")
    assert counts == [12, 12, 1, 3, 5, 7]
    assert len(set(pids)) == 5 and "complete/all.json" in records
