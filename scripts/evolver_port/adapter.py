"""Bridge public observations to the original Evolver decision procedures.

This is a compatibility adapter, not an alternative rules engine. Every chosen
action is checked against the authoritative legal mask; unsupported legacy
outputs raise instead of falling back to another policy.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from puerto_rico.core import actions as a
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import BuildingKind as B
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import Good, Role
from puerto_rico.rl.action_codec import ActionCodec

from .build import load, prepare

BUILDINGS = (
    B.SMALL_INDIGO_PLANT,
    B.SMALL_SUGAR_MILL,
    B.LARGE_INDIGO_PLANT,
    B.LARGE_SUGAR_MILL,
    B.TOBACCO_STORAGE,
    B.COFFEE_ROASTER,
    B.SMALL_MARKET,
    B.HACIENDA,
    B.CONSTRUCTION_HUT,
    B.SMALL_WAREHOUSE,
    B.HOSPICE,
    B.OFFICE,
    B.LARGE_MARKET,
    B.LARGE_WAREHOUSE,
    B.FACTORY,
    B.UNIVERSITY,
    B.HARBOR,
    B.WHARF,
    B.GUILD_HALL,
    B.RESIDENCE,
    B.FORTRESS,
    B.CUSTOMS_HOUSE,
    B.CITY_HALL,
)
ROLES = (
    Role.MAYOR,
    Role.SETTLER,
    Role.BUILDER,
    Role.CRAFTSMAN,
    Role.TRADER,
    Role.CAPTAIN,
    Role.PROSPECTOR,
)
GOODS = tuple(Good)


def crop(kind: str) -> int:
    """Legacy plantation/goods number (quarry is six)."""
    return 6 if kind == "quarry" else GOODS.index(Good(kind)) + 1


class EvolverPolicy:
    """Original workbook row per relative seat, with public-event VP recall."""

    def __init__(self, build: Path, seed: int = 0, row: int = 6) -> None:
        if not 6 <= row <= 2005:
            raise ValueError("DNA row must be 6..2005")
        self.engine = load(build, seed)
        prepare(self.engine)
        self.queue: list[int] = []
        self.calls: Counter[str] = Counter()
        for seat in range(1, 5):
            self.set("strcomputer_phase_list", self.engine.cells[f"P{seat}", row, 1].value, seat)
            for offset, family in enumerate(
                ("role", "manning", "buy_building", "choose_plantation")
            ):
                for phase in range(1, 4):
                    value = self.engine.cells[
                        f"P{seat}", row, 3 + offset * 6 + (phase - 1) * 2
                    ].value
                    self.set(f"strcomputer_{family}_phases", value, seat, phase)
                    if phase == 1:
                        self.set(f"strcomputer_{family}_priorities", value, seat)
            self.set("intcomputer_phase", 1, seat)

    def set(self, name: str, value: Any, *index: int) -> None:
        """Assign a legacy scalar/array cell without touching the live game."""
        target = self.engine.globals[name]
        (target.ref(list(index)) if index else target).set(value)

    def call(self, name: str, *args: Any) -> Any:
        self.calls[name] += 1
        return self.engine.call(name, *args)

    def synchronize(self, view: dict[str, Any], actor: int) -> None:
        """Map only the filtered public view; never accept a GameState."""
        if view.get("debug") or "plantation_deck" in view:
            raise ValueError("Evolver requires a non-debug public observation")
        for index, player in enumerate(view["players"]):
            if index != actor and player["secret_vp"] is not None:
                raise ValueError("opponent secret VP was exposed")
        for name, value in (
            ("intgovernor", view["governor"] + 1),
            ("intturn_number", view["round"]),
            ("intquarries_left", view["quarry_supply"]),
            ("intcolonists_left", view["colonist_supply"]),
            ("intcolonists_on_ship", view["colonist_ship"]),
        ):
            self.set(name, value)
        self.set("intvictory_points", view["vp_supply"], 0)
        for i, role in enumerate(ROLES, 1):
            self.set("introles", int(not view["role_availability"][role]), i, 1)
            self.set("introles", view["role_doubloon_bonuses"][role], i, 2)
        for i in range(1, 7):
            self.set(
                "intplantations_free",
                crop(view["visible_plantations"][i - 1])
                if i <= len(view["visible_plantations"])
                else 0,
                i,
            )
        for i in range(1, 5):
            self.set(
                "inttrader_contents",
                crop(view["trading_house"][i - 1]) if i <= len(view["trading_house"]) else 0,
                i,
            )
        for ship in view["cargo_ships"]:
            for col, value in enumerate(
                (ship["capacity"], crop(ship["good"]) if ship["good"] else 0, ship["load"]), 1
            ):
                self.set("intship_contents", value, ship["ship_id"] + 1, col)
        recall: Counter[int] = Counter()
        for event in view["events"]:
            if event["event_type"] == "victory_points_earned":
                recall[event["player"]] += event["amount"]
        for player in view["players"]:
            seat = player["seat"] + 1
            self.set("intmoney", player["doubloons"], seat)
            self.set("intvictory_points", recall[seat - 1], seat)
            island = player["plantations"] + [dict(kind="quarry", **q) for q in player["quarries"]]
            self.set("intplantation_spaces_left", 12 - len(island), seat)
            self.set("intmanned_quarries", sum(q["colonists"] for q in player["quarries"]), seat)
            for i in range(1, 13):
                tile = island[i - 1] if i <= len(island) else None
                self.set("intplantations", crop(tile["kind"]) if tile else 0, seat, i, 1)
                self.set("intplantations", tile["colonists"] if tile else 0, seat, i, 2)
            owned = {B(b["kind"]): b["colonists"] for b in player["buildings"]}
            self.set(
                "intbuilding_spaces_left",
                12 - sum(BUILDING_CATALOG[b].city_spaces for b in owned),
                seat,
            )
            self.set("intbuildings_manned", player["san_juan_colonists"], 0, seat)
            for i, building in enumerate(BUILDINGS, 1):
                self.set("intbuildings", int(building in owned), i, seat)
                self.set("intbuildings_manned", owned.get(building, 0), i, seat)
            for i, good in enumerate(GOODS, 1):
                self.set("intgoods", player["goods"][good], i, seat)
        for i, good in enumerate(GOODS, 1):
            self.set("intgoods", view["goods_supply"][good], i, 0)
        for i, building in enumerate(BUILDINGS, 1):
            used = sum(any(b["kind"] == building for b in p["buildings"]) for p in view["players"])
            self.set("intbuildings", BUILDING_CATALOG[building].quantity - used, i, 0)
        self.call("record_next_production", actor + 1)

    def act(self, view: dict[str, Any], decision: DecisionRequest, mask: tuple[bool, ...]) -> int:
        """Select a legal schema-3 action using the translated legacy procedures."""
        if self.queue:
            chosen = self.queue.pop(0)
        else:
            self.synchronize(view, decision.actor)
            chosen = self.decide(view, decision, mask)
        if chosen not in range(len(mask)) or not mask[chosen]:
            raise ValueError(f"Evolver produced illegal action {chosen} for {decision.kind}")
        return chosen

    def observe_role_boundary(self, view: dict[str, Any], actor: int) -> None:
        """Upstream updates all DNA phases before every player's role choice."""
        self.synchronize(view, actor)
        self.call("computer_phase_update")

    def decide(
        self, view: dict[str, Any], decision: DecisionRequest, mask: tuple[bool, ...]
    ) -> int:
        actor, seat = decision.actor, decision.actor + 1
        player = view["players"][actor]
        kind = decision.kind
        if kind == D.COLONIST_ALLOCATION:
            self.queue = self.allocation(player, decision)
            return self.queue.pop(0)
        if kind == D.STORAGE_PLAN:
            self.queue = self.storage(player)
            return self.queue.pop(0)
        legal = [ActionCodec.decode(i) for i, allowed in enumerate(mask) if allowed]
        selected: a.Action
        if kind == D.CHOOSE_ROLE:
            self.call("computer_phase_update")
            options = "".join(
                str(ROLES.index(x.role) + 1) for x in legal if isinstance(x, a.ChooseRole)
            )
            selected = a.ChooseRole(ROLES[int(self.call("intdecide_role", options, seat)) - 1])
        elif kind == D.CHOOSE_BUILDING_OR_PASS:
            available = "".join("1" if a.BuildBuilding(b) in legal else "0" for b in BUILDINGS)
            result = int(self.call("intdecide_building_bought", available, "0" * 23, seat))
            selected = a.BuildBuilding(BUILDINGS[result - 1]) if result else a.PassOptionalAction()
        elif kind == D.CHOOSE_PLANTATION_OR_QUARRY:
            choices: dict[str, a.Action] = {"0": a.PassOptionalAction()}
            for x in legal:
                if isinstance(x, a.ChoosePlantation):
                    number = (
                        6 if x.take_quarry else crop(view["visible_plantations"][x.market_index])
                    )
                    choices.setdefault(str(number), x)
            if a.PassOptionalAction() not in legal:
                choices.pop("0")
            plantation_result = str(
                int(self.call("intdecide_on_plantation", "".join(sorted(choices)), seat))
            )
            selected = choices[plantation_result]
        elif kind in (D.HACIENDA_OPTION, D.HOSPICE_OPTION, D.UNIVERSITY_OPTION):
            name, use, args = {
                D.HACIENDA_OPTION: (
                    "intdecide_on_hacienda_plantation",
                    a.UseHacienda(),
                    ("", seat),
                ),
                D.HOSPICE_OPTION: ("intdecide_on_hospice_man", a.UseHospice(), (0, seat)),
                D.UNIVERSITY_OPTION: ("intdecide_on_university_man", a.UseUniversity(), (0, seat)),
            }[kind]
            selected = use if self.call(name, *args) and use in legal else a.PassOptionalAction()
        elif kind == D.CHOOSE_CRAFTSMAN_PRODUCTION:
            selected = a.ProduceGoods()
        elif kind == D.CHOOSE_CRAFTSMAN_BONUS_GOOD:
            options = "".join("1" if a.ChooseCraftsmanBonusGood(g) in legal else "0" for g in GOODS)
            result = int(self.call("intdecide_free_good", options, seat))
            selected = a.ChooseCraftsmanBonusGood(GOODS[result - 1])
        elif kind == D.CHOOSE_GOOD_OR_PASS:
            goods = [g for g in GOODS if a.SellGood(g) in legal]
            owned = {B(b["kind"]) for b in player["buildings"] if b["colonists"]}
            bonus = int(B.SMALL_MARKET in owned) + 2 * int(B.LARGE_MARKET in owned)
            bonus += int(player["selected_role"] == Role.TRADER)
            result = int(
                self.call(
                    "intdecide_on_good_traded",
                    "".join(str(crop(g)) for g in view["trading_house"]),
                    "".join(str(crop(g)) for g in goods),
                    "".join(str(GOODS_CATALOG[g].trading_price + bonus) for g in goods),
                    seat,
                )
            )
            selected = a.SellGood(GOODS[result - 1]) if result else a.PassOptionalAction()
        elif kind in (D.CHOOSE_SHIPMENT, D.WHARF_OPTION, D.WHARF_SHIPMENT):
            selected = self.shipping(view, player, legal)
        else:
            raise NotImplementedError(kind)
        return ActionCodec.encode(selected)

    def allocation(self, player: dict[str, Any], decision: DecisionRequest) -> list[int]:
        """Retain the legacy reset/allocation and small-before-large placement order."""
        seat = decision.actor + 1
        received = int(decision.context.get("received", 0))
        self.set("intbuildings_manned", player["san_juan_colonists"] + received, 0, seat)
        self.call("reallocate_colonists", seat)
        values = []
        for target, _ in decision.context["targets"]:
            family, _, raw_index = target.partition(":")
            index = int(raw_index) if raw_index else 0
            if family == "plantation":
                value = self.engine.globals["intplantations"].ref([seat, index + 1, 2]).value
            elif family == "quarry":
                value = (
                    self.engine.globals["intplantations"]
                    .ref([seat, len(player["plantations"]) + index + 1, 2])
                    .value
                )
            elif family == "building":
                number = BUILDINGS.index(B(player["buildings"][index]["kind"])) + 1
                value = self.engine.globals["intbuildings_manned"].ref([number, seat]).value
            else:
                value = self.engine.globals["intbuildings_manned"].ref([0, seat]).value
            values.append(int(value))
        return [
            ActionCodec.mayor_set_base + i * ActionCodec.mayor_value_range + n
            for i, n in enumerate(values)
        ] + [ActionCodec.mayor_confirm_id]

    def shipping(
        self, view: dict[str, Any], player: dict[str, Any], legal: list[a.Action]
    ) -> a.Action:
        ships = view["cargo_ships"]
        counts = [player["goods"][g] for g in GOODS]
        boats = [[0] * 5 for _ in range(4)]
        for action in legal:
            if isinstance(action, a.ShipGoods):
                ship = ships[action.ship_id]
                boats[action.ship_id][GOODS.index(action.good)] = min(
                    player["goods"][action.good], ship["capacity"] - ship["load"]
                )
            elif isinstance(action, a.UseWharf):
                boats[3][GOODS.index(action.good)] = player["goods"][action.good]
        if not any(any(b) for b in boats):
            return a.PassOptionalAction()
        # Preserve the upstream decimal concatenation, including its >9 quirk.
        result = str(
            self.call(
                "strdecide_on_shipping",
                *("".join(map(str, b)) for b in boats),
                "".join(str(i + 1) for i, n in enumerate(counts) if n),
                "".join(map(str, counts)),
                "".join(str(crop(s["good"])) if s["good"] else "0" for s in ships),
                "".join(str(s["capacity"] - s["load"]) for s in ships),
                player["seat"] + 1,
            )
        )
        ship, good = int(result[0]), GOODS[int(result[1]) - 1]
        return a.UseWharf(good) if ship == 4 else a.ShipGoods(good, ship - 1)

    def storage(self, player: dict[str, Any]) -> list[int]:
        counts = [player["goods"][g] for g in GOODS]
        owned = {B(b["kind"]) for b in player["buildings"] if b["colonists"]}
        spaces = int(B.SMALL_WAREHOUSE in owned) + 2 * int(B.LARGE_WAREHOUSE in owned)
        types = sum(n > 0 for n in counts)
        problem = types - spaces - int(1 in counts)
        kept = counts.copy()
        if problem > 0:
            result = str(
                self.call(
                    "strdecide_on_goods_kept",
                    problem,
                    "".join(str(i + 1) for i, n in enumerate(counts) if n),
                    "".join(map(str, counts)),
                    spaces,
                    player["seat"] + 1,
                )
            )
            kept = [0] * 5
            kept[int(result[0]) - 1] = 1
            for item in result[1:]:
                kept[int(item) - 1] = counts[int(item) - 1]
        return [
            ActionCodec.storage_set_base + i * ActionCodec.storage_value_range + n
            for i, n in enumerate(kept)
        ] + [ActionCodec.storage_confirm_id]
