"""F21 protocol and transaction tests; no synthetic counts enter formal runs."""

from __future__ import annotations

import base64
import dataclasses
import multiprocessing as mp
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts import train_stage_f21 as runner
from scripts.stage_f20 import atomic_json, update_extra
from scripts.stage_f21 import (
    PILOT_SAMPLES,
    PROTOCOL,
    RUN_IDS,
    TARGET_SAMPLES,
    GenerationStore,
    NeedsHandoff,
    ProtocolViolation,
    RecoveryIdentity,
    WorkerJob,
    WorkerState,
    allocate_seeds,
    commit_update,
    consume_recovery,
    freeze_budget,
    make_update_lease,
    supervise_workers,
    validate_ready,
)

from puerto_rico.rl.ppo import require_torch


@pytest.fixture(autouse=True)
def _preserve_existing_experiment():
    path = runner.RUN_ROOT / "manifest.json"
    before = path.read_bytes() if path.exists() else None
    yield
    assert (path.read_bytes() if path.exists() else None) == before


def _identity() -> RecoveryIdentity:
    return RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind="INSTRUMENT",
        run_id="r0A",
        arm="A",
        replicate=0,
        target_samples=PILOT_SAMPLES,
        schedule_target_samples=TARGET_SAMPLES,
        training_seed=220_000_001,
        started_at=100.0,
        deadline_at=64_900.0,
        source_manifest_hash="source",
        input_manifest_hash="input",
        seed_manifest_hash="seeds",
        plan_hash="instrument",
    )


def _instrument_payload(identity: RecoveryIdentity, samples: int = 2048) -> dict[str, Any]:
    torch = require_torch()
    return {
        "model_state": {"weight": torch.tensor([1.0, 2.0])},
        "optimizer_state": {"state": {"exp_avg": torch.tensor([0.0])}},
        "global_env_steps": 1_300_000 + samples,
        "update_count": 123,
        "config": {"rollout_steps": 512},
        "stage_f21_state": {
            "recovery_identity": dataclasses.asdict(identity),
            "added_samples": samples,
            "added_updates": samples // 2048,
            "parent_update_count": 122,
            "collector_state": {"rng_state": [1], "lanes": [0, 1, 2, 3]},
            "opponents": [{}, {}, {}, {}],
            "telemetry": {"role_samples": 1},
        },
    }


def _instrument_root(tmp_path: Path) -> Path:
    return runner.create_instrument_context(tmp_path / "instrument", target_samples=4096)


def test_f21_fixed_counts_and_boundary() -> None:
    assert len(RUN_IDS) * TARGET_SAMPLES == 6_291_456
    assert TARGET_SAMPLES // 2048 == 512
    assert update_extra("B", 409 * 2048, TARGET_SAMPLES) == 0
    assert update_extra("B", 408 * 2048, TARGET_SAMPLES) > 0


def test_f21_budget_uses_full_evaluation_and_never_shrinks_target() -> None:
    feasible = freeze_budget(
        started_at=0, now=3000, pilot_cycle_seconds=380, dev_seconds=2200, holdout_seconds=17000
    )
    assert feasible is not None
    assert feasible.deadline == 100800
    assert feasible.train_finish < feasible.dev_finish < feasible.holdout_finish
    assert (
        freeze_budget(
            started_at=0,
            now=90000,
            pilot_cycle_seconds=380,
            dev_seconds=2200,
            holdout_seconds=17000,
        )
        is None
    )
    with pytest.raises(ValueError, match="nonfinite"):
        freeze_budget(
            started_at=0,
            now=float("nan"),
            pilot_cycle_seconds=380,
            dev_seconds=2200,
            holdout_seconds=17000,
        )


