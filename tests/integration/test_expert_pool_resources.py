"""Conservation includes public containers and Mayor's in-transit receipts."""

import random

import pytest
from scripts.expert_pool_p0p1 import conserved

from puerto_rico.core.engine import apply_action, legal_actions, new_game


@pytest.mark.parametrize("seed", range(9103200, 9103210))
def test_full_game_conservation(seed):
    state = new_game(seed=seed, governor=0)
    rng = random.Random(seed)
    conserved(state)
    while not state.game_over:
        apply_action(state, rng.choice(legal_actions(state, state.current_actor)))
        conserved(state)


@pytest.mark.parametrize("field", ["colonist_supply", "quarry_supply", "vp_supply"])
def test_damaged_supply_is_detected(field):
    state = new_game(seed=9103300)
    setattr(state, field, getattr(state, field) + 1)
    with pytest.raises(AssertionError):
        conserved(state)
