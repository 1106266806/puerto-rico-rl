"""Real state/transaction/native regressions for the new independent protocol."""

from __future__ import annotations

import ast
import errno
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from ops_reliability.assets import copy_verified, restore_input, verify_inputs
from ops_reliability.common import EVIDENCE, PRIMARY, Lease, publish, read, sha
from ops_reliability.control import SupportFault, ready
from ops_reliability.training import (
    build_runtime,
    collector_snapshot,
    decoded_state,
    equal,
    finite,
    restore_collector,
    snapshot,
)

from ops_reliability import assets, common


def asset_pair(tmp_path: Path) -> tuple[Path, Path]:
    a, b = tmp_path / "primary", tmp_path / "backup"
    for name in ("f21.pt", "ppo_config.json"):
        copy_verified(PRIMARY / "inputs" / name, a / "inputs" / name)
        copy_verified(a / "inputs" / name, b / "inputs" / name)
    return a, b


def test_real_independent_backup_restore_and_load(tmp_path: Path) -> None:
    a, b = asset_pair(tmp_path)
    assert restore_input(tmp_path / "路径恢复", primary=a, backup=b)["status"] == "PASS"
    assert sha(a / "inputs/f21.pt") == sha(b / "inputs/f21.pt")


@pytest.mark.parametrize("failure", ["missing", "wrong_model", "alias"])
def test_input_gate_rejects_before_any_work(tmp_path: Path, failure: str) -> None:
    a, b = asset_pair(tmp_path)
    model = a / "inputs/f21.pt"
    if failure == "missing":
        model.unlink()
    elif failure == "wrong_model":
        model.write_bytes(b"different model with same filename")
    else:
        (b / "inputs/f21.pt").unlink()
        os.link(model, b / "inputs/f21.pt")
    with pytest.raises((ValueError, FileNotFoundError)):
        verify_inputs(a, b)
    assert not (a / "runs").exists()


def test_disk_failure_cannot_publish_commit(tmp_path: Path, monkeypatch: Any) -> None:
    a, b = tmp_path / "primary", tmp_path / "backup"
    target = a / "runs/tx"
    publish(target / "value.json", {"sample": 1})

    def full(*args: Any) -> None:
        raise OSError(errno.ENOSPC, "injected bounded write failure")

    monkeypatch.setattr("ops_reliability.assets.shutil.copyfileobj", full)
    with pytest.raises(OSError, match="injected"):
        assets.commit(
            target,
            {"value.json": target / "value.json"},
            {"id": 1},
            Lease(30),
            primary_root=a,
            backup_root=b,
        )
    assert not (target / "receipt.json").exists()
    assert read(target / "value.json") == {"sample": 1}