def test_f21_v3_budget_accepts_v2_measured_scale_but_18h_does_not() -> None:
    cycle = 627.1391667227435
    dev = 3369.561398744583
    holdout = 26956.491189956665
    elapsed = 1034.6907420158386
    required = elapsed + 1.25 * (cycle * 64 + dev + holdout) + 3600
    assert 92_713 < required < 92_714
    assert 18 * 3600 < required < 28 * 3600
    budget = freeze_budget(
        started_at=0,
        now=elapsed,
        pilot_cycle_seconds=cycle,
        dev_seconds=dev,
        holdout_seconds=holdout,
    )
    assert budget is not None
    assert budget.deadline == 100800
    assert budget.train_finish < budget.dev_finish < budget.holdout_finish
    assert (
        freeze_budget(
            started_at=0,
            now=budget.train_finish - 1.25 * budget.estimated_train_seconds,
            pilot_cycle_seconds=cycle,
            dev_seconds=dev,
            holdout_seconds=holdout,
        )
        is not None
    )
    assert (
        freeze_budget(
            started_at=0,
            now=budget.train_finish - 1.25 * budget.estimated_train_seconds + 0.001,
            pilot_cycle_seconds=cycle,
            dev_seconds=dev,
            holdout_seconds=holdout,
        )
        is None
    )


def test_f21_v3_rejects_old_recovery_protocol() -> None:
    for old in ("stage_f21_role_exploration_v1", "stage_f21_role_exploration_v2"):
        with pytest.raises(ValueError, match="protocol"):
            dataclasses.replace(_identity(), protocol=old)


