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
        "run_kind": "INSTRUMENT",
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
    assert f23.manifest(tmp_path)["started_at"] == 1000.0
    value["deadline_at"] += 1
    atomic_json(tmp_path / "manifest.json", value)
    with pytest.raises(ProtocolViolation, match="clock"):
        f23.manifest(tmp_path)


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
    plan = f23.create_instrument(root)
    spec = plan["tasks"]["INSTRUMENT"][0]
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


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {1: "bad"}, {1, 2}, Path("x")])
def test_json_rejects_unsupported_values(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        f23.canonical_json_bytes(value)


def test_json_roundtrip_is_immutable_and_type_strict(tmp_path: Path) -> None:
    import json

    path = tmp_path / "input.json"
    original = {"tables": f23.TABLES, "model": "abc", "seed": 41}
    f23.write_once(path, original)
    saved = f23.read_json(path)
    assert saved != original  # Regression: the original comparison fails.
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    f23.write_once(path, original)
    f23.write_once(path, json.loads(json.dumps(original)))
    assert before == (path.read_bytes(), path.stat().st_mtime_ns)
    for field, changed in (("tables", list(reversed(f23.TABLES))), ("model", "xyz"), ("seed", 42)):
        with pytest.raises(ProtocolViolation, match=field):
            f23.write_once(path, {**original, field: changed})
    assert f23.canonical_json_bytes(True) != f23.canonical_json_bytes(1)
    assert f23.canonical_json_bytes(1) != f23.canonical_json_bytes(1.0)
    assert f23.canonical_json_bytes({"b": 2, "a": 1}) == f23.canonical_json_bytes({"a": 1, "b": 2})


def test_corrupt_frozen_json_is_not_rewritten(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        f23.write_once(path, {"ok": True})
    assert path.read_text(encoding="utf-8") == "{"


@pytest.mark.parametrize("state", ["INVALID", "INCOMPLETE", "NEEDS_HANDOFF", "BUDGET_INSUFFICIENT"])
def test_execution_guard_refuses_terminal_state(tmp_path: Path, state: str) -> None:
    fixture_manifest(tmp_path, time.time())
    f23.atomic_json(tmp_path / "final.json", {"status": state, "original_error": "retained"})
    before = (tmp_path / "final.json").read_bytes()
    with pytest.raises(ProtocolViolation, match="terminal"):
        f23.execution_guard(tmp_path)
    assert (tmp_path / "final.json").read_bytes() == before


def test_pause_consumed_once_and_deadline_not_extended(tmp_path: Path) -> None:
    value = fixture_manifest(tmp_path, time.time())
    f23.atomic_json(tmp_path / "pause_request.json", {"request_id": "one"})
    assert f23.pause_requested(tmp_path)
    f23.atomic_json(tmp_path / "pause_ack.json", {"request_id": "one"})
    assert not f23.pause_requested(tmp_path)
    assert f23.execution_guard(tmp_path) == value
    fixture_manifest(tmp_path, time.time() - f23.TOTAL_SECONDS - 1)
    with pytest.raises(TimeoutError):
        f23.execution_guard(tmp_path)


def test_preparation_required_before_manifest_creation(tmp_path: Path, monkeypatch) -> None:
    def absent():
        raise ProtocolViolation("preparation absent")

    monkeypatch.setattr(f23, "load_and_verify_preparation_ready", absent)
    with pytest.raises(ProtocolViolation, match="preparation absent"):
        f23.all_modes(tmp_path)
    assert not (tmp_path / "manifest.json").exists()
    assert not (tmp_path / "controller.lock").exists()


@pytest.mark.parametrize(
    "field,new",
    [
        ("protocol", "stage_f23_ecology_robustness_v1"),
        ("run_kind", "PILOT"),
        ("candidate", "r1A"),
        ("training_started", True),
    ],
)
def test_manifest_rejects_old_or_wrong_identity(tmp_path: Path, field: str, new: Any) -> None:
    value = fixture_manifest(tmp_path, time.time())
    value[field] = new
    f23.atomic_json(tmp_path / "manifest.json", value)
    with pytest.raises(ProtocolViolation):
        f23.manifest(tmp_path)


def test_formal_split_cannot_use_instrument_context(tmp_path: Path) -> None:
    fixture_manifest(tmp_path, time.time())
    with pytest.raises((ProtocolViolation, FileNotFoundError)):
        f23.run_split(tmp_path, "CONFIRM", 4)
    assert not (tmp_path / "evaluation").exists()


def test_validation_cache_requires_identity_and_all_commands(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(f23, "source_identity", lambda: {"files": {"x": "hash"}})
    f23.atomic_json(
        tmp_path / "validation_g1.json",
        {"status": "PASS", "source": {"files": {"x": "hash"}}, "results": []},
    )
    with pytest.raises(ProtocolViolation, match="command evidence"):
        f23.run_validation(tmp_path, "G1", engineering=True)
    f23.atomic_json(
        tmp_path / "validation_g1.json",
        {"status": "PASS", "source": {"files": {"x": "changed"}}, "results": []},
    )
    with pytest.raises(ProtocolViolation, match="identity"):
        f23.run_validation(tmp_path, "G1", engineering=True)


def test_replay_cache_rejects_missing_cases(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(f23, "artifact_identity", lambda root: {"source": "actual"})
    f23.atomic_json(
        tmp_path / "replay.json", {"status": "PASS", "identity": {"source": "actual"}, "cases": []}
    )
    with pytest.raises(ProtocolViolation, match="cases"):
        f23.validate_replay_cache(tmp_path)


def test_json_reentry_through_child_process(tmp_path: Path) -> None:
    import subprocess
    import sys

    path = tmp_path / "input.json"
    f23.write_once(path, {"tables": f23.TABLES})
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    code = (
        "from scripts.evaluate_stage_f23 import write_once,TABLES; from pathlib import Path; "
        "import sys; write_once(Path(sys.argv[1]), {'tables': TABLES})"
    )
    subprocess.run([sys.executable, "-c", code, str(path)], cwd=f23.ROOT, check=True, timeout=30)
    assert before == (path.read_bytes(), path.stat().st_mtime_ns)
