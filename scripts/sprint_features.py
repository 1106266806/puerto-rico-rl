"""Public production, role opportunities and worker matching for the sprint model.

The encoding version belongs to the policy, not the observation or action codec.
Call only on an unmodified sample from full_evolver_policy.encode. These columns
were zero in that encoder. Older weights must still use the original encoder.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from puerto_rico.core.actions import (
    BuildBuilding,
    ChooseCraftsmanBonusGood,
    ChoosePlantation,
    ChooseRole,
    SellGood,
    ShipGoods,
    UseWharf,
)
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import Good, Role
from puerto_rico.rl.action_codec import ActionCodec, MayorAllocationMicroState, StorageMicroState

if TYPE_CHECKING:
    from puerto_rico.core.model import GameState, PlayerState


VERSION = "sprint_public_production_v1"
GOODS = tuple(Good)
INDEX = {g.value: i for i, g in enumerate(GOODS)}
PRICES = [GOODS_CATALOG[g].trading_price for g in GOODS]
PLANTS = [s for s in BUILDING_CATALOG.values() if s.production_good is not None]
VIOLET_KEYS = [
    ActionCodec.encode(BuildBuilding(k)) for k, s in BUILDING_CATALOG.items() if not s.is_production
]


@dataclass(slots=True)
class Economy:
    """Board measures before the pending choice. No future opponent actions assumed."""

    fields: list[int]
    workers: list[int]
    slots: list[int]
    staffed: list[int]
    production: list[int]
    potential: list[int]
    shipment: list[int]
    sale: list[int]
    active: set[B]
    quarries: int
    vacant: int
    city: int
    building_vp: int


def _economy(p: PlayerState, state: GameState, room: list[int]) -> Economy:
    fields, workers, slots, staffed = [0] * 5, [0] * 5, [0] * 5, [0] * 5
    active = set()
    vacant = building_vp = 0
    city = 12
    for tile in p.plantations:
        i = INDEX[tile.kind.value]
        fields[i] += 1
        workers[i] += tile.colonists
    for building in p.buildings:
        spec = BUILDING_CATALOG[building.kind]
        vacant += spec.colonist_slots - building.colonists
        city -= spec.city_spaces
        building_vp += spec.vp
        if building.colonists:
            active.add(building.kind)
        if spec.production_good is not None:
            i = INDEX[spec.production_good]
            slots[i] += spec.colonist_slots
            staffed[i] += building.colonists
    quarries = sum(q.colonists for q in p.quarries)
    slots[0], staffed[0] = fields[0], workers[0]  # Corn needs no mill.
    market = int(B.SMALL_MARKET in active) + 2 * int(B.LARGE_MARKET in active)
    production, potential, shipment, sale = [], [], [], []
    for i, good in enumerate(GOODS):
        production.append(min(workers[i], staffed[i], state.goods_supply[good]))
        potential.append(min(fields[i], slots[i]))
        shipment.append(min(p.goods[good], room[i]))
        # A sale of corn for zero is different from having no legal sale.
        can_sell = p.goods[good] and (good not in state.trading_house or B.OFFICE in active)
        sale.append(PRICES[i] + market if can_sell and len(state.trading_house) < 4 else -1)
    return Economy(
        fields,
        workers,
        slots,
        staffed,
        production,
        potential,
        shipment,
        sale,
        active,
        quarries,
        vacant,
        city,
        building_vp,
    )


def _roles(
    state: GameState, p: PlayerState, board: list[Economy], role: Role, e: np.ndarray
) -> None:
    me = board[0]
    cash = p.doubloons + state.role_bonuses[role] + int(role == Role.PROSPECTOR)
    e[1] = cash / 12
    if role == Role.CRAFTSMAN:
        values = [sum(b.production) for b in board]
        e[2:7] = [
            values[0] / 6,
            max(values[1:]) / 6,
            (values[0] - max(values[1:])) / 6,
            sum(n > 0 for n in me.production) / 5,
            any(n and state.goods_supply[g] > n for n, g in zip(me.production, GOODS, strict=True)),
        ]
    elif role == Role.CAPTAIN:
        # First-load volume only, with no assumptions about how ships fill next.
        loads = [
            max(
                max(b.shipment),
                max(state.players[(p.seat + j) % 4].goods.values()) if B.WHARF in b.active else 0,
            )
            for j, b in enumerate(board)
        ]
        e[7:12] = [
            loads[0] / 7,
            max(loads[1:]) / 7,
            (loads[0] - max(loads[1:])) / 7,
            sum(n > 0 for n in me.shipment) / 5,
            B.HARBOR in me.active,
        ]
    elif role == Role.TRADER:
        rival = max(max(b.sale) for b in board[1:])
        sale = max(me.sale)
        e[12:17] = [
            (sale + 1) / 8,
            (rival + 1) / 8,
            (sale - rival) / 8,
            sale >= 0,
            (4 - len(state.trading_house)) / 4,
        ]
    elif role == Role.BUILDER:
        # Compare current purchasing power to printed prices, before other players act.
        owned = set(p.building_kinds)
        built = Counter(b.kind for player in state.players for b in player.buildings)
        affordable = [
            s
            for k, s in BUILDING_CATALOG.items()
            if k not in owned
            and built[k] < s.quantity
            and me.city >= s.city_spaces
            and s.cost <= cash + 1 + min(me.quarries, s.quarry_discount_limit)
        ]
        e[17:22] = [
            len(affordable) / 15,
            max((s.vp for s in affordable), default=0) / 4,
            any(
                s.production_good
                and me.fields[INDEX[s.production_good]] > me.slots[INDEX[s.production_good]]
                for s in affordable
            ),
            any(s.city_spaces == me.city for s in affordable),
            any(s.is_large for s in affordable),
        ]
    elif role == Role.MAYOR:
        e[22:26] = [
            ((state.colonist_ship + 3) // 4 + int(state.colonist_supply > 0)) / 6,
            me.vacant / 8,
            (sum(me.potential) - sum(me.production)) / 5,
            max(sum(b.potential) - sum(b.production) for b in board[1:]) / 5,
        ]
    elif role == Role.SETTLER:
        e[26:30] = [
            state.quarry_supply > 0,
            p.island_spaces_used < 12,
            any(INDEX[t.value] == 0 for t in state.face_up_plantations),
            any(
                me.slots[INDEX[t.value]] > me.fields[INDEX[t.value]]
                for t in state.face_up_plantations
            ),
        ]


def _mayor(
    p: PlayerState,
    b: Economy,
    micro: MayorAllocationMicroState,
    keys: np.ndarray,
    extra: np.ndarray,
    n: int,
    z: np.ndarray,
) -> None:
    # A prefix like [1,0] is meaningless without the original island order.
    # Read only committed targets; pending and future assignments are unknown.
    fields, mills = [0] * 5, [0] * 5
    for index in range(micro.index):
        count = micro.values[index]
        if not count:
            continue
        family, _, suffix = micro.targets[index][0].partition(":")
        if family == "plantation":
            fields[INDEX[p.plantations[int(suffix)].kind]] += count
        elif family == "building":
            good = BUILDING_CATALOG[p.buildings[int(suffix)].kind].production_good
            if good is not None:
                mills[INDEX[good]] += count
    z[90:95] = [v / 4 for v in fields]
    z[95:100] = [v / 4 for v in mills]
    z[100:105] = [max(0, fields[i] - mills[i]) / 4 if i else 0 for i in range(5)]
    target, cap = micro.targets[micro.index]
    family, _, suffix = target.partition(":")
    spare = micro.expected_total - sum(micro.values[: micro.index])
    future = sum(c for _, c in micro.targets[micro.index + 1 : -1])
    prior = matched = 0
    productive = False
    if family == "plantation":
        tile = p.plantations[int(suffix)]
        i = INDEX[tile.kind]
        prior = tile.colonists
        matched = 1 if i == 0 else max(0, b.slots[i] - fields[i])
        productive = True
    elif family == "building":
        building = p.buildings[int(suffix)]
        prior = building.colonists
        good = BUILDING_CATALOG[building.kind].production_good
        if good is not None:
            i = INDEX[good]
            matched = max(0, fields[i] - mills[i])
            productive = True
    elif family == "quarry":
        prior = p.quarries[int(suffix)].colonists
    z[105:111] = [
        prior / 3,
        matched / 4,
        productive,
        future / 15,
        (spare - cap - future) / 15,
        productive and matched == 0,
    ]
    for j in range(n):
        amount = int(keys[j]) - 128
        extra[j, 3:10] = [
            amount == prior,
            amount == cap,
            (spare - amount) / 15,
            min(amount, matched) / 3,
            productive and amount > matched,
            productive and amount < matched,
            min(spare - amount, future) / 15,
        ]


def augment(
    state: GameState,
    micro: MayorAllocationMicroState | StorageMicroState | None,
    mask: tuple,
    ids: list[int],
    data: tuple,
) -> tuple:
    """Add same-shape public features to one fresh encoding, without changing legality."""
    x, keys, extra = data
    if not ids or not all(mask[a] for a in ids) or state.pending_decision is None:
        raise ValueError("expected a nonterminal legal choice")
    seat = state.pending_decision.actor
    p = state.players[seat]
    occupied = {s.good: s.remaining_capacity for s in state.cargo_ships if s.good is not None}
    empty = max((s.capacity for s in state.cargo_ships if s.good is None), default=0)
    # A full ship of this type still prevents opening another ship of that type.
    room = [occupied.get(g, empty) for g in GOODS]
    board = [_economy(state.players[(seat + i) % 4], state, room) for i in range(4)]
    me = board[0]
    for i, b in enumerate(board):
        x[1 + i, 98:108] = [
            b.city / 12,
            b.building_vp / 24,
            b.quarries / 4,
            b.vacant / 8,
            sum(b.production) / 6,
            sum(b.potential) / 6,
            max(b.shipment) / 7,
            (max(b.sale) + 1) / 8,
            sum(k > 0 for k in b.production) / 5,
            sum(k > 0 for k in b.shipment) / 5,
        ]
        x[1 + i, 108:113] = [k / 4 for k in b.production]
        x[1 + i, 113:118] = [k / 4 for k in b.potential]
        x[1 + i, 118:123] = [k / 7 for k in b.shipment]
        x[1 + i, 123:128] = [(k + 1) / 8 for k in b.sale]
    city = min(b.city for b in board)
    vacancies = sum(b.vacant for b in board)
    x[0, 52:58] = [
        city / 12,
        city <= 2,
        vacancies / 20,
        max(4, vacancies) > state.colonist_supply,
        (len(Role) - len(state.available_roles)) / 4,
        empty / 7,
    ]
    for j, s in enumerate(PLANTS):
        i = INDEX[s.production_good]
        x[0, 58 + j] = min(s.colonist_slots, max(0, me.fields[i] - me.slots[i])) / 3
    for i, g in enumerate(GOODS):
        x[5 + i, 25:30] = [
            room[i] / 7,
            g in occupied,
            me.slots[i] > me.fields[i],
            me.workers[i] > me.staffed[i],
            me.staffed[i] > me.workers[i],
        ]
    if isinstance(micro, MayorAllocationMicroState):
        _mayor(p, me, micro, keys, extra, len(ids), x[-1])
    elif isinstance(micro, StorageMicroState):
        count = micro.current[micro.index]
        for j in range(len(ids)):
            amount = int(keys[j]) - 224
            extra[j, 3:7] = [
                amount == count,
                (count - amount) / 5,
                amount == 1,
                (max(micro.current[micro.index + 1 :], default=0) - count) / 5,
            ]
    else:
        built = (
            Counter(b.kind for player in state.players for b in player.buildings)
            if state.pending_decision.kind == D.CHOOSE_BUILDING_OR_PASS
            else None
        )
        for j, a in enumerate(ids):
            act = ActionCodec.decode(a, state)
            e = extra[j]
            if isinstance(act, ChooseRole):
                _roles(state, p, board, act.role, e)
            elif isinstance(act, ChoosePlantation) and not act.take_quarry:
                i = INDEX[state.face_up_plantations[act.market_index]]
                e[:5] = [
                    i == 0 or me.slots[i] > me.fields[i],
                    me.fields[i] == 0,
                    me.staffed[i] > me.workers[i],
                    room[i] / 7,
                    PRICES[i] / 4,
                ]
            elif isinstance(act, BuildBuilding):
                s = BUILDING_CATALOG[act.building]
                if not s.is_production:
                    if built is None:
                        raise ValueError("building at a non-builder decision")
                    e[8:12] = [
                        s.is_large,
                        me.city == s.city_spaces,
                        s.quantity - built[s.kind] == 1,
                        s.vp / (1 + float(e[0]) * 10) / 4,
                    ]
            elif isinstance(act, (ShipGoods, UseWharf, SellGood, ChooseCraftsmanBonusGood)):
                i = INDEX[act.good]
                e[2:6] = [
                    room[i] / 7,
                    me.shipment[i] / 7,
                    (me.sale[i] + 1) / 8,
                    max(b.shipment[i] for b in board[1:]) / 7,
                ]
    return data


def strip(x: np.ndarray, keys: np.ndarray, extra: np.ndarray, kind: np.ndarray) -> None:
    """Restore original inputs in place, preserving production building and role features."""
    if (
        x.shape != (len(kind), 14, 128)
        or keys.shape != (len(kind), 24)
        or extra.shape != (*keys.shape, 32)
    ):
        raise ValueError("expected batched full policy tensors")
    x[:, 0, 52:64] = 0
    x[:, 1:5, 98:128] = 0
    x[:, 5:10, 25:30] = 0
    x[:, -1, 90:111] = 0
    for decision, lo, hi in (
        (D.CHOOSE_ROLE, 1, 30),
        (D.CHOOSE_PLANTATION_OR_QUARRY, 0, 5),
        (D.COLONIST_ALLOCATION, 3, 10),
        (D.STORAGE_PLAN, 3, 7),
        (D.CHOOSE_SHIPMENT, 2, 6),
        (D.WHARF_SHIPMENT, 2, 6),
        (D.CHOOSE_GOOD_OR_PASS, 2, 6),
        (D.CHOOSE_CRAFTSMAN_BONUS_GOOD, 2, 6),
    ):
        extra[kind == list(D).index(decision), :, lo:hi] = 0
    # Other building keys already had the original production-good token here.
    for start in range(0, len(kind), 8192):
        block = slice(start, start + 8192)
        extra[block][np.isin(keys[block], VIOLET_KEYS), 8:12] = 0
