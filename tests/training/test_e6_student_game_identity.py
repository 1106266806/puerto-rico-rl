"""Reject cross-domain/parent/round recovery before constructing any policy."""

import copy

import pytest
from scripts.e6_student_data import scene
from scripts.e6_student_game import Game


def test_fixed_collection_scene_domains_and_budgets():
    for domain, index, round_ in [("Q", 7, 0), ("G", 127, 0), ("train", 127, 3)]:
        Game.validate_scene(scene(domain, 0, round_, index))
    for domain, index, round_ in [("Q", 8, 0), ("G", 128, 0), ("Q", 0, 1), ("train", 0, 4)]:
        with pytest.raises(ValueError):
            Game.validate_scene(scene(domain, 0, round_, index))


def test_recovery_requires_exact_expected_scene_without_loading_assets():
    spec = scene("Q", 0, 0, 0)
    value = dict(
        contract="e6-real-game-transaction-v2",
        joint={"lane": {"spec": spec}},
        model_sha="E6",
        mode="H_role",
        teacher_acts=True,
        candidates=[],
        pending_label=None,
        need_advance=False,
    )
    for wrong in (scene("G", 0, 0, 0), scene("Q", 1, 0, 0), scene("train", 0, 1, 0)):
        with pytest.raises(ValueError, match="domain/parent/round/scene"):
            Game.restore(value, None, wrong)
    missing = copy.deepcopy(value)
    del missing["joint"]
    with pytest.raises(ValueError, match="schema"):
        Game.restore(missing, None, spec)
