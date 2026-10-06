"""Real pool-ratio updates and cross-window transaction recovery."""

from __future__ import annotations

import base64
import dataclasses
import pickle
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from scripts import stage_f27 as protocol
from scripts import train_stage_f27 as runner
from scripts.stage_f20 import atomic_json, file_sha256
from scripts.stage_f21 import ProtocolViolation
from scripts.train_stage_f20 import _digest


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
            **protocol.execution_window(now, now + 3600),
            "window_id": "0001",
            "manifest_hash": file_sha256(path / "manifest.json"),
            "previous_closure_sha256": None,
        },
    )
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


def test_fixed_curricula_window_and_fairness() -> None:
    assert len(protocol.RUN_IDS) == 6
    p20, f20 = protocol.curriculum("P20")
    p10, f10 = protocol.curriculum("P10")
    assert p20["FROZEN_POOL"] == 0.20 and p10["FROZEN_POOL"] == 0.10
    assert sum(p20.values()) == pytest.approx(1)
    assert f20["FROZEN_POOL"] == pytest.approx(0.15)
    assert f10["FROZEN_POOL"] == pytest.approx(0.075)
    window = protocol.execution_window(protocol.FIRST_STOP_AT - 7200, protocol.FIRST_STOP_AT)
    assert window["dispatch_stop_at"] == protocol.FIRST_STOP_AT - 1800
    assert window["compute_finish_at"] == protocol.FIRST_STOP_AT - 900
    for start in (float("nan"), protocol.FIRST_STOP_AT - 1800):
        with pytest.raises(ValueError):
            protocol.execution_window(start, protocol.FIRST_STOP_AT)
    cursors = dict.fromkeys(protocol.RUN_IDS, 65536)
    assert protocol.next_barrier(131072, cursors, []) == 65536
    cursors["s0P10"] += 2048
    assert protocol.next_barrier(131072, cursors, [65536]) == 131072
    with pytest.raises(ProtocolViolation):
        protocol.next_barrier(131072, cursors, [])


@pytest.mark.parametrize("arm", ("P20", "P10"))
def test_sample_accounting_and_pool_floors(arm: str) -> None:
    targets, _floors = protocol.curriculum(arm)
    samples = {k: round(v * protocol.TARGET_SAMPLES) for k, v in targets.items()}
    samples[protocol.OLD_ORDER[0]] += protocol.TARGET_SAMPLES - sum(samples.values())
    assert protocol.validate_distribution(samples, arm)["status"] == "PASS"
    bad = {**samples, "FROZEN_POOL": 0}
    bad[protocol.OLD_ORDER[0]] += samples["FROZEN_POOL"]
    with pytest.raises(ProtocolViolation):
        protocol.validate_distribution(bad, arm)
    with pytest.raises(ProtocolViolation):
        protocol.validate_distribution({**samples, "FROZEN_POOL": True}, arm)


