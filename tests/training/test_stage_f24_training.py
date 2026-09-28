"""F24 curriculum accounting, identity and exploratory statistics."""

from __future__ import annotations

import base64
import multiprocessing
import pickle
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from scripts import train_stage_f24 as runner
from scripts.stage_f20 import atomic_json
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f24 import (
    B_EXPECTED_SAMPLES,
    B_FLOORS,
    B_TARGET_MIX,
    BUCKET_ORDER,
    PILOT_SAMPLES,
    POOL_BUCKET,
    SAFE_OFF_AT,
    F24Composition,
    F24PPORollout,
    F24SampleWeightedScheduler,
    choose_budget,
    crossed_ci,
    initial_clock,
    next_barrier,
    validate_b_curriculum,
)
from scripts.train_stage_f20 import _digest

from puerto_rico.rl.ppo import require_torch, seed_everything
from puerto_rico.rl.stage_f4 import (
    F4_BUCKET_FLOORS,
    F4_BUCKETS,
    F4_EXPECTED_EPISODE_SAMPLES,
    F4_TARGET_MIX,
    F4SampleWeightedScheduler,
    default_f4_compositions,
)


def test_clock_preserves_absolute_safe_off() -> None:
    early = initial_clock(SAFE_OFF_AT - 8 * 3600)
    assert early["deadline_at"] == SAFE_OFF_AT
    assert early["evaluation_finish_at"] == SAFE_OFF_AT - 3600
    assert early["validation_finish_at"] == SAFE_OFF_AT - 300
    assert early["watchdog_reap_at"] == SAFE_OFF_AT - 60
    assert SAFE_OFF_AT == 1790656200.0
    with pytest.raises(ValueError, match="insufficient"):
        initial_clock(SAFE_OFF_AT - 3600)


def test_v3_rejects_old_manifest_and_ready(tmp_path: Path) -> None:
    shutil.copy2(runner.V2_ROOT / "manifest.json", tmp_path / "manifest.json")
    shutil.copy2(runner.V2_ROOT / "PREPARATION_READY.json", tmp_path / "PREPARATION_READY.json")
    with pytest.raises(ProtocolViolation, match="identity or clock"):
        runner.validate_manifest(tmp_path)
    with pytest.raises(ProtocolViolation, match="READY identity"):
        runner.verify_preflight(tmp_path)


def test_v2_seed_reservations_are_frozen_and_excluded(tmp_path: Path) -> None:
    evidence = runner.verify_v2_seed_evidence()
    assert evidence["committed_training_samples"] == 0
    assert evidence["initialization_started"] is True
    assert evidence["initialization_episode_cursor"] is None
    assert len(evidence["namespaces"]) == 8

    allocated = runner.allocate_seeds(tmp_path / "fresh")
    for current in allocated["namespaces"].values():
        for old in evidence["namespaces"].values():
            assert not runner.progression_intersects(
                int(current["base"]),
                int(current["stride"]),
                int(current["count"]),
                int(old["base"]),
                int(old["stride"]),
                int(old["count"]),
            )

    historical = tmp_path / "historical"
    for name in runner.V2_EVIDENCE_SHA256:
        destination = historical / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(runner.V2_ROOT / name, destination)
    shutil.copy2(runner.V2_ROOT / "local_backup.json", historical / "local_backup.json")
    assert runner.verify_v2_seed_evidence(historical)["seed_sha256"] == evidence["seed_sha256"]
    path = historical / "seed_manifest.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ProtocolViolation, match="historical artifact changed"):
        runner.verify_v2_seed_evidence(historical)


def test_barrier_reentry_uses_historical_prefix() -> None:
    zero = dict.fromkeys(runner.RUN_IDS, 0)
    assert next_barrier(131_072, zero, []) == 65_536
    first = dict.fromkeys(runner.RUN_IDS, 65_536)
    assert next_barrier(131_072, first, []) == 65_536
    second_partial = {**first, "s0A": 67_584, "s0B": 69_632}
    assert next_barrier(131_072, second_partial, [65_536]) == 131_072
    completed = dict.fromkeys(runner.RUN_IDS, 131_072)
    assert next_barrier(131_072, completed, [65_536]) == 131_072
    assert next_barrier(131_072, completed, [65_536, 131_072]) is None
    with pytest.raises(ValueError, match="contiguous"):
        next_barrier(131_072, completed, [131_072])
    with pytest.raises(ValueError, match="crossed"):
        next_barrier(262_144, {**first, "s0A": 133_120}, [])


def test_paused_and_terminal_modes_do_not_bypass_guards(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "modes")
    atomic_json(root / "execution_status.json", {"status": "PAUSED"})
    with pytest.raises(runner.NeedsHandoff, match="resume-paused"):
        runner.guard_execution_mode(root, "all", False)
    runner.guard_execution_mode(root, "all", True)
    with pytest.raises(runner.NeedsHandoff, match="resume-paused"):
        runner.guard_execution_mode(root, "train", False)
    atomic_json(root / "final.json", {"status": "INVALID"})
    with pytest.raises(runner.NeedsHandoff, match="terminal"):
        runner.guard_execution_mode(root, "all", False)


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
            "run_kind": "INSTRUMENT",
            "training_started": False,
        },
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    controller = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(1)"],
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


