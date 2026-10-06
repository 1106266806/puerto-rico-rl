"""F26 new identities, exact terminal semantics and actual controller recovery."""

from __future__ import annotations

import copy
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import evaluate_stage_f26 as runner
from scripts import stage_f26 as protocol
from scripts.stage_f20 import atomic_json, balanced_assignments, file_sha256
from scripts.stage_f21 import NeedsHandoff, ProtocolViolation, read_json


def _instrument_root(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    start, end = time.time(), time.time() + 2000
    atomic_json(
        path / "manifest.json",
        dict(
            protocol=protocol.PROTOCOL,
            run_kind="INSTRUMENT",
            workers=4,
            torch_threads=1,
            training_started=False,
            started_at=start,
            deadline_at=end,
            evaluation_finish_at=end,
            validation_finish_at=end,
            watchdog_reap_at=end - 60,
            safe_off_at=end,
        ),
    )
    atomic_json(path / "source_manifest.json", runner.source_identity())
    atomic_json(path / "input_manifest.json", runner.verify_inputs())
    used = read_json(protocol.ORIGIN / "seed_manifest.json")["namespaces"]["EVALUATION"]["base"]
    atomic_json(path / "seed_manifest.json", dict(protocol=protocol.PROTOCOL, instrument_seed=used))
    runner.freeze_tasks(path, "INSTRUMENT")
    return path


def _synthetic_rows(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Test-only terminal data; never enter an experiment namespace."""
    assert spec["split"] == "INSTRUMENT"
    rows = []
    for focal, labels in enumerate(
        balanced_assignments(protocol.TABLE_TEMPLATES[spec["table_id"]], 0)
    ):
        players = [
            dict(
                seat=i,
                label=labels[i],
                rank=i + 1,
                score=40 - i,
                first_place=i == 0,
                score_margin=-i,
                behavior={},
            )
            for i in range(4)
        ]
        row = dict(spec)
        row.update(
            focal=focal,
            permutation_index=focal,
            labels=list(labels),
            terminal=True,
            terminal_rank=focal + 1,
            first_place=focal == 0,
            terminal_score=40 - focal,
            score_margin=-focal,
            terminal_digest="a" * 64,
            action_digest="b" * 64,
            rng_state_digest="c" * 64,
            behavior={},
            public_opportunities={},
            role_counts={},
            players=players,
            rounds=10,
            decisions=100,
        )
        rows.append(row)
    return rows


def _fake_worker(channel: Any, root_text: str, split: str) -> None:
    root = Path(root_text)
    assert protocol.validate_manifest(root)["run_kind"] == "INSTRUMENT" and split == "INSTRUMENT"
    channel.send(dict(status="READY", load_seconds=0.01))
    while True:
        request = channel.recv()
        if request == "STOP":
            channel.close()
            return
        spec = request["spec"]
        began = time.perf_counter()
        receipt = runner.commit_shard(root, spec, _synthetic_rows(spec), began, request["deadline"])
        if (root / "pause_on_first_commit").exists():
            try:
                with (root / "pause_claim").open("x"):
                    pass
            except FileExistsError:
                pass
            else:
                runner.request_pause(root)
        if (root / "lose_ack").exists():
            channel.close()
            return
        channel.send(dict(status="COMMITTED", ack=receipt))
        if (root / "duplicate_ack").exists():
            channel.send(dict(status="COMMITTED", ack=receipt))


def _exit_worker(channel: Any, root_text: str, split: str) -> None:
    channel.send(dict(status="READY", load_seconds=0.01))
    request = channel.recv()
    assert request != "STOP" and split == "INSTRUMENT"
    os._exit(7)


def test_fixed_identity_shapes_and_clock() -> None:
    assert protocol.EXPECTED_SHARDS == {"CALIBRATION": 96, "CONFIRM": 1536}
    assert len(protocol.TABLE_ORDER) == 6 and len(protocol.MODEL_ORDER) == 4
    clock = protocol.initial_clock(protocol.SAFE_OFF_AT - 7200)
    assert clock["deadline_at"] == protocol.SAFE_OFF_AT
    assert clock["evaluation_finish_at"] == protocol.SAFE_OFF_AT - 3600
    for start in (float("nan"), float("inf"), protocol.SAFE_OFF_AT - 3600):
        with pytest.raises(ValueError):
            protocol.initial_clock(start)


def test_statistics_pairing_shared_parent_and_input_rejection() -> None:
    ranks = np.full(protocol.EXPECTED_SHAPE, 3)
    ranks[1:] = 1
    first = ranks == 1
    rank, wins = protocol.paired_gains(ranks, first)
    assert rank.shape == wins.shape == (3, 6, 64)
    assert np.all(rank == 2) and np.all(wins == 1)
    reps, seeds = protocol.bootstrap_schedule()
    assert protocol.crossed_ci(rank, [0, 1], reps, seeds) == (2, (2, 2))
    same = np.zeros_like(rank)
    assert protocol.crossed_ci(same, [5], reps, seeds) == (0, (0, 0))
    for group in ([], [0, 0], [6], [-1], [True], [0.0]):
        with pytest.raises(ValueError):
            protocol.crossed_ci(rank, group, reps, seeds)
    for bad in (seeds.astype(float), seeds[:, :-1], np.full_like(seeds, 64)):
        with pytest.raises(ValueError):
            protocol.crossed_ci(rank, [0], reps, bad)
    with pytest.raises(ValueError):
        protocol.paired_gains(ranks, np.zeros_like(first))


def test_label_all_six_tables_and_thresholds() -> None:
    tables = {
        name: dict(rank=(0, (-0.1, 0.2)), first_place=(0, (-0.03, 0.1)))
        for name in protocol.TABLE_ORDER
    }
    assert protocol.evidence_label("COMPLETE", tables) == "TARGETED_RETENTION_SUPPORTED"
    tables["X01"]["rank"] = (0, (-0.1000001, 0.2))
    assert protocol.evidence_label("COMPLETE", tables) == "TARGETED_RETENTION_NOT_ESTABLISHED"
    assert protocol.evidence_label("INCOMPLETE", {}) == "NOT_ASSESSED"
    with pytest.raises(ValueError):
        protocol.evidence_label("COMPLETE", {})


def test_budget_fixed_quantity_and_no_clock_extension() -> None:
    manifest = dict(started_at=0, evaluation_finish_at=5000)
    result = protocol.freeze_budget(manifest, 100, [200, 1000, 50])
    assert result["feasible"] and result["expected_shards"] == 1536
    assert not protocol.freeze_budget(manifest, 4000, [1000] * 3)["feasible"]
    for values in ([0, 1, 2], [float("nan"), 1, 2], [1, 2]):
        with pytest.raises(ValueError):
            protocol.freeze_budget(manifest, 100, values)


def test_reserved_seed_arithmetic_and_exhaustion() -> None:
    result = protocol.allocate_namespaces([(340000000, 1, 4)], {340000004})
    assert result["CALIBRATION"]["base"] == 340000005
    assert result["CONFIRM"]["base"] == 340000009
    with pytest.raises(ProtocolViolation):
        protocol.allocate_namespaces([(340000000, 1, 10064)], set())


def test_read_only_status_and_request_without_manifest(tmp_path: Path) -> None:
    target = tmp_path / "absent"
    assert runner.status(target)["status"] == "NOT_STARTED"
    with pytest.raises(FileNotFoundError):
        runner.request_pause(target)
    assert not target.exists()


def test_immutable_json_and_strict_types(tmp_path: Path) -> None:
    path = tmp_path / "frozen.json"
    protocol.write_once(path, dict(tables=("A", "B"), flag=True))
    digest, mtime = file_sha256(path), path.stat().st_mtime_ns
    protocol.write_once(path, dict(flag=True, tables=["A", "B"]))
    assert (file_sha256(path), path.stat().st_mtime_ns) == (digest, mtime)
    for value in (dict(tables=["B", "A"], flag=True), dict(tables=["A", "B"], flag=1)):
        with pytest.raises(ProtocolViolation):
            protocol.write_once(path, value)
    for value in ({"x": float("nan")}, {1: "x"}, {"x": {1}}):
        with pytest.raises((ValueError, TypeError)):
            protocol.write_once(tmp_path / "bad.json", value)


def test_origin_checkpoint_identity_and_wrong_lr_before_load() -> None:
    model = "s0L"
    payload = runner.require_torch().load(
        runner.model_paths()[model][0], map_location="cpu", weights_only=False
    )
    runner.validate_checkpoint_before_load(model, payload)
    changed = copy.deepcopy(payload)
    changed["optimizer_state"]["param_groups"][0]["lr"] = 0.0003
    with pytest.raises(ProtocolViolation):
        runner.validate_checkpoint_before_load(model, changed)
    changed = copy.deepcopy(payload)
    changed["stage_f24_state"]["recovery_identity"]["protocol"] = "stage_f24"
    with pytest.raises(ProtocolViolation):
        runner.validate_checkpoint_before_load(model, changed)


def test_new_shard_validation_and_committed_corruption(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    specs = runner.verify_tasks(root, "INSTRUMENT")
    assert len(specs) == 8
    spec = specs[0]
    rows = _synthetic_rows(spec)
    runner.validate_shard(rows, spec)
    for alter in (
        lambda x: x.pop(),
        lambda x: x[0].update(focal=1),
        lambda x: x[0].update(model_id="s0R"),
        lambda x: x[0].update(terminal_rank=0),
        lambda x: x[0].update(labels=["E"] * 4),
        lambda x: x[0].update(manifest_hash="x"),
    ):
        bad = copy.deepcopy(rows)
        alter(bad)
        with pytest.raises(ProtocolViolation):
            runner.validate_shard(bad, spec)
    runner.commit_shard(root, spec, rows, time.perf_counter(), time.time() + 30)
    receipt = runner.validated_shard(root, spec)
    assert receipt is not None and receipt["rows"] == 4
    path = runner.shard_dir(root, spec) / "shard.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ProtocolViolation):
        runner.validated_shard(root, spec)


def test_competition_tie_and_first_group_not_legacy_joint_flag(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    spec = runner.verify_tasks(root, "INSTRUMENT")[0]
    rows = _synthetic_rows(spec)
    for row in rows:
        row["players"][1].update(rank=1, first_place=True, score=40, score_margin=0)
        p = row["players"][row["focal"]]
        row.update(
            terminal_rank=p["rank"],
            first_place=p["first_place"],
            terminal_score=p["score"],
            score_margin=p["score_margin"],
        )
    runner.validate_shard(rows, spec)


def test_real_controller_continuous_tasks_and_duplicate_ack(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    (root / "duplicate_ack").touch()
    result = runner.run_evaluation(
        root, "INSTRUMENT", 4, time.time() + 1500, instrument_worker=_fake_worker
    )
    assert result["status"] == "PASS" and result["complete"] == 8
    events = read_json(root / "instrument_worker_events.json")["events"]
    assert sum(x["kind"] == "COMMITTED" for x in events) == 8
    assert any(x["kind"] == "RETIRED" for x in events)


def test_real_controller_pause_drain_consumption_and_resume(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    marker = root / "pause_on_first_commit"
    marker.touch()
    result = runner.run_evaluation(
        root, "INSTRUMENT", 4, time.time() + 1500, instrument_worker=_fake_worker
    )
    assert result["status"] == "INCOMPLETE" and 0 < result["complete"] < 8
    runner.pause_after_drain(root)
    assert not runner.pause_requested(root)
    with pytest.raises(NeedsHandoff):
        runner.guard_execution_mode(root, "all")
    marker.unlink()
    atomic_json(root / "execution_status.json", dict(status="RUNNING"))
    result = runner.run_evaluation(
        root, "INSTRUMENT", 4, time.time() + 1500, instrument_worker=_fake_worker
    )
    assert result["status"] == "PASS" and result["complete"] == 8


def test_real_controller_ack_loss_retains_commit_without_retry(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    (root / "lose_ack").touch()
    with pytest.raises(NeedsHandoff):
        runner.run_evaluation(
            root, "INSTRUMENT", 4, time.time() + 1500, instrument_worker=_fake_worker
        )
    receipts = [runner.validated_shard(root, x) for x in runner.verify_tasks(root, "INSTRUMENT")]
    assert 0 < sum(x is not None for x in receipts) <= 4


def test_real_controller_unknown_exit_not_retried(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    with pytest.raises(NeedsHandoff):
        runner.run_evaluation(
            root, "INSTRUMENT", 1, time.time() + 1500, instrument_worker=_exit_worker
        )
    assert not any(runner.validated_shard(root, x) for x in runner.verify_tasks(root, "INSTRUMENT"))


def test_preflight_state_guards_and_no_formal_fault_worker(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    atomic_json(root / "final.json", dict(status="INVALID"))
    for mode in ("all", "evaluate", "summarize", "preflight"):
        with pytest.raises(NeedsHandoff):
            runner.guard_execution_mode(root, mode)
    assert runner.status(root)["status"] == "INVALID"
    with pytest.raises(ProtocolViolation):
        runner.run_evaluation(
            root, "CALIBRATION", 4, time.time() + 1500, instrument_worker=_fake_worker
        )


def test_read_only_policy_loading_forbids_training(tmp_path: Path, monkeypatch: Any) -> None:
    root = _instrument_root(tmp_path)
    torch = runner.require_torch()

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("training entry executed during read-only evaluation")

    monkeypatch.setattr(torch.optim.Adam, "step", forbidden)
    monkeypatch.setattr(runner.origin.F20PPOUpdater, "update", forbidden)
    monkeypatch.setattr(runner.origin, "save_checkpoint", forbidden)
    before = {name: file_sha256(path) for name, (path, _digest) in runner.model_paths().items()}
    policies = runner.load_policies(root, "INSTRUMENT")
    assert set(policies) == set(protocol.MODEL_ORDER)
    for name in protocol.MODEL_ORDER:
        assert {"E", "P0", "P1", "P2", "A", "B", "C", "D0"} <= set(policies[name])
        assert policies[name]["P0"] is policies["PARENT"]["P0"]
    assert before == {
        name: file_sha256(path) for name, (path, _digest) in runner.model_paths().items()
    }
