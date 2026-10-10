"""F31 actual updates, complete state restoration and immutable identity."""

from __future__ import annotations

import base64
import dataclasses
import functools
import pickle
import subprocess
import sys
import time
from pathlib import Path

import pytest
from scripts import stage_f31 as protocol
from scripts import train_stage_f31 as runner
from scripts.stage_f20 import atomic_json, file_sha256
from scripts.stage_f21 import ProtocolViolation
from scripts.train_stage_f20 import _digest

_input_reader = runner.verify_inputs


@functools.lru_cache(maxsize=1)
def verified_fixture_inputs():
    """Authenticate shared immutable historical inputs once for these instrument fixtures."""
    return _input_reader()


def test_ten_run_barriers_and_deadline_reserves() -> None:
    assert len(protocol.RUN_IDS) == 10
    cursors = dict.fromkeys(protocol.RUN_IDS, 0)
    assert protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, []) == 65536
    cursors["s0U"] = 131072
    with pytest.raises(ProtocolViolation):
        protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, [])
    cursors = dict.fromkeys(protocol.RUN_IDS, 65536)
    assert protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, [65536]) == 131072
    window = {
        **protocol.execution_window(protocol.FIRST_STOP_AT - 86400, protocol.FIRST_STOP_AT),
        "window_id": "0001",
    }
    schedule = protocol.phase_schedule(window, [100.0] * 8)
    assert schedule["g5_reserve_seconds"] == 9000
    assert schedule["evaluation_finish_at"] == protocol.FIRST_STOP_AT - 16200
    assert schedule["validation_finish_at"] == protocol.FIRST_STOP_AT - 7200
    assert window["compute_finish_at"] == protocol.FIRST_STOP_AT - 3600
    with pytest.raises(ValueError):
        protocol.execution_window(protocol.FIRST_STOP_AT - 3600, protocol.FIRST_STOP_AT)


@pytest.mark.parametrize("phase", ("FORMAL", "EVALUATION"))
def test_production_phase_lease_and_historical_receipt_bounds(
    tmp_path: Path, monkeypatch, phase: str
) -> None:
    root = instrument_root(tmp_path / phase)
    monkeypatch.setattr(runner, "RUN_ROOT", root)
    now = time.time()
    value = lease(root, "s0R", 0)
    if phase == "FORMAL":
        schedule = {"training_finish_at": now + 650, "training_dispatch_stop_at": now + 100}
        monkeypatch.setattr(runner, "freeze_training_schedule", lambda _root: schedule)
        atomic_json(root / "windows/0001/training_schedule.json", schedule)
        value["task_id"] = "train/FORMAL/s0R/000002048"
    else:
        schedule = {"evaluation_finish_at": now + 650, "evaluation_dispatch_stop_at": now + 100}
        monkeypatch.setattr(runner, "frozen_phase_schedule", lambda _root: schedule)
        atomic_json(root / "windows/0001/phase_schedule.json", schedule)
        value["task_id"] = "eval/EVALUATION/000/M2_SSS/s0R"
    runner.validate_lease(root, value)
    runner.verify_receipt_window(root, value)
    late = {**value, "deadline_at": now + 700}
    with pytest.raises(ProtocolViolation, match="phase cutoff"):
        runner.validate_lease(root, late)
    with pytest.raises(ProtocolViolation, match="phase cutoff"):
        runner.verify_receipt_window(root, late)


