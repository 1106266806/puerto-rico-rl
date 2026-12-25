"""Stateless public economy. No score history and no access to hidden piles."""

from __future__ import annotations

from typing import Any

import numpy as np

from full_evolver_policy import LIMIT
from land_ops import require
from puerto_rico.core.actions import (
    BuildBuilding,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    SellGood,
    ShipGoods,
    UseWharf,
)
from puerto_rico.rl.action_codec import MayorAllocationMicroState, StorageMicroState
from sprint_features import BUILDING_CATALOG as CAT
from sprint_features import GOODS, PRICES, ActionCodec, B, Role, _economy

LARGE = [B.GUILD_HALL, B.RESIDENCE, B.FORTRESS, B.CUSTOMS_HOUSE, B.CITY_HALL]
TARGET = LARGE + [B.HARBOR, B.WHARF, B.FACTORY, B.LARGE_MARKET]
PAY = [0, 0, 1, 2, 3, 5]


def price(k: B, q: int, lead: bool) -> int:
    return max(0, CAT[k].cost - min(q, CAT[k].quarry_discount_limit) - int(lead))


def legal_target(s: Any, p: Any, e: Any, k: B) -> bool:
    return bool(s.building_supply[k] and k not in p.building_kinds and e.city >= CAT[k].city_spaces)


def rooms(s: Any) -> tuple:
    assigned = {v.good: v.remaining_capacity for v in s.cargo_ships if v.good is not None}
    free = sorted([v.capacity for v in s.cargo_ships if v.good is None], reverse=True)
    return assigned, free, [assigned.get(g, free[0] if free else 0) for g in GOODS]


def loads(s: Any, p: Any) -> tuple:
    fixed, empty, room = rooms(s)
    amounts = sorted([p.goods[g] for g in GOODS if g not in fixed], reverse=True)
    maximum = sum(min(p.goods[g], n) for g, n in fixed.items()) + sum(
        min(x, y) for x, y in zip(amounts, empty, strict=False)
    )
    return maximum, [min(p.goods[g], r) for g, r in zip(GOODS, room, strict=True)]


def market(e: Any) -> int:
    return int(B.SMALL_MARKET in e.active) + 2 * int(B.LARGE_MARKET in e.active)


def sale(s: Any, p: Any, e: Any, blocked: Any = None) -> int:
    if len(s.trading_house) + int(blocked is not None) >= 4:
        return -1
    return max(
        (
            PRICES[i] + market(e)
            for i, g in enumerate(GOODS)
            if p.goods[g] and (B.OFFICE in e.active or (g not in s.trading_house and blocked != g))
        ),
        default=-1,
    )


def bonus(p: Any, k: B, own: bool) -> int:
    if k == B.GUILD_HALL:
        return sum(
            1 if b.kind in (B.SMALL_INDIGO_PLANT, B.SMALL_SUGAR_MILL) else 2
            for b in p.buildings
            if CAT[b.kind].is_production
        )
    if k == B.RESIDENCE:
        return max(4, p.island_spaces_used - 5)
    if k == B.FORTRESS:
        return p.total_colonists // 3
    if k == B.CUSTOMS_HOUSE:
        return p.vp_chips_acquired // 4 if own else -1
    return sum(not CAT[b.kind].is_production for b in p.buildings) + int(k not in p.building_kinds)


def prod(s: Any, e: Any, prior: list) -> tuple:
    raw = [min(x, y) for x, y in zip(e.workers, e.staffed, strict=True)]
    lo = [
        min(n, max(0, s.goods_supply[g] - sum(min(r.workers[i], r.staffed[i]) for r in prior)))
        for i, (g, n) in enumerate(zip(GOODS, raw, strict=True))
    ]
    return lo, e.production


def gap(s: Any, p: Any, e: Any, k: B, lead: bool, gain: int = 0) -> int:
    if not legal_target(s, p, e, k):
        return -1
    return max(
        0,
        price(k, e.quarries, lead)
        - p.doubloons
        - gain
        - (s.role_bonuses[Role.BUILDER] if lead else 0),
    )


def active_path(s: Any, p: Any, e: Any) -> bool:
    return B.UNIVERSITY in e.active and s.colonist_supply > 0


def protected(goods: list, slots: int) -> int:
    x = sorted(goods, reverse=True)
    return sum(x[:slots]) + int(any(x[slots:]))


