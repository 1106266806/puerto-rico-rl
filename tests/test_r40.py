"""Release gate for R40. No production games or development scores."""

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import psutil
import pytest
from scripts.night_recovery import RecoveryBlocked, exclusive

import r40_game as game
import r40_ops as ops
import r40_session as ses
from r40_plan import ELITE, schedule, sha
from r40_science import training
from r40_stats import confirm, retain, select, units


def test_domains() -> None:
    data = schedule()
    plans = data["plans"]
    parts = data["parts"]
    assert [len(parts[k]) for k in ("train", "dev", "test")] == [1200, 400, 400]
    for key in ("screen", "repeat", "train1", "train2", "train3", "dev"):
        rows = {r for p in plans[key] for r in p["lineup"]}
        assert rows <= set(parts["dev" if key == "dev" else "train"])
    for k in "ABCD":
        assert all(
            p["lineup"] is None and p["seat"] == i % 4 for i, p in enumerate(plans["confirm-" + k])
        )
    hard = [[-j] * 3 for j in range(1, 65)]
    mixed = training(plans["train1"], hard)
    for lineup in hard:
        assert [p["seat"] for p in mixed if p["lineup"] == lineup] == list(range(4)) * 2
    assert sum(a == b for a, b in zip(plans["train1"], mixed, strict=True)) == 1536


def test_decisions() -> None:
    def sample(rank: int) -> dict:
        return dict(rank=rank, spec=dict(seat=0), ranking_groups=[[0]] if rank == 1 else [[1], [0]])

    assert units(dict(spec=dict(seat=0), ranking_groups=[[1, 0, 2], [3]])) == 4
    assert retain([sample(3)] * 1024, [sample(1)] * 52 + [sample(2)] * 972)
    assert not retain([sample(3)] * 1024, [sample(1)] * 51 + [sample(2)] * 973)
    assert not retain([sample(2)] * 1024, [sample(1)] * 52 + [sample(2)] * 972)
    dev = {k: dict(n=512, units=1500, rank=2, last=0.2) for k in ("Elite", "A1", "A2", "A3")}
    assert not select(dev, "A")["winner"]
    dev["A1"]["units"] = 1900
    dev["A3"]["units"] = 1800
    assert select(dev, "A")["winner"] == "A3"
    dev["A2"]["n"] = 511
    with pytest.raises(ValueError):
        select(dev, "A")


@pytest.mark.skipif(
    not (ops.DIRS[0] / "engineering/q01/verified.json").exists(), reason="R40 local receipts"
)
def test_real_receipts() -> None:
    root = "engineering/q01/"
    for label in ("warm", "bonus"):
        for i in (1, 2):
            info = ses.load(root + label + f"/step{i:03}")
            for g in info["games"]:
                score = g["scores"]
                m = (4 * score[str(g["spec"]["seat"])] - sum(score.values())) / 3
                old = (2.5 - g["rank"]) / 1.5 + 0.25 * max(-1, min(1, m / 20))
                assert g["reward"] == pytest.approx(
                    old if label == "warm" else game.bonus_reward(old, units(g) / 12)
                )
    groups = [
        [ses.load(root + name + f"/{i:04}") for i in range(8)] * 64 for name in ("mock1", "mock2")
    ]
    assert confirm([groups] * 4)["ci"] == [0, 0]
    with pytest.raises(ValueError):
        confirm([groups] * 3)
    assert sha(ops.read("inputs/elite.pt")) == ELITE


def test_faults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    roots = [tmp_path / ("备份" * 18) / str(i) for i in range(2)]
    monkeypatch.setattr(ops, "DIRS", roots)
    monkeypatch.setattr(ses, "DIRS", roots)
    with pytest.raises(FileNotFoundError):
        ops.read("absent")
    with exclusive(tmp_path / "lock"):
        with pytest.raises(RecoveryBlocked), exclusive(tmp_path / "lock"):
            pass
    barrier = threading.Barrier(2)

    def publish(i: int) -> bool:
        barrier.wait(5)
        try:
            ops.once(roots[0] / "race", str(i).encode())
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(publish, [0, 1])) == 1
    ops.pair("input", b"baseline")
    with pytest.raises(ValueError):
        ops.pair("input", b"changed")
    with patch.object(ops.os, "fsync", side_effect=OSError("quota")):
        with pytest.raises(OSError):
            ses.durable("interrupted", dict(step=1), ops.now() + 20)
    assert ses.load("interrupted") is None
    ses.durable("saved", dict(step=1), ops.now() + 20)
    with patch.object(ops, "pair", side_effect=OSError("report")):
        with pytest.raises(OSError):
            ops.pair("report", b"x")
    assert ses.load("saved") == dict(step=1)
    (roots[0] / "input").write_bytes(b"replacement")
    with pytest.raises(ValueError):
        ops.read("input")
    with patch.object(ops.time, "time", return_value=0):
        assert ops.now() > ops.ORIGIN
    with patch.object(ops.time, "time", return_value=ops.DRAIN + 1):
        with pytest.raises(ValueError):
            ops.guard(1)
    with patch.object(ops, "now", return_value=ops.DISPATCH - 1):
        ops.guard(480)
        with pytest.raises(ValueError):
            ops.guard(700)


