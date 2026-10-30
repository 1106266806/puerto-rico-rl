"""Public-history-only projection. No seed, RNG or hidden-order input exists."""

from __future__ import annotations

import copy
import random
from collections import Counter
from dataclasses import dataclass, fields
from typing import Any

from puerto_rico.core import events as event_types
from puerto_rico.core.catalog import BUILDING_CATALOG, PLANTATION_COUNTS
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, Phase, PlantationType, Role
from puerto_rico.core.model import (
    BuildingInstance,
    CargoShipState,
    GameConfig,
    GameState,
    IslandTile,
    PlayerState,
)
from puerto_rico.rl.env import PuertoRicoEnv


class PublicMemory:
    """Account for every publicly revealed draw and discard, including reshuffles."""

    def __init__(self, initial: dict[str, Any]) -> None:
        if initial["round"] != 1 or initial["events"]:
            raise ValueError("complete history from initial state required")
        self.initial_governor = initial["governor"]
        self.unseen = Counter(
            {k.value: v for k, v in PLANTATION_COUNTS.items() if k is not PlantationType.QUARRY}
        )
        self.discard: list[str] = []
        self.market = list(initial["visible_plantations"])
        self.sequence = 0
        for p in initial["players"]:
            for tile in p["plantations"]:
                self._draw(tile["kind"])
        for tile in self.market:
            self._draw(tile)
        self.last = self._public_copy(initial)

    @staticmethod
    def _public_copy(visible: dict[str, Any]) -> dict[str, Any]:
        result = copy.deepcopy(visible)
        # Even the observer's own secret field is not forwarded. VP is reconstructed
        # independently from public scoring events, for all seats alike.
        for player in result["players"]:
            player["secret_vp"] = None
            player["secret_vp_hidden"] = True
        return result

    def _draw(self, kind: str) -> None:
        if not +self.unseen:
            self.unseen.update(self.discard)
            self.discard.clear()
        if self.unseen[kind] <= 0:
            raise ValueError("public draw contradicts remaining multiset")
        self.unseen[kind] -= 1

    def update(self, visible: dict[str, Any]) -> None:
        if len(visible["events"]) < self.sequence:
            raise ValueError("public history truncated")
        new_events = visible["events"][self.sequence :]
        for event in new_events:
            if event["sequence"] != self.sequence + 1:
                raise ValueError("public event gap")
            self.sequence += 1
            if event["event_type"] == "plantation_taken":
                kind = str(event["plantation"])
                if kind == "quarry":
                    continue
                if event["from_market"]:
                    self.market.remove(kind)
                else:
                    self._draw(kind)
        began = any(e["event_type"] == "role_chosen" and e["role"] == "settler" for e in new_events)
        ended = (self.last["current_role"] == "settler" or began) and visible[
            "current_role"
        ] != "settler"
        if ended:
            self.discard.extend(self.market)
            self.market = list(visible["visible_plantations"])
            for kind in self.market:
                self._draw(kind)
        # Events identify plantation type, not which indistinguishable duplicate
        # market slot was removed. The resulting public market fixes its order.
        if Counter(self.market) != Counter(visible["visible_plantations"]):
            raise ValueError("unobserved market transition")
        self.market = list(visible["visible_plantations"])
        self.last = self._public_copy(visible)


@dataclass(frozen=True)
class SearchContext:
    """Only exported, rules-visible data and public-memory accounting."""

    visible: dict[str, Any]
    unseen: tuple[str, ...]
    discard: tuple[str, ...]
    initial_governor: int
    legal: tuple[bool, ...]
    kind: str

    @classmethod
    def capture(cls, memory: PublicMemory, legal: tuple[bool, ...], kind: str) -> SearchContext:
        if kind not in ("choose_role", "choose_building_or_pass"):
            raise ValueError("search root must be role or building")
        if len(memory.last["events"]) != memory.sequence:
            raise ValueError("incomplete public memory")
        return cls(
            copy.deepcopy(memory.last),
            tuple(sorted(memory.unseen.elements())),
            tuple(memory.discard),
            memory.initial_governor,
            legal,
            kind,
        )


def _event(data: dict[str, Any]) -> Any:
    classes = {
        c.event_type.value: c
        for c in vars(event_types).values()
        if isinstance(c, type) and hasattr(c, "event_type")
    }
    cls = classes[data["event_type"]]
    d = {f.name: data[f.name] for f in fields(cls)}
    for name, enum in (
        ("role", Role),
        ("plantation", PlantationType),
        ("building", BuildingKind),
        ("good", Good),
        ("decision_kind", DecisionKind),
    ):
        if name in d:
            d[name] = enum(d[name])
    if "goods" in d:
        d["goods"] = tuple((Good(k), v) for k, v in d["goods"])
    for key in ("placements", "final_scores", "ranking_groups"):
        if key in d:
            d[key] = tuple(tuple(v) for v in d[key])
    if "ranking" in d:
        d["ranking"] = tuple(d["ranking"])
    return cls(**d)


