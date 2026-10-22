"""F25 real learning-rate, transaction and controller regressions."""

from __future__ import annotations

import base64
import multiprocessing
import pickle
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from scripts import train_stage_f25 as runner
from scripts.stage_f20 import atomic_json
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f25 import (
    ARM_LR,
    SAFE_OFF_AT,
    TARGET_SAMPLES,
    choose_budget,
    initial_clock,
    next_barrier,
    validate_core_config,
)
from scripts.train_stage_f20 import _digest

from puerto_rico.rl.ppo import require_torch


def test_fixed_clock_budget_and_barrier() -> None:
    start = SAFE_OFF_AT - 12 * 3600
    clock = initial_clock(start)
    assert SAFE_OFF_AT == 1791261000
    assert clock["evaluation_finish_at"] == SAFE_OFF_AT - 3600
    assert clock["validation_finish_at"] == SAFE_OFF_AT - 300
    assert clock["watchdog_reap_at"] == SAFE_OFF_AT - 60
    choice = choose_budget(clock, start + 600, 650, [12000, 13000, 14896.900481])
    assert choice is not None and choice["target_samples"] == TARGET_SAMPLES
    assert choose_budget(clock, SAFE_OFF_AT - 3 * 3600, 650, [12000, 13000, 14896.900481]) is None
    with pytest.raises(ValueError):
        choose_budget(clock, start, 650, [0, 1, 2])
    cursors = dict.fromkeys(runner.RUN_IDS, 65536)
    assert next_barrier(TARGET_SAMPLES, cursors, []) == 65536
    assert next_barrier(TARGET_SAMPLES, {**cursors, "s0L": 67584}, [65536]) == TARGET_SAMPLES
    with pytest.raises(ProtocolViolation):
        next_barrier(TARGET_SAMPLES, {**cursors, "s0L": 67584}, [])


