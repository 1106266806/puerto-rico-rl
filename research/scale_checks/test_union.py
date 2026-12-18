import gzip
import json
from pathlib import Path

import pytest

import scale_resume as r
from land_ops import sha
from scale_source import decode


def test_windows() -> None:
    raw = gzip.compress(b'{"ok":true}')
    ref = json.dumps(dict(key="k", window="orig", at=3, sha=sha(raw))).encode()
    assert decode("k", ref, lambda _: raw, "orig", 4)["ok"]
    for key, win, end in [("j", "orig", 4), ("k", "orig", 3), ("k", "new", 4)]:
        with pytest.raises(ValueError):
            decode(key, ref, lambda _: raw, win, end)
    with pytest.raises(ValueError):
        decode("k", ref, lambda _: b"bad", "orig", 4)


def test_conflict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(r, "OLD", [tmp_path])
    monkeypatch.setattr(r.o, "DIRS", [tmp_path])
    (tmp_path / "x.ref").touch()
    with pytest.raises(ValueError):
        r.union("x")


def test_wrong_model() -> None:
    with pytest.raises(ValueError):
        r.verify(dict(arm="B", spec={}, weights=["other"]), {}, "B", ["B6"])


def test_queue() -> None:
    assert r.run((), 0) is None
