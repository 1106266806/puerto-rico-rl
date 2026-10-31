import ast
import copy
from pathlib import Path

import pytest
from scripts.p2_diag_storage_op02 import REPLACEMENTS, controller_ast, ready
from scripts.p2_native import WindowBudget


@pytest.mark.parametrize(
    "free,c,d,want",
    [(7.99, 20, 40, False), (8, 15, 30, True), (12, 14.9, 40, False), (12, 20, 29.9, False)],
)
def test_unchanged_resource_gate(free, c, d, want):
    assert ready(int(free * 2**30), int(c * 2**30), int(d * 2**30)) is want


def test_only_operational_namespace_ast_changes():
    source = ast.parse(Path("scripts/p2_diag_storage_run.py").read_text(encoding="utf-8"))
    old = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "controller")
    revised = copy.deepcopy(controller_ast().body[0])
    back = {v: k for k, v in REPLACEMENTS.items()}
    for n in ast.walk(revised):
        if isinstance(n, ast.Constant) and type(n.value) is str and n.value in back:
            n.value = back[n.value]
    assert ast.dump(old) == ast.dump(revised)


def test_readonly_wait_budget_cannot_restart_after_clock_rollback(monkeypatch):
    import scripts.p2_native as n

    monkeypatch.setattr(n.time, "time", lambda: 100.0)
    monkeypatch.setattr(n.time, "monotonic", lambda: 10.0)
    b = WindowBudget(110.0)
    monkeypatch.setattr(n.time, "time", lambda: 1.0)
    monkeypatch.setattr(n.time, "monotonic", lambda: 21.0)
    with pytest.raises(TimeoutError):
        b.check()


def test_observer_has_no_training_import():
    import sys

    # This file runs separately from model qualification; no Torch in observer imports.
    assert "torch" not in sys.modules