def test_historical_listed_source_and_vintage_clock_are_isolated(tmp_path: Path) -> None:
    from tests.training.f25_legacy_compat import VintageClock

    now = time.time()
    clock = VintageClock(runner.legacy_component.SAFE_OFF_AT - 6 * 3600)
    assert clock.time() < runner.legacy_component.SAFE_OFF_AT
    assert runner.time.time() >= now
    assert clock.perf_counter is time.perf_counter
    assert clock.monotonic is time.monotonic
    evidence = runner.verify_v2_seed_evidence()
    assert evidence["committed_training_samples"] == 0
    assert evidence["initialization_episode_cursor"] is None
    for name in (*runner.legacy.V2_EVIDENCE_SHA256, "local_backup.json"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(runner.legacy.V2_ROOT / name, target)
    assert runner.verify_v2_seed_evidence(tmp_path) == evidence
    changed = tmp_path / "source_manifest.json"
    changed.write_bytes(changed.read_bytes() + b" ")
    with pytest.raises(ProtocolViolation, match="historical artifact changed"):
        runner.verify_v2_seed_evidence(tmp_path)


def test_actual_initialization_only_changes_lr_and_reentry(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "lr")
    r = runner.build_runtime(root, "s0R", "INSTRUMENT")
    low = runner.build_runtime(root, "s0L", "INSTRUMENT")
    assert _digest(r["model"].state_dict()) == _digest(low["model"].state_dict())
    ro, lo = r["optimizer"].state_dict(), low["optimizer"].state_dict()
    assert _digest(ro["state"]) == _digest(lo["state"])
    assert [{k: v for k, v in g.items() if k != "lr"} for g in ro["param_groups"]] == [
        {k: v for k, v in g.items() if k != "lr"} for g in lo["param_groups"]
    ]
    assert all(g["lr"] == ARM_LR["R"] for g in ro["param_groups"])
    assert all(g["lr"] == ARM_LR["L"] for g in lo["param_groups"])
    for runtime in (r, low):
        for lane in runtime["collector"].lanes:
            runtime["collector"]._start_lane(lane)
    states = [runtime["collector"].state_snapshot() for runtime in (r, low)]
    for state in states:
        state.pop("phase", None)
        for lane in state["lanes"]:
            lane["environment"] = pickle.loads(base64.b64decode(lane["environment"]))
    assert _digest(states[0]) == _digest(states[1])
    pair = root / "instrument/s0_initial.json"
    before = pair.read_bytes(), pair.stat().st_mtime_ns
    runner.build_runtime(root, "s0L", "INSTRUMENT")
    assert (pair.read_bytes(), pair.stat().st_mtime_ns) == before


def test_wrong_effective_config_and_adam_lr_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _instrument_root(tmp_path / "wrong")
    runtime = runner.build_runtime(root, "s0L", "INSTRUMENT")
    torch = require_torch()
    parent = torch.load(runner.PARENT, map_location="cpu", weights_only=False)
    with pytest.raises(ProtocolViolation, match="effective config"):
        validate_core_config(parent, runtime["config"])
    parent["config"] = runtime["config"].to_dict()
    with pytest.raises(ProtocolViolation, match="Adam learning rate"):
        validate_core_config(parent, runtime["config"])
    for group in parent["optimizer_state"]["param_groups"]:
        group["lr"] = ARM_LR["L"]
    validate_core_config(parent, runtime["config"])
    identity = runtime["identity"]
    assert identity.learning_rate == ARM_LR["L"]
    from dataclasses import replace

    with pytest.raises(ProtocolViolation):
        replace(identity, protocol=runner.legacy_component.PROTOCOL).validate()


def test_r_matches_f24_pool_two_full_updates(tmp_path: Path) -> None:
    from tests.training.test_stage_f24_training import _instrument_root as old_root
    from tests.training.test_stage_f24_training import _lease as old_lease

    f25 = _instrument_root(tmp_path / "f25")
    f24 = old_root(tmp_path / "f24")
    r = runner.build_runtime(f25, "s0R", "INSTRUMENT")
    b = runner.legacy.build_runtime(f24, "s0B", "INSTRUMENT")
    for before in (0, 2048):
        # The two runtimes share global RNG in one process; restore the complete
        # pre-rollout state before advancing the comparison runtime.
        from puerto_rico.rl.stage_f4 import capture_f4_rng_state

        rng_state = capture_f4_rng_state(r["collector"].lanes)
        runner.execute_one_update(r, _lease("s0R", before))
        runner.restore_f4_rng_state(rng_state, b["collector"].lanes)
        runner.legacy.execute_one_update(b, old_lease("s0B", before))
        assert _digest(r["model"].state_dict()) == _digest(b["model"].state_dict())
        assert _digest(r["optimizer"].state_dict()) == _digest(b["optimizer"].state_dict())


def test_validation_pause_and_old_credentials_refused(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "guard")
    atomic_json(root / "final.json", {"status": "INVALID"})
    for mode in ("all", "pilot", "train", "evaluate", "summarize"):
        with pytest.raises(runner.NeedsHandoff):
            runner.guard_execution_mode(root, mode, False)


def test_watchdog_reaps_registered_child_after_controller_exits(tmp_path: Path) -> None:
    root = tmp_path / "watchdog"
    root.mkdir()
    atomic_json(
        root / "manifest.json",
        {
            "protocol": runner.PROTOCOL,
            **initial_clock(SAFE_OFF_AT - 7 * 3600),
            "workers": 4,
            "torch_threads": 1,
            "run_kind": "EXPERIMENT",
            "training_started": False,
        },
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    controller = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
        stdin=subprocess.PIPE,
        creationflags=flags,
    )
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        creationflags=flags,
    )
    try:
        controller_created = runner.process_start(controller.pid)
        child_created = runner.process_start(child.pid)
        assert controller_created is not None and child_created is not None
        assert not runner.process_running(child.pid, child_created + 10)
        registry = root / (
            f"watchdog_registry_{controller.pid}_{int(controller_created * 1_000_000)}.json"
        )
        atomic_json(
            registry,
            {
                "controller_pid": controller.pid,
                "controller_created": controller_created,
                "descendants": {str(child.pid): child_created},
            },
        )
        assert controller.stdin is not None
        controller.stdin.write(b"x")
        controller.stdin.flush()
        controller.stdin.close()
        controller.wait(timeout=5)
        runner.watchdog(root, controller.pid, controller_created)
        child.wait(timeout=5)
        evidence = runner.read_json(root / "watchdog_cleanup.json")
        assert evidence["status"] == "CONTROLLER_EXIT_CLEANUP"
        assert evidence["survivors"] == {}
    finally:
        for process in (controller, child):
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)


