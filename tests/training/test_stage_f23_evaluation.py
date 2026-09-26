"""F23 table, provenance, statistics, and real-controller regressions."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import evaluate_stage_f23 as f23
from scripts.stage_f20 import atomic_json
from scripts.stage_f21 import ProtocolViolation, WorkerJob, supervise_workers


def fixture_manifest(root: Path, started: float) -> dict[str, Any]:
    value = {
        "protocol": f23.PROTOCOL,
        "started_at": started,
        "deadline_at": started + f23.TOTAL_SECONDS,
        "eval_finish_at": started + f23.TOTAL_SECONDS - f23.FINALIZATION_SECONDS,
        "workers": 4,
        "torch_threads": 1,
        "candidate": "r0A",
        "training_started": False,
    }
    atomic_json(root / "manifest.json", value)
    return value


def test_status_is_read_only_and_clock_cannot_reset(tmp_path: Path) -> None:
    assert f23.status(tmp_path)["status"] == "NOT_STARTED"
    assert not (tmp_path / "manifest.json").exists()
    value = fixture_manifest(tmp_path, 1000.0)
    assert f23.open_or_create_manifest(tmp_path)["started_at"] == 1000.0
    value["deadline_at"] += 1
    atomic_json(tmp_path / "manifest.json", value)
    with pytest.raises(ProtocolViolation, match="clock"):
        f23.open_or_create_manifest(tmp_path)


def test_sixteen_tables_and_equal_family_weights() -> None:
    assert len(f23.TABLES) == 16
    assert tuple(map(len, f23.FAMILIES.values())) == (9, 3, 3)
    assert set(f23.TABLE_ORDER) == set(f23.TEMPLATES)
    assert all(
        template.count("E") == 1 and len(template) == 4 for template in f23.TEMPLATES.values()
    )
    gain = np.zeros((16, 192))
    for name in f23.FAMILIES["EXPERT_CONCENTRATION"]:
        gain[f23.TABLE_ORDER.index(name)] = 3
    for name in f23.FAMILIES["CANDIDATE_DENSITY"]:
        gain[f23.TABLE_ORDER.index(name)] = -3
    assert np.array_equal(f23.primary_by_seed(gain), np.zeros(192))
    gain[f23.TABLE_ORDER.index("D00")] = 100
    assert np.array_equal(f23.primary_by_seed(gain), np.zeros(192))


def test_model_aliases_keep_focal_and_opponents_distinct() -> None:
    frozen = {"A": object(), "B": object(), "C": object(), "D0": object()}
    endpoints = {name: object() for name in ("D0", "r0A", "r1A", "r2A")}
    baseline = f23.make_policy_map(frozen, endpoints, "D0")
    candidate = f23.make_policy_map(frozen, endpoints, "r0A")
    assert baseline["E"] is endpoints["D0"]
    assert candidate["E"] is endpoints["r0A"]
    assert baseline["P0"] is candidate["P0"] is endpoints["r0A"]
    assert baseline["P1"] is endpoints["r1A"]
    assert baseline["P2"] is endpoints["r2A"]
    assert all(candidate[name] is frozen[name] for name in frozen)
    with pytest.raises(ProtocolViolation, match="reserved"):
        f23.make_policy_map({**frozen, "E": object()}, endpoints, "D0")


def test_seed_allocations_avoid_history_and_each_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        f23,
        "_progressions_and_values",
        lambda: ([(280_000_000, 1, 6)], {280_000_006}, {"test": True}),
    )
    result = f23.allocate_fresh_seeds(tmp_path)
    cal = result["namespaces"]["CALIBRATION"]
    confirm = result["namespaces"]["CONFIRM"]
    assert cal["base"] >= 280_000_007
    assert confirm["base"] >= cal["base"] + 6
    assert f23.allocate_fresh_seeds(tmp_path) == result


def test_fixed_task_count_order_and_seed_separation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    atomic_json(tmp_path / "input_manifest.json", {"id": "fixture"})
    atomic_json(
        tmp_path / "seed_manifest.json",
        {
            "namespaces": {
                "CALIBRATION": {"base": 280_000_000, "count": 6, "stride": 1},
                "CONFIRM": {"base": 281_000_000, "count": 192, "stride": 1},
            }
        },
    )
    monkeypatch.setattr(f23, "verify_source", lambda _root: "frozen-source")
    monkeypatch.setattr(
        f23.prior,
        "model_paths",
        lambda: {
            "D0": (Path("d0.pt"), "d0-sha"),
            "r0A": (Path("r0a.pt"), f23.CANDIDATE_SHA256),
        },
    )
    cal = f23.task_specs(tmp_path, "CALIBRATION")
    confirm = f23.task_specs(tmp_path, "CONFIRM")
    assert (len(cal), len(confirm)) == (192, 6144)
    assert [row["candidate_id"] for row in confirm[:2]] == ["D0", "r0A"]
    assert [row["protocol"] for row in confirm[:4]] == ["X01", "X01", "X02", "X02"]
    assert {row["seed"] for row in cal}.isdisjoint({row["seed"] for row in confirm})
    assert [row["seed_index"] for row in confirm[:32]] == [0] * 32


def test_source_freeze_rejects_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f23, "source_identity", lambda: {"files": {"entry": "a"}})
    f23.freeze_source(tmp_path)
    monkeypatch.setattr(f23, "source_identity", lambda: {"files": {"entry": "b"}})
    with pytest.raises(ProtocolViolation, match="source changed"):
        f23.verify_source(tmp_path)


def test_bootstrap_seed_unit_and_classification_boundaries() -> None:
    draws = f23.bootstrap_indices()
    assert draws.shape == (10_000, 192)
    assert f23.seed_ci(np.zeros(192), draws) == (0.0, (0.0, 0.0))
    assert f23.seed_ci(np.ones(192), draws) == (1.0, (1.0, 1.0))
    with pytest.raises(ValueError):
        f23.seed_ci(np.zeros(191), draws)
    rank = (0.2, (0.01, 0.3))
    first = (0.1, (0.0, 0.2))
    families = {name: {"rank": rank, "first_place": first} for name in f23.FAMILIES}
    tables = {name: {"rank": rank, "first_place": first} for name in f23.TABLE_ORDER}
    args = dict(
        execution_status="COMPLETE", primary=rank, families=families, tables=tables, macro=rank
    )
    assert f23.robustness_label(**args) == "ROBUSTNESS_PASS"
    tables["X01"] = {"rank": (0.2, (-0.101, 0.3)), "first_place": first}
    assert f23.robustness_label(**args) == "AVERAGE_GAIN_WITH_ROBUSTNESS_GAPS"
    assert (
        f23.robustness_label(**{**args, "primary": (0.2, (0, 0.3))})
        == "NO_SUPPORTED_GENERALIZATION"
    )
    assert f23.robustness_label(**{**args, "execution_status": "INCOMPLETE"}) == "NOT_ASSESSED"
    with pytest.raises(ValueError, match="inventory"):
        f23.robustness_label(**{**args, "tables": {}})


def test_budget_cutoff_and_nonfinite_timing() -> None:
    state = {"eval_finish_at": 40_600}
    assert f23.budget_feasible(state, 40_475, [100, 99, 98])["feasible"]
    assert not f23.budget_feasible(state, 40_475.01, [100, 99, 98])["feasible"]
    with pytest.raises(ValueError, match="timing"):
        f23.budget_feasible(state, 1000, [math.nan, 1, 1])


def test_pause_request_is_consumed(tmp_path: Path) -> None:
    atomic_json(tmp_path / "pause_request.json", {"request_id": "one"})
    assert f23.pause_requested(tmp_path)
    atomic_json(tmp_path / "pause_ack.json", {"request_id": "one"})
    assert not f23.pause_requested(tmp_path)


def test_new_table_shard_checks_order_ties_and_governor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(f23, "initial_governor", lambda _seed: 1)
    spec = {
        "split": "INSTRUMENT",
        "candidate_id": "r0A",
        "checkpoint_samples": 1_048_576,
        "protocol": "D02",
        "seed_index": 0,
        "seed": 5,
        "checkpoint_sha256": "model",
        "source_manifest_hash": "source",
        "opponent_registry_hash": "registry",
        "opponent_identity_hash": "opponents",
    }
    from scripts.stage_f20 import balanced_assignments

    assignments = balanced_assignments(f23.TEMPLATES["D02"], 0)
    rows = []
    for focal, labels in enumerate(assignments):
        row = {
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "checkpoint_sha256",
                "source_manifest_hash",
                "opponent_registry_hash",
                "opponent_identity_hash",
            )
        }
        row.update(
            {
                "focal": focal,
                "permutation_index": focal,
                "labels": list(labels),
                "initial_governor": 1,
                "relative_start_seat": (focal - 1) % 4,
                "terminal": True,
                "terminal_rank": 1 if focal < 2 else 3,
                "first_place": focal < 2,
                "top_group_size": 2,
                "terminal_score": 50,
                "score_margin": 0,
                "terminal_digest": "a" * 64,
                "action_digest": "b" * 64,
                "rng_state_digest": "c" * 64,
                "public_opportunities": {},
                "role_counts": {},
            }
        )
        rows.append(row)
    f23.validate_f23_shard(rows, spec)
    rows[0]["labels"] = ["E", "D0", "D0", "D0"]
    with pytest.raises(ProtocolViolation, match="order"):
        f23.validate_f23_shard(rows, spec)
    rows[0]["labels"] = list(assignments[0])
    rows[0]["top_group_size"] = 0
    with pytest.raises(ProtocolViolation, match="terminal"):
        f23.validate_f23_shard(rows, spec)


def test_entrypoint_excludes_training_calls() -> None:
    source = (f23.ROOT / "scripts/evaluate_stage_f23.py").read_text(encoding="utf-8")
    assert "F20PPOUpdater" not in source
    assert "collector.collect" not in source
    assert "save_checkpoint(" not in source
    assert "run_evaluation(" not in source


def test_real_worker_controller_commits_new_template(tmp_path: Path) -> None:
    root = tmp_path / "instrument"
    root.mkdir()
    fixture_manifest(root, time.time())
    atomic_json(root / "input_manifest.json", {"instrument": True})
    old_seed = int(
        f23.read_json(
            f23.ROOT
            / "runs/strategy_diagnostics/stage_f22_candidate_confirmation/seed_manifest.json"
        )["namespaces"]["CALIBRATION"]["base"]
    )
    atomic_json(
        root / "seed_manifest.json",
        {
            "namespaces": {
                "CALIBRATION": {"base": old_seed, "count": 6, "stride": 1},
                "CONFIRM": {"base": old_seed + 100, "count": 192, "stride": 1},
            }
        },
    )
    f23.freeze_source(root)
    plan = f23.freeze_tasks(root)
    spec = plan["tasks"]["CALIBRATION"][0]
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
        targets=[(f23._eval_worker, (str(root),))],
        next_job=next_job,
        lookup_commit=lambda job: f23.validated_shard(root, job.request["spec"]),
        on_commit=lambda _index, job, _receipt: committed.append(job.task_id),
        done=lambda: len(committed) == 1,
        phase_finish=time.time() + 300,
        recovery_keys=["instrument/eval"],
        journal_path=root / "worker_events.json",
        instrument=True,
    )
    assert committed == [spec["task_id"]]
    receipt = f23.validated_shard(root, spec)
    assert receipt is not None and receipt["rows"] == 4 and receipt["seconds"] > 0
    events = f23.read_json(root / "worker_events.json")["events"]
    assert [
        item["kind"] for item in events if item["kind"] in {"READY", "DISPATCH", "COMMITTED"}
    ] == ["READY", "DISPATCH", "COMMITTED"]