@pytest.mark.parametrize("run_id", ("s0P20", "s0P10"))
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
    runner.ensure_window(resumed_root, time.time() + 3600, True)
    assert runner.recovery_identity(resumed_root, run_id, "INSTRUMENT") == old_identity
    assert "deadline_at" not in dataclasses.asdict(old_identity)
    with pytest.raises(ProtocolViolation, match="lease"):
        runner.validate_lease(resumed_root, old_lease)
    code = (
        "import sys; from pathlib import Path; "
        "from scripts import train_stage_f27 as r; "
        "from tests.training.test_stage_f27_training import lease; "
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


def test_p20_matches_f25_low_lr_two_full_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.training.f27_legacy_web_compat import authenticated_archived_web_view

    authenticated_archived_web_view(monkeypatch)
    from tests.training.test_stage_f25_training import _instrument_root, _lease

    from puerto_rico.rl.stage_f4 import capture_f4_rng_state

    root = instrument_root(tmp_path / "f27")
    old_root = _instrument_root(tmp_path / "f25")
    runtime = runner.build_runtime(root, "s0P20", "INSTRUMENT")
    prior = runner.origin.build_runtime(old_root, "s0L", "INSTRUMENT")
    assert _digest(runtime["optimizer"].state_dict()) == _digest(prior["optimizer"].state_dict())
    for before in (0, 2048):
        rng = capture_f4_rng_state(runtime["collector"].lanes)
        runner.execute_one_update(runtime, lease(root, "s0P20", before))
        runner.restore_f4_rng_state(rng, prior["collector"].lanes)
        runner.origin.execute_one_update(prior, _lease("s0L", before))
        assert _digest(runtime["model"].state_dict()) == _digest(prior["model"].state_dict())
        assert _digest(runtime["optimizer"].state_dict()) == _digest(
            prior["optimizer"].state_dict()
        )


def test_window_overlap_old_protocol_and_source_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "guard")
    with pytest.raises(runner.NeedsHandoff):
        runner.ensure_window(root, time.time() + 4000, True)
    monkeypatch.setattr(runner, "source_identity", lambda: {"changed": True})
    monkeypatch.setattr(
        runner, "build_policy", lambda _config: pytest.fail("weight construction occurred")
    )
    with pytest.raises(ProtocolViolation, match="source"):
        runner.build_runtime(root, "s0P10", "INSTRUMENT")
    value = runner.read_json(root / "manifest.json")
    atomic_json(root / "manifest.json", {**value, "protocol": runner.origin.PROTOCOL})
    with pytest.raises(ProtocolViolation):
        runner.validate_manifest(root)


def test_watchdog_reaps_persistently_registered_orphan(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "orphan")
    controller = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read(1)"], stdin=subprocess.PIPE
    )
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        stamp = runner.process_start(controller.pid)
        runner.register_process(root, child.pid, "test_orphan", owner_pid=controller.pid)
        controller.stdin.write(b"x")
        controller.stdin.flush()
        controller.wait(timeout=10)
        runner.watchdog(root, controller.pid, stamp, "0001")
        child.wait(timeout=5)
        evidence = list((root / "windows/0001/cleanups").glob("*.json"))
        assert runner.read_json(evidence[0])["survivors"] == []
        assert not runner.process_running(child.pid, runner.process_start(child.pid) or -1)
    finally:
        for process in (controller, child):
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)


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
    runner.ensure_window(root, time.time() + 3600, True)
    repeated = runner.run_training_wave(
        root, protocol.WAVES[0], 4096, "INSTRUMENT", runner.active_window(root)["compute_finish_at"]
    )
    assert repeated == result
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


def test_identity_changes_lr_arm_or_curriculum_are_rejected(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "identity")
    identity = runner.recovery_identity(root, "s0P10", "INSTRUMENT")
    for bad in (
        dataclasses.replace(identity, learning_rate=3e-4),
        dataclasses.replace(identity, arm="P20"),
        dataclasses.replace(identity, protocol=runner.origin.PROTOCOL),
        dataclasses.replace(identity, curriculum_hash="a" * 64),
    ):
        with pytest.raises(ProtocolViolation):
            bad.validate()


def test_immutable_json_semantics_and_conflicts(tmp_path: Path) -> None:
    path = tmp_path / "fixed.json"
    runner.write_once(path, {"array": ("P20", "P10"), "scalar": 1})
    before = path.read_bytes(), path.stat().st_mtime_ns
    runner.write_once(path, {"scalar": 1, "array": ["P20", "P10"]})
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    for changed in (
        {"array": ["P10", "P20"], "scalar": 1},
        {"array": ["P20", "P10"], "scalar": True},
    ):
        with pytest.raises(ProtocolViolation):
            runner.write_once(path, changed)


