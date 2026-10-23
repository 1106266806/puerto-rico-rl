"""Predeclared F55 decisions, exact independent audit and no deadline extension."""

from pathlib import Path

import numpy as np
import pytest
from scripts.f55_context import COMPUTE_END, DELIVERY_END, OBSERVER_END, RUN_ROOT, TABLES
from scripts.f55_protocol import formal_budget
from scripts.f55_statistics import calculate


def matrices():
    rng = np.random.default_rng(22055)
    result = {}
    for t in TABLES:
        rank = rng.integers(1, 5, (7, 64 if t == "X01" else 32, 4), dtype=np.int64)
        result[t] = dict(
            rank=rank,
            first=(rank == 1).astype(np.int64),
            tied_last=(rank == 4).astype(np.int64),
            native_fourth=(rank == 4).astype(np.int64),
        )
    return result


def test_crossed_statistics_matches_independent_fraction_and_weights():
    from scripts.f46_statistics import compare
    from scripts.f55_independent import recompute

    values = matrices()
    path = RUN_ROOT / "bootstrap_draws.npz"
    proof = compare(calculate(values, path), recompute(values, path))
    assert proof["status"] == "PASS"
    assert proof["max_absolute_error"] <= 1e-12
    assert proof["values_checked"] > 1000


@pytest.mark.parametrize("tradeoff", [False, True])
def test_predeclared_x01_and_d01_gate(tradeoff: bool):
    values = matrices()
    for table in TABLES:
        values[table]["first"][:] = 0
        values[table]["first"][0] = 1
        values[table]["first"][[2, 4, 6]] = 1
    if tradeoff:
        values["D01"]["first"][[1, 3, 5]] = 1
        values["D01"]["first"][[2, 4, 6]] = 0
    result = calculate(values, RUN_ROOT / "bootstrap_draws.npz")
    assert result["interpretation"] == (
        "SIGNAL_WITH_D01_TRADEOFF" if tradeoff else "ROLE_REPLAY_FOLLOWUP_CANDIDATE"
    )
    values["X01"]["first"][[1, 3, 5]] = 1
    assert (
        calculate(values, RUN_ROOT / "bootstrap_draws.npz")["interpretation"]
        == "DEGRADATION_NOT_REPLICATED"
    )


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf"), True])
def test_budget_rejects_unknown_or_invalid_timing(bad):
    with pytest.raises(ValueError):
        formal_budget(1792800000.0, bad, 600.0, 8000.0, 7400.0)


def test_frozen_leases_never_slide_to_hard_stop():
    value = formal_budget(1792800000.0, 1300.0, 600.0, 8000.0, 7400.0)
    assert value["fits"]
    assert value["leases"]["audit"] <= COMPUTE_END
    assert value["leases"]["deliver"] <= DELIVERY_END
    assert value["leases"]["safety"] <= OBSERVER_END
    late = formal_budget(COMPUTE_END - 1.0, 1300.0, 600.0, 8000.0, 7400.0)
    assert not late["fits"]


def test_preexisting_native_identity_rejected_before_registration():
    from scripts.f55_native import register
    from scripts.training_runtime_safety import ProcessIdentity

    with pytest.raises(RuntimeError, match="predates"):
        register(ProcessIdentity(4, 1), "must_not_own_user_process")


def test_corrupt_registration_is_not_silently_skipped(tmp_path: Path, monkeypatch):
    import scripts.f55_native as module

    # Deliberately corrupt input is evidence, not a launched process authority.
    folder = tmp_path / "negative_native_inputs"
    folder.mkdir()
    fault = folder / "123_456.json"
    fault.write_bytes(b"")
    authority = Path("native/123_456.json")
    read_authority = module.read

    def read_fixture(path):
        assert path == authority
        return read_authority(fault)

    # Preserve the production authority filter while redirecting only this
    # deliberately corrupt test input to its clearly marked evidence file.
    monkeypatch.setattr(module, "evidence_files", lambda: [authority])
    monkeypatch.setattr(module, "read", read_fixture)
    with pytest.raises(RuntimeError, match="corrupt"):
        module.registered()


def test_first_bank_parent_and_workers_share_fixed_native_lease(monkeypatch):
    import time

    from scripts import f55_deadline, f55_evaluation, f55_run

    finish = time.time() + 120
    armed = []
    dispatched = []
    monkeypatch.setattr(f55_run, "scientific_gate", lambda stage: None)
    monkeypatch.setattr(f55_run, "preliminary_schedule", lambda: {"bank_finish_at": finish})
    monkeypatch.setattr(f55_deadline, "arm_native_deadline", armed.append)

    def evaluate(split, deadline):
        dispatched.append((split, deadline))
        return {"status": "ENGINEERING_LEASE_PROBE"}

    monkeypatch.setattr(f55_evaluation, "evaluate", evaluate)
    assert f55_run.bank()["status"] == "ENGINEERING_LEASE_PROBE"
    assert armed == [finish]
    assert dispatched == [("BANK", finish)]


def test_archived_worker_f55_output_is_explicit_and_readonly_elsewhere(monkeypatch):
    from scripts.f55_context import WORKSPACE
    from tests.training.f27_legacy_web_compat import permitted_archive_test_output

    expected = WORKSPACE / "runs/f55t"
    origin = Path("D:/readonly_test_origin")
    monkeypatch.setenv("F55_TEST_OUTPUT_ROOT", str(expected))
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "F55 engineering output boundary")
    assert permitted_archive_test_output(expected / "unit", origin)
    assert not permitted_archive_test_output(origin / "runs/f27_fixture", origin)
    assert not permitted_archive_test_output(expected.parent / "f54t", origin)
    monkeypatch.setenv("F55_TEST_OUTPUT_ROOT", str(expected.parent / "foreign"))
    assert not permitted_archive_test_output(expected / "unit", origin)
    monkeypatch.setenv("F55_TEST_OUTPUT_ROOT", str(expected))
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    assert not permitted_archive_test_output(expected / "unit", origin)
