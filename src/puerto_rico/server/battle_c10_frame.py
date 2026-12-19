"""Build the public Report317 C10 inputs on the trusted side of the boundary."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from puerto_rico.core.enums import PlantationType, Role
from puerto_rico.core.events import PlantationTaken, RoleChosen
from puerto_rico.core.model import GameState
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.battle_c10_encode import GOODS, encode, legal_ids
from puerto_rico.server.battle_c10_features import augment

TOTALS = {"corn": 10, "indigo": 12, "sugar": 11, "tobacco": 9, "coffee": 8}


def _draw(u: int, d: int, count: int) -> tuple[int, int]:
    """A depleted pile is refilled only on the next actual draw."""
    if count <= u:
        return u - count, d
    if count > u + d:
        raise ValueError("invalid public plantation count")
    return u + d - count, 0


def public_land(state: GameState, market_sizes: dict[int, int] | None = None) -> np.ndarray:
    """Rebuild deck totals from public events, including Hacienda and mid-refill reshuffles.

    Market discards occur at the end of Settler, never on arbitrary round boundaries.
    The engine may publicly redistribute visible tiles in a correction. Counting the
    current visible set, rather than the old names, preserves that distinction.
    """
    if state.config.ruleset_version != "basic-4p-v2" or state.event_sequence != len(state.events):
        raise ValueError("missing public land history")
    u, d, market = 41, 0, 5  # 50 initial tiles, four on islands, five showing.
    corrections = market_sizes or {}
    market = corrections.get(0, market)
    settler = False

    def finish() -> tuple[int, int, int]:
        size = min(5, u + d + market)
        return (*_draw(u, d + market, size), size)

    for seq, event in enumerate(state.events, 1):
        if event.sequence != seq:
            raise ValueError("public event sequence gap")
        if isinstance(event, RoleChosen):
            if settler:
                u, d, market = finish()
            settler = event.role == Role.SETTLER
        if isinstance(event, PlantationTaken) and event.plantation != PlantationType.QUARRY:
            if not settler:
                raise ValueError("missing public Settler event")
            if event.from_market:
                market -= 1
                if market < 0:
                    raise ValueError("public market is inconsistent")
            else:
                u, d = _draw(u, d, 1)
        if seq in corrections:
            # A referee may redistribute already visible plantations at a role boundary.
            if settler:
                u, d, market = finish()
                settler = False
            market = corrections[seq]

    if settler and state.current_role != Role.SETTLER:
        u, d, market = finish()
    if market != len(state.face_up_plantations):
        raise ValueError("public market count changed outside Settler")
    seen = Counter(t.kind.value for p in state.players for t in p.plantations)
    seen.update(tile.value for tile in state.face_up_plantations)
    r = u + d
    if r != 50 - seen.total() or seen - Counter(TOTALS):
        raise ValueError("public land conservation failed")
    result = np.zeros((14, 4), dtype=np.float32)
    for row, good in enumerate(GOODS, 5):
        total = TOTALS[good.value]
        remaining = total - seen[good.value]
        if r:
            result[row, :3] = [remaining * d / r / total, remaining * u / r / total, remaining / r]
    result[0, 3] = u / 46
    return result


def make_packet(
    env: PuertoRicoEnv, mask: tuple[bool, ...], market_sizes: dict[int, int] | None = None
) -> dict[str, Any]:
    """Never send a game, journal, hidden state, live RNG or observation extras to the worker."""
    if env.state is None or env.done or env.agent_selection is None:
        raise ValueError("C10 requires a pending decision")
    if (env.ruleset_version, env.action_schema_version, env.observation_schema_version) != (
        "basic-4p-v2",
        3,
        2,
    ) or env.action_mask(env.agent_selection) != mask:
        raise ValueError("C10 rules or action mask mismatch")
    ids = legal_ids(mask)
    if len(ids) == 1:
        return {"ids": ids}
    x, keys, extra = augment(
        env.state, env._micro, mask, ids, encode(env.state, env._micro, mask, ids)
    )
    return {
        "ids": ids,
        "x": x.tolist(),
        "keys": keys.tolist(),
        "extra": extra.tolist(),
        "memory": public_land(env.state, market_sizes).tolist(),
    }
