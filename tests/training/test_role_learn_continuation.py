"""Continuation keeps scientific functions/seeds and removes only forecast vetoes."""

import ast
import subprocess
from pathlib import Path

import pytest
from scripts import role_learn_control as control
from scripts import role_learn_ops as ops
from scripts import role_learn_work as work


def test_storage_revision_is_disjoint_and_unknown_revision_rejected():
    old, new = ops.execution_paths(""), ops.execution_paths("02")
    for a, b in zip(old, new, strict=True):
        assert a != b and a not in b.parents and b not in a.parents
    with pytest.raises(ValueError, match="unregistered"):
        ops.execution_paths("03")


@pytest.mark.parametrize(
    "file,excluded",
    [
        ("scripts/role_learn_work.py", {"production_admission"}),
        ("scripts/role_learn_qualify.py", set()),
        ("scripts/role_learn_data.py", set()),
        ("scripts/role_learn_analysis.py", set()),
        (
            "scripts/role_learn_ops.py",
            {"put", "input_check", "freeze_check", "execution_paths", "continuation_check"},
        ),
    ],
)
def test_scientific_function_ast_matches_real_qualified_parent(file, excluded):
    root = Path(__file__).resolve().parents[2]
    original = subprocess.check_output(["git", "show", "e1e07eb:" + file], cwd=root).decode()

    def functions(text):
        return {
            n.name: ast.dump(n, include_attributes=False)
            for n in ast.parse(text).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in excluded
        }

    assert functions(original) == functions((root / file).read_text(encoding="utf8"))


def test_historical_over_budget_forecast_is_readable_and_not_a_veto(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    p = tmp_path / "control/budgets/initial.json"
    p.parent.mkdir(parents=True)
    p.write_text("{}")
    forecast = dict(admitted=False, required_seconds=146767, available_seconds=142725)
    monkeypatch.setattr(ops, "get", lambda name: forecast)
    assert control.estimate_budget() == forecast


def test_new_forecast_exceeding_window_is_recorded_without_stopping(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    monkeypatch.setattr(ops, "manifest", lambda: dict(arms=["P"], conditions=["mother"]))
    costs = dict(
        demo=[10],
        bc={},
        ppo={"P": dict(base=dict(seconds=10000, receipt=dict(update_seconds=[5000])))},
        evaluation={mode: {"T1": 10} for mode in ops.MODES},
    )
    monkeypatch.setattr(ops, "get", lambda name: dict(costs=costs))
    recorded = []
    monkeypatch.setattr(ops, "put", lambda name, value: recorded.append((name, value)))
    monkeypatch.setattr(control.time, "time", lambda: 0)
    monkeypatch.setattr(control.confirm, "cutoff", lambda _: 100)
    result = control.estimate_budget()
    assert result["advisory_only"] and not result["would_fit_complete_matrix"]
    assert recorded == [("control/budgets/initial.json", result)]


@pytest.mark.parametrize("data_only", [True, False])
def test_production_does_not_read_forecast_as_admission(monkeypatch, data_only):
    monkeypatch.setenv("NIGHT_WORKLOAD", "TRAINING")
    monkeypatch.setenv("ROLE_LEARN_RESUME_SHA", "actual-bound-point-fixture")

    def get(name):
        assert name == "control/qualification.json", "forecast must not decide admission"
        return dict(status="PASS")

    monkeypatch.setattr(ops, "get", get)
    monkeypatch.setattr(ops, "continuation_check", lambda: None)
    work.production_admission(data_only)


def test_unit_deadline_still_blocks_dispatch_before_launch(monkeypatch):
    monkeypatch.setattr(ops, "freeze_check", lambda: None)
    monkeypatch.setattr(control.time, "time", lambda: 1000)
    monkeypatch.setattr(control.confirm, "cutoff", lambda _: 1400)
    with pytest.raises(control.DispatchWindowClosed):
        control.dispatch("must_not_launch", [], maximum=300)


def test_sealed_execution_write_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    seal = tmp_path / "control/window_delivery_seal.json"
    seal.parent.mkdir()
    seal.write_text("{}")
    with pytest.raises(ValueError, match="sealed"):
        ops.put("control/status.json", dict(status="COMPLETE"))


@pytest.mark.parametrize("origin,automation", [("manual", "02"), ("scheduled_heartbeat", "old")])
def test_launcher_rejects_manual_or_old_supervision_receipt(
    tmp_path, monkeypatch, origin, automation
):
    from scripts import role_learn_launch as launch

    monkeypatch.setattr(ops, "get", lambda name: dict(automation_id="02", created_at=100))
    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    p = tmp_path / "control/manifest.json"
    p.parent.mkdir()
    p.write_text("{}")
    with pytest.raises(ValueError, match="identity mismatch"):
        launch.verify_trigger(dict(origin=origin, automation_id=automation, at=101))


@pytest.mark.parametrize(
    "origin,age", [("scheduled_heartbeat", 1), ("active_user_supervision", 901)]
)
def test_active_start_requires_distinct_fresh_supervision(tmp_path, monkeypatch, origin, age):
    from scripts import role_learn_launch as launch

    monkeypatch.setattr(ops, "PRIMARY", tmp_path)
    p = tmp_path / "control/manifest.json"
    p.parent.mkdir()
    p.write_text("{}")
    monkeypatch.setattr(launch.time, "time", lambda: 2000)
    with pytest.raises(ValueError, match="stale or invalid"):
        launch.verify_active_supervision(
            dict(origin=origin, manifest_sha256=launch.sha(p), at=2000 - age)
        )
