"""Synthetic boundaries reach real core decisions and conserve finite supplies."""

import pytest
from scripts.e6_student_boundary_acceptance import CASES, conservation, fixture


@pytest.mark.parametrize("case", CASES)
def test_preregistered_boundary_is_legal_and_conserves_resources(case):
    env = fixture(case)
    assert env.agent_selection == 0
    assert any(env.action_mask())
    conservation(env.state)


def test_boundary_inventory_refuses_unregistered_case():
    with pytest.raises(ValueError, match="unregistered"):
        fixture("new-study")
