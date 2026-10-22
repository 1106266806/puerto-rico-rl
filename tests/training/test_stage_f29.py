"""F29 numerical, transaction, information and real worker lifecycle regressions."""

from __future__ import annotations

import io
import multiprocessing as mp
import os
import random
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import torch
from scripts import diagnose_stage_f29 as runner
from scripts import stage_f29 as s
from scripts.stage_f21 import WorkerJob, supervise_workers

from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import select_masked_action


@pytest.mark.parametrize("mask", [[[True, True]], [[True, False]]])
def test_same_policy_zero_and_single_legal(mask: Any) -> None:
    logits = torch.tensor([[2.0, -8.0]])
    values = s.compare_same_states(logits, logits.clone(), torch.tensor(mask))
    assert values["kl"].item() == 0
    assert values["tv"].item() == 0
    assert not values["changed"].item()
    if sum(mask[0]) == 1:
        assert torch.isnan(values["parent_margin"]).all()


def test_hand_calculated_kl_tv_and_direction() -> None:
    parent = torch.tensor([[0.75, 0.25]]).log()
    other = torch.tensor([[0.5, 0.5]]).log()
    mask = torch.ones_like(parent, dtype=torch.bool)
    value = s.compare_same_states(parent, other, mask)
    expected = 0.75 * np.log(0.75 / 0.5) + 0.25 * np.log(0.25 / 0.5)
    assert value["kl"].item() == pytest.approx(expected, abs=1e-6)
    assert value["tv"].item() == pytest.approx(0.25)
    assert value["parent_probability"].item() == pytest.approx(0.5)
    assert value["parent_margin"].item() == pytest.approx(0.5)


def test_illegal_logits_have_no_effect_and_extremes_are_finite() -> None:
    mask = torch.tensor([[True, False, True]])
    parent = torch.tensor([[1e4, -1e4, -1e4]])
    candidate = torch.tensor([[-1e4, 1e4, 1e4]])
    first = s.compare_same_states(parent, candidate, mask)
    candidate[0, 1] = -1e4
    second = s.compare_same_states(parent, candidate, mask)
    assert torch.equal(first["kl"], second["kl"])
    assert first["candidate_action"].item() == 2
    assert torch.isfinite(first["kl"]).all()


@pytest.mark.parametrize("kind", ["empty", "dtype", "shape", "nan"])
def test_bad_inference_input_rejected(kind: str) -> None:
    logits = torch.zeros(2, 3)
    mask = torch.ones(2, 3, dtype=torch.bool)
    if kind == "empty":
        mask[0] = False
    elif kind == "dtype":
        mask = mask.float()
    elif kind == "shape":
        mask = mask[:, :2]
    else:
        logits[0, 0] = float("nan")
    with pytest.raises((ValueError, FloatingPointError)):
        s.compare_same_states(logits, logits.clone(), mask)


def test_tie_break_matches_frozen_evaluation() -> None:
    logits = torch.zeros(5, 4)
    mask = torch.tensor([[False, True, True, False]] * 5)
    expected, _, _ = select_masked_action(logits, mask, deterministic=True)
    value = s.compare_same_states(logits, logits, mask)
    assert torch.equal(value["candidate_action"], expected)
    assert torch.equal(expected, torch.ones(5, dtype=torch.long))


def test_recording_copies_visible_input_calls_once_and_preserves_rng() -> None:
    env = PuertoRicoEnv()
    env.reset(seed=960000041)
    actor = env.agent_selection
    observation, mask = env.observe(actor), env.action_mask(actor)
    assert env.state is not None and env.state.pending_decision is not None
    calls = []

    class Delegate:
        def act(self, obs: Any, decision: Any, legal: Any) -> int:
            calls.append((obs, decision, legal))
            return int(np.flatnonzero(legal)[0])

    sink: list[dict[str, Any]] = []
    state = random.getstate()
    np_state = np.random.get_state()
    torch_state = torch.get_rng_state().clone()
    action = s.RecordingPolicy(Delegate(), sink).act(observation, env.state.pending_decision, mask)
    assert len(calls) == 1 and sink[0]["action_id"] == action
    assert random.getstate() == state
    assert np.array_equal(np.random.get_state()[1], np_state[1])
    assert torch.equal(torch.get_rng_state(), torch_state)
    assert sink[0]["public"]["players"][1, 2] == -1
    before = sink[0]["observation"].copy()
    observation["players"][:] = 999
    assert np.array_equal(sink[0]["observation"], before)
    assert sink[0]["public"]["players"][1, 2] == -1
    assert "seed" not in sink[0]["public"] and "hidden_deck" not in sink[0]["public"]


