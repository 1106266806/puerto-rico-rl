"""One policy for every non-forced decision, using public tokens and legal candidates."""

from __future__ import annotations

from typing import Any

import numpy as np
import torch
from torch import nn

from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    SellGood,
    ShipGoods,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import building_cost
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, PlantationType, Role
from puerto_rico.rl.action_codec import (
    ActionCodec as Codec,
)
from puerto_rico.rl.action_codec import (
    MayorAllocationMicroState,
    StorageMicroState,
)
from puerto_rico.rl.observation import policy_observation

GOODS = list(Good)
TILES = list(PlantationType)
BUILDINGS = list(BuildingKind)
KINDS = list(DecisionKind)
LIMIT = 24
TOKEN_COUNT = 14
ROW = 128
ACTIONS = 256
CAND = 32
Sample = tuple[np.ndarray, np.ndarray, np.ndarray]


def legal_ids(mask: tuple) -> list[int]:
    ids = [i for i, ok in enumerate(mask) if ok]
    if not 1 <= len(ids) <= LIMIT:
        raise ValueError("candidate bound")
    return ids


def micro_ids(micro: Any, action: Any) -> list[int]:
    """Invert only the canonical bounded adapter, with confirmation included."""
    if isinstance(micro, MayorAllocationMicroState):
        counts = dict(action.placements)
        return [
            Codec.mayor_set_base + i * Codec.mayor_value_range + counts.get(t, 0)
            for i, (t, _) in enumerate(micro.targets)
        ] + [Codec.mayor_confirm_id]
    if isinstance(micro, StorageMicroState):
        keeps = dict(action.goods_by_type)
        return [
            Codec.storage_set_base + i * Codec.storage_value_range + keeps.get(t, 0)
            for i, t in enumerate(micro.goods)
        ] + [Codec.storage_confirm_id]
    return [Codec.encode(action)]


