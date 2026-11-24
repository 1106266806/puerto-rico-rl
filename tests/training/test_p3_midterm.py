import os
from pathlib import Path

import pytest
from experiment_ops.core import publish
from scripts import p3_midterm_public_history as pilot
from scripts.p3_midterm_work import unit_key
from scripts.p3_public_history_receipts import Receipts
from scripts.training_runtime_safety import ProcessIdentity

from puerto_rico.rl import public_history_spec as spec


def test_pilot_has_fixed_endpoints_and_no_test_domain() -> None:
    training = list(pilot.training_units())
    endpoints = list(pilot.endpoint_units())
    dev = list(pilot.dev_units())
    assert len(training) == len({unit_key(row) for row in training}) == 96
    assert len(endpoints) == 6
    assert {row["update"] for row in endpoints} == {16}
    assert {row["table"] for row in dev} == {"D1", "D3", "D7"}
    assert 4 * len(dev) == 864
    assert spec.UPDATES == 128
    assert spec.training_scene(0, 0)["seed"] != spec.training_scene(0, 0, "midterm_train")["seed"]
    assert (
        spec.evaluation_scene("dev", "D1", 0, 0)["seed"]
        != spec.evaluation_scene("midterm_dev", "D1", 0, 0)["seed"]
    )
    with pytest.raises(ValueError, match="outside the registered schedule"):
        spec.evaluation_scene("midterm_dev", "D2", 0, 0)
    with pytest.raises(ValueError, match="unknown P3 evaluation domain"):
        spec.evaluation_scene("midterm_test", "T1", 0, 0)


def test_pilot_receipt_cannot_load_as_original_p3(tmp_path: Path) -> None:
    roots = (tmp_path / "D", tmp_path / "F")
    original = Receipts(*roots, "a" * 64)
    store = Receipts(*roots, "a" * 64, task=spec.MIDTERM_TASK)
    row = next(pilot.training_units())
    key = unit_key(row)
    store.publish(key, row, {"completed": True}, lambda: None)
    assert store.load(key, row, cold=True) == {"completed": True}
    with pytest.raises(RuntimeError, match="does not match"):
        original.load(key, row)


def test_pilot_native_starter_authenticates_venv_descendant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    coordinator = ProcessIdentity(321, 1000)
    job_root = ProcessIdentity(432, 2000)
    worker = ProcessIdentity(os.getpid(), 4000)
    launched = {node.pid: node for node in (coordinator, job_root, worker)}
    ownership = {coordinator: {job_root.pid: job_root}, job_root: {worker.pid: worker}}
    monkeypatch.setattr(pilot.process, "identity", launched.get)
    monkeypatch.setattr(pilot.process, "descendants", ownership.get)
    row = {"stage": "qualification", "unit": "warm"}
    publish(
        tmp_path / "dispatch/first.json",
        {
            "manifest_sha256": "f" * 64,
            "row": row,
            "mode": "work",
            "attempt": "first",
            "parent_pid": coordinator.pid,
            "parent_created_ticks": str(coordinator.created_ticks),
        },
    )
    publish(
        tmp_path / "process/first/command_fixed/launch.json",
        {"pid": job_root.pid, "created_ticks": str(job_root.created_ticks)},
    )
    pilot._registered(tmp_path, "f" * 64, row, "work", "first")
    ownership[job_root].clear()
    with pytest.raises(RuntimeError, match="authenticated native Job ancestry"):
        pilot._registered(tmp_path, "f" * 64, row, "work", "first")