def _instrument_root(path: Path, target: int = 4096) -> Path:
    path.mkdir(parents=True)
    # Instrument identity has its own fixed origin; G5 may run after the
    # formal evaluation cut-off without fabricating a new formal clock.
    stamp = time.time()
    atomic_json(
        path / "manifest.json",
        {
            "protocol": runner.PROTOCOL,
            "started_at": stamp,
            "deadline_at": stamp + 1800,
            "evaluation_finish_at": stamp + 1800,
            "validation_finish_at": stamp + 1800,
            "watchdog_reap_at": stamp + 1740,
            "safe_off_at": stamp + 1800,
            "workers": 4,
            "torch_threads": 1,
            "run_kind": "INSTRUMENT",
            "training_started": False,
        },
    )
    runner.freeze_input_and_source(path)
    atomic_json(
        path / "seed_manifest.json",
        {
            "protocol": runner.PROTOCOL,
            "namespaces": {},
            "instrument_reservation": [
                runner.INSTRUMENT_BASE,
                runner.SEED_STRIDE,
                runner.INSTRUMENT_COUNT,
            ],
        },
    )
    atomic_json(
        path / "instrument_spec.json",
        {
            "protocol": runner.PROTOCOL,
            "run_kind": "INSTRUMENT",
            "target_samples": target,
            "seed_base": runner.INSTRUMENT_BASE,
        },
    )
    return path


def _lease(run_id: str, before: int) -> dict:
    after = before + 2048
    now = time.time()
    return {
        "task_id": f"instrument/{run_id}/{after}",
        "run_id": run_id,
        "from_samples": before,
        "to_samples": after,
        "dispatched_at": now,
        "deadline_at": now + 600,
    }