def encode(state: Any, micro: Any, mask: tuple, ids: list[int]) -> Sample:
    """No replay ID, private rival VP, game seed, future tile, or teacher input."""
    d = state.pending_decision
    seat = d.actor
    obs = policy_observation(state, seat, mask)
    players = obs["players"]
    if not (players[1:, 2] == -1).all() or state.game_over:
        raise ValueError("visibility")
    island = obs["island"]
    b = obs["buildings"]
    inventory = obs["player_goods"]
    x = np.zeros((TOKEN_COUNT, ROW), dtype=np.float32)
    x[0, KINDS.index(d.kind)] = 1
    x[0, 16:28] = obs["global_features"] / [20, 10, 7, 3, 3, 75, 10, 8, 100, 10, 4, 1]
    x[0, 28:42] = (obs["roles"] / [1, 6]).reshape(-1)
    x[0, 42:47] = obs["visible_plantations"] / 6
    x[0, 47:51] = obs["trading_house"] / 5
    x[0, 51] = len(ids) / 10
    x[1:5, :12] = players / [3, 15, 40, 1, 8, 12, 12, 8, 1, 1, 7, 20]
    x[1:5, 12:17] = inventory / 5
    x[1:5, 17:29] = island.reshape(4, -1) / 3
    x[1:5, 29 : 29 + 3 * len(BUILDINGS)] = (b / [1, 3, 3]).reshape(4, -1)
    x[10:13, :4] = obs["ships"] / [7, 5, 7, 7]
    for i, good in enumerate(GOODS):
        tile = TILES.index(PlantationType(good.value))
        token = x[i + 5]
        token[:4] = inventory[:, i] / 5
        token[4:12] = island[:, tile, :].reshape(-1) / 3
        token[12] = state.goods_supply[good] / 12
        token[13] = int(i + 1 in obs["trading_house"])
        prod = [j for j, k in enumerate(BUILDINGS) if BUILDING_CATALOG[k].production_good == good]
        if prod:
            token[14:18] = b[:, prod, 2].sum(axis=1) / 4
            token[18:22] = b[:, prod, 1].sum(axis=1) / 4
        if good == Good.CORN:
            token[14:18] = token[4:12:2]
            token[18:22] = token[5:12:2]
        token[22:25] = [s[3] / 7 if s[1] in (0, i + 1) else 0 for s in obs["ships"]]
    z = x[-1]
    if micro is not None:
        z[0] = micro.index / 25
        z[1] = micro.max_steps / 25
        z[2 : 2 + len(micro.values)] = np.asarray(micro.values) / 4
    if isinstance(micro, MayorAllocationMicroState):
        target, cap = micro.targets[micro.index]
        family, _, idx = target.partition(":")
        z[28:31] = [
            micro.expected_total / 20,
            (micro.expected_total - sum(micro.values)) / 15,
            min(cap, 5) / 5,
        ]
        z[31 + ("plantation", "quarry", "building", "san_juan").index(family)] = 1
        person = state.players[seat]
        if family == "building":
            kind = person.buildings[int(idx)].kind
            z[36 + BUILDINGS.index(kind)] = 1
            good = BUILDING_CATALOG[kind].production_good
            if good is not None:
                z[60:85] = x[5 + GOODS.index(good), :25]
        elif family == "plantation":
            good = Good(person.plantations[int(idx)].kind.value)
            z[60:85] = x[5 + GOODS.index(good), :25]
            z[85 + GOODS.index(good)] = 1
    if isinstance(micro, StorageMicroState):
        z[60:85] = x[5 + micro.index, :25]
        z[85 + micro.index] = 1
    keys = np.full(LIMIT, ACTIONS, dtype=np.int64)
    extra = np.zeros((LIMIT, CAND), dtype=np.float32)
    for j, a in enumerate(ids):
        e = extra[j]
        if micro is not None:
            amount = Codec.decode_micro(a, micro).amount
            keys[j] = 128 + amount if isinstance(micro, MayorAllocationMicroState) else 224 + amount
            e[:3] = [amount / 5, amount == 0, amount > 0]
            continue
        keys[j] = a
        act = Codec.decode(a, state)
        good = None
        if isinstance(act, ChooseRole):
            e[0] = obs["roles"][list(Role).index(act.role), 1] / 3
        elif isinstance(act, ChoosePlantation) and not act.take_quarry:
            tile = int(obs["visible_plantations"][act.market_index]) - 1
            good = Good(TILES[tile].value)
            keys[j] = 17 + tile
        elif isinstance(act, BuildBuilding):
            item = BUILDING_CATALOG[act.building]
            price = building_cost(state, seat, act.building)
            e[:6] = [
                price / 10,
                item.vp / 4,
                item.colonist_slots / 3,
                item.city_spaces / 2,
                item.is_production,
                (players[0, 1] - price) / 10,
            ]
            good = item.production_good
        elif isinstance(act, (ShipGoods, UseWharf, SellGood, ChooseCraftsmanBonusGood)):
            good = act.good
            if isinstance(act, ShipGoods):
                space = obs["ships"][act.ship_id, 3]
                e[:2] = [space / 7, min(space, inventory[0, GOODS.index(good)]) / 7]
            if isinstance(act, UseWharf):
                e[1] = inventory[0, GOODS.index(good)] / 7
        if good is not None:
            e[6] = GOODS.index(good) / 4
            e[7:] = x[5 + GOODS.index(good), :25]
    return x, keys, extra


class Policy(nn.Module):
    """Four independent pre-norm blocks with joint policy and value outputs."""

    def __init__(self) -> None:
        super().__init__()
        self.project = nn.Linear(ROW, 64)
        self.types = nn.Parameter(torch.randn(TOKEN_COUNT, 64) * 0.15)
        self.layers = nn.Sequential(
            *(
                nn.TransformerEncoderLayer(
                    64, 4, 128, dropout=0.0, batch_first=True, norm_first=True
                )
                for _ in range(4)
            )
        )
        self.context = nn.Sequential(nn.Linear(192, 64), nn.LayerNorm(64))
        self.embed = nn.Embedding(ACTIONS + 1, 64, padding_idx=ACTIONS)
        self.detail = nn.Linear(CAND, 64)
        self.policy = nn.Sequential(nn.Linear(192, 64), nn.GELU(), nn.Linear(64, 1))
        self.value = nn.Linear(64, 1)
        nn.init.zeros_(self.value.weight)
        nn.init.zeros_(self.value.bias)

    def forward(self, x: torch.Tensor, keys: torch.Tensor, extra: torch.Tensor) -> tuple:
        hidden = self.layers(self.project(x) + self.types)
        h = self.context(torch.cat([hidden[:, 0], hidden[:, 1], hidden[:, -1]], dim=-1))
        choice = self.embed(keys) + self.detail(extra)
        context = h[:, None, :].expand_as(choice)
        score = self.policy(torch.cat((choice, context, choice * context), dim=-1)).squeeze(-1)
        return score.masked_fill(keys == ACTIONS, -1e9), self.value(h).squeeze(-1)
