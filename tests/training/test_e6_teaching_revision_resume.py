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
