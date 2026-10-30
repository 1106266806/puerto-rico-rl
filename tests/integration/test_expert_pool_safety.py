"""Admission refusals use the actual frozen asset and deadline implementations."""

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from experiment_ops.core import Deadline, Refused
from experiment_ops.native import run
from scripts import training_process_safety as native
from scripts.training_runtime_safety import ProcessIdentity

from puerto_rico.bots.expert_pool import observation
from puerto_rico.bots.expert_pool.assets import verify
from puerto_rico.rl.env import PuertoRicoEnv


@pytest.mark.parametrize("damage", ("missing", "corrupted"))
def test_missing_or_damaged_asset_cannot_load(tmp_path, damage):
    (tmp_path / "control").mkdir()
    manifest = {
        "schema": 1,
        "ruleset": "basic-4p-v2",
        "action_schema": 3,
        "files": {"weight.bin": hashlib.sha256(b"original").hexdigest()},
    }
    (tmp_path / "control/expert_manifest.json").write_text(json.dumps(manifest))
    if damage == "corrupted":
        (tmp_path / "weight.bin").write_bytes(b"damaged")
    with pytest.raises((FileNotFoundError, ValueError)):
        verify(tmp_path)


@pytest.mark.parametrize("wall,monotonic", ((900.0, 61.0), (1101.0, 51.0)))
def test_current_deadline_refuses_clock_rollback_or_crossing(monkeypatch, wall, monotonic):
    clocks = [1000.0, 50.0]
    monkeypatch.setattr("experiment_ops.core.time.time", lambda: clocks[0])
    monkeypatch.setattr("experiment_ops.core.time.monotonic", lambda: clocks[1])
    deadline = Deadline(1100.0, 10)
    clocks[:] = wall, monotonic
    with pytest.raises(TimeoutError):
        deadline.check()


def test_entity_overflow_is_refused_instead_of_truncated(monkeypatch):
    env = PuertoRicoEnv()
    env.reset(seed=9103510)
    monkeypatch.setattr(observation, "ENTITY_SLOTS", 1)
    with pytest.raises(ValueError, match="truncation forbidden"):
        observation.encode(env, env.agent_selection)


def test_current_native_entry_timeout_closes_job(tmp_path):
    with pytest.raises(Refused, match="cutoff reached"):
        run(
            [sys.executable, "-c", "import time;time.sleep(60)"],
            Path.cwd(),
            tmp_path,
            time.time() + 30,
            0.25,
        )
    closed = list(tmp_path.glob("command_*/closed.json"))
    assert len(closed) == 1
    assert json.loads(closed[0].read_text())["all_job_processes_exited"]


def test_current_job_owner_death_uses_actual_creation_identity(tmp_path):
    marker = tmp_path / "child_pid"
    evidence = tmp_path / "owner"
    child = (
        "from pathlib import Path;import os,time;"
        f"Path({str(marker)!r}).write_text(str(os.getpid()));time.sleep(60)"
    )
    source = (
        "from pathlib import Path;import sys,time;from experiment_ops.native import run;"
        f"run([sys.executable,'-c',{child!r}],Path.cwd(),Path({str(evidence)!r}),time.time()+30,20)"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", source], creationflags=subprocess.CREATE_NO_WINDOW
    )
    owner_identity = child_identity = None
    try:
        cutoff = time.monotonic() + 15
        while not marker.exists():
            assert holder.poll() is None
            assert time.monotonic() < cutoff
            time.sleep(0.02)
        child_identity = native.identity(int(marker.read_text()))
        assert child_identity is not None
        writers = list((evidence / "native").glob("*_writer.json"))
        assert len(writers) == 1
        owner = json.loads(writers[0].read_text())
        owner_identity = ProcessIdentity(owner["pid"], int(owner["created_ticks"]))
        assert native.identity(owner_identity.pid) == owner_identity
        native.terminate(owner_identity, time.time() + 5)
        cutoff = time.monotonic() + 5
        while native.identity(child_identity.pid) == child_identity:
            assert time.monotonic() < cutoff
            time.sleep(0.02)
        holder.wait(timeout=5)
    finally:
        for identity in (owner_identity, child_identity):
            if identity is not None and native.identity(identity.pid) == identity:
                native.terminate(identity, time.time() + 5)
        if holder.poll() is None:
            holder.kill()
        holder.wait(timeout=5)