def test_immutable_write_reentry_and_conflict(tmp_path: Path) -> None:
    path = tmp_path / "record.json"
    s.publish(path, {"a": 1})
    first = path.stat().st_mtime_ns
    s.publish(path, {"a": 1})
    assert path.stat().st_mtime_ns == first
    with pytest.raises(s.ProtocolViolation):
        s.publish(path, {"a": 2})
    assert not list(tmp_path.glob("*.tmp"))


def fixture_spec(root: Path) -> dict[str, Any]:
    spec = {
        "protocol": s.PROTOCOL,
        "task_id": "diagnose/000/M2_SSS/PARENT",
        "model_id": "PARENT",
        "table_id": "M2_SSS",
        "seed_index": 0,
    }
    s.publish(root / "task_manifest.json", {"tasks": [spec]})
    return spec


@pytest.mark.parametrize(
    "field,value",
    [("protocol", "old"), ("table_id", "D00"), ("model_id", "s0L"), ("seed_index", 2)],
)
def test_wrong_task_identity_rejected(tmp_path: Path, field: str, value: Any) -> None:
    spec = fixture_spec(tmp_path)
    changed = {**spec, field: value}
    with pytest.raises(s.ProtocolViolation):
        s.validate_spec(tmp_path, changed)


def test_damaged_commit_never_reverts_to_uncommitted(tmp_path: Path) -> None:
    spec = fixture_spec(tmp_path)
    directory = s.shard_directory(tmp_path, spec)
    s.publish(directory / "shard.json", {"spec": spec, "focals": [0, 1, 2, 3]})
    buffer = io.BytesIO()
    np.savez_compressed(buffer, x=np.arange(3))
    s.publish_bytes(directory / "rows.npz", buffer.getvalue())
    pointer = {
        "task_id": spec["task_id"],
        "sha256": s.file_sha256(directory / "rows.npz"),
        "task_manifest_sha256": s.file_sha256(tmp_path / "task_manifest.json"),
        "files": {name: s.file_sha256(directory / name) for name in ("rows.npz", "shard.json")},
    }
    s.publish(directory / "commit.json", pointer)
    assert s.validated_commit(tmp_path, spec) == pointer
    (directory / "rows.npz").write_bytes(b"damaged")
    with pytest.raises(s.ProtocolViolation, match="damaged"):
        s.validated_commit(tmp_path, spec)


def test_missing_seat_rejected_even_with_updated_file_hash(tmp_path: Path) -> None:
    spec = fixture_spec(tmp_path)
    directory = s.shard_directory(tmp_path, spec)
    s.publish(directory / "shard.json", {"spec": spec, "focals": [0, 1, 2, 2]})
    s.publish_bytes(directory / "rows.npz", b"test")
    s.publish(
        directory / "commit.json",
        {
            "task_id": spec["task_id"],
            "task_manifest_sha256": s.file_sha256(tmp_path / "task_manifest.json"),
            "files": {name: s.file_sha256(directory / name) for name in ("rows.npz", "shard.json")},
        },
    )
    with pytest.raises(s.ProtocolViolation, match="seats"):
        s.validated_commit(tmp_path, spec)


def fake_worker(channel: Any, root_text: str, lose_ack: bool) -> None:
    channel.send({"status": "READY"})
    while True:
        request = channel.recv()
        if request == "STOP":
            return
        receipt = {"task_id": request["id"], "sha256": "f" * 64}
        s.publish(Path(root_text) / "commit.json", receipt)
        if lose_ack:
            os._exit(0)
        channel.send({"status": "COMMITTED", "ack": receipt})