def features(s: Any, micro: Any, ids: list, arm: str) -> tuple:
    ent: np.ndarray = np.zeros((14, 32), np.float32)
    opt = np.zeros((LIMIT, 32), np.float32)
    if arm in ("P", "Z"):
        return ent, opt
    require(arm in "TDQFMVW" and len(arm) == 1, "arm")
    seat = s.pending_decision.actor
    players = [s.players[(seat + i) % 4] for i in range(4)]
    p = players[0]
    _, _, room = rooms(s)
    board = [_economy(r, s, room) for r in players]
    me = board[0]
    roles = s.available_roles
    chooser = s.phase_context.get("chooser", -1)
    can = Role.TRADER in roles
    own = can or (s.current_role == Role.TRADER and chooser == seat)
    sale0 = max(me.sale)
    trader_bonus = s.role_bonuses[Role.TRADER] if can else 0
    gain = trader_bonus + max(0, sale0 + int(own)) if sale0 >= 0 else trader_bonus
    free = 4 - len(s.trading_house)
    mayor = Role.MAYOR in roles
    mine = me.quarries
    if arm in "TD":
        for i, k in enumerate(TARGET):
            before = [gap(s, p, me, k, v) for v in (True, False)]
            after = [max(0, n - gain) for n in before]
            ent[5 + i, :8] = [
                before[0] >= 0,
                *(max(n, 0) / 10 for n in before),
                *(n / 10 for n in after),
                *(x > 0 and not y for x, y in zip(before, after, strict=True)),
                s.building_supply[k] == 1,
            ]
        ent[1, :8] = [
            can,
            sale0 >= 0,
            sale0 == 0,
            max(0, sale0) / 7,
            trader_bonus / 20,
            gain / 28,
            Role.BUILDER in roles,
            p.doubloons / 100,
        ]
        if arm == "D":
            for i, (r, e) in enumerate(zip(players, board, strict=True)):
                best = max(e.sale)
                before = (r.seat - s.governor) % 4
                ent[1 + i, 8:24] = [
                    best >= 0,
                    max(0, best) / 7,
                    B.OFFICE in e.active,
                    market(e) / 3,
                    r.doubloons / 100,
                    e.quarries / 8,
                    e.city / 12,
                    free / 4,
                    before / 3,
                    (before - 1) % 4 / 3,
                    before > s.role_selection_position,
                    i == 1,
                    free == 1,
                    can and sale0 < 0,
                    can and sale0 >= 0,
                    not can,
                ]
                for j, k in enumerate(TARGET):
                    if not i:
                        continue
                    n = gap(s, r, e, k, True)
                    ent[5 + j, 8 + 5 * (i - 1) : 13 + 5 * (i - 1)] = [
                        n >= 0,
                        max(n, 0) / 10,
                        n > 0 and n <= max(0, best),
                        gap(s, r, e, k, False) == 0,
                        n == 0,
                    ]
    if arm == "Q":
        ent[1, :16] = [
            Role.SETTLER in roles,
            s.quarry_supply / 8,
            (12 - p.island_spaces_used) / 12,
            B.CONSTRUCTION_HUT in me.active,
            B.HOSPICE in me.active,
            s.colonist_supply > 0,
            p.san_juan_colonists / 75,
            mine / 8,
            len(p.quarries) / 8,
            me.production[0] / 12,
            me.potential[0] / 12,
            sum(me.production) / 12,
            mayor,
            any(x.value == "corn" for x in s.face_up_plantations),
            mine == 0,
            mine == 1,
        ]
        ent[1, 16:20] = [
            max(0, 1 - p.san_juan_colonists),
            me.workers[0] / 12,
            me.fields[0] / 12,
            me.vacant / 36,
        ]
        for j, k in enumerate(TARGET):
            costs = [price(k, n, False) for n in range(3)]
            ent[5 + j, :9] = [
                legal_target(s, p, me, k),
                *(v / 10 for v in costs),
                *(costs[i] - costs[i + 1] for i in (0, 1)),
                *(costs[i] > p.doubloons >= costs[i + 1] for i in (0, 1)),
                price(k, mine, True) / 10,
            ]
    if arm in "FMVW":
        for i, (r, e) in enumerate(zip(players, board, strict=True)):
            lo, hi = prod(s, e, board[:i])
            n, m = sum(bool(x) for x in lo), sum(bool(x) for x in hi)
            active = e.active
            z = ent[i + 1]
            if arm == "F":
                z[:22] = [
                    *(x / 12 for x in lo + hi),
                    n / 5,
                    m / 5,
                    PAY[n] / 5,
                    PAY[m] / 5,
                    B.FACTORY in active,
                    B.FACTORY in r.building_kinds,
                    active_path(s, r, e),
                    mayor,
                    Role.CRAFTSMAN in roles,
                    r.doubloons / 100,
                    legal_target(s, r, e, B.FACTORY),
                    any(x and s.goods_supply[g] > x for x, g in zip(hi, GOODS, strict=True)),
                ]
                z[22:31] = [
                    0 < gap(s, r, e, k, False) <= PAY[m] and B.FACTORY in active for k in TARGET
                ]
            if arm == "M":
                z[:16] = [
                    *(x >= 0 for x in e.sale),
                    *((max(x, 0)) / 7 for x in e.sale),
                    market(e) / 3,
                    B.OFFICE in active,
                    free / 4,
                    can,
                    B.CITY_HALL in active,
                    active_path(s, r, e),
                ]
                for j, k in enumerate((B.SMALL_MARKET, B.LARGE_MARKET)):
                    cost = price(
                        k, e.quarries, chooser == r.seat and s.current_role == Role.BUILDER
                    )
                    z[16 + 8 * j : 24 + 8 * j] = [
                        legal_target(s, r, e, k),
                        k in active,
                        cost / 10,
                        ((cost + j) // (1 + j)) / 10,
                        (j + 1) / 2,
                        CAT[k].vp / 4,
                        k in r.building_kinds,
                        mayor,
                    ]
            if arm in "VW":
                total, first = loads(s, r)
                stock = [r.goods[g] for g in GOODS]
                slots = int(B.SMALL_WAREHOUSE in active) + 2 * int(B.LARGE_WAREHOUSE in active)
                z[:16] = [
                    sum(stock) / 50,
                    sum(lo) / 12,
                    sum(hi) / 12,
                    total / 18,
                    max(first) / 7,
                    slots / 3,
                    protected(stock, slots) / 50,
                    max(0, sum(stock) - protected(stock, slots)) / 50,
                    free / 4,
                    B.OFFICE in active,
                    Role.CAPTAIN in roles,
                    Role.CRAFTSMAN in roles,
                    (r.seat - s.governor - 1) % 4 / 3,
                    max(e.sale) >= 0,
                    any(x and s.goods_supply[g] > x for x, g in zip(hi, GOODS, strict=True)),
                    len(roles) / 7,
                ]
                for j in range(len(GOODS)):
                    ent[5 + j, 4 * i : 4 * i + 4] = [
                        stock[j] / 12,
                        lo[j] / 12,
                        hi[j] / 12,
                        first[j] / 7,
                    ]
                ent[10, 4 * i : 4 * i + 4] = [
                    0,
                    max(
                        0,
                        sum(stock)
                        - total
                        - protected(stock, slots)
                        - (
                            max(stock)
                            if B.WHARF in active and not r.used_wharf_this_captain_phase
                            else 0
                        ),
                    )
                    / 50,
                    B.WHARF in active and not r.used_wharf_this_captain_phase,
                    B.HARBOR in active,
                ]
                if arm == "W":
                    wharf = B.WHARF in active and not r.used_wharf_this_captain_phase
                    z[16:] = [
                        B.HARBOR in active,
                        wharf,
                        max(stock) / 12,
                        max(x - y for x, y in zip(stock, first, strict=True)) / 12,
                        sum(bool(x) for x in first) / 5,
                        e.city / 12,
                        active_path(s, r, e),
                        mayor,
                        Role.BUILDER in roles,
                        s.colonist_supply / 75,
                        s.vp_supply / 100,
                        bool(s.triggered_end_conditions),
                        r.san_juan_colonists / 75,
                        r.total_colonists / 75,
                        (r.seat - s.governor) % 4 / 3,
                        s.role_selection_position / 4,
                    ]
                    for j, k in enumerate(LARGE):
                        b = bonus(r, k, i == 0)
                        ent[5 + j, 16 + 4 * i : 20 + 4 * i] = [
                            legal_target(s, r, e, k),
                            gap(s, r, e, k, True) == 0,
                            k in active,
                            b / 32 if b >= 0 else -1,
                        ]
    if arm in "VW":
        for j, ship in enumerate(s.cargo_ships):
            ent[11 + j, :8] = [
                ship.remaining_capacity / 7,
                ship.capacity / 7,
                ship.good is None,
                *(ship.good == g for g in GOODS),
            ]
        ent[0, :15] = [
            *(s.goods_supply[g] / 12 for g in GOODS),
            *(g in s.trading_house for g in GOODS),
            *(room[j] / 7 for j in range(5)),
        ]
    for j, key in enumerate(ids):
        z = opt[j]
        if isinstance(micro, (MayorAllocationMicroState, StorageMicroState)):
            if isinstance(micro, MayorAllocationMicroState):
                typ, _, idx = micro.targets[micro.index][0].partition(":")
                bk = p.buildings[int(idx)].kind if typ == "building" else None
                relevant = {
                    "Q": typ == "quarry" or typ == "plantation",
                    "F": bk == B.FACTORY
                    or typ == "plantation"
                    or (bk is not None and CAT[bk].is_production),
                    "M": bk in (B.SMALL_MARKET, B.LARGE_MARKET, B.OFFICE),
                    "V": typ == "plantation" or bk in (B.SMALL_WAREHOUSE, B.LARGE_WAREHOUSE),
                    "W": typ == "plantation" or bk in (B.SMALL_WAREHOUSE, B.LARGE_WAREHOUSE),
                }
                if relevant.get(arm, False):
                    z[:3] = [
                        1,
                        ActionCodec.decode_micro(key, micro).amount / 75,
                        sum(micro.values[: micro.index]) / 75,
                    ]
                if arm == "W" and bk in [*LARGE, B.HARBOR, B.WHARF]:
                    z[16:19] = [
                        1,
                        ActionCodec.decode_micro(key, micro).amount / 75,
                        sum(micro.values[: micro.index]) / 75,
                    ]
            elif arm in "VW":
                z[:3] = [
                    1,
                    ActionCodec.decode_micro(key, micro).amount / 12,
                    micro.current[micro.index] / 12,
                ]
            continue
        act = ActionCodec.decode(key, s)
        role = act.role if isinstance(act, ChooseRole) else None
        k = act.building if isinstance(act, BuildBuilding) else None
        skip = isinstance(act, PassOptionalAction)
        if arm in "TD":
            sold = act.good if isinstance(act, SellGood) else None
            income = (
                PRICES[GOODS.index(sold)] + market(me) + int(chooser == seat)
                if sold
                else gain
                if role == Role.TRADER
                else 0
            )
            z[:8] = [
                role == Role.TRADER,
                role == Role.BUILDER,
                sold is not None,
                skip,
                income / 28,
                sold is not None and income == 0,
                sum(0 < gap(s, p, me, b, False) <= income for b in TARGET) / 9,
                price(k, mine, chooser == seat) / 10 if k else 0,
            ]
            if arm == "D":
                others = []
                for i in (1, 2, 3):
                    r, e = players[i], board[i]
                    v = sale(s, r, e, sold)
                    others.append(max(0, v))
                    z[8 + (i - 1) * 4 : 12 + (i - 1) * 4] = [
                        v >= 0,
                        max(0, v) / 7,
                        max(e.sale) > v,
                        any(0 < gap(s, r, e, b, True) <= v for b in TARGET),
                    ]
                z[20:24] = [
                    sold is not None and free == 1,
                    sold is not None
                    and free > 1
                    and any(
                        max(board[i].sale) > sale(s, players[i], board[i], sold) for i in (1, 2, 3)
                    ),
                    (
                        income
                        - sum(sorted(others, reverse=True)[: max(0, free - int(sold is not None))])
                        / 3
                    )
                    / 28,
                    (income - max(others)) / 28,
                ]
        if arm == "Q":
            land = isinstance(act, ChoosePlantation)
            z[:8] = [
                role == Role.SETTLER,
                land and act.take_quarry,
                land
                and not act.take_quarry
                and s.face_up_plantations[act.market_index].value == "corn",
                skip,
                mine == 0,
                mine == 1,
                price(k, mine, chooser == seat) / 10 if k else 0,
                me.production[0] / 12,
            ]
        if arm == "F":
            z[:6] = [
                role == Role.CRAFTSMAN,
                k == B.FACTORY,
                skip,
                active_path(s, p, me),
                ent[1, 13],
                ent[1, 12],
            ]
        if arm == "M":
            z[:7] = [
                role == Role.TRADER,
                k == B.SMALL_MARKET,
                k == B.LARGE_MARKET,
                isinstance(act, SellGood),
                skip,
                market(me) / 3,
                ent[1, 27] if k == B.LARGE_MARKET else ent[1, 19] if k == B.SMALL_MARKET else 0,
            ]
        if arm in "VW":
            g = getattr(act, "good", None)
            z[:8] = [
                role == Role.CAPTAIN,
                role == Role.CRAFTSMAN,
                role == Role.TRADER,
                skip,
                isinstance(act, ShipGoods),
                isinstance(act, UseWharf),
                p.goods[g] / 12 if g else 0,
                room[GOODS.index(g)] / 7 if g else 0,
            ]
            if arm == "W":
                z[16:26] = [
                    k == B.HARBOR,
                    k == B.WHARF,
                    k in LARGE,
                    bonus(p, k, True) / 32 if k in LARGE else 0,
                    price(k, mine, chooser == seat) / 10 if k else 0,
                    CAT[k].vp / 4 if k else 0,
                    active_path(s, p, me),
                    mayor,
                    isinstance(act, UseWharf) and B.HARBOR in me.active,
                    k is not None and s.building_supply[k] == 1,
                ]
    return ent, opt