def test_f21_v3_rejects_old_manifest_without_rewriting_it(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(runner, "validate_preparation", lambda: {"engineering_status": "PASS"})
    monkeypatch.setattr(runner, "file_sha256", lambda path: "frozen-preparation")
    for old in ("stage_f21_role_exploration_v1", "stage_f21_role_exploration_v2"):
        root = tmp_path / old
        path = root / "manifest.json"
        atomic_json(
            path,
            {
                "protocol": old,
                "started_at": 100.0,
                "deadline_at": 100.0 + runner.TOTAL_SECONDS,
                "target_samples": TARGET_SAMPLES,
                "workers": 4,
                "torch_threads": 1,
                "preparation_manifest_hash": "frozen-preparation",
            },
        )
        original = path.read_bytes()
        with pytest.raises(ValueError, match="identity/budget"):
            runner.open_or_create_manifest(root)
        assert path.read_bytes() == original


def test_f21_v3_historical_pilot_audit_covers_both_versions(monkeypatch) -> None:
    history: dict[str, Any] = {"values": set(), "progressions": set(), "provenance": []}
    v1 = runner.audit_prior_f21_pilot(
        history,
        runner.ROOT / "runs/ppo_baseline/stage_f21_role_exploration",
        "v1",
        require_complete_eval=False,
    )
    v2_root = runner.ROOT / "runs/ppo_baseline/stage_f21_role_exploration_v2"
    v2 = runner.audit_prior_f21_pilot(history, v2_root, "v2", require_complete_eval=True)
    assert v1["pilot_eval_shards"] == 2
    assert v2["pilot_eval_shards"] == 156
    assert len(v2["checkpoint_sources"]) == 6
    assert all(v2["pilot_cursors"][run_id] > 4 for run_id in RUN_IDS)
    v2_seeds = runner.read_json(v2_root / "seed_manifest.json")["namespaces"]
    assert all(
        (
            int(v2_seeds[f"PILOT_TRAIN_r{i}"]["base"]),
            runner.SEED_STRIDE,
            max(v2["pilot_cursors"][f"r{i}A"], v2["pilot_cursors"][f"r{i}B"]),
        )
        in history["progressions"]
        for i in range(3)
    )
    assert {int(v2_seeds["PILOT_EVAL"]["base"]) + i for i in range(6)} <= history["values"]
    assert {item["name"] for item in v2["reserved_not_used"]} == {
        "TRAIN_r0",
        "TRAIN_r1",
        "TRAIN_r2",
        "DEV",
        "HOLDOUT",
        "REPLAY",
    }
    original = runner.read_json

    def altered(path: Path) -> dict[str, Any]:
        result = original(path)
        if path == v2_root / "seed_manifest.json":
            result["namespaces"]["PILOT_TRAIN_r0"]["base"] += 1
        return result

    monkeypatch.setattr(runner, "read_json", altered)
    with pytest.raises(ProtocolViolation, match="identity/count"):
        runner.audit_prior_f21_pilot(
            {"values": set(), "progressions": set(), "provenance": []},
            v2_root,
            "v2",
            require_complete_eval=True,
        )
    monkeypatch.undo()
    original_hash = runner.file_sha256

    def missing_source(path: Path) -> str:
        if path == v2_root / "pilot/r0A/latest.json":
            raise FileNotFoundError(path)
        return original_hash(path)

    monkeypatch.setattr(runner, "file_sha256", missing_source)
    with pytest.raises(FileNotFoundError):
        runner.audit_prior_f21_pilot(
            {"values": set(), "progressions": set(), "provenance": []},
            v2_root,
            "v2",
            require_complete_eval=True,
        )


def test_f21_seed_progressions_are_exact_and_disjoint() -> None:
    plan = allocate_seeds({220_000_000}, [(220_000_001, 1_000_003, 100)], start=220_000_000)
    assert plan["TRAIN_r0"]["base"] == 220_000_002
    from scripts.stage_f20 import progression_intersects

    occupied = []
    for spec in plan.values():
        progression = (spec["base"], spec["stride"], spec["count"])
        assert all(not progression_intersects(*progression, *other) for other in occupied)
        occupied.append(progression)


def test_f21_ready_rejects_identity_changes() -> None:
    expected = {
        "protocol": PROTOCOL,
        "target_samples": TARGET_SAMPLES,
        "started_at": 1.0,
        "deadline_at": 64801.0,
        "source_manifest_hash": "s",
        "input_manifest_hash": "i",
        "seed_manifest_hash": "z",
        "frozen_plan_hash": "p",
    }
    ready = {**expected, "status": "PASS", "all_g1_pass": True, "missing": []}
    validate_ready(ready, expected)
    for key in expected:
        with pytest.raises(ValueError, match="identity mismatch"):
            validate_ready({**ready, key: "changed"}, expected)
    with pytest.raises(ValueError, match="missing"):
        validate_ready({**ready, "missing": ["test"]}, expected)


def test_f21_update_lease_limits_each_update_not_segment() -> None:
    lease = make_update_lease("r0A", 65_536, 1000, 100)
    assert lease.to_samples == 67_584
    assert lease.deadline_at == 1000
    with pytest.raises(TimeoutError):
        make_update_lease("r0A", 65_536, 1000, 1000)


def test_f21_pointer_is_only_commit_marker_and_rejects_corruption(tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    payload = _instrument_payload(identity)
    receipt = {"task_id": "train/r0A/000002048", "added_samples": 2048, "update_count": 1}
    generation = commit_update(store, payload, receipt, time.time() + 30)
    assert store.committed_samples() == 2048
    assert store.pointer()["current"]["sha256"]
    assert store.committed_checkpoint() == generation
    generation.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="damaged"):
        store.committed_samples()


def test_f21_generation_without_pointer_never_counts(tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    generation = store.generation_path(1)
    generation.parent.mkdir(parents=True)
    generation.write_bytes(b"uncommitted")
    assert store.committed_samples() == 0
    committed = commit_update(
        store,
        _instrument_payload(identity),
        {"task_id": "x", "added_samples": 2048, "update_count": 1},
        time.time() + 30,
    )
    assert committed.is_file()
    assert store.committed_samples() == 2048
    assert len(list((store.run_dir / "quarantine").glob("update_*.pt"))) == 1


def test_f21_pointer_failure_preserves_orphan_then_retries(monkeypatch, tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    receipt = {"task_id": "train/r0A/000002048", "added_samples": 2048, "update_count": 1}
    original = store.commit_pointer

    def interrupted(*_args, **_kwargs):
        raise OSError("injected pointer failure")

    monkeypatch.setattr(store, "commit_pointer", interrupted)
    with pytest.raises(OSError, match="injected"):
        commit_update(store, _instrument_payload(identity), receipt, time.time() + 30)
    assert store.committed_samples() == 0
    assert store.generation_path(1).exists()
    monkeypatch.setattr(store, "commit_pointer", original)
    commit_update(store, _instrument_payload(identity), receipt, time.time() + 30)
    assert store.committed_samples() == 2048
    assert len(list((store.run_dir / "quarantine").glob("update_*.pt"))) == 1


def test_f21_spawned_wave_is_one_update_and_resumable(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    first = runner.run_training_wave(root, ("r0A",), 2048, "INSTRUMENT", time.time() + 180)
    assert first["status"] == "PASS"
    assert len(first["acks"]["r0A"]) == 1
    assert first["acks"]["r0A"][0]["added_samples"] == 2048
    second = runner.run_training_wave(root, ("r0A",), 2048, "INSTRUMENT", time.time() + 180)
    assert second == first


@pytest.mark.parametrize("run_id", ("r0A", "r0B"))
def test_f21_real_formal_rollout_and_cross_process_restore(tmp_path: Path, run_id: str) -> None:
    continuous = runner.create_instrument_context(tmp_path / "continuous")
    restarted = runner.create_instrument_context(tmp_path / "restarted")
    direct = runner.build_runtime(continuous, run_id, "INSTRUMENT")
    for before in (0, 2048):
        runner.execute_one_update(
            direct, make_update_lease(run_id, before, time.time() + 180, time.time())
        )
    first = runner.build_runtime(restarted, run_id, "INSTRUMENT")
    runner.execute_one_update(first, make_update_lease(run_id, 0, time.time() + 180, time.time()))
    script = (
        "import sys,time; from pathlib import Path; "
        "from scripts import train_stage_f21 as r; "
        "x=r.build_runtime(Path(sys.argv[1]),sys.argv[2],'INSTRUMENT'); "
        "r.execute_one_update(x,r.make_update_lease(sys.argv[2],2048,time.time()+180,time.time()))"
    )
    process = subprocess.run(
        [sys.executable, "-c", script, str(restarted), run_id],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert process.returncode == 0, process.stderr
    torch = require_torch()
    left = torch.load(
        direct["store"].committed_checkpoint(), map_location="cpu", weights_only=False
    )
    other = runner.build_runtime(restarted, run_id, "INSTRUMENT")
    right = torch.load(
        other["store"].committed_checkpoint(), map_location="cpu", weights_only=False
    )
    for field in ("model_state", "optimizer_state", "global_env_steps", "update_count"):
        assert runner.f20_runner._digest(left[field]) == runner.f20_runner._digest(right[field]), (
            field
        )
    for field in (
        "collector_state",
        "opponents",
        "added_samples",
        "added_updates",
        "last_rollout",
        "last_update",
        "last_extra",
        "last_role_samples",
    ):
        values = [payload["stage_f21_state"][field] for payload in (left, right)]
        if field == "collector_state":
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
        if field == "last_rollout":
            values = [
                {
                    key: item
                    for key, item in value.items()
                    if key not in {"rollout_seconds", "env_steps_per_second"}
                }
                for value in values
            ]
        digests = [runner.f20_runner._digest(value) for value in values]
        if digests[0] != digests[1]:
            atomic_json(
                tmp_path / "first_semantic_difference.json", {"field": field, "digests": digests}
            )
        assert digests[0] == digests[1], field
    for field in ("role_samples", "completed_games"):
        assert (
            left["stage_f21_state"]["telemetry"][field]
            == right["stage_f21_state"]["telemetry"][field]
        )
    assert other["added"] == 4096
    assert left["stage_f21_state"]["recovery_identity"]["run_kind"] == "INSTRUMENT"


def _lifecycle_worker(conn, root_text, gate, mode):
    root = Path(root_text)
    if mode == "hang_start":
        gate.wait(60)
        return
    assert gate.wait(10)
    assert not conn.connection.poll(), "dispatch occurred before READY"
    conn.send({"status": "READY"})
    if mode == "duplicate_ready":
        conn.send({"status": "READY"})
    while True:
        request = conn.recv()
        if request == "STOP":
            break
        task = request["task_id"]
        marker = root / "interrupted_once.json"
        if mode == "exit_before" or (mode == "external_once" and not marker.exists()):
            atomic_json(marker, {"seen": True})
            os._exit(3)
        if mode == "hang_task":
            mp.get_context("spawn").Event().wait(60)
            return
        output = root / (task + ".json")
        atomic_json(output, {"task_id": task, "value": 1})
        if mode == "exit_after":
            os._exit(0)
        ack = {"status": "COMMITTED", "task_id": task, "sha256": runner.file_sha256(output)}
        if mode == "wrong_ack":
            ack["task_id"] = "wrong"
        conn.send(ack)
        if mode == "late_ack":
            conn.send(ack)
    conn.close()


def _exercise_supervisor(
    root,
    *,
    mode="normal",
    count=8,
    workers=4,
    unit_seconds=20,
    startup_seconds=10,
    confirm=False,
    ready_order=None,
):
    from tests.training.lifecycle_barriers import ReadySchedule

    gate = mp.get_context("spawn").Event()
    synchronized = mode == "normal" and workers == 4 and count > 0
    schedule = (
        ReadySchedule(workers, ready_order or tuple(range(workers))) if synchronized else None
    )
    pending = iter(f"task_{i}" for i in range(count))
    completions = []
    identities = []

    def next_job(index):
        task = next(pending, None)
        if task is None:
            return None
        return WorkerJob(task, {"op": "INSTRUMENT", "task_id": task}, time.time() + unit_seconds)

    def lookup(job):
        path = root / (job.task_id + ".json")
        if not path.exists():
            return None
        return {"task_id": job.task_id, "sha256": runner.file_sha256(path)}

    def completed(index, job, receipt):
        assert job.task_id not in completions
        completions.append(job.task_id)
        if schedule is not None:
            schedule.first_commit.set()

    def tick(slots):
        identities[:] = slots
        if schedule is not None:
            schedule.tick(slots)
        elif mode != "hang_start":
            gate.set()
        if confirm:
            for slot in slots:
                if slot.state is WorkerState.BUSY:
                    atomic_json(
                        root / "external_interruptions.json",
                        {
                            "instrument": {
                                "confirmed": True,
                                "reason": "test external interruption",
                                "worker_token": slot.token,
                            }
                        },
                    )

    try:
        result = supervise_workers(
            root=root,
            targets=[
                (_lifecycle_worker, (str(root), schedule.gates[i] if schedule else gate, mode))
                for i in range(workers)
            ],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=completed,
            done=lambda: (
                len(completions) == count and (schedule is None or schedule.all_ready.is_set())
            ),
            phase_finish=time.time() + 35,
            recovery_keys=["instrument"] * workers,
            journal_path=root / "events.json",
            instrument=True,
            startup_seconds=startup_seconds,
            instrument_tick=tick,
        )
        return result, completions
    finally:
        assert all(not slot.process.is_alive() for slot in identities)


def test_f21_parent_waits_for_ready_and_dispatches_each_task_once(tmp_path):
    result, completed = _exercise_supervisor(tmp_path)
    assert len(completed) == result["completed_this_controller"] == 8
    events = runner.read_json(tmp_path / "events.json")["events"]
    ready = set()
    for event in events:
        if event["kind"] == "READY":
            ready.add(event["worker"])
        if event["kind"] == "DISPATCH":
            assert event["worker"] in ready
    assert len(ready) == 4


@pytest.mark.parametrize("mode", ("duplicate_ready", "wrong_ack"))
def test_f21_parent_rejects_invalid_worker_messages(tmp_path, mode):
    with pytest.raises(ProtocolViolation):
        _exercise_supervisor(tmp_path, mode=mode, workers=1, count=2)


def test_f21_commit_before_eof_is_counted_once(tmp_path):
    _, completed = _exercise_supervisor(tmp_path, mode="exit_after", workers=1, count=1)
    assert completed == ["task_0"]


def test_f21_eof_before_commit_is_not_retried_without_evidence(tmp_path):
    with pytest.raises(NeedsHandoff, match="unconfirmed"):
        _exercise_supervisor(tmp_path, mode="exit_before", workers=1, count=1)
    assert not (tmp_path / "task_0.json").exists()


def test_f21_identical_late_ack_does_not_double_count(tmp_path):
    _, completed = _exercise_supervisor(tmp_path, mode="late_ack", workers=1, count=3)
    assert completed == ["task_0", "task_1", "task_2"]


@pytest.mark.parametrize("mode", ("hang_start", "hang_task"))
def test_f21_hung_owned_process_is_reaped_with_hard_limit(tmp_path, mode):
    began = time.monotonic()
    with pytest.raises(NeedsHandoff, match="TIMEOUT"):
        _exercise_supervisor(
            tmp_path, mode=mode, workers=1, count=1, unit_seconds=0.5, startup_seconds=3
        )
    assert time.monotonic() - began < 15


def test_f21_confirmed_external_interruption_recovers_only_once(tmp_path):
    _, completed = _exercise_supervisor(
        tmp_path, mode="external_once", workers=1, count=2, confirm=True
    )
    assert completed == ["task_0", "task_1"]
    evidence = runner.read_json(tmp_path / "external_interruptions.json")["instrument"]
    with pytest.raises(NeedsHandoff, match="exhausted"):
        consume_recovery(tmp_path, "instrument", evidence["worker_token"])


@pytest.mark.parametrize(
    "boundary", ("temporary", "generation", "pointer", "milestone", "receipt", "progress")
)
def test_f21_commit_boundaries_reconcile_without_fake_samples(tmp_path, monkeypatch, boundary):
    from scripts import stage_f21 as stage

    identity = dataclasses.replace(_identity(), target_samples=2048)
    store = GenerationStore(tmp_path / "run", identity)
    receipt = {"task_id": "train/r0A/000002048", "added_samples": 2048, "update_count": 1}
    payload = _instrument_payload(identity)
    original_json = stage.atomic_json
    original_replace = stage.os.replace
    original_save = require_torch().save
    original_pointer = store.commit_pointer
    original_milestone = store.ensure_milestone

    def fail_save(*args, **kwargs):
        original_save(*args, **kwargs)
        raise OSError("fault temporary")

    def fail_replace(source, target):
        original_replace(source, target)
        if Path(target) == store.generation_path(1):
            raise OSError("fault generation")

    def fail_pointer(*args):
        original_pointer(*args)
        raise OSError("fault pointer")

    def fail_milestone():
        original_milestone()
        raise OSError("fault milestone")

    def fail_json(path, value):
        if (boundary == "receipt" and path.parent.name == "receipts") or (
            boundary == "progress" and path.name == "progress.json"
        ):
            raise OSError("fault derived file")
        return original_json(path, value)

    with monkeypatch.context() as patch:
        if boundary == "temporary":
            patch.setattr(require_torch(), "save", fail_save)
        if boundary == "generation":
            patch.setattr(stage.os, "replace", fail_replace)
        if boundary == "pointer":
            patch.setattr(store, "commit_pointer", fail_pointer)
        if boundary == "milestone":
            patch.setattr(store, "ensure_milestone", fail_milestone)
        if boundary in {"receipt", "progress"}:
            patch.setattr(stage, "atomic_json", fail_json)
        with pytest.raises(OSError, match="fault"):
            commit_update(store, payload, receipt, time.time() + 30)
    if boundary in {"temporary", "generation"}:
        assert store.committed_samples() == 0
        commit_update(store, _instrument_payload(identity), receipt, time.time() + 30)
    recovered = store.reconcile()
    assert store.committed_samples() == 2048
    assert recovered["checkpoint_seconds"] is None
    assert (store.run_dir / "milestone_000002048.pt").exists()
    assert store.receipt_path(1).exists()
    assert runner.read_json(store.run_dir / "progress.json")["added_samples"] == 2048


def test_f21_instrument_identity_cannot_enter_real_runtime(tmp_path):
    root = runner.create_instrument_context(tmp_path / "instrument")
    with pytest.raises(ProtocolViolation, match="cannot enter"):
        runner.recovery_identity(root, "r0A", "PILOT", 930_000_041)
    with pytest.raises(ProtocolViolation, match="experiment directory"):
        runner.create_instrument_context(runner.RUN_ROOT)


def test_f21_invalid_resume_preserves_original_error(tmp_path):
    path = tmp_path / "final_execution.json"
    atomic_json(path, {"execution_status": "INVALID", "error": "original"})
    before = path.read_bytes()
    with pytest.raises(ProtocolViolation, match="cannot resume"):
        runner.validate_resume_status(tmp_path)
    assert path.read_bytes() == before


def test_f21_preflight_does_not_start_experiment(tmp_path, monkeypatch):
    root = tmp_path / "engineering"
    existing = tmp_path / "existing_experiment"
    atomic_json(existing / "manifest.json", {"started_at": 123, "deadline_at": 456})
    before = (existing / "manifest.json").read_bytes()
    monkeypatch.setattr(runner, "RUN_ROOT", existing)
    monkeypatch.setattr(runner, "verify_historical_baseline", lambda root: None)
    monkeypatch.setattr(runner, "freeze_seed_history", lambda root: None)
    monkeypatch.setattr(runner, "preparation_expected", lambda root: {"protocol": PROTOCOL})
    calls = []
    monkeypatch.setattr(runner, "run_g1", lambda root: calls.append("tests"))
    monkeypatch.setattr(
        runner, "open_or_create_manifest", lambda *_: pytest.fail("formal clock opened")
    )
    monkeypatch.setattr(runner, "run_or_restore_pilot", lambda *_: pytest.fail("pilot started"))
    result = runner.preflight(root)
    assert result["engineering_status"] == "PASS"
    assert calls == ["tests"]
    assert not (root / "manifest.json").exists()
    assert not (root / "READY_FOR_FORMAL.json").exists()
    assert (existing / "manifest.json").read_bytes() == before


def test_f21_publish_missing_ready_preserves_frozen_budget(tmp_path):
    root = runner.create_instrument_context(tmp_path / "instrument")
    atomic_json(root / "checkpoints/G1.json", {"status": "PASS"})
    budget = dataclasses.asdict(
        freeze_budget(
            started_at=0, now=100, pilot_cycle_seconds=380, dev_seconds=2200, holdout_seconds=17000
        )
    )
    result = {"status": "PASS", "budget": budget}
    atomic_json(root / "pilot_summary.json", result)
    runner.publish_pilot_plan(root, result)
    first = (root / "frozen_plan.json").read_bytes()
    (root / "READY_FOR_FORMAL.json").unlink()
    runner.publish_pilot_plan(root, result)
    assert (root / "frozen_plan.json").read_bytes() == first
    assert runner.read_json(root / "frozen_plan.json")["budget"] == budget
    changed = {"status": "PASS", "budget": {**budget, "deadline": 999}}
    with pytest.raises(ProtocolViolation, match="immutable"):
        runner.publish_pilot_plan(root, changed)
