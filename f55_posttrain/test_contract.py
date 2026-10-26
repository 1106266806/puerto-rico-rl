"""Safety and scientific invariants of additive post-training continuation."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType

import pytest

from f55_posttrain import context as c


def test_deadlines_and_shared_slack() -> None:
    assert c.HARD_END == 1793061000
    assert c.HARD_END - c.COMPUTE_END == 2700
    assert c.NETWORK_END == 1793057400
    assert c.remaining_gate("dev", c.COMPUTE_END - 1)["forecast_fits"] is False
    assert c.remaining_gate("audit", c.COMPUTE_END - 1)["forecast_is_advisory"] is True
    with pytest.raises(TimeoutError):
        c.remaining_gate("dev", c.COMPUTE_END)
    assert set(c.STAGES) == set(c.DURATIONS)
    assert sum(c.DURATIONS.values()) == pytest.approx(30073.49114561081)


@pytest.mark.parametrize(
    "name",
    [
        "formal_result.json",
        "formal/s0U/latest.json",
        "cal/transactions/00000.json",
        "seed_manifest.json",
        "bank/bank_manifest.json",
        "bootstrap_draws.npz",
        "source_manifest.json",
    ],
)
def test_inherited_inputs_remain_read_only(name: str) -> None:
    path = c.OLD_R / name
    assert c.route(path) == path
    with pytest.raises(ValueError):
        c.scientific_publish(path, {"forbidden": True})


@pytest.mark.parametrize(
    "name",
    [
        "dev_result.json",
        "dev/transactions/00000.json",
        "sealed/statistics.json",
        "history_audit.json",
    ],
)
def test_only_new_scientific_outputs_are_routed(name: str) -> None:
    assert c.route(c.OLD_R / name) == c.RUN / name


def test_clone_preserves_code_and_isolates_globals() -> None:
    module = ModuleType("original")
    exec("factor=2\ndef calculate(value):return factor*value", module.__dict__)
    other = c.clone(module, factor=3)
    assert other.calculate.__code__ is module.calculate.__code__
    assert module.calculate(7) == 14 and other.calculate(7) == 21


def test_new_outputs_cannot_escape() -> None:
    with pytest.raises(ValueError):
        c.publish(c.OLD_E / "forbidden.json", {})
    with pytest.raises(ValueError):
        c.publish(c.ROOT / "outside.json", {})


def test_controller_sources_do_not_contain_old_dispatch() -> None:
    text = (c.ROOT / "f55_posttrain/science.py").read_text(encoding="utf8")
    assert "optimizer.step(" not in text
    assert 'run_phase("FORMAL"' not in text
    assert 'evaluate("CAL"' not in text


def test_scientific_clone_code_objects_and_original_globals() -> None:
    from scripts import f55_data, f55_evaluation, f55_independent, f55_training

    from f55_posttrain.authority import scientific_modules

    before = vars(f55_data)["read"]
    modules = scientific_modules()
    for name, old, names in (
        ("evaluation", f55_evaluation, ("recorded", "tasks", "policies")),
        ("data", f55_data, ("integrity", "extract", "replay")),
        ("independent", f55_independent, ("extract_original", "recompute")),
        ("training", f55_training, ("recovery_identity", "validate_update_metrics")),
    ):
        for fn in names:
            assert getattr(modules[name], fn).__code__ is getattr(old, fn).__code__
    assert vars(f55_data)["read"] is before


def test_repair_paths_outside_original_dependency_inventory() -> None:
    from f55_posttrain.recovery import REPAIR_FILES

    source = c.read(c.OLD_R / "source_manifest.json")
    assert not set(REPAIR_FILES) & set(source["files"])
    assert len(REPAIR_FILES) == 2


def test_engineering_candidate_cannot_dispatch_science() -> None:
    with pytest.raises(ValueError, match="engineering candidate"):
        c.require_admission()


def test_missing_experiment_specific_qualification_is_rejected(tmp_path: Path) -> None:
    import json

    from f55_posttrain.prepare import qualification

    path = tmp_path / "qualification.json"
    path.write_text(json.dumps(dict(status="PASS", qualified_files={}, checks={})), encoding="utf8")
    with pytest.raises(ValueError, match="complete experiment-specific"):
        qualification(path, {})


def test_partial_report_preserves_not_assessed() -> None:
    from f55_posttrain.recovery import support

    text = support("delivery").render(dict(scientific_status="NOT_ASSESSED", safe_to_sleep=False))
    assert "NOT_ASSESSED" in text and "false" in text
    assert "H remains recommended; F21 default; no promotion." in text