def world(context: SearchContext, seed: int) -> PuertoRicoEnv:
    """Construct a hypothetical authoritative world from public inputs alone."""
    v = context.visible
    if v["debug"] or v["game_over"] or "plantation_deck" in v:
        raise ValueError("debug/terminal/hidden context refused")
    public_events = v["events"]
    if [e["sequence"] for e in public_events] != list(range(1, len(public_events) + 1)):
        raise ValueError("incomplete public event history")
    tally, overflow, supply = [0] * 4, [0] * 4, 100
    for e in public_events:
        if e["event_type"] == "victory_points_earned":
            p, amount = e["player"], e["amount"]
            tally[p] += amount
            overflow[p] += max(0, amount - supply)
            supply = max(0, supply - amount)
    if supply != v["vp_supply"]:
        raise ValueError("VP history/supply mismatch")
    players = []
    for p in sorted(v["players"], key=lambda p: p["seat"]):
        seat = p["seat"]
        if p["secret_vp"] is not None and p["secret_vp"] != tally[seat]:
            raise ValueError("own VP/public memory mismatch")
        players.append(
            PlayerState(
                seat=seat,
                name=p["name"],
                doubloons=p["doubloons"],
                secret_vp=tally[seat],
                vp_chips_acquired=tally[seat],
                vp_overflow=overflow[seat],
                goods={Good(k): n for k, n in p["goods"].items()},
                plantations=[
                    IslandTile(PlantationType(t["kind"]), t["colonists"]) for t in p["plantations"]
                ],
                quarries=[IslandTile(PlantationType.QUARRY, t["colonists"]) for t in p["quarries"]],
                buildings=[
                    BuildingInstance(BuildingKind(t["kind"]), t["colonists"])
                    for t in p["buildings"]
                ],
                san_juan_colonists=p["san_juan_colonists"],
                selected_role=Role(p["selected_role"]) if p["selected_role"] else None,
            )
        )
    selected = [
        e
        for e in public_events
        if e["round_index"] == v["round"] and e["event_type"] == "role_chosen"
    ]
    current = Role(v["current_role"]) if v["current_role"] else None
    phase_context: dict[str, Any] = {}
    if current is not None:
        if current is not Role.BUILDER or not selected:
            raise ValueError("unsupported search phase")
        chooser = selected[-1]["actor"]
        order = [(chooser + i) % 4 for i in range(4)]
        phase_context = {
            "role": current.value,
            "chooser": chooser,
            "order": order,
            "cursor": order.index(v["current_actor"]),
        }
    rng = random.Random(seed)
    deck = [PlantationType(k) for k in context.unseen]
    rng.shuffle(deck)
    owned = Counter(b.kind for p in players for b in p.buildings)
    state = GameState(
        config=GameConfig(player_names=tuple(p.name for p in players)),
        seed=seed,
        rng=rng,
        players=players,
        available_roles={Role(k) for k, yes in v["role_availability"].items() if yes},
        role_bonuses={Role(k): n for k, n in v["role_doubloon_bonuses"].items()},
        face_up_plantations=[PlantationType(k) for k in v["visible_plantations"]],
        plantation_deck=deck,
        plantation_discard=[PlantationType(k) for k in context.discard],
        quarry_supply=v["quarry_supply"],
        colonist_supply=v["colonist_supply"],
        colonist_ship=v["colonist_ship"],
        vp_supply=supply,
        vp_overflow=sum(overflow),
        building_supply={k: spec.quantity - owned[k] for k, spec in BUILDING_CATALOG.items()},
        goods_supply={Good(k): n for k, n in v["goods_supply"].items()},
        trading_house=[Good(k) for k in v["trading_house"]],
        cargo_ships=[
            CargoShipState(
                s["ship_id"], s["capacity"], Good(s["good"]) if s["good"] else None, s["load"]
            )
            for s in v["cargo_ships"]
        ],
        round_index=v["round"],
        governor=v["governor"],
        initial_governor=context.initial_governor,
        role_selection_position=len(selected),
        current_role=current,
        current_actor=v["current_actor"],
        phase=Phase(v["phase"]),
        selected_roles=[Role(e["role"]) for e in selected],
        phase_context=phase_context,
        triggered_end_conditions={
            e["condition"] for e in public_events if e["event_type"] == "game_end_triggered"
        },
        events=[_event(e) for e in public_events],
        event_sequence=len(public_events),
    )
    env = PuertoRicoEnv()
    env.state = state
    from puerto_rico.core.engine import legal_actions

    # The original engine owns the decision context too; reconstruct only public root fields.
    if current is None:
        ctx: dict[str, Any] = {"available_roles": tuple(state.available_roles)}
    else:
        from puerto_rico.core.engine import _prepare_builder_actor

        _prepare_builder_actor(state)
        ctx = dict(state.pending_decision.context) if state.pending_decision else {}
    actor = state.current_actor
    if actor is None:
        raise ValueError("missing root actor")
    state.pending_decision = DecisionRequest(
        actor, DecisionKind(context.kind), state.round_index, current, ctx
    )
    legal_actions(state, actor)
    if env.action_mask() != context.legal:
        raise ValueError("public reconstruction legal mask differs")
    state.validate_basic_invariants()
    return env
