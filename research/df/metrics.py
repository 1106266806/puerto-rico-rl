"""Analysis-only opportunity/event ledger. No channels back into action selection."""

from __future__ import annotations

from collections import Counter
from typing import Any

from features import (
    CAT,
    GOODS,
    LARGE,
    TARGET,
    ActionCodec,
    B,
    BuildBuilding,
    ChoosePlantation,
    ChooseRole,
    Role,
    _economy,
    active_path,
    bonus,
    gap,
    price,
    rooms,
)


class Tracker:
    def __init__(self, seat: int) -> None:
        self.seat = seat
        self.c: Counter = Counter()
        self.offset = 0
        self.phase = 0
        self.last_trade: dict = {}
        self.transactions: list = []
        self.seen: set = set()
        self.prev: dict = {}
        self.risk: dict = {}
        self.last_income: dict = {}
        self.received: Counter = Counter()
        self.trader = -1
        self.arrivals: dict = {}
        self.activation: dict = {}
        self.last_build: dict = {}
        self.band = "r1"
        self.before_ships: dict = {}
        self.builds: list = []
        self.next_gaps: list = []
        self.trade_gaps: list = []
        self.trades: list = []
        self.shop: list = []
        self.production: list = []
        self.craft = -1
        self.coins = 0
        self.last_production: dict = {}
        self.seen_builders: list = []
        self.threats: list = []

    def before(self, env: Any, key: int) -> None:
        s = env.state
        self.offset = len(s.events)
        self.prev = {}
        if env._micro is not None:
            return
        a = s.pending_decision.actor
        p = s.players[a]
        c = self.c
        k = s.pending_decision.kind.value
        if k not in (
            "choose_role",
            "choose_plantation_or_quarry",
            "choose_building_or_pass",
            "choose_good_or_pass",
            "choose_shipment",
            "wharf_shipment",
            "choose_craftsman_production",
        ):
            return
        act = ActionCodec.decode(key, s)
        band = "r" + str(min(4, 1 + (s.round_index - 1) // 4))
        self.band = band
        if isinstance(act, ChooseRole):
            self.close_trade()
            self.phase += 1
            if self.risk:
                if self.risk["next"] == a:
                    self.risk["took"] = act.role == Role.TRADER
                    if self.risk["took"]:
                        self.risk["phase"] = self.phase
                self.risk = {}
            if act.role == Role.CRAFTSMAN:
                self.craft = a
            if act.role == Role.TRADER:
                self.coins = s.role_bonuses[Role.TRADER]
                self.trader = a
                self.last_income = {i: 0 for i in range(4)}
                self.last_income[a] = s.role_bonuses[Role.TRADER]
            if act.role == Role.BUILDER:
                self.seen_builders.append(self.phase)
                self.last_build = dict(self.received)
            if act.role == Role.CAPTAIN:
                self.congestion(s, "captain")
            if a != self.seat:
                return
            c["choices"] += 1
            c[band + ".choices"] += 1
            c[band + ".role." + act.role.value] += 1
            c[band + ".both"] += int({Role.CAPTAIN, Role.TRADER} <= s.available_roles)
            c[band + ".cash_sum"] += p.doubloons
            c[band + ".role_coins"] += s.role_bonuses[act.role]
            c[band + ".prospect"] += int(act.role == Role.PROSPECTOR)
            if Role.SETTLER in s.available_roles:
                c["settler_available"] += 1
                c["settler_chosen"] += int(act.role == Role.SETTLER)
            nextseat = (a + 1) % 4 if s.role_selection_position < 3 else (s.governor + 1) % 4
            r = s.players[nextseat]
            room = rooms(s)[2]
            e = _economy(r, s, room)
            own = _economy(p, s, room)
            if (Role.TRADER in s.available_roles or s.role_selection_position == 3) and max(
                e.sale
            ) >= 3:
                self.risk = dict(
                    next=nextseat,
                    round=s.round_index,
                    took=False,
                    last=len(s.trading_house) == 3 and max(own.sale) >= 0,
                    same=any(x >= 0 and y >= 0 for x, y in zip(own.sale, e.sale, strict=True))
                    and B.OFFICE not in e.active,
                    available=Role.TRADER in s.available_roles,
                )
                self.threats.append(self.risk)
            self.next_gaps.append([self.phase, band, [gap(s, p, own, b, False) for b in TARGET]])
        if k == "choose_good_or_pass":
            self.trade_gaps = [
                [gap(s, r, _economy(r, s, rooms(s)[2]), b, False) for b in TARGET]
                for r in s.players
            ]
        if k == "choose_building_or_pass":
            self.prev["mine"] = sum(q.colonists for q in p.quarries)
            self.prev["lead"] = s.phase_context["chooser"] == a
        if k in ("choose_shipment", "wharf_shipment"):
            self.before_ships = dict(zip(GOODS, rooms(s)[2], strict=True))
        if a != self.seat:
            return
        if k in ("choose_shipment", "wharf_shipment"):
            self.congestion(s, "decision")
            self.before_ships = dict(zip(GOODS, rooms(s)[2], strict=True))
        if k not in ("choose_building_or_pass", "choose_plantation_or_quarry"):
            return
        actions = [ActionCodec.decode(i, s) for i, v in enumerate(env.action_mask(a)) if v]
        if k == "choose_plantation_or_quarry" and any(
            isinstance(x, ChoosePlantation) and x.take_quarry for x in actions
        ):
            n = min(2, len(p.quarries))
            corn = any(g.value == "corn" for g in s.face_up_plantations)
            name = f"quarry.{n}.{int(corn)}"
            c[name + ".opportunity"] += 1
            took = isinstance(act, ChoosePlantation) and act.take_quarry
            c[name + ".take"] += int(took)
            if n not in self.seen:
                self.seen.add(n)
                c[f"quarry.{n}.first"] += 1
                c[f"quarry.{n}.first_take"] += int(took)
            if took:
                c[name + ".round_sum"] += s.round_index
        if k == "choose_building_or_pass":
            available = {x.building for x in actions if isinstance(x, BuildBuilding)}
            e = _economy(p, s, rooms(s)[2])
            c["build_choices"] += 1
            keys = (B.SMALL_MARKET, B.LARGE_MARKET, B.FACTORY)
            self.shop.append(
                dict(
                    phase=self.phase,
                    available=[b in available for b in keys],
                    prices=[price(b, e.quarries, self.prev["lead"]) for b in keys],
                    active=[b in e.active for b in keys],
                    owned=[b in p.building_kinds for b in keys],
                    path=active_path(s, p, e) or Role.MAYOR in s.available_roles,
                    capacity=list(e.production),
                    picked=act.building.value if isinstance(act, BuildBuilding) else "skip",
                )
            )
            for rec in self.next_gaps:
                if len(rec) == 3:
                    rec.append([gap(s, p, e, b, self.prev["lead"]) for b in TARGET])
            for b in available:
                if b not in [*TARGET, B.SMALL_MARKET]:
                    continue
                name = b.value
                c[name + ".available"] += 1
                bought = isinstance(act, BuildBuilding) and act.building == b
                if name not in self.seen:
                    self.seen.add(name)
                    c[name + ".first"] += 1
                    c[name + ".first_buy"] += int(bought)
                c[name + ".with_harbor"] += int(B.HARBOR in available and b != B.HARBOR)
                c[name + ".with_large"] += int(any(x in available and x != b for x in LARGE))
                c[name + ".with_wharf"] += int(B.WHARF in available and b != B.WHARF)
                c[name + ".capacity"] += sum(e.production)
                c[name + ".sale_types"] += sum(v >= 0 for v in e.sale)
                c[name + ".path"] += int(active_path(s, p, e) or Role.MAYOR in s.available_roles)
                c[name + ".buy"] += int(bought)

    def congestion(self, s: Any, k: str) -> None:
        c = self.c
        stock = sum(sum(r.goods.values()) for r in s.players)
        free = sum(v.remaining_capacity for v in s.cargo_ships)
        c[k + ".n"] += 1
        c[k + ".stock"] += stock
        c[k + ".room"] += free
        c[k + ".over"] += int(stock > free)
        c[k + ".conflict"] += int(sum(any(r.goods[g] for r in s.players) for g in GOODS) > 3)
        c[
            k
            + ".order."
            + str((self.seat - s.phase_context.get("chooser", s.pending_decision.actor)) % 4)
        ] += 1

    def close_trade(self) -> None:
        if self.trader < 0:
            return
        if self.threats and self.threats[-1].get("phase") == self.phase:
            values = self.last_income.copy()
            gain = values.pop(self.trader)
            self.threats[-1].update(
                coins=self.coins,
                sale=gain - self.coins,
                gain=gain,
                net3=3 * gain - sum(values.values()),
                other=max(values.values()),
            )
        self.trader = -1

    def after(self, s: Any) -> None:
        c = self.c
        p = s.players[self.seat]
        active = {tile.kind for tile in p.buildings if tile.colonists}
        for ev in s.events[self.offset :]:
            k = ev.event_type.value
            i = getattr(ev, "player", None)
            if k == "good_sold":
                self.last_income[i] += ev.doubloons
                self.trades.append(
                    dict(
                        phase=self.phase,
                        seat=i,
                        income=self.last_income[i],
                        active=i == self.trader,
                        gaps=self.trade_gaps,
                        buys=[],
                    )
                )
                self.last_trade[i] = len(self.trades) - 1
            if k == "goods_produced" and i == self.seat:
                self.last_production = dict(
                    phase=self.phase,
                    lead=self.craft == i,
                    types=sum(v > 0 for _, v in ev.goods),
                    factory=B.FACTORY in active,
                    goods=[g.value for g, v in ev.goods if v],
                    lost=[],
                    sold=[],
                    shipped=[],
                )
                self.production.append(self.last_production)
            if self.last_production:
                if k == "good_sold" and i == self.seat:
                    self.last_production["sold"].append(ev.good.value)
                if k == "goods_shipped":
                    if i == self.seat:
                        self.last_production["shipped"].append(ev.good.value)
                    elif ev.ship_id is not None:
                        for good in GOODS:
                            if (
                                p.goods[good]
                                and self.before_ships.get(good, 0) > 0
                                and not rooms(s)[2][GOODS.index(good)]
                            ):
                                self.last_production["lost"].append(good.value)
            if k == "building_built":
                r = s.players[i]
                b = ev.building
                for j, idx in self.last_trade.items():
                    trade = self.trades[idx]
                    if not 1 <= self.phase - trade["phase"] <= 3:
                        continue
                    trade.setdefault("first_buyer", i)
                    if i == j:
                        trade["buys"].append(
                            [b.value, max(0, trade["income"] - r.doubloons), self.phase]
                        )
                    elif (
                        not s.building_supply[b]
                        and b in TARGET
                        and trade["gaps"][j][TARGET.index(b)] >= 0
                    ):
                        trade.setdefault("sold_out", []).append(b.value)
                if i == self.seat:
                    c[self.band + ".spent"] += ev.cost_paid
                    c[self.band + ".face"] += CAT[b].vp
                    c[b.value + ".cost"] += ev.cost_paid
                    for n in range(1, self.prev["mine"] + 1):
                        delta = price(b, n - 1, self.prev["lead"]) - price(b, n, self.prev["lead"])
                        c[f"mine{n}.discount"] += delta
                        c[self.band + ".discount"] += delta
                        c[f"mine{n}.needed"] += int(delta > 0 and not p.doubloons)
                    self.arrivals[b.value] = ev.round_index
            if i != self.seat:
                continue
            if k == "good_sold":
                c[self.band + ".sales"] += ev.doubloons
                for b, n in ((B.SMALL_MARKET, 1), (B.LARGE_MARKET, 2)):
                    if b in active:
                        self.pay(b, n)
            if k == "goods_produced" and B.FACTORY in active:
                from features import PAY

                n = PAY[sum(v > 0 for _, v in ev.goods)]
                if n:
                    self.pay(B.FACTORY, n)
                    c[self.band + ".factory"] += n
            if k == "victory_points_earned":
                c[self.band + ".chips"] += ev.amount
            if k == "goods_shipped":
                if B.HARBOR in active:
                    self.pay(B.HARBOR, 1)
                if ev.ship_id is None:
                    self.pay(B.WHARF, ev.quantity)
                    if self.before_ships.get(ev.good, 1) == 0:
                        c["wharf.blocked"] += ev.quantity
        if len(s.events) > self.offset:
            for b in p.buildings:
                if b.colonists:
                    self.activation.setdefault(b.kind.value, s.round_index)
            for i, q in enumerate(p.quarries):
                if q.colonists:
                    self.activation.setdefault(f"mine{i + 1}", s.round_index)

    def pay(self, k: B, n: int) -> None:
        self.c[k.value + ".uses"] += 1
        self.received[k.value] += n

    def finish(self, s: Any) -> dict:
        self.close_trade()
        p = s.players[self.seat]
        for b in p.buildings:
            self.c[b.kind.value + ".occupied"] += int(b.colonists > 0)
            self.c[b.kind.value + ".face"] += CAT[b.kind].vp
            if b.kind in LARGE and b.colonists:
                self.c[b.kind.value + ".bonus"] += bonus(p, b.kind, True)
        for t in self.trades:
            t["staffed"] = [
                b.kind.value
                for b in s.players[t["seat"]].buildings
                if b.colonists and any(x[0] == b.kind.value for x in t["buys"])
            ]
        return dict(
            shop=self.shop,
            production=self.production,
            builders=self.seen_builders,
            last_phase=self.phase,
            counts=dict(self.c),
            threats=self.threats,
            trades=self.trades,
            gaps=self.next_gaps,
            first=self.activation,
            bought=self.arrivals,
            paid=dict(self.received),
            before_last=self.last_build,
        )