def test_waitable_process_identity_rejects_reused_pid(tmp_path: Path) -> None:
    child = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read(1)"], stdin=subprocess.PIPE
    )
    try:
        created = runner.process_start(child.pid)
        assert created is not None
        assert not runner.terminate_registered(child.pid, created + 10, time.time() + 5)
        assert child.poll() is None
        assert runner.terminate_registered(child.pid, created, time.time() + 5)
        child.wait(timeout=5)
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)


def test_receipt_window_bounds_and_strict_manifest_types(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "receipt")
    receipt = lease(root, "s0P10", 0)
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


def test_watchdog_records_observed_descendant_after_controller_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "observed")
    script = (
        "import subprocess,sys; "
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "print(p.pid,flush=True); sys.stdin.read(1)"
    )
    controller = subprocess.Popen(
        [sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    child_pid = int(controller.stdout.readline())
    created = runner.process_start(controller.pid)
    child_created = runner.process_start(child_pid)
    observed = threading.Event()
    original = runner.register_process
    errors = []

    def register(*args, **kwargs):
        result = original(*args, **kwargs)
        if result["pid"] == child_pid:
            observed.set()
        return result

    monkeypatch.setattr(runner, "register_process", register)

    def watch():
        try:
            runner.watchdog(root, controller.pid, created, "0001")
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=watch)
    thread.start()
    try:
        assert observed.wait(timeout=10), "watchdog never registered the actual child"
        controller.stdin.write("x")
        controller.stdin.flush()
        controller.wait(timeout=5)
        thread.join(timeout=10)
        assert not thread.is_alive() and not errors
        assert not runner.process_running(child_pid, child_created)
        path = next((root / "windows/0001/cleanups").glob("*.json"))
        assert str(child_pid) in runner.read_json(path)["registered_descendants"]
    finally:
        if controller.poll() is None:
            controller.terminate()
        controller.wait(timeout=5)
        if child_created is not None:
            runner.terminate_registered(child_pid, child_created, time.time() + 5)
        thread.join(timeout=10)


def test_authenticated_historical_view_rejects_engine_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import diagnose_stage_f19 as diagnostic
    from tests.training.f27_legacy_web_compat import f18_authenticated_source_view

    f18_authenticated_source_view(monkeypatch)
    original = diagnostic.f18.file_hash
    engine = (runner.ROOT / "src/puerto_rico/core/engine.py").resolve()

    def changed(path: Path) -> str:
        return "0" * 64 if Path(path).resolve() == engine else original(path)

    monkeypatch.setattr(diagnostic.f18, "file_hash", changed)
    with pytest.raises(ValueError, match="protected historical source"):
        diagnostic.f18.source_identity()


def test_local_commit_gate_rejects_untracked_code_and_ignores_remote_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "git_fixture"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True, timeout=15)

    git("init", "-b", "codex/f27-fixture")
    git(
        "-c",
        "user.name=F27 fixture",
        "-c",
        "user.email=f27@example.invalid",
        "commit",
        "--allow-empty",
        "-m",
        "test: fixture base",
    )
    execution = repo / "execution.py"
    execution.write_text("# isolated local backup fixture\n", encoding="utf-8")
    root = tmp_path / "backup"
    source = {"protocol": runner.PROTOCOL, "files": {"execution.py": file_sha256(execution)}}
    atomic_json(root / "source_manifest.json", source)
    monkeypatch.setattr(runner, "ROOT", repo)
    monkeypatch.setattr(runner, "source_identity", lambda: source)
    with pytest.raises(subprocess.CalledProcessError):
        runner.verify_local_commit(root)
    git("add", "execution.py")
    git(
        "-c",
        "user.name=F27 fixture",
        "-c",
        "user.email=f27@example.invalid",
        "commit",
        "-m",
        "test: tracked execution",
    )
    atomic_json(
        root / "remote_backup.json",
        {"backup_status": "PUSH_PENDING", "reason": "test-only timeout"},
    )
    assert runner.verify_local_commit(root)["status"] == "VERIFIED"
