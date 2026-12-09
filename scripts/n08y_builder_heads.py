"""Frozen N08_Y inference and matched Builder residual heads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from puerto_rico.bots.expert_pool.policies import FrozenExpert
from puerto_rico.core.actions import BuildBuilding, PassOptionalAction
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import building_cost, legal_actions
from puerto_rico.core.enums import DecisionKind, Good, PlantationType
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.ppo import encode_policy_observation

CODEC = ActionCodec()
PASS = CODEC.encode(PassOptionalAction())
KINDS = tuple(BUILDING_CATALOG)
SLOTS = tuple(sorted([CODEC.encode(BuildBuilding(kind)) for kind in KINDS] + [PASS]))
SLOT_BY_ID = {action_id: i for i, action_id in enumerate(SLOTS)}
ROW_WIDTH = 12 + len(KINDS) + len(Good)
WIDTH = 64
MEMBERS = ("s0M", "s1M", "s2M")
BUILDER = DecisionKind.CHOOSE_BUILDING_OR_PASS


def builder_rows(state: Any, seat: int, mask: tuple[bool, ...]) -> np.ndarray:
    """Encode exactly the engine candidates; column zero identifies legal rows."""
    if state.pending_decision.kind != BUILDER or state.pending_decision.actor != seat:
        raise ValueError("candidate features require the focal purchase decision")
    actions = {CODEC.encode(action): action for action in legal_actions(state, seat)}
    if sorted(actions) != np.flatnonzero(mask).tolist() or PASS not in actions:
        raise ValueError("Builder legal mask disagrees with semantic actions")
    rows = np.zeros((len(SLOTS), ROW_WIDTH), dtype=np.float32)
    player = state.players[seat]
    for action_id, action in actions.items():
        row = rows[SLOT_BY_ID[action_id]]
        row[0] = 1
        if isinstance(action, PassOptionalAction):
            row[1] = 1
            row[3] = player.doubloons
            continue
        if not isinstance(action, BuildBuilding):
            raise ValueError("unexpected semantic action in Builder purchase decision")
        spec = BUILDING_CATALOG[action.building]
        cost = building_cost(state, seat, action.building)
        row[2:7] = cost, player.doubloons - cost, spec.vp, spec.city_spaces, spec.colonist_slots
        # The catalog identity and purchase type identify which building fields apply.
        row[11 + KINDS.index(action.building)] = 1
        row[-1] = state.building_supply[action.building]
        good = spec.production_good
        if good is None:
            continue
        plantation = PlantationType(good.value)
        fields = [tile for tile in player.plantations if tile.kind == plantation]
        mills = [
            building
            for building in player.buildings
            if BUILDING_CATALOG[building.kind].production_good == good
        ]
        row[7:11] = (
            len(fields),
            sum(tile.colonists for tile in fields),
            sum(BUILDING_CATALOG[building.kind].production_capacity for building in mills),
            sum(building.colonists for building in mills),
        )
        row[11 + len(KINDS) + tuple(Good).index(good)] = 1
    return rows


class ResidualHead(nn.Module):
    def __init__(self, variant: str, hidden_size: int) -> None:
        super().__init__()
        if variant not in ("B", "C"):
            raise ValueError("unknown trainable head variant")
        self.variant = variant
        self.global_encoder = nn.Sequential(
            nn.Linear(hidden_size + len(SLOTS) * ROW_WIDTH, WIDTH), nn.ReLU()
        )
        fixed_parameters = (WIDTH + 1) * WIDTH + (WIDTH + 1) * len(SLOTS)
        input_size = WIDTH if variant == "B" else WIDTH + ROW_WIDTH
        output_size = len(SLOTS) if variant == "B" else 1
        width = (
            WIDTH
            if variant == "B"
            else min(
                range(1, fixed_parameters + 1),
                key=lambda n: abs(n * (input_size + 2) + 1 - fixed_parameters),
            )
        )
        self.scorer = nn.Sequential(
            nn.Linear(input_size, width), nn.ReLU(), nn.Linear(width, output_size)
        )
        nn.init.zeros_(self.scorer[-1].weight)
        nn.init.zeros_(self.scorer[-1].bias)

    def forward(self, hidden: torch.Tensor, rows: torch.Tensor) -> torch.Tensor:
        global_state = self.global_encoder(torch.cat((hidden, rows.flatten(1)), dim=1))
        if self.variant == "B":
            return self.scorer(global_state)
        repeated = global_state.unsqueeze(1).expand(-1, len(SLOTS), -1)
        return self.scorer(torch.cat((repeated, rows), dim=2)).squeeze(-1)


def select(scores: np.ndarray, rows: np.ndarray) -> tuple[int, list[list[float]]]:
    legal = np.flatnonzero(rows[:, 0])
    active = scores[legal]
    if not len(legal) or not np.isfinite(active).all():
        raise ValueError("Builder requires finite scores on every legal action")
    weights = np.exp(active.astype(np.float64) - active.max())
    return SLOTS[legal[active.argmax()]], [
        [SLOTS[slot], float(score), float(prob)]
        for slot, score, prob in zip(legal, active, weights / weights.sum(), strict=True)
    ]


class FrozenN08Y:
    def __init__(self, assets: Path) -> None:
        self.policies = [FrozenExpert(assets, member).policy for member in MEMBERS]
        self.focal_model = self.policies[0].model
        self.hidden_size = self.focal_model.policy_head.in_features

    @torch.inference_mode()
    def builder(
        self, env: Any, mask: tuple[bool, ...]
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        seat = env.agent_selection
        rows = builder_rows(env.state, seat, mask)
        tensor = torch.as_tensor(encode_policy_observation(env.observe(seat))).unsqueeze(0)
        hidden = self.focal_model.trunk(tensor)
        raw = self.focal_model.policy_head(hidden)[0].numpy()
        return hidden[0].numpy(), rows, np.where(rows[:, 0], raw[list(SLOTS)], 0)

    @torch.inference_mode()
    def choose(self, observation: Any, decision: Any, mask: tuple[bool, ...]) -> int:
        if decision.kind != DecisionKind.COLONIST_ALLOCATION:
            return self.policies[0].act(observation, decision, mask)
        tensor = torch.as_tensor(encode_policy_observation(observation)).unsqueeze(0)
        ids = np.flatnonzero(mask)
        total = np.zeros(len(ids), dtype=np.float64)
        for policy in self.policies:
            scores = policy.model(tensor)[0][0].numpy()[ids].astype(np.float64)
            if not np.isfinite(scores).all():
                raise ValueError("nonfinite N08 member legal logit")
            weights = np.exp(scores - scores.max())
            total += weights / weights.sum()
        return int(ids[(total / len(self.policies)).argmax()])
