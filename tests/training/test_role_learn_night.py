"""Night adapter binding and inherited ledger checks; no scientific updates."""

import json
from pathlib import Path

import pytest
from scripts import role_learn_night as night
from scripts import role_learn_supervise as supervisor
from scripts.role_learn_night_plan import inherited_history


def test_history_keeps_max_cumulative_counts_and_known_duration():
    value = dict(
        parent=dict(attempts_by_issue=dict(namespace=8, resource=10), repair_seconds=410),
        nested=[dict(attempts_by_issue=dict(namespace=7, new_root=2), repair_seconds=300)],
    )
    result = inherited_history(value)
    assert result["attempts_by_issue"] == dict(namespace=8, resource=10, new_root=2)
    assert result["repair_seconds"] == 410 and not result["reset"]
    assert result["raw_parent"] == value


def test_unknown_legacy_duration_is_not_claimed_as_zero_actual_time():
    result = inherited_history(dict(attempts_by_issue=dict(namespace=8)))
    assert result["legacy_duration_unknown"]
    assert "not asserted zero" in result["duration_scope"]


@pytest.mark.parametrize(
    "value",
    [
        {},
        dict(attempts_by_issue=dict(a=11)),
        dict(attempts_by_issue=dict(a=True)),
        dict(attempts_by_issue=dict(a=1), repair_seconds=-1),
    ],
)
def test_invalid_or_missing_history_refused(value):
    with pytest.raises(ValueError):
        inherited_history(value)


def test_diagnosis_mirror_is_read_only_and_normal_restore_hashes_actual_file(tmp_path, monkeypatch):
    monkeypatch.setattr(night, "ROOT", tmp_path)
    monkeypatch.setattr(night.ops, "CONTROL", tmp_path / "control")
    source = tmp_path / "checkpoint.bin"
    source.write_bytes(b"actual immutable state")
    before = set(tmp_path.rglob("*"))
    artifacts = {}
    assert night.mirror(source, artifacts, False) == str(source)
    assert set(tmp_path.rglob("*")) == before and not artifacts
    name = night.mirror(source, artifacts, True)
    assert (tmp_path / name).read_bytes() == source.read_bytes()
    assert len(artifacts) == 1 and Path(name).parts[0] == "control"
    before = set(tmp_path.rglob("*"))
    assert night.mirror(source, {}, False) == name
    assert set(tmp_path.rglob("*")) == before


def test_receipt_binds_actual_adapter_token_and_stage(tmp_path, monkeypatch):
    receipt = tmp_path / "receipt.json"
    for key, value in dict(
        NIGHT_RECEIPT=str(receipt),
        NIGHT_PLAN_SHA256="a" * 64,
        NIGHT_TOKEN="restore_unique",
        NIGHT_STAGE="qualification",
    ).items():
        monkeypatch.setenv(key, value)
    night.response(status="TEST_FIXTURE_ONLY", checks={})
    row = json.loads(receipt.read_text(encoding="utf8"))
    assert row["token"] == "restore_unique" and row["stage"] == "qualification"
    assert row["plan_sha256"] == "a" * 64


@pytest.mark.parametrize(
    "phase,scope,valid",
    [("PREPRODUCTION", False, True), ("PRODUCTION", False, False), ("PRODUCTION", True, True)],
)
def test_engineering_revision_respects_frozen_production_scope(
    tmp_path, monkeypatch, phase, scope, valid
):
    obj = object.__new__(supervisor.Supervisor)
    obj.repo = tmp_path
    obj.plan = dict(allow_engineering_revision=True, diagnosis_state_roots=["runs/state"])
    obj.stage = dict(phase=phase)
    monkeypatch.setattr(obj, "inventory", lambda: {"source": "fixed"})
    monkeypatch.setattr(obj, "git", lambda *args: b"a" * 40)
    monkeypatch.setattr(obj, "git_identity", lambda commit: None)
    checks = {
        k: True
        for k in (
            "root_cause_verified",
            "inputs_verified",
            "scientific_state_verified",
            "processes_stopped",
            "scientific_semantics_unchanged",
        )
    }
    checks["repair_outside_frozen_dependencies"] = scope
    row = dict(
        status="ENGINEERING_REVISION_REQUIRED",
        reason="fixture candidate implementation defect",
        checks=checks,
    )
    monkeypatch.setattr(supervisor.engine.Supervisor, "adapter", lambda self, role: (0, row))
    expected = (
        supervisor.engine.EngineeringRevisionRequired
        if valid
        else supervisor.engine.RecoveryBlocked
    )
    with pytest.raises(expected):
        obj.adapter("diagnose")


def test_unproven_revision_never_bypasses_gate(tmp_path, monkeypatch):
    obj = object.__new__(supervisor.Supervisor)
    obj.repo = tmp_path
    obj.plan = dict(allow_engineering_revision=True, diagnosis_state_roots=["runs/state"])
    obj.stage = dict(phase="PREPRODUCTION")
    monkeypatch.setattr(obj, "inventory", lambda: {})
    monkeypatch.setattr(obj, "git", lambda *args: b"a" * 40)
    monkeypatch.setattr(
        supervisor.engine.Supervisor,
        "adapter",
        lambda self, role: (
            0,
            dict(status="ENGINEERING_REVISION_REQUIRED", reason="unproven", checks={}),
        ),
    )
    with pytest.raises(supervisor.engine.RecoveryBlocked, match="unproven"):
        obj.adapter("diagnose")


@pytest.mark.parametrize(
    "night,qualification,budget", [(False, True, True), (True, False, True), (True, True, False)]
)
def test_production_rejects_missing_night_qualification_or_full_budget(
    monkeypatch, night, qualification, budget
):
    from scripts import role_learn_ops as learning_ops
    from scripts.role_learn_work import production_admission

    monkeypatch.setenv("NIGHT_WORKLOAD", "TRAINING" if night else "ENGINEERING")
    monkeypatch.setenv("ROLE_LEARN_RESUME_SHA", "test_only")
    monkeypatch.setattr(
        learning_ops,
        "get",
        lambda name: (
            dict(status="PASS" if qualification else "FAIL")
            if "qualification" in name
            else dict(admitted=budget)
        ),
    )
    with pytest.raises(ValueError):
        production_admission()
