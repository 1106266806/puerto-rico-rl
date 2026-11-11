"""Pure checks for the monitoring repair; no experiment assets or model are opened."""

from __future__ import annotations

import json
from copy import deepcopy
from unittest.mock import Mock

import pytest
from experiment_ops.core import Refused
from scripts import e6_advice_selection_monitor_resume as repair


def prefix():
    names = {
        repair.original.eval_path(16, 0, seat).removesuffix(".json") + suffix: "a" * 64
        for seat in range(4)
        for suffix in (".json", "_P.json", "_E.json", "_G.json")
    }
    return dict(
        status="PASS",
        task=repair.original.TASK,
        manifest=repair.previous.MANIFEST,
        source_freeze=repair.previous.FREEZE,
        complete_triples=196,
        confirmation_games=588,
        failed_unit=repair.FAILED,
        failed_indices=[16, 0],
        budget_counts=deepcopy(repair.COUNTS),
        gate_sha="7c7cd5855b4c98391ba53c152c42892f9b4ce5651efc0a39fe4ad08f192acbc5",
        dataset_sha="346861dd5f6baca9fb0e06d9d4f95ff093d9f590b27dde296cfbeadd5236d3cc",
        orphan_payloads=[],
        temporary_files=[],
        fresh_engine_games=0,
        policy_calls=0,
        fits=0,
        failed_unit_receipts=names,
    )


def test_exact_committed_prefix_contract_accepts_no_new_scientific_work():
    repair.check_prefix(prefix())


@pytest.mark.parametrize(
    "key,value",
    [
        ("complete_triples", 195),
        ("confirmation_games", 589),
        ("policy_calls", 1),
        ("fits", 1),
        ("failed_indices", [16, 1]),
        ("orphan_payloads", ["orphan"]),
        ("temporary_files", ["part"]),
        ("gate_sha", "b" * 64),
    ],
)
def test_prefix_cannot_silently_change_identity_or_accounting(key, value):
    row = prefix()
    row[key] = value
    with pytest.raises(ValueError, match="exact monitor stop"):
        repair.check_prefix(row)


def test_every_original_receipt_must_be_bound_by_a_sha():
    row = prefix()
    row["failed_unit_receipts"].pop(next(iter(row["failed_unit_receipts"])))
    with pytest.raises(ValueError, match="twelve original arms"):
        repair.check_prefix(row)
    row = prefix()
    row["failed_unit_receipts"][next(iter(row["failed_unit_receipts"]))] = "invalid"
    with pytest.raises(ValueError, match="invalid original receipt SHA"):
        repair.check_prefix(row)


@pytest.mark.parametrize(
    "key",
    [
        "actions",
        "final_rng",
        "final_opponents",
        "teacher_trace",
        "opportunity",
        "queries",
        "result",
    ],
)
def test_replay_cannot_match_only_the_scores(key):
    before = {
        "actions": [{"action_type": "choose_role", "role": "builder"}],
        "final_rng": "a",
        "final_opponents": {1: "b"},
        "teacher_trace": [1],
        "opportunity": {"accepted": False},
        "queries": 1,
        "result": {"scores": {0: 30}, "state_hash": "a" * 64},
    }
    after = deepcopy(before)
    after[key] = "different"
    with pytest.raises(ValueError, match="complete game differs"):
        repair.check_replay_payload(before, after)
    repair.check_replay_payload(before, deepcopy(before))


def test_replay_cannot_drop_diagnostics_to_manufacture_equality():
    with pytest.raises(ValueError, match="payload fields changed"):
        repair.check_replay_payload({"result": {}, "final_rng": "a"}, {"result": {}})


@pytest.mark.parametrize("path", ["../outside", "C:/outside", "control/other/file.json"])
def test_archived_evidence_cannot_escape_its_explicit_scope(path):
    with pytest.raises(ValueError, match="escaped its scope"):
        repair.archived(dict(path=path, sha256="a" * 64))


