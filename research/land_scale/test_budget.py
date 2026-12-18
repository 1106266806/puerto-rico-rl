"""In-memory crash scenarios. No game or optimizer invoked."""

from __future__ import annotations

from pathlib import Path

import budget as b
import pytest


@pytest.fixture
def ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple:
    roots = [tmp_path / "one", tmp_path / "two"]
    monkeypatch.setattr(b, "DIRS", roots)
    monkeypatch.setattr(b.o.native, "DIRS", roots)
    monkeypatch.setattr(b.o, "guard", lambda *_: None)
    k = next(iter(b.SLOTS))
    return k, ({"domain": "PROBETRAIN", "rep": 1, "index": 0}, "A", (("path", "hash"),), True, True)


def test_unstarted(ledger: tuple) -> None:
    k, arg = ledger
    assert b.reserve(k, arg) == b.reserve(k, arg)
    row = b.report()["buckets"]["train"]
    assert row["undispatched"] == 432 and row["reserved"] == 1 and row["dispatched"] == 0
    with pytest.raises(ValueError):
        b.reserve(k, (arg[0], "C", *arg[2:]))
    with pytest.raises(ValueError):
        b.reserve(k, (arg[0], "A", (("path", "bad"),), True, True))


def test_after_completion(ledger: tuple, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def stub(arg: tuple) -> tuple:
        calls.append(1)
        return {"arm": arg[1]}, b"frozen"

    monkeypatch.setattr(b.actor, "play", stub)
    k, arg = ledger
    assert b.worker(k, arg, "one") == b.worker(k, arg, "two")
    assert len(calls) == 1
    b.verified(k)
    b.verified(k)
    row = b.report()["buckets"]["train"]
    assert row["dispatched"] == row["completed"] == row["verified"] == 1
    with pytest.raises(ValueError):
        b.gate()


def test_failed(ledger: tuple, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(arg: tuple) -> tuple:
        raise RuntimeError("fault")

    monkeypatch.setattr(b.actor, "play", fail)
    k, arg = ledger
    with pytest.raises(RuntimeError):
        b.worker(k, arg, "one")
    with pytest.raises(ValueError):
        b.worker(k, arg, "two")
    r = b.report()
    assert r["repair_reserved"] == r["repair_dispatched"] == 0
    assert r["buckets"]["train"]["failed"] == 1
    assert r["buckets"]["train"]["undispatched"] == 431


def test_unknown(ledger: tuple) -> None:
    k, arg = ledger
    b.reserve(k, arg)
    b.event(k, "dispatched", rev="one")
    with pytest.raises(ValueError):
        b.worker(k, arg, "two")
    assert b.report()["buckets"]["train"]["pending"] == 1
    assert len(b.SLOTS) == 516
    assert sum(b.CAPS.values()) + 64 + 60 == 640


def test_empty_buffer() -> None:
    import gzip

    assert b.decode_payload(gzip.compress(b.o.pack((b"{}", b"")))) == (b"{}", b"")