@pytest.mark.parametrize("lose_ack", [False, True])
def test_real_controller_counts_disk_commit_once_and_drains(tmp_path: Path, lose_ack: bool) -> None:
    dispatched, settled = [], []
    deadline = time.time() + 15

    def next_job(_index: int) -> WorkerJob | None:
        if dispatched:
            return None
        dispatched.append("one")
        return WorkerJob("one", {"id": "one"}, deadline)

    def lookup(_job: WorkerJob) -> dict[str, Any] | None:
        path = tmp_path / "commit.json"
        return s.read_json(path) if path.exists() else None

    supervise_workers(
        root=tmp_path,
        targets=[(fake_worker, (str(tmp_path), lose_ack))],
        next_job=next_job,
        lookup_commit=lookup,
        on_commit=lambda _index, job, _receipt: settled.append(job.task_id),
        done=lambda: bool(settled),
        phase_finish=deadline,
        recovery_keys=["no_auto_restart"],
        journal_path=tmp_path / "journal.json",
        instrument=True,
        startup_seconds=8,
    )
    assert dispatched == settled == ["one"]
    journal = s.read_json(tmp_path / "journal.json")["events"]
    assert sum(row["kind"] == "COMMITTED" for row in journal) == 1
    assert any(row["kind"] == "RETIRED" for row in journal)