def test_ordinary_worker_requires_admitted_full_unit_replay(monkeypatch):
    monkeypatch.setattr(repair, "install", lambda: None)
    monkeypatch.setattr(repair, "signed_repair", lambda: {})

    def reject():
        raise ValueError("replay still pending")

    monkeypatch.setattr(repair, "validated_replay", reject)
    scientific = Mock()
    monkeypatch.setattr(repair.original, "worker", scientific)
    with pytest.raises(ValueError, match="replay still pending"):
        repair.main(["worker", "a" * 32, "evaluate", "16", "1"])
    scientific.assert_not_called()


def test_science_cannot_skip_the_revalidation_barrier(monkeypatch):
    called = []
    monkeypatch.setattr(repair, "dispatch_replay", lambda: called.append("replay"))
    monkeypatch.setattr(repair, "_old_science", lambda: called.append("science"))
    repair.science()
    assert called == ["replay", "science"]


def test_failed_revalidation_does_not_dispatch_old_science(monkeypatch):
    scientific = Mock()
    monkeypatch.setattr(repair, "_old_science", scientific)

    def reject():
        raise ValueError("revalidation failed")

    monkeypatch.setattr(repair, "dispatch_replay", reject)
    with pytest.raises(ValueError, match="revalidation failed"):
        repair.science()
    scientific.assert_not_called()


def monitor_case(kind="scan_error"):
    case = dict(kind=kind, calls=2, elapsed=20.0, failure="Expected injected failure")
    journal = dict(
        status="PASS",
        thread_alive=False,
        error=None,
        pending_segments=0,
        durable_sha256="a",
        queued_sha256="a",
        maximum_resource_age=0.2,
        maximum_write_age=0.2,
    )
    capacity = dict(
        thread_alive=False,
        scan_timeout=10.0,
        refresh_after=15.0,
        maximum_snapshot_age=30.0,
        maximum_success_age=20.0,
        updates_original_size_cache=False,
        attempts=[dict(attempt=1, status="PASS"), dict(attempt=2, status="FAIL")],
        scans=[{}],
        status="FAIL",
        error="capacity failure",
        fault=dict(
            kind="SCANNER_EXCEPTION",
            attempt=2,
            exception_type="OSError",
            message="OSError: Intentional capacity-scan exception",
        ),
    )
    if kind == "scan_timeout":
        capacity["fault"] = dict(kind="SCAN_TIMEOUT", attempt=2, scan_elapsed=10.01)
    proof = dict(
        implementation_sha256="b" * 64,
        original_resource_gap=2.0,
        per_write_capacity_check_retained=True,
        capacity=capacity,
        journal=journal,
        status="FAIL",
        errors=["Capacity witness failed"],
    )
    witness = dict(status="FAIL", errors=["Capacity witness failed"])
    closed = [dict(all_job_processes_exited=True, error="Capacity witness failed", exit_code=None)]
    return case, proof, witness, closed


@pytest.mark.parametrize("kind", ["scan_error", "scan_timeout"])
def test_injected_qualification_requires_specific_second_scan_fault(kind):
    case, proof, witness, closed = monitor_case(kind)
    repair.check_monitor_case(case, proof, witness, closed, "b" * 64)


@pytest.mark.parametrize(
    "fault",
    [
        "kind",
        "attempt",
        "live_thread",
        "writer_error",
        "other_resource",
        "natural_exit",
        "wrong_exception",
        "wrong_implementation",
    ],
)
def test_another_failure_cannot_masquerade_as_the_scanner_qualification(fault):
    case, proof, witness, closed = monitor_case()
    if fault == "kind":
        proof["capacity"]["fault"]["kind"] = "STALE_SNAPSHOT"
    elif fault == "attempt":
        proof["capacity"]["fault"]["attempt"] = 3
    elif fault == "live_thread":
        proof["capacity"]["thread_alive"] = True
    elif fault == "writer_error":
        proof["journal"]["error"] = "unrelated disk failure"
    elif fault == "other_resource":
        witness["errors"] = ["MemoryError: RSS violation"]
    elif fault == "natural_exit":
        case["elapsed"] = 42.0
    elif fault == "wrong_exception":
        proof["capacity"]["fault"]["exception_type"] = "MemoryError"
    elif fault == "wrong_implementation":
        proof["implementation_sha256"] = "c" * 64
    with pytest.raises(ValueError):
        repair.check_monitor_case(case, proof, witness, closed, "b" * 64)