def test_local_blob_gate_rejects_assume_unchanged(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path / "git_repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)

    git("init", "--initial-branch=codex/f31-unit")
    git("config", "user.name", "F31 unit")
    git("config", "user.email", "f31-unit@example.invalid")
    code = repo / "execution.py"
    code.write_text("value = 1\n", encoding="utf-8")
    git("add", "execution.py")
    git("commit", "-m", "test: seed execution blob")
    root = repo / "run"
    root.mkdir()
    atomic_json(root / "source_manifest.json", {"files": {"execution.py": file_sha256(code)}})
    monkeypatch.setattr(runner, "ROOT", repo)
    monkeypatch.setattr(
        runner, "verify_source", lambda _root: file_sha256(root / "source_manifest.json")
    )
    verified = runner.verify_local_commit(root)
    assert set(verified["file_git_blobs"]) == {"execution.py"}
    git("update-index", "--assume-unchanged", "execution.py")
    code.write_text("value = 2\n", encoding="utf-8")
    assert not git("diff", "--name-only").stdout
    with pytest.raises(ProtocolViolation, match="committed execution bytes"):
        runner.verify_local_commit(root)


def instrument_root(path: Path, target: int = 4096) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    now = time.time()
    atomic_json(
        path / "manifest.json",
        {**protocol.experiment_spec(), "run_kind": "INSTRUMENT", "started_at": now},
    )
    atomic_json(
        path / "windows/0001/window.json",
        {
            **protocol.execution_window(now, now + 14400),
            "window_id": "0001",
            "manifest_hash": file_sha256(path / "manifest.json"),
            "previous_closure_sha256": None,
        },
    )
    with pytest.MonkeyPatch.context() as context:
        context.setattr(runner, "verify_inputs", verified_fixture_inputs)
        runner.freeze_input_and_source(path)
    used = runner.read_json(runner.origin.RUN_ROOT / "seed_manifest.json")["namespaces"][
        "EVALUATION"
    ]["base"]
    atomic_json(
        path / "seed_manifest.json",
        {
            "protocol": protocol.PROTOCOL,
            "namespaces": {"INSTRUMENT": {"base": used, "stride": 1, "count": 1}},
            "instrument_reservation": [
                protocol.INSTRUMENT_BASE,
                protocol.SEED_STRIDE,
                protocol.INSTRUMENT_COUNT,
            ],
        },
    )
    atomic_json(
        path / "instrument_spec.json",
        {"protocol": protocol.PROTOCOL, "run_kind": "INSTRUMENT", "target_samples": target},
    )
    return path


def lease(root: Path, run_id: str, before: int) -> dict:
    now = time.time()
    return {
        "task_id": f"train/INSTRUMENT/{run_id}/{before + 2048:09d}",
        "run_id": run_id,
        "from_samples": before,
        "to_samples": before + 2048,
        "dispatched_at": now,
        "deadline_at": now + 600,
        "window_id": runner.active_window(root)["window_id"],
        "window_hash": runner.window_hash(root),
    }


def close_window(root: Path) -> None:
    # Test fixture closes only after its synchronous update or bounded child exits.
    atomic_json(root / "execution_status.json", {"status": "PAUSED", "window_id": "0001"})
    atomic_json(root / "windows/0001/pause_result.json", {"status": "PAUSED", "window_id": "0001"})
    atomic_json(
        root / "windows/0001/closure.json",
        {
            "safe_to_sleep": True,
            "survivors": [],
            "ended_at": time.time(),
            "window_id": "0001",
            "window_hash": runner.window_hash(root),
            "window_result_sha256": file_sha256(root / "windows/0001/pause_result.json"),
            "lock_released": True,
        },
    )


def semantic_payload(path: Path) -> dict:
    payload = runner.require_torch().load(path, map_location="cpu", weights_only=False)
    stage = payload["stage_f24_state"]
    collector = stage["collector_state"]
    collector = {
        **collector,
        "lanes": [
            {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
            for lane in collector["lanes"]
        ],
    }
    rollout = {
        k: v
        for k, v in stage["last_rollout"].items()
        if k not in {"rollout_seconds", "env_steps_per_second"}
    }
    return {
        **{
            k: payload[k]
            for k in ("model_state", "optimizer_state", "global_env_steps", "update_count")
        },
        "collector_state": collector,
        "opponents": stage["opponents"],
        "added_samples": stage["added_samples"],
        "added_updates": stage["added_updates"],
        "last_rollout": rollout,
        "last_update": stage["last_update"],
        "last_role_samples": stage["last_role_samples"],
    }


@pytest.mark.parametrize("run_id", ("s0U", "s0R"))
def test_two_real_updates_exact_after_cross_process_new_window(tmp_path: Path, run_id: str) -> None:
    direct_root = instrument_root(tmp_path / "direct")
    resumed_root = instrument_root(tmp_path / "resumed")
    direct = runner.build_runtime(direct_root, run_id, "INSTRUMENT")
    for before in (0, 2048):
        runner.execute_one_update(direct, lease(direct_root, run_id, before))
    first = runner.build_runtime(resumed_root, run_id, "INSTRUMENT")
    old_identity = first["identity"]
    old_lease = lease(resumed_root, run_id, 0)
    runner.execute_one_update(first, old_lease)
    close_window(resumed_root)
    runner.ensure_window(resumed_root, time.time() + 14400, True)
    assert runner.recovery_identity(resumed_root, run_id, "INSTRUMENT") == old_identity
    assert "deadline_at" not in dataclasses.asdict(old_identity)
    with pytest.raises(ProtocolViolation, match="lease"):
        runner.validate_lease(resumed_root, old_lease)
    code = (
        "import sys; from pathlib import Path; "
        "from scripts import train_stage_f31 as r; "
        "from tests.training.test_stage_f31_training import lease; "
        "root=Path(sys.argv[1]); run=sys.argv[2]; "
        "x=r.build_runtime(root,run,'INSTRUMENT'); "
        "r.execute_one_update(x,lease(root,run,2048))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code, str(resumed_root), run_id],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert completed.returncode == 0, completed.stderr
    store = runner.GenerationStore(resumed_root / "instrument" / run_id, old_identity)
    left = semantic_payload(direct["store"].committed_checkpoint())
    right = semantic_payload(store.committed_checkpoint())
    for key in left:
        assert _digest(left[key]) == _digest(right[key]), key


def test_pause_consumed_once_and_status_does_not_create(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    assert runner.status(missing)["status"] == "NOT_STARTED" and not missing.exists()
    with pytest.raises(FileNotFoundError):
        runner.request_pause(missing)
    root = instrument_root(tmp_path / "pause")
    request = runner.request_pause(root)
    assert runner.request_pause(root)["request_id"] == request["request_id"]
    assert runner.pause_requested(root)
    result = runner.finish_pause(root, "USER_REQUEST")
    assert result["status"] == "ENGINEERING_CHECKPOINT"
    assert not runner.pause_requested(root)
    assert not (root / "final.json").exists()


def test_four_real_workers_completed_wave_reentry_keeps_timing(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "wave")
    result = runner.run_training_wave(
        root, protocol.WAVES[0], 4096, "INSTRUMENT", runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "PASS" and set(result["cursors"].values()) == {4096}
    path = root / "instrument" / f"wave_000004096_{'_'.join(protocol.WAVES[0])}.json"
    before = path.read_bytes(), path.stat().st_mtime_ns
    close_window(root)
    runner.ensure_window(root, time.time() + 14400, True)
    repeated = runner.run_training_wave(
        root, protocol.WAVES[0], 4096, "INSTRUMENT", runner.active_window(root)["compute_finish_at"]
    )
    assert repeated == result
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


def test_identity_changes_lr_arm_or_curriculum_are_rejected(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "identity")
    identity = runner.recovery_identity(root, "s0R", "INSTRUMENT")
    for bad in (
        dataclasses.replace(identity, learning_rate=3e-4),
        dataclasses.replace(identity, arm="U"),
        dataclasses.replace(identity, protocol=runner.origin.PROTOCOL),
        dataclasses.replace(identity, curriculum_hash="a" * 64),
    ):
        with pytest.raises(ProtocolViolation):
            bad.validate()


def test_immutable_json_semantics_and_conflicts(tmp_path: Path) -> None:
    path = tmp_path / "fixed.json"
    runner.write_once(path, {"array": ("U", "R"), "scalar": 1})
    before = path.read_bytes(), path.stat().st_mtime_ns
    runner.write_once(path, {"scalar": 1, "array": ["U", "R"]})
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    for changed in (
        {"array": ["R", "U"], "scalar": 1},
        {"array": ["U", "R"], "scalar": True},
    ):
        with pytest.raises(ProtocolViolation):
            runner.write_once(path, changed)


def test_receipt_window_bounds_and_strict_manifest_types(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "receipt")
    receipt = lease(root, "s0R", 0)
    runner.verify_receipt_window(root, receipt)
    for bad in (
        {**receipt, "window_hash": "a" * 64},
        {**receipt, "deadline_at": receipt["dispatched_at"] + 901},
    ):
        with pytest.raises(ProtocolViolation):
            runner.verify_receipt_window(root, bad)
    manifest = runner.read_json(root / "manifest.json")
    atomic_json(root / "manifest.json", {**manifest, "training_started": 0})
    with pytest.raises(ProtocolViolation):
        runner.validate_manifest(root)


def test_both_arms_begin_with_identical_core_collector_and_rng(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "paired_initial")
    c = runner.build_runtime(root, "s0U", "INSTRUMENT")
    for lane in c["collector"].lanes:
        c["collector"]._start_lane(lane)
    c["collector"]._initialized = True
    c_state = c["collector"].state_snapshot()
    c_state.pop("phase")  # Provenance identifies the arm, not a game-state difference.
    left = {
        "model": c["model"].state_dict(),
        "adam": c["optimizer"].state_dict(),
        "collector": c_state,
        "opponents": runner.snapshot_opponents(c["collector"]),
    }
    k = runner.build_runtime(root, "s0R", "INSTRUMENT")
    for lane in k["collector"].lanes:
        k["collector"]._start_lane(lane)
    k["collector"]._initialized = True
    k_state = k["collector"].state_snapshot()
    k_state.pop("phase")
    right = {
        "model": k["model"].state_dict(),
        "adam": k["optimizer"].state_dict(),
        "collector": k_state,
        "opponents": runner.snapshot_opponents(k["collector"]),
    }
    for field in left:
        assert _digest(left[field]) == _digest(right[field]), field
    assert c["updater"].other_coefficient == k["updater"].other_coefficient == 0.10
    assert c["updater"].role_coefficient == 0.10 and k["updater"].role_coefficient == 0.30