def test_status_pause_do_not_create_experiment(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    monkeypatch.setattr(runner, "RUN_ROOT", tmp_path / "absent")
    for mode in ("status", "pause"):
        monkeypatch.setattr("sys.argv", ["diagnose_stage_f29", "--mode", mode])
        runner.main()
        assert "NOT_CREATED" in capsys.readouterr().out
        assert not (tmp_path / "absent").exists()


def test_production_source_has_no_training_operations() -> None:
    import ast

    tree = ast.parse((s.ROOT / "scripts/stage_f29.py").read_text())
    called = [
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    ]
    assert "backward" not in called and "step" not in called and "save_checkpoint" not in called


def test_fixed_inventory_and_original_seed_order(tmp_path: Path) -> None:
    s.publish(tmp_path / "manifest.json", {"protocol": s.PROTOCOL})
    s.publish(tmp_path / "input_manifest.json", {"identity": "test-only"})
    specs = s.tasks(tmp_path)
    assert len(specs) == 56 and len({spec["task_id"] for spec in specs}) == 56
    assert [spec["model_id"] for spec in specs[:7]] == list(s.MODEL_ORDER)
    assert {spec["seed"] for spec in specs} == {380000012, 380000013}


def publisher(path_text: str, barrier: Any = None) -> None:
    if barrier is not None:
        barrier.wait(timeout=20)
    s.publish(Path(path_text), {"immutable": True})


def test_real_concurrent_publication_is_immutable(tmp_path: Path) -> None:
    path = tmp_path / "shared.json"
    context = mp.get_context("spawn")
    barrier = context.Barrier(4)
    children = [context.Process(target=publisher, args=(str(path), barrier)) for _ in range(3)]
    try:
        for child in children:
            child.start()
        barrier.wait(timeout=20)
        for child in children:
            child.join(12)
            assert child.exitcode == 0
    finally:
        for child in children:
            if child.is_alive():
                child.terminate()
                child.join(2)
    assert s.read_json(path) == {"immutable": True}


def pausing_worker(channel: Any, root_text: str) -> None:
    channel.send({"status": "READY"})
    request = channel.recv()
    assert request != "STOP"
    spec = request["spec"]
    receipt = {"task_id": spec["task_id"], "sha256": "e" * 64}
    s.publish(Path(root_text) / "pause_request.json", {"reason": "TEST_USER_REQUEST"})
    s.publish(Path(root_text) / "saved.json", receipt)
    channel.send({"status": "COMMITTED", "ack": receipt})
    assert channel.recv() == "STOP"


def test_real_run_inventory_pause_drains_without_next_dispatch(
    tmp_path: Path, monkeypatch: Any
) -> None:
    stop = time.time() + 15
    s.publish(tmp_path / "windows/0001/window.json", {"window_id": "0001", "stop_at": stop})
    s.publish(tmp_path / "watchdog_launch.json", {"pid": -1, "created_at": 0})
    monkeypatch.setattr(s, "worker", pausing_worker)

    def lookup(root: Path, spec: Any) -> Any:
        path = root / "saved.json"
        if not path.exists():
            return None
        value = s.read_json(path)
        return value if value["task_id"] == spec["task_id"] else None

    monkeypatch.setattr(s, "validated_commit", lookup)
    specs = [{"task_id": "first"}, {"task_id": "second"}]
    result = runner.run_inventory(tmp_path, specs, 1, stop - 1, stop)
    assert result["completed_this_controller"] == 1
    assert s.read_json(tmp_path / "progress.json")["committed_shards"] == 1
    events = s.read_json(next(tmp_path.glob("lifecycle_*.json")))["events"]
    assert sum(event["kind"] == "DISPATCH" for event in events) == 1


def test_dispatch_cutoff_with_empty_inflight_terminates(tmp_path: Path, monkeypatch: Any) -> None:
    stop = time.time() + 10
    s.publish(tmp_path / "windows/0001/window.json", {"window_id": "0001", "stop_at": stop})
    s.publish(tmp_path / "watchdog_launch.json", {"pid": -1, "created_at": 0})
    monkeypatch.setattr(s, "worker", pausing_worker)
    monkeypatch.setattr(s, "validated_commit", lambda *_args: None)
    result = runner.run_inventory(tmp_path, [{"task_id": "never"}], 1, time.time() - 1, stop)
    assert result["completed_this_controller"] == 0
    events = s.read_json(next(tmp_path.glob("lifecycle_*.json")))["events"]
    assert not any(event["kind"] == "DISPATCH" for event in events)


def test_wrong_model_hash_rejected_before_loader(tmp_path: Path, monkeypatch: Any) -> None:
    checkpoint = tmp_path / "model.pt"
    checkpoint.write_bytes(b"wrong model")
    s.publish(
        tmp_path / "input_manifest.json",
        {"files": {}, "models": {"PARENT": {"path": str(checkpoint), "sha256": "0" * 64}}},
    )
    called = []
    monkeypatch.setattr(s.prior_eval, "load_policies", lambda *_args: called.append(True))
    with pytest.raises(s.ProtocolViolation, match="before loading"):
        s.load_policies(tmp_path)
    assert called == []


def test_resume_uses_actual_closure_preserves_clock_and_old_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    now = time.time()
    old = {"window_id": "0001", "started_at": now - 100, "stop_at": now + 10000}
    s.publish(tmp_path / "manifest.json", {"started_at": 123, "protocol": s.PROTOCOL})
    s.publish(tmp_path / "windows/0001/window.json", old)
    s.publish(tmp_path / "windows/0001/closure.json", {"safe_to_sleep": True})
    s.publish(tmp_path / "status.json", {"status": "PARTIAL"})
    s.publish(tmp_path / "watchdog_launch.json", {"pid": 42, "created_at": 10})
    s.publish(tmp_path / "pause_request.json", {"reason": "USER_REQUEST"})
    prior_hash = s.file_sha256(tmp_path / "windows/0001/window.json")
    manifest_hash = s.file_sha256(tmp_path / "manifest.json")

    class DummyProcess:
        pid = 43

    monkeypatch.setattr(runner, "process_running", lambda *_args: False)
    monkeypatch.setattr(runner, "process_start", lambda *_args: 11.0)
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_args, **_kwargs: DummyProcess())
    value = runner.resume_window(tmp_path, now + 3600)
    assert value["window_id"] == "0002" and value["stop_at"] < old["stop_at"]
    assert s.file_sha256(tmp_path / "windows/0001/window.json") == prior_hash
    assert s.file_sha256(tmp_path / "manifest.json") == manifest_hash
    assert not (tmp_path / "pause_request.json").exists()
    assert (tmp_path / "windows/0001/consumed_pause_request.json").exists()


def test_native_pid_reuse_guard_does_not_match_current_process() -> None:
    assert runner.process_running(os.getpid(), 0.0) is False
