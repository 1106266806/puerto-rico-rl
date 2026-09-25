"""F22 fixed-checkpoint selection, source, scheduling, and inference tests."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import evaluate_stage_f22 as f22
from scripts.stage_f20 import atomic_json
from scripts.stage_f21 import ProtocolViolation, WorkerJob, supervise_workers


def _manifest(root: Path, started: float = 1000.0) -> dict[str, Any]:
    value = {
        "protocol": f22.PROTOCOL,
        "started_at": started,
        "deadline_at": started + f22.TOTAL_SECONDS,
        "eval_finish_at": started + f22.TOTAL_SECONDS - f22.FINALIZATION_SECONDS,
        "workers": 4,
        "torch_threads": 1,
    }
    atomic_json(root / "manifest.json", value)
    return value


def _dev_arrays() -> tuple[np.ndarray, np.ndarray]:
    ranks = np.full((4, 13, 12, 4), 3.0)
    first = np.zeros_like(ranks)
    ranks[1] = 2.0
    first[1] = 1.0
    return ranks, first


def test_manifest_clock_and_status_does_not_create_root(tmp_path: Path) -> None:
    assert f22.status(tmp_path)["status"] == "NOT_STARTED"
    assert not (tmp_path / "manifest.json").exists()
    value = _manifest(tmp_path)
    assert f22.manifest(tmp_path)["started_at"] == 1000.0
    value["deadline_at"] += 1
    atomic_json(tmp_path / "manifest.json", value)
    with pytest.raises(ProtocolViolation, match="clock"):
        f22.manifest(tmp_path)


def test_exact_dev_selection_and_lexicographic_tie() -> None:
    ranks, first = _dev_arrays()
    mixed, controls = f22.protocol_groups()
    selected, table = f22.select_candidate(ranks, first, mixed, controls)
    assert selected == "r0A"
    assert all(table["r0A"]["checks"].values())
    ranks[2] = ranks[1]
    first[2] = first[1]
    assert f22.select_candidate(ranks, first, mixed, controls)[0] == "r0A"
    ranks[1] = 3
    first[1] = 0
    assert f22.select_candidate(ranks, first, mixed, controls)[0] == "r1A"


def test_dev_selection_rejects_ineligible_and_invalid_inputs() -> None:
    ranks = np.full((4, 13, 12, 4), 3.0)
    first = np.zeros_like(ranks)
    mixed, controls = f22.protocol_groups()
    assert f22.select_candidate(ranks, first, mixed, controls)[0] is None
    ranks[0, 0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="invalid DEV"):
        f22.select_candidate(ranks, first, mixed, controls)
    ranks[0, 0, 0, 0] = 3
    with pytest.raises(ValueError, match="indices"):
        f22.select_candidate(ranks, first, [0] * 6, controls)


def test_exact_threshold_uses_integer_totals() -> None:
    ranks = np.full((4, 13, 12, 4), 3.0)
    first = np.zeros_like(ranks)
    mixed, controls = f22.protocol_groups()
    # 28 paired rank points out of 288 mixed games is below 0.10.
    flat = ranks[1, mixed].reshape(-1)
    flat[:28] = 2
    ranks[1, mixed] = flat.reshape(6, 12, 4)
    assert not f22.select_candidate(ranks, first, mixed, controls)[1]["r0A"]["checks"]["primary"]
    flat[28] = 2
    ranks[1, mixed] = flat.reshape(6, 12, 4)
    assert f22.select_candidate(ranks, first, mixed, controls)[1]["r0A"]["checks"]["primary"]


def test_seed_allocator_exact_collision_and_separate_namespaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        f22,
        "_progressions_and_values",
        lambda: ([(260_000_000, 1, 6)], {260_000_006}, {"test": True}),
    )
    result = f22.allocate_fresh_seeds(tmp_path)
    first = result["namespaces"]["CALIBRATION"]
    second = result["namespaces"]["CONFIRM"]
    assert first["base"] >= 260_000_007
    assert second["base"] >= first["base"] + 6
    assert f22.allocate_fresh_seeds(tmp_path) == result


def test_task_counts_order_and_model_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    atomic_json(tmp_path / "selection.json", {"selected": "r1A"})
    atomic_json(
        tmp_path / "seed_manifest.json",
        {
            "namespaces": {
                "CALIBRATION": {"base": 280_000_000, "count": 6, "stride": 1},
                "CONFIRM": {"base": 281_000_000, "count": 192, "stride": 1},
            }
        },
    )
    monkeypatch.setattr(f22, "verify_source", lambda _root: "frozen-source")
    monkeypatch.setattr(
        f22.prior,
        "model_paths",
        lambda: {"D0": (Path("d0.pt"), "d0-hash"), "r1A": (Path("r1a.pt"), "r1a-hash")},
    )
    cal = f22.task_specs(tmp_path, "CALIBRATION")
    confirm = f22.task_specs(tmp_path, "CONFIRM")
    assert (len(cal), len(confirm)) == (156, 4992)
    assert [row["candidate_id"] for row in confirm[:2]] == ["D0", "r1A"]
    assert confirm[0]["checkpoint_samples"] == 0
    assert confirm[1]["checkpoint_samples"] == f22.TARGET_ADDED_SAMPLES
    assert {row["seed"] for row in cal}.isdisjoint({row["seed"] for row in confirm})
    assert [row["seed_index"] for row in confirm[:26]] == [0] * 26


def test_source_freeze_rejects_code_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f22, "source_identity", lambda: {"files": {"entry": "a"}})
    f22.freeze_source(tmp_path)
    monkeypatch.setattr(f22, "source_identity", lambda: {"files": {"entry": "b"}})
    with pytest.raises(ProtocolViolation, match="source changed"):
        f22.verify_source(tmp_path)


def test_bootstrap_paired_seed_axis_and_zero_difference() -> None:
    draws = f22.bootstrap_indices()
    assert draws.shape == (10_000, 192)
    zero = np.zeros((13, 192))
    assert f22.paired_seed_ci(zero, [0, 1], draws) == (0.0, (0.0, 0.0))
    gain = np.ones((13, 192))
    gain[0] = -1
    assert f22.paired_seed_ci(gain, [0], draws) == (-1.0, (-1.0, -1.0))
    assert f22.paired_seed_ci(gain, [1], draws) == (1.0, (1.0, 1.0))
    with pytest.raises(ValueError, match="group"):
        f22.paired_seed_ci(gain, [1, 1], draws)


def test_candidate_label_all_fixed_gates() -> None:
    positive = (0.2, (0.01, 0.3))
    controls = {"M1": {"rank": (0.0, (-0.1, 0.1)), "first_place": (0.0, (-0.03, 0.1))}}
    args = {
        "execution_status": "COMPLETE",
        "primary": positive,
        "controls": controls,
        "mixed_points": [0.0] * 6,
        "macro": (0.1, (0.0, 0.2)),
    }
    assert f22.candidate_label(**args) == "CANDIDATE_ACCEPTANCE_PASS"
    assert f22.candidate_label(**{**args, "mixed_points": [-0.101]}) == (
        "IMPROVEMENT_WITH_RETENTION_GAPS"
    )
    assert f22.candidate_label(**{**args, "primary": (0.2, (0.0, 0.3))}) == (
        "NO_SUPPORTED_IMPROVEMENT"
    )
    assert f22.candidate_label(**{**args, "execution_status": "INCOMPLETE"}) == "NOT_ASSESSED"


def test_budget_cutoff_and_nonfinite_timing() -> None:
    state = {"deadline_at": 1000 + f22.TOTAL_SECONDS}
    cutoff = state["deadline_at"] - f22.FINALIZATION_SECONDS
    assert f22.budget_feasible(state, cutoff - 125, [100])["feasible"]
    assert not f22.budget_feasible(state, cutoff - 124.9, [100])["feasible"]
    with pytest.raises(ValueError, match="timing"):
        f22.budget_feasible(state, 1000, [math.nan])


def test_pause_request_consumption_and_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manifest(tmp_path, time.time())
    atomic_json(tmp_path / "pause_request.json", {"request_id": "one"})
    assert f22.pause_requested(tmp_path)
    atomic_json(tmp_path / "pause_ack.json", {"request_id": "one", "status": "PAUSED"})
    assert not f22.pause_requested(tmp_path)
    monkeypatch.setattr(f22.time, "time", lambda: 1000 + f22.TOTAL_SECONDS)
    _manifest(tmp_path)
    with pytest.raises(TimeoutError, match="deadline"):
        f22.request_pause(tmp_path)


def test_entrypoint_has_no_training_update_path() -> None:
    source = (f22.ROOT / "scripts/evaluate_stage_f22.py").read_text(encoding="utf-8")
    assert "F20PPOUpdater" not in source
    assert "collector.collect" not in source
    assert "save_checkpoint(" not in source
    assert "run_evaluation(" not in source


def test_real_instrument_worker_through_controller(tmp_path: Path) -> None:
    """A real four-seat shard must pass READY, disk commit, and parent ACK."""
    root = tmp_path / "instrument"
    root.mkdir()
    _manifest(root, time.time())
    atomic_json(root / "input_manifest.json", {"instrument": True})
    atomic_json(root / "selection.json", {"selected": "r0A"})
    old_seed = int(f22.dev_specs()[0]["seed"])
    atomic_json(
        root / "seed_manifest.json",
        {
            "namespaces": {
                "CALIBRATION": {"base": old_seed, "count": 6, "stride": 1},
                "CONFIRM": {"base": old_seed + 100, "count": 192, "stride": 1},
            }
        },
    )
    f22.freeze_source(root)
    plan = f22.freeze_tasks(root)
    spec = plan["tasks"]["CALIBRATION"][0]
    assert spec["seed"] == old_seed
    sent = False
    committed: list[str] = []

    def next_job(_index: int) -> WorkerJob | None:
        nonlocal sent
        if sent:
            return None
        sent = True
        deadline = time.time() + 300
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    supervise_workers(
        root=root,
        targets=[(f22._eval_worker, (str(root),))],
        next_job=next_job,
        lookup_commit=lambda job: f22.validated_shard(root, job.request["spec"]),
        on_commit=lambda _index, job, _receipt: committed.append(job.task_id),
        done=lambda: len(committed) == 1,
        phase_finish=time.time() + 300,
        recovery_keys=["instrument/eval"],
        journal_path=root / "worker_events.json",
        instrument=True,
    )
    assert committed == [spec["task_id"]]
    receipt = f22.validated_shard(root, spec)
    assert receipt is not None and receipt["rows"] == 4
    events = f22.read_json(root / "worker_events.json")["events"]
    assert [
        event["kind"] for event in events if event["kind"] in {"READY", "DISPATCH", "COMMITTED"}
    ] == ["READY", "DISPATCH", "COMMITTED"]
