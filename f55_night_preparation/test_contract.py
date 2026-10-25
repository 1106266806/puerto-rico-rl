"""Complete-scale planning checks and real refusal of unsafe source migration."""

from __future__ import annotations

import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts.night_process import run_tree

from f55_night_preparation import audit, contract


def rows() -> list[dict[str, Any]]:
    return [
        {
            "status": "COMMITTED",
            "spec": {"table_id": table, "model_id": model, "seed_index": seed},
            "rows": [{"focal": seat} for seat in range(4)],
            "wall_seconds": 1.0,
        }
        for table in contract.TABLES
        for model in contract.CONDITIONS
        for seed in range(4)
    ]


def test_complete_projection_counts_every_condition_table_and_seed_once() -> None:
    value = rows()
    assert contract.cal_projection(value) == 280.0
    value.reverse()
    assert contract.cal_projection(value) == 280.0
    next(r for r in value if r["spec"] == {"table_id": "X01", "model_id": "s2R", "seed_index": 3})[
        "wall_seconds"
    ] = 11
    assert contract.cal_projection(value) == 440.0


@pytest.mark.parametrize("damage", ["missing", "duplicate", "seat", "condition", "seed", "status"])
def test_incomplete_or_replaced_cal_never_estimates_a_fitting_budget(damage: str) -> None:
    value = rows()
    if damage == "missing":
        value.pop()
    elif damage == "duplicate":
        value[-1] = copy.deepcopy(value[0])
    elif damage == "seat":
        value[-1]["rows"][-1]["focal"] = 2
    elif damage == "condition":
        value[-1]["spec"]["model_id"] = "selected_fast_checkpoint"
    elif damage == "seed":
        value[-1]["spec"]["seed_index"] = 4
    else:
        value[-1]["status"] = "UNCOMMITTED"
    with pytest.raises(ValueError):
        contract.cal_projection(value)


@pytest.mark.parametrize("bad", [None, True, False, "392", 0, -1, float("nan"), float("inf")])
def test_unknown_timing_cannot_be_treated_as_zero(bad: object) -> None:
    with pytest.raises(ValueError):
        contract.assess(contract.ADMISSION_END, bad, 3992)  # type: ignore[arg-type]


def test_fitting_arithmetic_never_signs_an_admission() -> None:
    result = contract.assess(
        contract.ADMISSION_END,
        392.454,
        3992.892,
        compatibility_passed=True,
        rehearsal_passed=True,
    )
    assert result["timing_fits"] is True
    assert result["qualification_ready"] is True
    assert result["scientific_launch_authorized"] is False
    assert result["sample_and_acceptance_counts"] == contract.COUNTS
    assert result["durations_seconds"]["shared_recovery"] == 5400


def test_cap_is_a_rejection_gate_and_never_truncates_slow_evidence() -> None:
    at = contract.ADMISSION_END
    exact = contract.assess(at, 648, 5280)
    assert exact["durations_seconds"]["dev"] == 8100
    assert exact["timing_fits"] is True
    for cal, projection in [(648.001, 5280), (648, 5280.001)]:
        result = contract.assess(at, cal, projection)
        assert result["durations_seconds"]["dev"] > 8100
        assert result["timing_fits"] is False
    assert contract.assess(at + 0.001, 392, 3992)["timing_fits"] is False


def test_original_complete_qualification_and_733_raw_dependencies_retained() -> None:
    result = audit.verify_retained()
    assert result["core_dependencies"] == 733
    assert result["bank_transactions"] == 128
    assert result["pilot_endpoints"] == 6
    assert result["new_entry_qualified_by_old_tests"] is False


def test_actual_new_component_is_rejected_by_original_closed_source_set() -> None:
    result = audit.compatibility()
    assert result["status"] == "BLOCKED_ENTRY_ONLY_MIGRATION"
    reasons = {r["code"]: r for r in result["blockers"]}
    assert "scripts/night_recovery.py" in reasons["FROZEN_COMPLETE_SOURCE_SET_DIFFERS"]["added"]
    assert reasons["FROZEN_OFFICIAL_BINDING_POINTS_AT_OLD_WORKTREE"]["binding_is_frozen_artifact"]
    assert "OLD_CAL_EXCLUSIVE_TASK_MANIFEST_ALREADY_EXISTS" in reasons
    assert result["scientific_launch_authorized"] is False


@pytest.mark.parametrize("mode", ["train", "cal"])
def test_preparation_cli_cannot_dispatch_science(tmp_path: Path, mode: str) -> None:
    code = run_tree(
        [sys.executable, "-B", "-m", "f55_night_preparation.audit", mode],
        audit.ROOT,
        tmp_path / mode,
        time.time() + 30,
    )
    assert code == 2
    assert "Scientific dispatch disabled" in (tmp_path / mode / "stderr.log").read_text()


def test_original_actual_root_guard_refuses_the_new_scientific_root(tmp_path: Path) -> None:
    script = (
        "import sys;from pathlib import Path;"
        f"sys.path[:0]=[{str(audit.OLD)!r},{str(audit.OLD / 'src')!r}];"
        "from scripts.f55_training import guard_root_stage;"
        f"target=Path({str(audit.ROOT / audit.RUN)!r});"
        "\ntry:guard_root_stage(target,'FORMAL')\n"
        "except ValueError as e:\n"
        " assert str(e)=='F55 runtime root outside explicit context';"
        "print('REAL_FROZEN_ROOT_GUARD_REJECTED')\n"
        "else:raise AssertionError('original guard accepted migrated root')\n"
    )
    environment = {
        k: ""
        for k in os.environ
        if k.startswith(("F55_", "F42_", "VALIDATION_SOURCE_BINDING", "F55_CONT_"))
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    code = run_tree(
        [sys.executable, "-B", "-c", script],
        audit.ROOT,
        tmp_path / "actual_guard",
        time.time() + 90,
        environment,
    )
    assert code == 0, (tmp_path / "actual_guard" / "stderr.log").read_text()
    assert (
        "REAL_FROZEN_ROOT_GUARD_REJECTED" in (tmp_path / "actual_guard" / "stdout.log").read_text()
    )


@pytest.mark.parametrize("role", ["task", "repair", "validate", "restore"])
def test_bound_night_hooks_refuse_before_any_scientific_dispatch(tmp_path: Path, role: str) -> None:
    receipt = tmp_path / "receipt.json"
    code = run_tree(
        [sys.executable, "-B", "-m", "f55_night_preparation.adapter", role],
        audit.ROOT,
        tmp_path / "command",
        time.time() + 60,
        {
            "NIGHT_PLAN_SHA256": "a" * 64,
            "NIGHT_TOKEN": "isolated_engineering_hook",
            "NIGHT_STAGE": "preparation",
            "NIGHT_RECEIPT": str(receipt),
        },
    )
    assert code == 78
    row = json.loads(receipt.read_bytes())
    assert row["token"] == "isolated_engineering_hook"
    assert row["plan_sha256"] == "a" * 64
    assert row["failure_kind"] == "INPUT_IDENTITY"
    assert row["new_children_dispatched"] == 0
    assert row["checks"]["complete_state_verified"] is False
    assert row["formal_training_started"] is False
