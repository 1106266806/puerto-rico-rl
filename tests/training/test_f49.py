"""F49 admission, scope and complete-evidence contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from scripts.f49_context import DEVELOPMENT_END, R1_END
from scripts.f49_protocol import formal_budget, require_agent


def test_fixed_e1_budget_and_absolute_cutoff() -> None:
    assert formal_budget(DEVELOPMENT_END - 1)["fits"]
    assert formal_budget(DEVELOPMENT_END - 1)["finish_at"] <= R1_END
    assert not formal_budget(DEVELOPMENT_END)["fits"]
    assert not formal_budget(DEVELOPMENT_END + 1)["fits"]
    with pytest.raises(ValueError):
        formal_budget(DEVELOPMENT_END - 1, 8999)
    with pytest.raises(ValueError):
        formal_budget(float("nan"))


def test_only_sol_execution_configuration() -> None:
    require_agent("gpt-6.1-sol", "xhigh")
    with pytest.raises(ValueError):
        require_agent("gpt-6-astra", "high")


def test_gate_command_set_and_no_scientific_entrypoint() -> None:
    from scripts.f49_run import qualification_commands

    with pytest.raises(ValueError):
        qualification_commands("R1")
    with pytest.raises(ValueError):
        qualification_commands("R2")
    import scripts.f49_data as data

    assert not hasattr(data, "replay") and not hasattr(data, "extract")


@pytest.mark.parametrize("missing", ["setup", "call", "teardown"])
def test_each_report_phase_required(tmp_path: Path, monkeypatch: Any, missing: str) -> None:
    import scripts.f49_testmap as module

    monkeypatch.setattr(module, "ENGINEERING", tmp_path)
    (tmp_path / "qualification_test_map.json").write_text(
        json.dumps({"collection": ["tests/a.py::test_a"]})
    )
    events = tmp_path / "events.jsonl"
    events.write_text(
        "\n".join(
            json.dumps(dict(nodeid="tests/a.py::test_a", when=phase, outcome="passed"))
            for phase in ("setup", "call", "teardown")
            if phase != missing
        )
    )
    with pytest.raises(ValueError, match="incomplete"):
        module.verify_executed(events)


def test_one_successful_three_phase_set_is_complete(tmp_path: Path, monkeypatch: Any) -> None:
    import scripts.f49_testmap as module

    monkeypatch.setattr(module, "ENGINEERING", tmp_path)
    (tmp_path / "qualification_test_map.json").write_text(
        json.dumps({"collection": ["tests/a.py::test_a"]})
    )
    events = tmp_path / "events.jsonl"
    events.write_text(
        "\n".join(
            json.dumps(dict(nodeid="tests/a.py::test_a", when=phase, outcome="passed"))
            for phase in ("setup", "call", "teardown")
        )
    )
    assert module.verify_executed(events)["executed_count"] == 1
