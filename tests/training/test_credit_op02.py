"""Operational continuation preserves compute calls and immutable production admission."""

import ast
import copy
import subprocess
import sys

import pytest
from experiment_ops.core import Refused, publish, read, sha
from scripts import credit_op02 as op


def test_only_explicit_controller_operational_delta():
    source = ast.parse((op.ROOT / "scripts/credit_supervisor.py").read_text(encoding="utf-8"))
    expected = copy.deepcopy(
        next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "controller")
    )
    expected.body = [
        n
        for n in expected.body
        if not (isinstance(n, ast.ImportFrom) and n.module == "scripts.credit_ops")
    ]
    actual = op.controller_ast().body[0]
    inverse = {v: k for k, v in op.DELTA.items()}
    for n in ast.walk(actual):
        if isinstance(n, ast.Constant) and type(n.value) is str and n.value in inverse:
            n.value = inverse[n.value]
    assert ast.dump(actual) == ast.dump(expected)


@pytest.mark.parametrize(
    "label", ["production_C0S", "production_C1M", "production_C1S", "production_C0M"]
)
def test_dispatch_preserves_frozen_entry_and_all_arguments(monkeypatch, label):
    captured = []
    monkeypatch.setattr(op.original, "dispatch", lambda *a: captured.append(a))
    args = ["scripts/credit_work.py", "train", label.rsplit("_", 1)[1]]
    op.resumed_dispatch(label, args, 600, 10.2)
    expected_label = "production_C1S_op02" if label == "production_C1S" else label
    assert captured == [(expected_label, args, 600, 10.2)]


def test_remaining_budget_counts_committed_updates_not_failed_attempts(monkeypatch):
    monkeypatch.setattr(op, "manifest", lambda: {"window": {"compute_end": 9999999999}})
    old = dict(
        update_max_seconds={"C0S": 1, "C1M": 2, "C1S": 3, "C0M": 4}, evaluation_max_seconds=5
    )
    diagnosis = dict(
        restore_points={"C0S": {"updates": 64}, "C1M": {"updates": 64}, "C1S": {"updates": 21}}
    )
    value = op.remaining_budget(diagnosis, old)
    assert value["remaining_updates"] == dict(C0S=0, C1M=0, C1S=43, C0M=64)
    assert value["raw_seconds"] == 43 * 3 + 64 * 4 + 384 * 5 + 15 * 90 + 600
    assert value["required_seconds"] == value["raw_seconds"] * 1.5 + 7200
    diagnosis["restore_points"]["C1S"]["updates"] = 65
    with pytest.raises(ValueError):
        op.remaining_budget(diagnosis, old)


def test_bound_operational_source_tampering_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(op, "ROOT", tmp_path)
    monkeypatch.setattr(op, "OP", tmp_path / "op")
    monkeypatch.setattr(op, "check_freeze", lambda: None)
    source = tmp_path / "launcher.py"
    source.write_text("original", encoding="utf-8")
    publish(
        op.OP / "plan.json",
        dict(
            status="QUALIFIED_OPERATIONAL_REVISION", files={"launcher.py": sha(source)}, bindings={}
        ),
    )
    op.check_plan()
    source.write_text("changed", encoding="utf-8")
    with pytest.raises(Refused):
        op.check_plan()


def test_terminal_outer_is_never_restarted(tmp_path, monkeypatch):
    monkeypatch.setattr(op, "CONTROL", tmp_path)
    monkeypatch.setattr(op, "check_plan", lambda: None)
    monkeypatch.setattr(op, "manifest", lambda: {})
    (tmp_path / "outer02").mkdir()
    with pytest.raises(ValueError, match="cannot restart"):
        op.outer()


def test_outer_failure_is_persisted_without_starting_compute(tmp_path, monkeypatch):
    monkeypatch.setattr(op, "CONTROL", tmp_path)
    monkeypatch.setattr(op, "OP", tmp_path / "op")
    monkeypatch.setattr(op, "check_plan", lambda: None)
    monkeypatch.setattr(op, "register", lambda _: dict(pid=17, created_ticks="19"))
    monkeypatch.setattr(
        op,
        "manifest",
        lambda: {
            "window": {
                "compute_end": 9999999999,
                "network_end": 9999999999,
                "writer_end": 9999999999,
            }
        },
    )
    publish(op.OP / "remaining_budget.json", dict(required_seconds=7200))
    monkeypatch.setattr(
        op.original, "wait_resources", lambda _: (_ for _ in ()).throw(MemoryError("fixture"))
    )
    monkeypatch.setattr(op, "run", lambda *_: pytest.fail("compute must not start"))
    with pytest.raises(MemoryError):
        op.outer()
    assert read(tmp_path / "outer02/closed.json")["status"] == "NEEDS_DIAGNOSIS"
    assert "fixture" in read(tmp_path / "agent_requests/outer_failure02/request.json")["error"]


def test_operational_interpreter_does_not_load_torch():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import scripts.credit_op02; assert 'torch' not in sys.modules",
        ],
        cwd=op.ROOT,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
