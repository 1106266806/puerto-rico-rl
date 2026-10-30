"""Two lossless layouts of the same bounded rules-visible input, opt-in only."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from puerto_rico.rl.action_codec import MayorAllocationMicroState
from puerto_rico.rl.env import PuertoRicoEnv

CONTRACT = "expert-pool-observation-v1"
ENTITY_SLOTS = 192
ENTITY_WIDTH = 32
PAYLOAD_WIDTH = ENTITY_WIDTH - 4
KEYS = (
    "global_features",
    "players",
    "player_goods",
    "island",
    "buildings",
    "roles",
    "ships",
    "visible_plantations",
    "trading_house",
    "final_scores",
    "rank_by_player",
    "observation_schema_version",
)


@dataclass(frozen=True)
class EncodedDecision:
    entities: np.ndarray
    padding: np.ndarray
    flat: np.ndarray
    action_mask: np.ndarray
    contract: str = CONTRACT


def encode(env: PuertoRicoEnv, viewer: int) -> EncodedDecision:
    """No events, seed, RNG, future deck or opponent secret VP are consumed."""
    observation = env.observe(viewer)
    rows = []
    for kind, key in enumerate(KEYS, 1):
        data = np.asarray(observation[key], dtype=np.float32)
        shaped = data.reshape(-1, data.shape[-1]) if data.ndim > 1 else data.reshape(1, -1)
        for index, values in enumerate(shaped):
            owner = (
                index // (data.shape[1] if data.ndim == 3 else 1)
                if key in ("players", "player_goods", "island", "buildings")
                else -1
            )
            for offset in range(0, len(values), PAYLOAD_WIDTH):
                row = np.zeros(ENTITY_WIDTH, dtype=np.float32)
                row[:4] = (kind, owner, index, offset)
                row[4 : 4 + len(values[offset : offset + PAYLOAD_WIDTH])] = values[
                    offset : offset + PAYLOAD_WIDTH
                ]
                rows.append(row)
    micro = env._micro
    prefix = np.zeros(28, dtype=np.float32)
    if micro is not None:
        prefix[:3] = (1 if hasattr(micro, "targets") else 2, micro.index, micro.max_steps)
        prefix[3 : 3 + len(micro.values)] = micro.values
    rows.append(np.concatenate((np.array([13, 0, 0, 0], dtype=np.float32), prefix)))
    remaining = np.zeros(ENTITY_WIDTH, dtype=np.float32)
    remaining[:4] = (15, 0, 0, 0)
    if isinstance(micro, MayorAllocationMicroState):
        remaining[4:7] = (
            micro.expected_total,
            sum(micro.values),
            micro.expected_total - sum(micro.values),
        )
        from puerto_rico.core.enums import BuildingKind, PlantationType

        own = env.observe_structured(viewer)["players"][0]
        for slot, (target, capacity) in enumerate(micro.targets):
            row = np.zeros(ENTITY_WIDTH, dtype=np.float32)
            row[:4] = (16, 0, slot, 0)
            target_kind, _, target_index = target.partition(":")
            identity = -1
            if target_kind == "building":
                identity = list(BuildingKind).index(
                    BuildingKind(own["buildings"][int(target_index)]["kind"])
                )
            elif target_kind in ("plantation", "quarry"):
                identity = list(PlantationType).index(
                    PlantationType(
                        own["plantations" if target_kind == "plantation" else "quarries"][
                            int(target_index)
                        ].get("kind", "quarry")
                    )
                )
            row[4:7] = (
                ("plantation", "quarry", "building", "san_juan").index(target_kind),
                identity,
                capacity,
            )
            rows.append(row)
    rows.append(remaining)
    if env.state is None:
        raise ValueError("environment not reset")
    decision = env.state.pending_decision
    from puerto_rico.core.enums import DecisionKind

    header = np.zeros(ENTITY_WIDTH, dtype=np.float32)
    header[:6] = (
        14,
        0,
        0,
        0,
        list(DecisionKind).index(decision.kind) if decision else -1,
        (env.agent_selection - viewer) % 4,
    )
    rows.append(header)
    if len(rows) > ENTITY_SLOTS:
        raise ValueError("entity bound exceeded; truncation forbidden")
    entities = np.zeros((ENTITY_SLOTS, ENTITY_WIDTH), dtype=np.float32)
    entities[: len(rows)] = rows
    padding = np.arange(ENTITY_SLOTS) >= len(rows)
    # The flat view includes precisely the same typed rows and padding.
    return EncodedDecision(
        entities,
        padding,
        entities.reshape(-1).copy(),
        np.asarray(env.action_mask(viewer), dtype=bool),
    )
