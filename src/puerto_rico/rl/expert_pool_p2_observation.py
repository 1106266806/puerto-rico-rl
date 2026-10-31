"""P2-only finite representation of the public San Juan capacity sentinel."""

from __future__ import annotations

import numpy as np

from puerto_rico.bots.expert_pool.observation import EncodedDecision
from puerto_rico.bots.expert_pool.observation import encode as original_encode
from puerto_rico.core.catalog import FOUR_PLAYER_SETUP
from puerto_rico.rl.action_codec import MayorAllocationMicroState
from puerto_rico.rl.env import PuertoRicoEnv

CONTRACT = "expert-pool-p2-observation-v1"
COLONIST_BOUND = FOUR_PLAYER_SETUP.colonist_supply + FOUR_PLAYER_SETUP.colonist_ship
assert COLONIST_BOUND == 79


def encode(env: PuertoRicoEnv, viewer: int) -> EncodedDecision:
    """Change one public implementation constant; preserve all other input bytes."""
    micro = env._micro
    if isinstance(micro, MayorAllocationMicroState):
        if not 0 <= micro.expected_total <= COLONIST_BOUND:
            raise ValueError("P2 visible allocation total outside four-player bound")
        for target, capacity in micro.targets:
            family = target.partition(":")[0]
            if family == "san_juan":
                if capacity != 10**9:
                    raise ValueError("unrecognized San Juan capacity sentinel")
            elif family not in ("plantation", "quarry", "building") or not 1 <= capacity <= 3:
                raise ValueError("unrecognized allocation capacity")
    old = original_encode(env, viewer)
    entities = old.entities.copy()
    slots = (entities[:, 0] == 16) & (entities[:, 4] == 3) & ~old.padding
    if slots.sum() != (1 if isinstance(micro, MayorAllocationMicroState) else 0):
        raise ValueError("San Juan entity identity mismatch")
    if slots.any() and not np.all(entities[slots, 6] == 10**9):
        raise ValueError("San Juan encoded capacity mismatch")
    entities[slots, 6] = COLONIST_BOUND
    return EncodedDecision(
        entities, old.padding, entities.reshape(-1).copy(), old.action_mask, CONTRACT
    )
