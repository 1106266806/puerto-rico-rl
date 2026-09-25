"""Acceptance checks for F21.2 holdout completion and source accounting."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import complete_stage_f21_holdout as completion
from scripts.stage_f20 import atomic_json, file_sha256
from scripts.stage_f21 import ProtocolViolation, WorkerJob, supervise_workers


def _instrument_worker(conn: Any, root_text: str) -> None:
    root = Path(root_text)
    conn.send({"status": "READY"})
    while True:
        request = conn.recv()
        if request == "STOP":
            break
        task_id = request["task_id"]
        path = root / f"{task_id}.json"
        atomic_json(path, {"task_id": task_id})
        conn.send({"status": "COMMITTED", "task_id": task_id, "sha256": file_sha256(path)})
    conn.close()


def test_fixed_origin_partition_and_sleep_boundary() -> None:
    inv = completion.read_json(completion.RUN_ROOT / "inventory.json")
    assert inv["counts"] == {"all": 8736, "referenced": 4395, "new": 4341}
    refs = set(inv["references"])
    missing = set(inv["pending_task_ids"])
    assert refs.isdisjoint(missing)
    assert refs | missing == {row["task_id"] for row in inv["all_tasks"]}
    assert "eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075" in refs


def test_new_spec_changes_only_execution_source() -> None:
    row = {"task_id": "eval/HOLDOUT/r0A/M1_RRR/0000", "source_manifest_hash": "old", "seed": 12}
    newer = completion.completion_spec(row, "new")
    assert row["source_manifest_hash"] == "old"
    assert newer == {**row, "source_manifest_hash": "new"}


def test_origin_source_change_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    original = completion.file_sha256

    def corrupted(path: str | Path) -> str:
        if Path(path).name == "stage_f21.py":
            return "changed"
        return original(path)

    monkeypatch.setattr(completion, "file_sha256", corrupted)
    with pytest.raises(ProtocolViolation, match="origin source changed"):
        completion.validate_origin_code()


def test_manifest_clock_and_identity(tmp_path: Path) -> None:
    started = time.time()
    root = tmp_path / "case"
    root.mkdir()
    value = {
        "protocol": completion.PROTOCOL,
        "origin_protocol": completion.ORIGIN_PROTOCOL,
        "started_at": started,
        "deadline_at": started + completion.TOTAL_SECONDS,
        "eval_finish_at": started + completion.TOTAL_SECONDS - completion.FINALIZATION_SECONDS,
        "workers": 4,
        "torch_threads": 1,
        "expected_referenced": 4395,
        "expected_new": 4341,
        "expected_total": 8736,
    }
    atomic_json(root / "manifest.json", value)
    assert completion.manifest(root)["started_at"] == started
    value["deadline_at"] += 1
    atomic_json(root / "manifest.json", value)
    with pytest.raises(ProtocolViolation, match="clock"):
        completion.manifest(root)


def test_new_shard_provenance_and_corruption(tmp_path: Path) -> None:
    inv = completion.read_json(completion.RUN_ROOT / "inventory.json")
    original = next(row for row in inv["all_tasks"] if row["task_id"] in inv["references"])
    source_hash = "new-source"
    spec = completion.completion_spec(original, source_hash)
    old_rows = completion.read_json(completion.origin_shard_path(original))["rows"]
    rows = [{**row, "source_manifest_hash": source_hash} for row in old_rows]
    path = completion.new_shard_path(tmp_path, spec)
    payload = {
        "execution_protocol": completion.PROTOCOL,
        "execution_source_hash": source_hash,
        "origin_protocol": completion.ORIGIN_PROTOCOL,
        "origin_source_hash": file_sha256(completion.ORIGIN / "source_manifest.json"),
        "origin_task_id": spec["task_id"],
        "rows": rows,
        "game_seconds": 3.0,
    }
    atomic_json(path, payload)
    assert completion.validated_new_record(tmp_path, spec)["rows"] == 4
    payload["origin_task_id"] = "wrong"
    atomic_json(path, payload)
    with pytest.raises(ProtocolViolation, match="provenance"):
        completion.validated_new_record(tmp_path, spec)


def test_paused_ack_requires_no_active_controller(tmp_path: Path) -> None:
    started = time.time()
    atomic_json(
        tmp_path / "manifest.json",
        {
            "protocol": completion.PROTOCOL,
            "origin_protocol": completion.ORIGIN_PROTOCOL,
            "started_at": started,
            "deadline_at": started + completion.TOTAL_SECONDS,
            "eval_finish_at": started + completion.TOTAL_SECONDS - completion.FINALIZATION_SECONDS,
            "workers": 4,
            "torch_threads": 1,
            "expected_referenced": 4395,
            "expected_new": 4341,
            "expected_total": 8736,
        },
    )
    with pytest.raises(ProtocolViolation, match="no active"):
        completion.request_pause(tmp_path)
    atomic_json(tmp_path / "pause_ack.json", {"request_id": "pause-1", "status": "PAUSED"})
    atomic_json(tmp_path / "final.json", {"status": "PAUSED"})
    assert completion.request_pause(tmp_path)["message"] == "已安全暂停，可以合盖。"


def test_replay_inventory_has_fixed_20_cases() -> None:
    inv = completion.read_json(completion.RUN_ROOT / "inventory.json")
    cases = completion.replay_specs(inv)
    assert len(cases) == 20
    assert len({row["protocol"] for row in cases}) == 13
    assert len({row["task_id"] for row in cases}) == 20
    assert "eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075" in {row["task_id"] for row in cases}


def test_paired_direction_and_complete_tensor(monkeypatch: pytest.MonkeyPatch) -> None:
    # The production grid must be complete before computing any label.
    def fast_ci(values: np.ndarray) -> tuple[float, tuple[float, float]]:
        point = float(values.mean())
        return point, (point, point)

    monkeypatch.setattr(completion, "crossed_paired_ci", fast_ci)
    rows = []
    for candidate in completion.MODEL_IDS:
        for protocol in completion.F4_PROTOCOL_TEMPLATES:
            for seed in range(96):
                for seat in range(4):
                    rank = 3 if candidate.endswith("B") else 2
                    rows.append(
                        {
                            "candidate_id": candidate,
                            "protocol": protocol,
                            "seed_index": seed,
                            "focal": seat,
                            "terminal_rank": rank,
                            "first_place": False,
                            "public_opportunities": {},
                            "role_counts": {},
                        }
                    )
    result = completion.compute_statistics(rows)
    assert result["rank_tensor_shape"] == [7, 13, 96, 4]
    assert result["main_comparisons"]["B_minus_A"][0] == -1.0
    assert result["learning_evidence_status"] == "NO_SUPPORTED_IMPROVEMENT"
    with pytest.raises(ProtocolViolation, match="incomplete"):
        completion.compute_statistics(rows[:-1])


def test_no_training_calls_in_completion_entrypoint() -> None:
    path = completion.ROOT / "scripts/complete_stage_f21_holdout.py"
    source = path.read_text(encoding="utf-8")
    assert "run_formal_training(" not in source
    assert "run_or_restore_pilot(" not in source
    assert "old_eval.run_evaluation(" not in source
    assert "old_eval.summarize(" not in source


def test_status_reads_display_only(tmp_path: Path) -> None:
    started = time.time()
    atomic_json(
        tmp_path / "manifest.json",
        {
            "protocol": completion.PROTOCOL,
            "origin_protocol": completion.ORIGIN_PROTOCOL,
            "started_at": started,
            "deadline_at": started + completion.TOTAL_SECONDS,
            "eval_finish_at": started + completion.TOTAL_SECONDS - COMPLETION_FINALIZATION,
            "workers": 4,
            "torch_threads": 1,
            "expected_referenced": 4395,
            "expected_new": 4341,
            "expected_total": 8736,
        },
    )
    atomic_json(tmp_path / "progress.json", {"new_complete": 12, "new_missing": 4329})
    assert completion.status(tmp_path)["new_complete_display"] == 12


def test_four_worker_controller_pauses_and_resumes_without_duplication(tmp_path: Path) -> None:
    all_tasks = [f"task_{index}" for index in range(8)]
    committed: set[str] = set()
    in_flight: set[str] = set()
    should_pause = False

    def run_wave() -> None:
        queue = iter(task for task in all_tasks if task not in committed)

        def next_job(_index: int) -> WorkerJob | None:
            if should_pause:
                return None
            task = next(queue, None)
            if task is None:
                return None
            in_flight.add(task)
            return WorkerJob(task, {"op": "EVAL", "task_id": task}, time.time() + 10)

        def lookup(job: WorkerJob) -> dict[str, Any] | None:
            path = tmp_path / f"{job.task_id}.json"
            if not path.exists():
                return None
            return {"task_id": job.task_id, "sha256": file_sha256(path)}

        def on_commit(_index: int, job: WorkerJob, _receipt: dict[str, Any]) -> None:
            nonlocal should_pause
            assert job.task_id not in committed
            committed.add(job.task_id)
            in_flight.remove(job.task_id)
            if len(committed) >= 4 and len(committed) < len(all_tasks):
                should_pause = True

        supervise_workers(
            root=tmp_path,
            targets=[(_instrument_worker, (str(tmp_path),)) for _ in range(4)],
            next_job=next_job,
            lookup_commit=lookup,
            on_commit=on_commit,
            done=lambda: len(committed) == len(all_tasks) or (should_pause and not in_flight),
            phase_finish=time.time() + 15,
            recovery_keys=["INSTRUMENT"] * 4,
            journal_path=tmp_path / "events.json",
            instrument=True,
        )

    run_wave()
    assert 4 <= len(committed) < 8
    assert not in_flight
    should_pause = False
    run_wave()
    assert committed == set(all_tasks)
    assert not in_flight


COMPLETION_FINALIZATION = completion.FINALIZATION_SECONDS
