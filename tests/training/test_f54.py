"""F54 budget and explicit-context contracts; no scientific game execution."""

from datetime import datetime

import pytest
from scripts.f54_context import DEADLINE, PROTOCOL, WORKSPACE
from scripts.f54_protocol import formal_budget, require_agent
from tests.training.validation_seeds import resolve_replay_seed


@pytest.mark.parametrize("wall", [1, 6531.540559, 7200, 9000])
def test_budget_no_extension(wall):
    now = datetime.fromisoformat("2026-10-23T18:00:00+08:00").timestamp()
    value = formal_budget(now, wall)
    assert value["fits"]
    assert value["required_seconds"] == max(9000, 1.25 * wall) + 23400
    assert value["leases"]["data"] == value["leases"]["replay"]
    assert value["leases"]["release"] == value["leases"]["audit"]
    assert value["leases"]["safety"] < DEADLINE


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -1, True])
def test_bad_time_rejected(value):
    with pytest.raises(ValueError):
        formal_budget(value, 10)
    with pytest.raises(ValueError):
        formal_budget(1, value)


def test_late_budget_no_dispatch():
    value = formal_budget(datetime.fromisoformat("2026-10-23T20:00:00+08:00").timestamp(), 1)
    assert not value["fits"] and value["leases"] == {}


def test_agent_mismatch_rejected():
    require_agent("gpt-6.1-sol", "xhigh")
    with pytest.raises(ValueError):
        require_agent("gpt-6-astra", "high")


def test_context_is_independent():
    from scripts.f53_context import RUN_ROOT as old
    from scripts.f54_context import RUN_ROOT

    assert RUN_ROOT != old and RUN_ROOT.is_relative_to(WORKSPACE)
    assert PROTOCOL == "stage_f54_existing_data_reaudit_v1"


def test_missing_seed_binding_refused():
    with pytest.raises(ValueError):
        resolve_replay_seed({"F54_CONTEXT": "missing"}, 0)


def test_cli_cannot_bypass_missing_admission(tmp_path, monkeypatch):
    from scripts import f54_run

    monkeypatch.setattr(f54_run, "RUN_ROOT", tmp_path)
    for stage in ("data", "replay", "v2", "statistics", "audit", "release"):
        with pytest.raises(FileNotFoundError):
            f54_run.stage_gate(stage)