def complete_replay_fixture(tmp_path, monkeypatch):
    primary, backup = tmp_path / "primary", tmp_path / "backup"
    monkeypatch.setattr(repair.ops, "PRIMARY", primary)
    monkeypatch.setattr(repair.ops, "BACKUP", backup)

    def put(name, value):
        raw = json.dumps(value, sort_keys=True).encode()
        for root in (primary, backup):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        return repair.sha(backup / name)

    def get(name):
        return json.loads((backup / name).read_text())

    monkeypatch.setattr(repair.ops, "get", get)
    token = "a" * 32
    records = []
    mapping = {}
    for seat in range(4):
        for mode in ("P", "E", "G"):
            position = len(records)
            index = 588 + position
            old = repair.original.eval_path(16, 0, seat).removesuffix(".json") + f"_{mode}.json"
            new = f"control/repairs/monitor_gap_01_replays/{token}/{seat}_{mode}.json"
            identity = dict(seat=seat, mode=mode, parent=0)
            source_payload = f"fixture/source_{seat}_{mode}.json"
            replay_payload = f"fixture/replay_{seat}_{mode}.json"
            source_sha = put(source_payload, dict(complete=True, seat=seat, mode=mode))
            replay_sha = put(replay_payload, dict(complete=True, seat=seat, mode=mode))
            old_sha = put(old, dict(payload=source_payload, sha256=source_sha, identity=identity))
            mapping[old] = old_sha
            budget_path = f"budget/evaluation/{index:04}_fixture.json"
            budget_sha = put(budget_path, dict(stage="evaluation", logical=[16, 0, seat, mode]))
            new_sha = put(
                new,
                dict(
                    payload=replay_payload,
                    sha256=replay_sha,
                    identity=identity,
                    replay_token=token,
                    original=dict(path=old, sha256=old_sha),
                    budget_path=budget_path,
                    budget_sha256=budget_sha,
                ),
            )
            records.append(
                dict(
                    original=old,
                    original_receipt_sha256=old_sha,
                    replay=new,
                    replay_receipt_sha256=new_sha,
                    budget_path=budget_path,
                    budget_sha256=budget_sha,
                    budget_index=index,
                    payload_sha256=replay_sha,
                )
            )
    prefix_path = tmp_path / "prefix.json"
    prefix_path.write_text(json.dumps(dict(failed_unit_receipts=mapping)))
    put(repair.REPAIR, dict(evidence=dict(prefix={"dummy": True})))
    monkeypatch.setattr(repair, "archived", lambda ref: prefix_path)
    complete = dict(
        status="PASS",
        token=token,
        failed_unit=repair.FAILED,
        games=12,
        rows=records,
        complete_payload_equality=True,
        budget_before=588,
        budget_after=600,
    )
    return token, complete, primary, backup


def test_full_replay_verifies_all_old_and_new_payload_copies_and_actual_reservations(
    tmp_path, monkeypatch
):
    token, complete, _, _ = complete_replay_fixture(tmp_path, monkeypatch)
    repair.check_complete_replay(token, complete)


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate",
        "missing_backup_payload",
        "changed_budget",
        "wrong_token",
        "missing_arm",
        "old_budget",
    ],
)
def test_replay_mapping_cannot_admit_incomplete_or_damaged_evidence(
    tmp_path, monkeypatch, mutation
):
    token, complete, primary, backup = complete_replay_fixture(tmp_path, monkeypatch)
    if mutation == "duplicate":
        complete["rows"][1] = deepcopy(complete["rows"][0])
    elif mutation == "missing_backup_payload":
        (backup / "fixture/replay_0_P.json").unlink()
    elif mutation == "changed_budget":
        path = backup / complete["rows"][0]["budget_path"]
        path.write_text("changed")
    elif mutation == "wrong_token":
        complete["token"] = "b" * 32
    elif mutation == "missing_arm":
        complete["rows"].pop()
    elif mutation == "old_budget":
        complete["budget_before"] = 576
        complete["budget_after"] = 588
    with pytest.raises((ValueError, FileNotFoundError, Refused)):
        repair.check_complete_replay(token, complete)
