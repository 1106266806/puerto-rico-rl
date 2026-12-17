"""Synthetic checks. No rollout, optimizer, or historical task launch."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import members_game as mg  # noqa: E402
import members_ops as o  # noqa: E402
import members_run as run  # noqa: E402
from members_results import intervals  # noqa: E402


def test_domains() -> None:
    for b in [*o.BATCH, "E6"]:
        for i in range(512):
            p = o.case(b, i)
            for key, field in [
                ("game", "seed"),
                ("policy", "sampling_seed"),
                ("opponents", "namespace"),
            ]:
                h = hashlib.sha256(
                    f"PR_EVOLVER_R40_MEMBERS_01/{b}/{i}/{i % 4}/{key}".encode()
                ).hexdigest()
                assert p[field] == (h if field == "namespace" else int(h[:15], 16))
            assert p["lineup"] == ([6] * 3 if b == "E6" else None)
    assert sum(len(bs) * len(arms) * 512 for bs, arms in o.STAGES) == 32768


def test_order() -> None:
    assert [mg.indices(a) for a in o.MAIN + o.DUO] == [
        [0],
        [1],
        [2],
        [0, 1, 2],
        [0, 1],
        [0, 2],
        [1, 2],
    ]


def test_bootstrap() -> None:
    x = np.tile([[0, 3, 6, 12, 4, 3, 12]], (512, 1))
    for n, seed in [(4, 2026121706), (7, 2026121707), (4, 2026121708)]:
        d = intervals(x[:, :n], seed, 125)
        assert d["N"]["ci"] == [1, 1]
        if n == 7:
            assert d["N-P23"]["adj"] == [0, 0]
        elif seed == 2026121706:
            assert d["N-best"] == {"mean": 0.5, "adj": [0.5, 0.5]}
        else:
            assert d["N-L3"]["adj"] == []


def test_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    assert [v - o.START for v in (o.STOP, o.DRAIN, o.HARD, o.SEAL)] == [19200, 19800, 20100, 21000]
    monkeypatch.setattr(o, "now", lambda: o.STOP)
    with pytest.raises(ValueError, match="deadline"):
        o.guard(True)


def test_commit_and_corruption(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dirs = [tmp_path / "alpha", tmp_path / "beta"]
    monkeypatch.setattr(o.base, "DIRS", dirs)
    monkeypatch.setattr(run, "DIRS", dirs)
    monkeypatch.setattr(run, "now", lambda: o.START + 1)
    with pytest.raises(SystemExit):
        run.publish("test", {"ok": True}, True)
    with pytest.raises(FileNotFoundError):
        run.fetch("test")
    assert run.fetch("test", True) == {"ok": True}
    ref = json.loads(o.read(run.path("test") + ".ref"))
    (dirs[1] / "objects" / (ref["sha"] + ".gz")).write_bytes(b"bad")
    with pytest.raises(ValueError):
        run.fetch("test", True)


def test_exclusion(tmp_path: Path) -> None:
    p = tmp_path / "controller.lock"
    with o.base.exclusive(p), pytest.raises(o.base.RecoveryBlocked), o.base.exclusive(p):
        pass