def test_native(tmp_path: Path) -> None:
    command = [
        sys.executable,
        "-c",
        "import subprocess,sys,time;subprocess.Popen("
        "[sys.executable,'-c','import time;time.sleep(20)']);time.sleep(20)",
    ]
    with pytest.raises(ValueError, match="timeout"):
        ops.supervise(command, tmp_path / "timeout", ops.now() + 15, 1.5)
    result = json.loads((tmp_path / "timeout/closed.json").read_bytes())
    assert result["empty"] and len(result["population"]) >= 2
    assert not any(psutil.pid_exists(int(pid)) for pid in result["population"])
    assert (
        ops.supervise(
            [sys.executable, "-c", "import os;os._exit(19)"], tmp_path / "death", ops.now() + 30, 15
        )
        == 19
    )
    assert psutil.Process().is_running()


@pytest.mark.skipif(not (ops.DIRS[0] / "inputs/assets").exists(), reason="R40 local bundle")
def test_admission() -> None:
    from concurrent.futures import ProcessPoolExecutor

    assert psutil.virtual_memory().available >= 15 * 2**30
    with ProcessPoolExecutor(8) as pool:
        rows = sum(pool.map(admit_rows, range(6, 2006, 250)), [])
    assert rows == list(range(6, 2006))


def admit_rows(start: int) -> list[int]:
    game.init()
    from full_evolver_policy import legal_ids
    from puerto_rico.rl.action_codec import ActionCodec

    runtime, adapter = game.loader._load_modules((ops.DIRS[1] / "inputs/assets").resolve())
    checked = []
    for r in range(start, start + 250):
        p = adapter.EvolverPolicy(ops.DIRS[1] / "inputs/assets/model", seed=42, row=r)
        for _ in range(4):
            p.engine.rnd()
        game.loader._attach_transport_compatibility(p, adapter.GOODS)
        checked.append(r)
    assert legal_ids((True, False, True)) == [0, 2]
    assert legal_ids(tuple(i in (2, 112) for i in range(ActionCodec.action_space_size))) == [2, 112]
    return checked


def test_recover_pointer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    roots = [tmp_path / "primary", tmp_path / "backup"]
    monkeypatch.setattr(ops, "DIRS", roots)
    monkeypatch.setattr(ses, "DIRS", roots)
    original = ops.once

    def interrupt(path: Path, data: bytes) -> None:
        if path == roots[0] / "batch.ref":
            raise InterruptedError("primary unavailable")
        original(path, data)

    with patch.object(ops, "once", side_effect=interrupt), pytest.raises(InterruptedError):
        ses.durable("batch", dict(cursor=16), ops.now() + 30)
    assert not (roots[0] / "batch.ref").exists()
    assert ses.load("batch") == ses.load("batch") == dict(cursor=16)
    assert (roots[0] / "batch.ref").is_file()
    with pytest.raises(ValueError):
        ses.durable("batch", dict(cursor=32), ops.now() + 30)
    assert ses.load("batch") == dict(cursor=16)


def test_observer_exit(tmp_path: Path) -> None:
    child = "import time;time.sleep(30)"
    nested = (
        "from experiment_ops.native import Job;import sys,subprocess,os,time;"
        "job=Job();"
        f"p=subprocess.Popen([sys.executable,'-c',{child!r}],creationflags=4);"
        "job.resume(p);print(p.pid,flush=True);time.sleep(.6);os._exit(17)"
    )
    folder = tmp_path / "observer"
    assert ops.supervise([sys.executable, "-c", nested], folder, ops.now() + 30, 20) == 17
    assert not psutil.pid_exists(int((folder / "stdout.log").read_text().strip()))
    assert json.loads((folder / "closed.json").read_bytes())["empty"]


def test_clock_and_limits(tmp_path: Path) -> None:
    from types import SimpleNamespace

    with (
        patch.object(
            ops.psutil, "virtual_memory", return_value=SimpleNamespace(available=6 * 2**30 - 1)
        ),
        pytest.raises(ValueError),
    ):
        ops.guard(1)
    with (
        patch.object(ops.time, "monotonic", return_value=ops.DRAIN - ops.ORIGIN + 1),
        pytest.raises(ValueError),
    ):
        ops.guard(1)
    (tmp_path / "lease.json").write_bytes(ops.encode(dict(end=ops.now() + 0.5)))
    with pytest.raises(ValueError, match="unit timeout"):
        ops.supervise(
            [sys.executable, "-c", "import time;time.sleep(30)"],
            tmp_path / "worker",
            ops.now() + 20,
            10,
            True,
        )
    assert json.loads((tmp_path / "worker/closed.json").read_bytes())["empty"]


def test_windows_atomic_lease(tmp_path: Path) -> None:
    session = ses.Session(None, "fixture", "engineering", {})
    session.folder = tmp_path
    session.lease(11)
    path = tmp_path / "lease.json"
    with path.open("rb"), pytest.raises(PermissionError):
        session.lease(12)
    with ThreadPoolExecutor(2) as pool:
        with ops.lease_lock(tmp_path), path.open("rb") as stream:
            writer = pool.submit(session.lease, 13)
            assert json.load(stream)["end"] == 11
        writer.result()
    assert ops.lease_end(path) == 13
    with ThreadPoolExecutor(2) as pool:
        reader = pool.submit(lambda: [ops.lease_end(path) for _ in range(500)])
        for i in range(14, 514):
            session.lease(i)
        assert all(13 <= v <= 513 for v in reader.result())
    assert ops.lease_end(path) == 513
