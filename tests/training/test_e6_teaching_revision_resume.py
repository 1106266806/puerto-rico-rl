"""The DEV adapter cannot change old tables or replay their committed prefix."""

from unittest.mock import Mock

import pytest
from scripts import e6_teaching_revision_resume as resume


def test_new_lane_selected_only_for_registered_parent_tables():
    old = object()
    new = Mock(return_value=object())
    for i in range(1, 7):
        scene = dict(table=f"D{i}", opponents=["s0M", "E6", "Strategic"])
        assert resume.select_lane(scene, old, new) is old
    new.assert_not_called()
    for i in (7, 8):
        scene = dict(table=f"D{i}", opponents=["P1", "E6", "s0M"])
        assert resume.select_lane(scene, old, new) is new.return_value
    with pytest.raises(ValueError, match="registered table"):
        resume.select_lane(dict(table="D7", opponents=["s0M", "E6", "Strategic"]), old, new)


def test_repair_rejects_training_and_replay():
    with pytest.raises(ValueError, match="Only repaired DEV"):
        resume.validity("train", [0, 450])
    with pytest.raises(ValueError, match="cannot be reissued"):
        resume.validity("dev", [107])
    resume.validity("dev", [108])


def test_builds_real_frozen_lane_adapter(monkeypatch):
    from puerto_rico.rl import expert_pool_credit as credit
    from puerto_rico.rl.generalist_runtime import Lane as GeneralistLane

    monkeypatch.setattr(resume, "signed_repair", lambda: {"parents": {"P0": object()}})
    resume.lane_class.cache_clear()
    try:
        lane = resume.lane_class()
        assert issubclass(lane, credit.Lane)
        assert lane.advance is GeneralistLane.advance
        assert "Neural" in lane._make_bots.__code__.co_names
        assert callable(resume.evaluation_game())
    finally:
        resume.lane_class.cache_clear()