def test_expired_unit_never_publishes_pointer(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    target = a / "tx"
    publish(target / "data.json", {"id": 1})
    lease = Lease(0.005)
    time.sleep(0.01)
    with pytest.raises(TimeoutError):
        assets.commit(
            target, {"data.json": target / "data.json"}, {}, lease, primary_root=a, backup_root=b
        )
    assert not (target / "receipt.json").exists()


def test_full_state_and_actual_next_gradient_exact() -> None:
    model, updater, collector, config = build_runtime(PRIMARY / "inputs", 0)
    warmup, _ = collector.collect(16)
    updater.update(warmup)
    point = snapshot(model, updater, collector, config, 0, 0)
    next_batch, _ = collector.collect(16)
    expected_metrics = updater.update(next_batch)
    expected = snapshot(model, updater, collector, config, 0, 0)
    restored, optimizer, runtime, resumed_config = build_runtime(PRIMARY / "inputs", 0, point)
    actual_batch, _ = runtime.collect(16)
    actual_metrics = optimizer.update(actual_batch)
    equal(vars(next_batch), vars(actual_batch))
    equal(expected_metrics, actual_metrics)
    equal(
        decoded_state(expected),
        decoded_state(snapshot(restored, optimizer, runtime, resumed_config, 0, 0)),
    )


def test_snapshot_is_independent_and_rng_damage_rejected() -> None:
    model, updater, collector, config = build_runtime(PRIMARY / "inputs", 1)
    collector.collect(2)
    point = snapshot(model, updater, collector, config, 1, 0)
    old = point["collector"]["fields"]["episodes_started"]
    collector.episodes_started += 1
    assert point["collector"]["fields"]["episodes_started"] == old
    point["rng"].pop("numpy")
    with pytest.raises(ValueError, match="complete"):
        build_runtime(PRIMARY / "inputs", 1, point)


def test_collector_field_omission_is_not_silently_accepted() -> None:
    _, _, collector, _ = build_runtime(PRIMARY / "inputs", 2)
    collector.collect(1)
    value = collector_snapshot(collector)
    value["fields"].pop("_initialized")
    with pytest.raises(ValueError, match="incomplete"):
        restore_collector(collector, value)


def test_numeric_mismatch_is_not_repairable() -> None:
    import numpy as np

    with pytest.raises(FloatingPointError):
        finite(np.array([float("nan")]))
    with pytest.raises(ValueError, match="array differs"):
        equal(np.array([1]), np.array([2]))


def test_clock_rollback_does_not_refund_elapsed(monkeypatch: Any) -> None:
    wall, monotonic = [1000.0], [50.0]
    monkeypatch.setattr("ops_reliability.common.time.time", lambda: wall[0])
    monkeypatch.setattr("ops_reliability.common.time.monotonic", lambda: monotonic[0])
    lease = Lease(10, 1100)
    wall[0], monotonic[0] = 900, 61
    with pytest.raises(TimeoutError):
        lease.check()


def test_clock_forward_does_not_cross_absolute_cutoff(monkeypatch: Any) -> None:
    wall, monotonic = [1000.0], [50.0]
    monkeypatch.setattr("ops_reliability.common.time.time", lambda: wall[0])
    monkeypatch.setattr("ops_reliability.common.time.monotonic", lambda: monotonic[0])
    lease = Lease(10, 1005)
    wall[0] = 1006
    with pytest.raises(TimeoutError):
        lease.check()
    wall[0] = 900
    with pytest.raises(TimeoutError):
        lease.check()


def test_unit_gate_ignores_total_forecast_but_keeps_save_time() -> None:
    total_remaining_estimate = 100_000
    assert total_remaining_estimate > 100
    assert common.may_dispatch(30, 10, 1100, now=1000)
    assert not common.may_dispatch(95, 10, 1100, now=1000)


def test_support_fault_has_exact_repair_scope(tmp_path: Path) -> None:
    path = tmp_path / "launch.py"
    path.write_text("READY = False\n", encoding="utf-8")
    with pytest.raises(SupportFault):
        ready(path)
    path.write_text("READY = True\n", encoding="utf-8")
    ready(path)
    path.write_text("READY = 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ready(path)


def test_true_competing_writers_same_identity_and_conflict(tmp_path: Path) -> None:
    code = """
import sys,time
from pathlib import Path
from ops_reliability.common import register,publish
register('concurrent_receipt_fixture')
base=Path(sys.argv[1]); label=sys.argv[2]
(base/(label+'.ready')).write_text('ready')
while not (base/'go').exists(): time.sleep(.005)
publish(base/'identity.json',{'pid':42,'created_ticks':'134374951430084597'})
"""
    children = [
        subprocess.Popen(
            [sys.executable, "-B", "-c", code, str(tmp_path), str(i)],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for i in range(3)
    ]
    try:
        deadline = time.monotonic() + 15
        while len(list(tmp_path.glob("*.ready"))) < 3:
            if time.monotonic() >= deadline:
                raise TimeoutError("concurrent writers never reached barrier")
            time.sleep(0.01)
        (tmp_path / "go").write_text("release", encoding="utf-8")
        for child in children:
            assert child.wait(timeout=10) == 0
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
    before = (tmp_path / "identity.json").read_bytes()
    with pytest.raises(ValueError, match="conflict"):
        publish(tmp_path / "identity.json", {"pid": 43, "created_ticks": "134374951430084597"})
    assert (tmp_path / "identity.json").read_bytes() == before


def test_status_cli_is_readonly() -> None:
    before = {str(p): (sha(p), p.stat().st_mtime_ns) for p in EVIDENCE.rglob("*.json")}
    result = subprocess.run(
        [sys.executable, "-B", "scripts/ops_reliability.py", "status"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=20,
    )
    assert "phase" in json.loads(result.stdout)
    after = {str(p): (sha(p), p.stat().st_mtime_ns) for p in EVIDENCE.rglob("*.json")}
    assert before == after


def test_long_chinese_path_and_utf8_receipt(tmp_path: Path) -> None:
    path = tmp_path / ("路径" * 35) / ("路径" * 35) / ("路径" * 35) / "结果.json"
    publish(path, {"策略": "F21", "结果": "保全"})
    assert read(path) == {"策略": "F21", "结果": "保全"}
    copy_verified(path, tmp_path / "copy.json")
    assert sha(path) == sha(tmp_path / "copy.json")


def test_orphan_backup_receipt_does_not_block_safe_new_attempt(
    tmp_path: Path, monkeypatch: Any
) -> None:
    a, b = tmp_path / "primary", tmp_path / "backup"
    target = a / "runs/tx"
    publish(target / "attempt1/data.json", {"value": 1})
    lease = Lease(30)
    calls = [0]
    original_check = lease.check

    def interrupted() -> None:
        calls[0] += 1
        if calls[0] == 3:
            raise TimeoutError("injected after backup receipt, before commit")
        original_check()

    monkeypatch.setattr(lease, "check", interrupted)
    with pytest.raises(TimeoutError, match="injected"):
        assets.commit(
            target,
            {"attempt1/data.json": target / "attempt1/data.json"},
            {"id": 1},
            lease,
            primary_root=a,
            backup_root=b,
        )
    assert not (target / "receipt.json").exists()
    publish(target / "attempt2/data.json", {"value": 1})
    assets.commit(
        target,
        {"attempt2/data.json": target / "attempt2/data.json"},
        {"id": 1},
        Lease(30),
        primary_root=a,
        backup_root=b,
    )
    assert assets.verify_transaction(target, primary_root=a, backup_root=b)["identity"]["id"] == 1
    assert len(list((b / "runs/tx/receipts").glob("*.json"))) == 2
    assert read(target / "attempt1/data.json") == {"value": 1}


def test_cleanup_reference_check_refuses_retained_source() -> None:
    result = assets.cleanup_references(common.ROOT, ["ops_reliability/training.py"])
    assert result["status"] == "REFUSED_REFERENCED" and not result["deletion_performed"]


def test_duplicate_launch_refused_without_overwrite(tmp_path: Path) -> None:
    claim = tmp_path / "launch_claim.json"
    common.exclusive_claim(claim, {"protocol": "OPS_RELIABILITY_01", "owner": "first"})
    old = claim.read_bytes()
    with pytest.raises(ValueError, match="duplicate launch"):
        common.exclusive_claim(claim, {"protocol": "OPS_RELIABILITY_01", "owner": "first"})
    assert claim.read_bytes() == old


def test_old_temporary_suffix_boundary_reproduced_then_fixed(tmp_path: Path) -> None:
    old_common = subprocess.check_output(
        ["git", "show", "c97ca79:ops_reliability/common.py"], timeout=10
    ).decode("utf-8")
    old_assets = subprocess.check_output(
        ["git", "show", "c97ca79:ops_reliability/assets.py"], timeout=10
    ).decode("utf-8")
    original_functions: list[ast.stmt] = []
    for original_source, name in [(old_common, "io_path"), (old_assets, "copy_verified")]:
        original_functions.append(
            next(
                n
                for n in ast.parse(original_source).body
                if isinstance(n, ast.FunctionDef) and n.name == name
            )
        )
    namespace: dict[str, Any] = {"Path": Path, "os": os, "shutil": shutil, "uuid": uuid, "sha": sha}
    exec(
        compile(ast.Module(body=original_functions, type_ignores=[]), "original_c97ca79", "exec"),
        namespace,
    )
    source = tmp_path / "source.json"
    publish(source, {"boundary": "real filesystem"})
    count = 219 - len(str(tmp_path / "" / "data.json")) - 1
    target = tmp_path / ("x" * count) / "data.json"
    assert len(str(target)) == 219
    with pytest.raises(OSError):
        namespace["copy_verified"](source, target)
    copy_verified(source, target)
    assert sha(source) == sha(target)


def test_preproduction_repair_use_cannot_reset_at_launch(tmp_path: Path, monkeypatch: Any) -> None:
    from ops_reliability.control import preproduction_budget

    monkeypatch.setattr("ops_reliability.control.EVIDENCE", tmp_path)
    directory = tmp_path / "preproduction_repairs"
    started = directory / "01.started.json"
    publish(started, {"attempt": 1})
    with pytest.raises(ValueError, match="unfinished"):
        preproduction_budget("new-frozen-sha")
    publish(
        directory / "01.finished.json",
        {
            "started_sha256": sha(started),
            "status": "PASS",
            "elapsed_seconds": 12.5,
            "new_manifest_sha256": "new-frozen-sha",
        },
    )
    budget = preproduction_budget("new-frozen-sha")
    assert budget["used_attempts"] == 1 and budget["remaining_attempts"] == 1
    assert budget["remaining_seconds"] == 5387.5
    with pytest.raises(ValueError, match="qualify"):
        preproduction_budget("wrong-source")