def test_budget_chooses_once_from_fixed_tiers() -> None:
    manifest = {
        "started_at": 0.0,
        "evaluation_finish_at": 30_000.0,
    }
    chosen = choose_budget(manifest, 1000.0, 500.0, [8_000.0, 9_000.0, 10_000.0])
    assert chosen is not None
    assert chosen["target_samples"] in (131_072, 262_144)
    assert choose_budget(manifest, 20_000.0, 500.0, [8_000.0] * 3) is None
    with pytest.raises(ValueError):
        choose_budget(manifest, 1000.0, float("nan"), [1.0, 2.0, 3.0])


def test_five_bucket_adapter_matches_frozen_scheduler() -> None:
    compositions = default_f4_compositions()
    old = F4SampleWeightedScheduler(compositions, learner_seat_formula="episode_id_mod_4")
    new = F24SampleWeightedScheduler(
        compositions,
        order=F4_BUCKETS,
        targets=F4_TARGET_MIX,
        floors=F4_BUCKET_FLOORS,
        expected_samples=F4_EXPECTED_EPISODE_SAMPLES,
    )
    for episode in range(60):
        a = old.next_assignment(episode)
        b = new.next_assignment(episode)
        assert a.bucket == b.bucket
        assert a.assignment == b.assignment
        count = 80 + episode % 9
        old.record_samples(episode, count)
        new.record_samples(episode, count)
        old.complete_episode(episode)
        new.complete_episode(episode)


def test_five_bucket_collector_matches_f4_trajectory(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "five_buckets")
    runtime = runner.build_runtime(root, "s0A", "INSTRUMENT")
    old = runtime["collector"]
    seed_everything(runtime["seed"])
    before, _metrics = old.collect(64)
    new = F24PPORollout(
        runtime["model"],
        runtime["config"],
        old.compositions,
        old.frozen_policies,
        phase=old.phase,
        training_seed_base=old.training_seed_base,
        training_seed_stride=old.training_seed_stride,
        opponent_registry=old.opponent_registry,
        opponent_hashes=old.opponent_hashes,
        learner_seat_formula="episode_id_mod_4",
        scheduler_order=F4_BUCKETS,
        scheduler_targets=F4_TARGET_MIX,
        scheduler_floors=F4_BUCKET_FLOORS,
        scheduler_expected=F4_EXPECTED_EPISODE_SAMPLES,
    )
    seed_everything(runtime["seed"])
    after, _new_metrics = new.collect(64)
    for key in ("observations", "actions", "rewards", "dones", "values", "log_probs"):
        assert _digest(before.flattened()[key]) == _digest(after.flattened()[key]), key
    old_state = old.state_snapshot()
    new_state = new.state_snapshot()
    for key in ("episode_cursor", "rng_state", "health", "active_assignments"):
        assert _digest(old_state[key]) == _digest(new_state[key]), key
    assert new_state["distribution"]["total_samples"] == 256


def test_pool_schedule_and_recovery_are_exact() -> None:
    scheduler = F24SampleWeightedScheduler(default_f4_compositions())
    seen = set()
    for episode in range(50):
        scheduled = scheduler.next_assignment(episode)
        seen.add(scheduled.bucket)
        assert scheduled.assignment.ppo_seat == episode % 4
        if scheduled.bucket == POOL_BUCKET:
            assert set(scheduled.assignment.composition.tokens) <= {"P0", "P1", "P2"}
        scheduler.record_samples(episode, 150)
        scheduler.complete_episode(episode)
    assert seen == set(BUCKET_ORDER)
    snapshot = scheduler.state_snapshot()
    restored = F24SampleWeightedScheduler(default_f4_compositions(), state=snapshot)
    assert restored.state_snapshot() == snapshot
    assert restored.next_assignment(50) == scheduler.next_assignment(50)
    corrupted = dict(snapshot)
    corrupted["targets"] = dict(B_TARGET_MIX, FROZEN_POOL=0.3)
    with pytest.raises(ValueError, match="identity"):
        F24SampleWeightedScheduler(default_f4_compositions(), state=corrupted)


def test_pool_composition_validation() -> None:
    assert F24Composition(("P0", "P1", "P2")).name == "P0+P1+P2"
    with pytest.raises(ValueError):
        F24Composition(("P0", "SECRET", "P2"))


