"""F53 explicit engineering scope, quota, full gates and host visibility contracts."""

from __future__ import annotations

import ast
from datetime import datetime
from typing import Any

import pytest
from scripts.f53_context import DEADLINE, PROTOCOL, R1_END, T0, WORKSPACE


def test_new_deadline_and_sealed_engineering_scope_are_explicit() -> None:
    from scripts.f53_context import SCOPE

    assert DEADLINE == datetime.fromisoformat("2026-10-23T08:30:00+08:00").timestamp()
    assert T0 == datetime.fromisoformat("2026-10-22T15:30:02.277+08:00").timestamp()
    assert PROTOCOL == "stage_f53_ready_barrier_execution_preflight_v1"
    assert SCOPE == "ENGINEERING_REPAIR_AND_EXECUTION_PREFLIGHT_EFFECTS_SEALED"
    tree = ast.parse((WORKSPACE / "scripts/f53_run.py").read_text(encoding="utf-8"))
    functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert functions.isdisjoint({"release", "sealed_statistics", "audit", "replay", "integrity"})


def test_model_mismatch_is_not_an_admission() -> None:
    from scripts.f53_protocol import require_agent

    require_agent("gpt-6.1-sol", "xhigh")
    for model, effort in [("gpt-6-astra", "high"), ("gpt-6.1-sol", "high"), (None, None)]:
        with pytest.raises(ValueError, match="mismatch"):
            require_agent(model, effort)


def test_both_complete_gates_preserve_five_plugins_and_all_twelve_commands() -> None:
    from scripts.f53_run import qualification_commands

    for stage in ("V1", "V2"):
        commands = qualification_commands(stage)
        assert len(commands) == 12
        for plugin in (
            "f25_legacy_compat",
            "f27_legacy_web_compat",
            "f53_legacy_asset_compat",
            "f53_collection",
            "f41_restart_evidence",
        ):
            assert "tests.training." + plugin in commands[0]
        assert commands[8][-1] == stage and commands[9][-1] == stage
        assert "tests" in commands[0]
    with pytest.raises(ValueError):
        qualification_commands("TARGETED")

    from types import SimpleNamespace

    from scripts.stage_f21 import WorkerState
    from tests.training.lifecycle_barriers import hold_completion_until_all_ready

    def available(index):
        return "available"

    arguments = {"next_job": available, "done": lambda: True}
    hold_completion_until_all_ready(arguments)
    assert arguments["next_job"] is available
    assert arguments["next_job"](0) == "available"
    assert not arguments["done"]()
    arguments["instrument_tick"]([SimpleNamespace(state=WorkerState.IDLE) for _ in range(4)])
    assert arguments["done"]()


def test_second_gate_budget_cannot_use_a_shortened_estimate() -> None:
    from scripts.f53_protocol import formal_budget

    budget = formal_budget(T0 + 100, 6701)
    assert budget["v2_seconds"] == 9000
    assert budget["required_seconds"] == 12600
    assert budget["fits"]
    assert not formal_budget(R1_END + 1, 1)["fits"]
    for bad in (float("nan"), float("inf"), -1, True):
        with pytest.raises(ValueError):
            formal_budget(T0, bad)


def test_execution_preflight_selects_every_actual_test_body() -> None:
    from scripts.f53_preflight import inventory
    from tests.training.test_f52_spawn_inventory import qualified_phase_finish

    assert (
        qualified_phase_finish({"VALIDATION_SEED_PROTOCOL": PROTOCOL, "F53_PHASE_FINISH": "123"})
        == 123
    )
    with pytest.raises(KeyError):
        qualified_phase_finish({"VALIDATION_SEED_PROTOCOL": PROTOCOL, "F52_PHASE_FINISH": "123"})
    with pytest.raises(ValueError):
        qualified_phase_finish({"VALIDATION_SEED_PROTOCOL": "unknown", "F53_PHASE_FINISH": "123"})

    value = inventory()
    assert value["selection"] == "ENTIRE_COLLECTED_SUITE_NO_IMPORT_ONLY_SUBSTITUTION"
    tests = value["tests"]
    for node in (
        "tests/training/test_stage_f21_training.py::test_f21_parent_waits_for_ready_and_dispatches_each_task_once",
        "tests/training/test_stage_f21_evaluation.py::test_f21_spawned_four_seat_shard_is_atomic",
        "tests/training/test_stage_f25_training.py::test_watchdog_reaps_registered_child_after_controller_exits",
        "tests/training/test_stage_f29.py::test_real_concurrent_publication_is_immutable",
    ):
        assert node in tests
        assert tests[node]["actual_body_required"]
        assert tests[node]["concurrency_review"]


def test_host_snapshot_is_full_scope() -> None:
    from scripts.f53_native import snapshot

    rows, evidence = snapshot()
    assert 4 in rows and len(rows) >= 16
    assert evidence["host_System_PID4_visible"]
    assert evidence["self_crosscheck_GetProcessTimes"]


def test_sandbox_only_snapshot_refuses_exit_proof(monkeypatch: Any) -> None:
    from scripts import f53_native as module
    from scripts import training_process_safety as native

    own = native.identity(__import__("os").getpid())
    assert own is not None
    monkeypatch.setattr(
        module,
        "decode_snapshot",
        lambda raw, address: {own.pid: {"created_ticks": own.created_ticks}},
    )
    with pytest.raises(RuntimeError, match="host population unavailable"):
        module.exit_population(set())