@pytest.mark.parametrize("run_id", ("s0R", "s0L"))
def test_real_update_matches_next_update_after_cross_process_restore(
    tmp_path: Path, run_id: str
) -> None:
    direct_root = _instrument_root(tmp_path / "direct")
    resumed_root = _instrument_root(tmp_path / "resumed")
    direct = runner.build_runtime(direct_root, run_id, "INSTRUMENT")
    runner.execute_one_update(direct, _lease(run_id, 0))
    runner.execute_one_update(direct, _lease(run_id, 2048))
    first = runner.build_runtime(resumed_root, run_id, "INSTRUMENT")
    runner.execute_one_update(first, _lease(run_id, 0))
    script = (
        "import sys,time; from pathlib import Path; "
        "from scripts import train_stage_f25 as r; "
        "root=Path(sys.argv[1]); run=sys.argv[2]; "
        "x=r.build_runtime(root,run,'INSTRUMENT'); "
        "r.execute_one_update(x,{'task_id':f'instrument/{run}/4096',"
        "'run_id':run,'from_samples':2048,'to_samples':4096,"
        "'dispatched_at':time.time(),'deadline_at':time.time()+600})"
    )
    process = subprocess.run(
        [sys.executable, "-c", script, str(resumed_root), run_id],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert process.returncode == 0, process.stderr
    torch = require_torch()
    left = torch.load(
        direct["store"].committed_checkpoint(), map_location="cpu", weights_only=False
    )
    right_store = runner.GenerationStore(
        resumed_root / "instrument" / run_id,
        runner.recovery_identity(resumed_root, run_id, "INSTRUMENT"),
    )
    right = torch.load(right_store.committed_checkpoint(), map_location="cpu", weights_only=False)
    for name in ("model_state", "optimizer_state", "global_env_steps", "update_count"):
        assert _digest(left[name]) == _digest(right[name]), name
    for name in (
        "collector_state",
        "opponents",
        "added_samples",
        "added_updates",
        "last_rollout",
        "last_update",
        "last_role_samples",
    ):
        values = [payload["stage_f24_state"][name] for payload in (left, right)]
        if name == "collector_state":
            values = [
                {
                    **value,
                    "lanes": [
                        {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
                        for lane in value["lanes"]
                    ],
                }
                for value in values
            ]
        if name == "last_rollout":
            values = [
                {
                    key: item
                    for key, item in value.items()
                    if key not in {"rollout_seconds", "env_steps_per_second"}
                }
                for value in values
            ]
        assert _digest(values[0]) == _digest(values[1]), name


def test_spawned_four_worker_wave_commits_each_update_once(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "wave", target=4096)
    result = runner.run_training_wave(
        root,
        ("s0R", "s0L", "s1R", "s1L"),
        4096,
        "INSTRUMENT",
        time.time() + 1500,
    )
    assert result["status"] == "PASS"
    assert result["cursors"] == {name: 4096 for name in ("s0R", "s0L", "s1R", "s1L")}
    journal = root / "instrument" / "wave_000004096_s0R_s0L_s1R_s1L.json"
    frozen = (journal.read_bytes(), journal.stat().st_mtime_ns)
    repeated = runner.run_training_wave(
        root, ("s0R", "s0L", "s1R", "s1L"), 4096, "INSTRUMENT", time.time() + 1500
    )
    assert repeated == result
    assert (journal.read_bytes(), journal.stat().st_mtime_ns) == frozen
    for name in result["cursors"]:
        assert len(result["acks"][name]) == 2
        store = runner.GenerationStore(
            root / "instrument" / name,
            runner.recovery_identity(root, name, "INSTRUMENT"),
        )
        assert store.committed_samples() == 4096


def test_instrument_source_conflict_rejected_before_weight_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _instrument_root(tmp_path / "source")
    monkeypatch.setattr(runner, "source_identity", lambda: {"changed": True})
    monkeypatch.setattr(runner, "build_policy", lambda _config: pytest.fail("loaded weights"))
    with pytest.raises(ProtocolViolation, match="source"):
        runner.build_runtime(root, "s0R", "INSTRUMENT")


def test_immutable_f24_json_keeps_bytes_and_order(tmp_path: Path) -> None:
    path = tmp_path / "frozen.json"
    runner.write_once(path, {"tables": (("X01", "P0"), ("H03", "P2")), "target": 1})
    original = (path.read_bytes(), path.stat().st_mtime_ns)
    runner.write_once(path, {"target": 1, "tables": [["X01", "P0"], ["H03", "P2"]]})
    assert (path.read_bytes(), path.stat().st_mtime_ns) == original
    for changed in (
        {"tables": [["H03", "P2"], ["X01", "P0"]], "target": 1},
        {"tables": [["X01", "P0"], ["H03", "P2"]], "target": 1.0},
    ):
        with pytest.raises(ProtocolViolation):
            runner.write_once(path, changed)


def _synchronized_writer(path, value, barrier, output, operation):
    """Make both spawned writers reach publication before either can commit."""
    from scripts import evaluate_stage_f23 as legacy

    name = "replace" if operation == "legacy" else "link"
    original = getattr(runner.os, name)

    def publish(source, destination):
        slot = barrier.wait(timeout=30)
        if operation == "legacy":
            if slot == 0:
                result = original(source, destination)
                barrier.wait(timeout=30)
                return result
            barrier.wait(timeout=30)
        return original(source, destination)

    setattr(runner.os, name, publish)
    try:
        if operation == "runtime":
            runtime = runner.build_runtime(Path(path), value, "INSTRUMENT")
            output.put(
                (
                    "PASS",
                    _digest(runtime["model"].state_dict()),
                    _digest(runtime["optimizer"].state_dict()),
                )
            )
        else:
            writer = legacy.write_once if operation == "legacy" else runner.write_once
            writer(Path(path), value)
            output.put(("PASS",))
    except Exception as error:
        output.put((type(error).__name__, str(error)))
    finally:
        setattr(runner.os, name, original)


def _run_synchronized_writers(path, values, operation="fixed"):
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    output = context.Queue()
    children = [
        context.Process(
            target=_synchronized_writer, args=(str(path), value, barrier, output, operation)
        )
        for value in values
    ]
    try:
        for child in children:
            child.start()
        results = [output.get(timeout=60) for _ in children]
        for child in children:
            child.join(timeout=10)
            assert child.exitcode == 0
        return results
    finally:
        for child in children:
            if child.is_alive():
                child.terminate()
            if child.pid is not None:
                child.join(timeout=5)
        output.close()
        output.join_thread()


def test_concurrent_immutable_publication_and_conflict(tmp_path: Path) -> None:
    path = tmp_path / "initial.json"
    values = [{"tables": ("P0", "P1"), "model": 1}, {"model": 1, "tables": ["P0", "P1"]}]
    assert all(row[0] == "PASS" for row in _run_synchronized_writers(path, values))
    before = path.read_bytes(), path.stat().st_mtime_ns
    runner.write_once(path, values[0])
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    assert not list(tmp_path.glob(".*.tmp"))

    conflicting = tmp_path / "conflict.json"
    results = _run_synchronized_writers(conflicting, [{"model": 1}, {"model": 2}])
    assert sorted(row[0] for row in results) == ["PASS", "ProtocolViolation"]
    assert runner.read_json(conflicting) in ({"model": 1}, {"model": 2})
    assert not list(tmp_path.glob(".*.tmp"))


def test_real_concurrent_rl_initialization_and_reentry(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "concurrent")
    results = _run_synchronized_writers(root, ["s0R", "s0L"], "runtime")
    assert all(row[0] == "PASS" for row in results), results
    assert results[0][1] == results[1][1]
    assert results[0][2] != results[1][2]
    paths = [root / "instrument/s0_initial.json"] + [
        root / f"instrument/{run_id}/initial_transition.json" for run_id in ("s0R", "s0L")
    ]
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
    results = _run_synchronized_writers(root, ["s0R", "s0L"], "runtime")
    assert all(row[0] == "PASS" for row in results), results
    assert before == {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}


def test_validation_pause_at_real_command_boundary(tmp_path: Path, monkeypatch) -> None:
    root = _instrument_root(tmp_path / "validation_pause")
    commands = [[sys.executable, "-c", "print('validation boundary')"]] * 2
    monkeypatch.setattr(runner, "validation_commands", lambda stage: commands)
    original = runner.subprocess.run
    original_json = runner.atomic_json
    calls = []
    published = threading.Event()
    pause_result = []
    requester = threading.Thread(target=lambda: pause_result.append(runner.request_pause(root)))

    def publish_request(path, value):
        original_json(path, value)
        if Path(path).name == "pause_request.json":
            published.set()

    monkeypatch.setattr(runner, "atomic_json", publish_request)

    def run_then_pause(command, **kwargs):
        result = original(command, **kwargs)
        calls.append(result.returncode)
        if len(calls) == 1:
            requester.start()
            assert published.wait(timeout=5)
        return result

    monkeypatch.setattr(runner.subprocess, "run", run_then_pause)
    with runner.exclusive_controller_lock(root):
        with pytest.raises(runner.NeedsHandoff, match="command boundary"):
            runner.run_validation(root, "G1")
        assert runner._pause_after_drain(root)["status"] == "PAUSED"
    assert not (root / "controller.lock").exists()
    requester.join(timeout=5)
    assert not requester.is_alive()
    assert pause_result[0]["status"] == "PAUSED"
    assert not (root / "validation_g1.json").exists()
    assert len(runner.read_json(root / "validation_g1_progress.json")["results"]) == 1
    assert not runner.pause_requested(root)
    assert runner.run_validation(root, "G1")["status"] == "PASS"
    assert calls == [0, 0]


def test_publication_failure_leaves_no_committed_or_partial_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "initial.json"

    def fail_link(source, destination):
        raise OSError("injected publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(runner.os, "link", fail_link)
        with pytest.raises(OSError, match="publication failure"):
            runner.write_once(path, {"model": 1})
    assert not path.exists()
    assert list(tmp_path.iterdir()) == []
    runner.write_once(path, {"model": 1})
    path.write_text("{broken", encoding="utf-8")
    before = path.read_bytes(), path.stat().st_mtime_ns
    with pytest.raises(ValueError):
        runner.write_once(path, {"model": 1})
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


def test_pointer_failure_does_not_count_orphan_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import stage_f20

    root = _instrument_root(tmp_path / "pointer", target=2048)
    runtime = runner.build_runtime(root, "s0R", "INSTRUMENT")
    original = stage_f20.atomic_json

    def fail_pointer(path, value):
        if Path(path).name == "latest.json":
            raise OSError("injected pointer failure")
        return original(path, value)

    monkeypatch.setattr(stage_f20, "atomic_json", fail_pointer)
    with pytest.raises(OSError, match="pointer failure"):
        runner.execute_one_update(runtime, _lease("s0R", 0))
    assert runtime["store"].committed_samples() == 0
    assert runtime["store"].generation_path(1).exists()
    monkeypatch.setattr(stage_f20, "atomic_json", original)
    fresh = runner.build_runtime(root, "s0R", "INSTRUMENT")
    runner.execute_one_update(fresh, _lease("s0R", 0))
    assert fresh["store"].committed_samples() == 2048
    assert list((fresh["store"].run_dir / "quarantine").glob("update_*.pt"))