def test_curriculum_uses_learner_samples_not_episode_counts() -> None:
    count = 100_000
    buckets = {
        bucket: {"sample_count": int(count * B_TARGET_MIX[bucket])} for bucket in BUCKET_ORDER
    }
    buckets[F4_BUCKETS[0]]["sample_count"] += count - sum(
        row["sample_count"] for row in buckets.values()
    )
    assert validate_b_curriculum({"buckets": buckets}, count)["status"] == "PASS"
    buckets[POOL_BUCKET]["sample_count"] = 10_000
    buckets[F4_BUCKETS[0]]["sample_count"] += 10_000
    assert validate_b_curriculum({"buckets": buckets}, count)["status"] == "FAIL"


def test_crossed_ci_preserves_sign_and_replicate_axis() -> None:
    gains = np.ones((3, 28, 24), dtype=float) * 0.25
    gains[2] = -0.05
    draws = np.random.default_rng(24024)
    reps = draws.integers(0, 3, size=(10_000, 3))
    seeds = draws.integers(0, 24, size=(10_000, 24))
    point, (low, high) = crossed_ci(gains, [0, 1], reps, seeds)
    assert point == pytest.approx(0.15)
    assert low < point < high
    with pytest.raises(ValueError):
        crossed_ci(gains, [0, 0], reps, seeds)


def test_fixed_protocol_constants() -> None:
    assert PILOT_SAMPLES == 16_384
    assert sum(B_TARGET_MIX.values()) == pytest.approx(1.0)
    assert B_FLOORS[POOL_BUCKET] == 0.15
    assert B_EXPECTED_SAMPLES[POOL_BUCKET] == 190.0


def _instrument_root(path: Path, target: int = 4096) -> Path:
    path.mkdir(parents=True)
    # Instrument identity has its own fixed origin; G5 may run after the
    # formal evaluation cut-off without fabricating a new formal clock.
    stamp = SAFE_OFF_AT - 7 * 3600
    atomic_json(
        path / "manifest.json",
        {
            "protocol": runner.PROTOCOL,
            **initial_clock(stamp),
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


@pytest.mark.parametrize("run_id", ("s0A", "s0B"))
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
        "from scripts import train_stage_f24 as r; "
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
        ("s0A", "s0B", "s1A", "s1B"),
        4096,
        "INSTRUMENT",
        time.time() + 1500,
    )
    assert result["status"] == "PASS"
    assert result["cursors"] == {name: 4096 for name in ("s0A", "s0B", "s1A", "s1B")}
    journal = root / "instrument" / "wave_000004096_s0A_s0B_s1A_s1B.json"
    frozen = (journal.read_bytes(), journal.stat().st_mtime_ns)
    repeated = runner.run_training_wave(
        root, ("s0A", "s0B", "s1A", "s1B"), 4096, "INSTRUMENT", time.time() + 1500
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
        runner.build_runtime(root, "s0A", "INSTRUMENT")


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


def test_old_shared_temporary_race_is_reproduced(tmp_path: Path) -> None:
    results = _run_synchronized_writers(tmp_path / "initial.json", [{"model": 1}] * 2, "legacy")
    assert all(row[0] in {"PASS", "FileNotFoundError", "PermissionError"} for row in results)
    assert any(row[0] in {"FileNotFoundError", "PermissionError"} for row in results)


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


def test_real_ab_initialization_synchronized_and_reentered(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "initialization")
    results = _run_synchronized_writers(root, ["s0A", "s0B"], "runtime")
    assert all(row[0] == "PASS" for row in results), results
    assert results[0][1:] == results[1][1:]
    pair = root / "instrument/s0_initial.json"
    initial = runner.read_json(pair)
    assert (initial["model_digest"], initial["adam_digest"]) == results[0][1:]
    before = pair.read_bytes(), pair.stat().st_mtime_ns
    # Existing-file reentry never reaches publication, hence needs no barrier wait.
    repeated = _run_synchronized_writers(root, ["s0A", "s0B"], "runtime")
    assert repeated == results
    assert (pair.read_bytes(), pair.stat().st_mtime_ns) == before
    assert not list(root.rglob("latest.json"))


def test_pointer_failure_does_not_count_orphan_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import stage_f20

    root = _instrument_root(tmp_path / "pointer", target=2048)
    runtime = runner.build_runtime(root, "s0A", "INSTRUMENT")
    original = stage_f20.atomic_json

    def fail_pointer(path, value):
        if Path(path).name == "latest.json":
            raise OSError("injected pointer failure")
        return original(path, value)

    monkeypatch.setattr(stage_f20, "atomic_json", fail_pointer)
    with pytest.raises(OSError, match="pointer failure"):
        runner.execute_one_update(runtime, _lease("s0A", 0))
    assert runtime["store"].committed_samples() == 0
    assert runtime["store"].generation_path(1).exists()
    monkeypatch.setattr(stage_f20, "atomic_json", original)
    fresh = runner.build_runtime(root, "s0A", "INSTRUMENT")
    runner.execute_one_update(fresh, _lease("s0A", 0))
    assert fresh["store"].committed_samples() == 2048
    assert list((fresh["store"].run_dir / "quarantine").glob("update_*.pt"))
