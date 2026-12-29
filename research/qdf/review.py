"""Offline independent replay and event census. Never performs policy inference."""

from __future__ import annotations

import json
from typing import Any

from common import Row, check, encode
from table import validate

from puerto_rico.core.replay import state_hash
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.rl.env import PuertoRicoEnv
from sprint_features import BUILDING_CATALOG as CAT

# ruff: noqa: E402
from sprint_features import GOODS, B, BuildBuilding, Role, _economy

LARGE = [B.GUILD_HALL, B.RESIDENCE, B.FORTRESS, B.CUSTOMS_HOUSE, B.CITY_HALL]
PAY = [0, 0, 1, 2, 3, 5]


def price(k: Any, q: int, lead: bool) -> int:
    return max(0, int(CAT[k].cost) - min(q, int(CAT[k].quarry_discount_limit)) - int(lead))


class Audit(PuertoRicoEnv):  # type: ignore[misc]
    def _metadata(self) -> Row:
        return {}


def economy(s: Any, j: int) -> Any:
    return _economy(s.players[j], s, [0] * 5)


def cap(s: Any, j: int) -> Row:
    v = economy(s, j)
    return dict(
        now=list(v.production),
        potential=list(v.potential),
        fields=list(v.fields),
        slots=list(v.slots),
        staff=list(v.staffed),
        workers=list(v.workers),
        stock=[s.goods_supply[g] for g in GOODS],
    )


def audit(rec: Row, p: Row) -> Row:
    validate(rec, p)
    env: Any = Audit()
    env.reset(seed=p["seed"])
    s = env.state
    check(s.initial_governor == p["governor"], "governor")
    phases: list[Row] = []
    builds: list[Row] = []
    shops: list[Row] = []
    staff: dict[str, int] = {}
    end8 = []
    semantic = 0
    for a in rec["actions"]:
        mask = env.action_mask()
        check(type(a) is int and 0 <= a < len(mask) and mask[a], "illegal")
        i = env.agent_selection
        k = s.pending_decision.kind.value
        rd = s.round_index
        start = len(s.events)
        if k == "choose_role":
            role = env.codec.decode(a, s).role
            nxt = (i + 1) % 4 if s.role_selection_position < 3 else (s.governor + 1) % 4
            own = economy(s, i)
            other = economy(s, nxt)
            avail = Role.TRADER in s.available_roles
            risk = (avail or s.role_selection_position == 3) and max(other.sale) >= 3
            last = len(s.trading_house) == 3 and max(own.sale) >= 0
            same = (
                any(x >= 0 and y >= 0 for x, y in zip(own.sale, other.sale, strict=True))
                and B.OFFICE not in other.active
            )
            phase = dict(
                idx=len(phases),
                r=rd,
                i=i,
                role=role.value,
                avail=sorted(v.value for v in s.available_roles),
                coins=s.role_bonuses[role],
                nxt=nxt,
                risk=risk,
                block=risk and avail and (last or same),
                last=last,
                same=same,
            )
            if role == Role.TRADER:
                phase["sales"] = [0] * 4
            if role == Role.CRAFTSMAN:
                phase.update(
                    prod=[[0] * 5 for _ in range(4)],
                    factory=[B.FACTORY in economy(s, j).active for j in range(4)],
                    extra=[0] * 4,
                    cash=[0] * 4,
                )
            if role == Role.CAPTAIN:
                phase.update(vp=[0] * 4, harbor=[0] * 4, ship=[0] * 4)
            phases.append(phase)
        ph = phases[-1]
        if k == "choose_building_or_pass":
            options = [env.codec.decode(j, s) for j, v in enumerate(mask) if v]
            legal = [x.building.value for x in options if isinstance(x, BuildBuilding)]
            shops.append(dict(r=rd, idx=ph["idx"], i=i, legal=legal))
            pre = cap(s, i)
            mine = sum(v.colonists for v in s.players[i].quarries)
            lead = i == ph["i"]
        if k == "choose_craftsman_production":
            cash = s.players[i].doubloons
        *_, info = env.step(a)
        if info["micro_step"]:
            continue
        semantic += 1
        if k == "choose_craftsman_production":
            ph["cash"][i] = s.players[i].doubloons - cash
        for ev in s.events[start:]:
            kind = ev.event_type.value
            j = getattr(ev, "player", None)
            if kind == "building_built":
                b = ev.building
                paid = ev.cost_paid
                check(paid == price(b, mine, lead) and b.value in legal, "price")
                builds.append(
                    dict(
                        i=j,
                        r=rd,
                        idx=ph["idx"],
                        kind=b.value,
                        cost=paid,
                        save=price(b, 0, lead) - paid,
                        large=b in LARGE,
                        cap=pre if b == B.FACTORY else None,
                    )
                )
            elif kind == "good_sold":
                ph["sales"][j] += ev.doubloons
            elif kind == "goods_produced":
                if k == "choose_craftsman_bonus_good":
                    ph["extra"][j] += sum(v for _, v in ev.goods)
                else:
                    for g, v in ev.goods:
                        ph["prod"][j][GOODS.index(g)] += v
            elif kind == "goods_shipped":
                ph["ship"][j] += ev.quantity
                ph["harbor"][j] += int(
                    any(b.kind == B.HARBOR and b.colonists for b in s.players[j].buildings)
                )
            elif kind == "victory_points_earned":
                ph["vp"][j] += ev.amount
        if k in ("choose_building_or_pass", "university_option", "colonist_allocation"):
            for tile in s.players[i].buildings:
                if tile.colonists and tile.kind in (B.FACTORY, B.HARBOR):
                    staff.setdefault(str(i) + "/" + tile.kind.value, rd)
        if rd == 8 and (s.round_index > 8 or env.done):
            end8 = [cap(s, j) for j in range(4)]
    check(env.terminated and not env.truncated and state_hash(s) == rec["terminal"], "terminal")
    board = []
    for i, pl in enumerate(s.players):
        chips = pl.secret_vp
        face = sum(CAT[b.kind].vp for b in pl.buildings)
        bonus = large_building_bonus(pl)
        board.append([chips + face + bonus, chips, face, bonus, pl.doubloons + pl.total_goods])
        check(chips == sum(ph["vp"][i] for ph in phases if "vp" in ph), "vp")
    check(
        board == rec["board"] and json.loads(encode(env.ranking_groups)) == rec["groups"], "board"
    )
    for ph in phases:
        if "prod" in ph:
            for j, v in enumerate(ph["prod"]):
                check(
                    ph["cash"][j] == PAY[sum(n > 0 for n in v)] * int(ph["factory"][j]), "factory"
                )
    return dict(
        uid=p["uid"],
        board=board,
        terminal=rec["terminal"],
        semantic=semantic,
        steps=len(rec["actions"]),
        builds=builds,
        shops=shops,
        phases=phases,
        staff=staff,
        end8=end8,
        quarries=[len(pl.quarries) for pl in s.players],
    )
