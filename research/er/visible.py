"""Only a before-action projection. No object identity or outcomes enter table keys."""

from copy import copy

from puerto_rico.core.catalog import BUILDING_CATALOG as CAT
from puerto_rico.core.enums import BuildingKind
from puerto_rico.core.visibility import rules_visible_observation

HIGH = {"coffee", "tobacco"}


def visible(s, j):
    state = copy(s)
    state.events = (
        [e for e in s.events if e.event_type.value == "game_end_triggered"]
        if s.triggered_end_conditions
        else []
    )
    v = rules_visible_observation(state, j)
    ck = all(p["secret_vp"] is None for p in v["players"] if p["seat"] != j)
    if not ck or v["debug"]:
        raise ValueError("visibility")
    return v


def potential(player, supply):
    plants = {x["kind"] for x in player["plantations"] if x["colonists"]}
    lines = {"corn"} | {
        CAT[BuildingKind(b["kind"])].production_good.value
        for b in player["buildings"]
        if b["colonists"] and CAT[BuildingKind(b["kind"])].production_good
    }
    return {g for g in lines & plants if supply[g] > 0}


def project(v, j):
    players = sorted(v["players"], key=lambda p: p["seat"])
    p = players[j]
    roles = v["role_availability"]
    left = sum(x["selected_role"] is None for x in players)

    def can(r):
        return int(left > 0 and roles[r])

    spaces = [
        12 - sum(CAT[BuildingKind(b["kind"])].city_spaces for b in x["buildings"]) for x in players
    ]
    trigger = bool(v["events"])
    close = v["vp_supply"] <= 10 or v["colonist_supply"] <= 8 or min(spaces) <= 2
    supply = v["goods_supply"]
    prod = [potential(x, supply) for x in players]
    stock = {g for g, n in p["goods"].items() if n}
    office = any(b["kind"] == "office" and b["colonists"] for b in p["buildings"])
    sell = len(v["trading_house"]) < 4 and any(office or g not in v["trading_house"] for g in stock)
    ships = v["cargo_ships"]

    def can_ship(g):
        occupied = [s for s in ships if s["good"] == g]
        return (
            any(s["capacity"] > s["load"] for s in occupied)
            if occupied
            else any(s["good"] is None for s in ships)
        )

    return dict(
        rd=min(16, v["round"]),
        trigger=int(trigger),
        close=int(close),
        free=spaces[j],
        mayor=can("mayor"),
        own=int(p["selected_role"] is None),
        produce=int(len(prod[j]) >= 3),
        kinds=len(prod[j]),
        craft=can("craftsman"),
        sell=int(sell),
        trade=can("trader"),
        mines=min(2, sum(bool(q["colonists"]) for q in p["quarries"])),
        builder=can("builder"),
        ship=min(2, sum(map(can_ship, stock))),
        captain=can("captain"),
        high=int(bool(prod[j] & HIGH)),
        rivals=min(2, sum(bool(prod[k] & HIGH) for k in range(4) if k != j)),
    )


def key(v, name, cost=None):
    size = CAT[BuildingKind(name)].city_spaces if name not in ("production", "quarry") else 0
    pressure = 1 if v["trigger"] or size and size == v["free"] else 2 if v["close"] else 3
    band = -1 if cost is None else 0 if not cost else 1 if cost <= 3 else 2 if cost <= 6 else 3
    x, y = {
        "factory": ("produce", "craft"),
        "small_market": ("sell", "trade"),
        "large_market": ("sell", "trade"),
        "quarry": ("mines", "builder"),
        "harbor": ("ship", "captain"),
        "production": ("high", "rivals"),
    }.get(name, ("mayor", "own"))
    return [v["rd"], band, pressure, v[x], v[y]]
