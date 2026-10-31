"""Operational import isolation must retain the exact frozen Win32 scope and controller."""

import ast
import runpy
import subprocess
import sys
import threading

import pytest
from scripts.p2_light_supervisor import NATIVE_NAMES, ROOT, load_controller, stoppable_budget
from scripts.p2_native import WindowBudget


def test_bootstrap_uses_frozen_native_declarations_without_torch():
    controller = load_controller()
    assert controller.__name__ == "scripts.night_recovery"
    assert "torch" not in sys.modules and "scripts.train_stage_f34" not in sys.modules
    module = sys.modules["scripts.f35_maintenance"]
    tree = ast.parse((ROOT / "scripts/f35_maintenance.py").read_text(encoding="utf-8"))
    names = {
        n.name
        for n in tree.body
        if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in NATIVE_NAMES
    }
    assert names == NATIVE_NAMES
    assert all(hasattr(module, name) for name in names)


def test_unchanged_schema_two_training_restore_commit_and_resume(tmp_path):
    controller = load_controller()
    fixtures = runpy.run_path(str(ROOT / "tests/training/test_night_policy_v2.py"))
    path = fixtures["prepared"](tmp_path, "training_startup")
    assert controller.Supervisor(path).execute() == 0
    rows = fixtures["rows"](path)
    assert rows[-1]["kind"] == "COMPLETE"
    assert any(r["kind"] == "DIAGNOSED" for r in rows)
    repairs = [r for r in rows if r["kind"] == "REPAIR_FINISHED"]
    assert len(repairs) == 1 and repairs[0]["passed"]
    assert repairs[0]["commit"] != controller.load_plan(path)["baseline_commit"]
    before = list(rows)
    assert controller.Supervisor(path).execute() == 0
    assert fixtures["rows"](path) == before
    assert "torch" not in sys.modules


def test_real_outer_entry_stays_small_and_completes_supervised_repair(tmp_path):
    controller = load_controller()
    fixtures = runpy.run_path(str(ROOT / "tests/training/test_night_policy_v2.py"))
    path = fixtures["prepared"](tmp_path, "training_startup")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/p2_light_supervisor.py"), "run", str(path)],
        capture_output=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    import json

    plan = controller.load_plan(path)
    resource = json.loads(
        (
            tmp_path
            / "training_startup/repo"
            / plan["evidence"]
            / "outer_scope/whole_tree_resources.json"
        ).read_bytes()
    )
    assert resource["status"] == "PASS" and resource["maximum_tree_rss"] < 512 * 2**20


def test_outer_stop_request_does_not_replace_original_deadline():
    import time

    requested = threading.Event()
    cls = stoppable_budget(WindowBudget, requested)
    lease = cls(time.time() + 60)
    requested.set()
    with pytest.raises(RuntimeError, match="monitor requested"):
        lease.check()
    requested.clear()
    with pytest.raises(TimeoutError):
        cls(time.time() - 1)
