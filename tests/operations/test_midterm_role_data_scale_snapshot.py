"""Regression coverage for role snapshot capture at an eventless boundary."""

from __future__ import annotations

import pytest
from finite_search import midterm_role_q_collect as collect


def test_role_snapshot_refreshes_when_public_event_sequence_has_not_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = collect._ReplayEnv()
    env.reset(seed=20)
    live = env.observe_structured(0)
    memory = collect.PublicMemory(live)
    focus = env.agent_selection
    memory.last.update(round=0, current_actor=(focus + 1) % 4, phase="captain")
    assert memory.sequence == collect._state(env).event_sequence
    monkeypatch.setitem(collect.ROUND_TARGETS, "EARLY", 1)

    root = collect._root_payload(
        env,
        memory,
        {
            "root_id": "regression",
            "split": "TRAIN",
            "table_id": "S",
            "focus": focus,
            "rotation": 0,
            "round_band": "EARLY",
        },
    )
    snapshot = root["context"]["visible"]
    assert (snapshot["round"], snapshot["current_actor"], snapshot["phase"]) == (
        live["round"],
        focus,
        live["phase"],
    )
    assert snapshot["events"] == live["events"]
    assert all(player["secret_vp"] is None for player in snapshot["players"])
