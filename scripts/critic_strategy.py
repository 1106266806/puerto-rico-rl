"""Descriptive whole-game economic opportunities; legality comes from the engine."""

from collections import Counter
from dataclasses import replace

from puerto_rico.core.actions import BuildBuilding, ChooseRole, PassOptionalAction, SellGood
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind
from puerto_rico.core.events import BuildingBuilt, GoodSold, GoodsShipped, RoleBonusCollected
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import large_building_bonus


def summarize(game):
    state = new_game(seed=game["spec"]["seed"])
    seat = game["spec"]["seat"]
    large = {
        k: dict(first_offer=None, purchased=None, occupied=None)
        for k, v in BUILDING_CATALOG.items()
        if v.city_spaces == 2
    }
    counts = Counter()
    sales = []
    flows = []
    end_triggers = []
    for action_offset, raw in enumerate(game["actions"]):
        action = action_from_dict(raw)
        decision = state.pending_decision
        round_ = state.round_index
        if decision.actor == seat:
            actions = (
                legal_actions(state, seat)
                if decision.kind.value
                in ("choose_role", "choose_building_or_pass", "choose_good_or_pass")
                else ()
            )
            if isinstance(action, ChooseRole):
                for a in actions:
                    counts["available_" + a.role.value] += 1
                counts["chosen_" + action.role.value] += 1
            if decision.kind.value == "choose_building_or_pass":
                counts["build_offer"] += 1
                counts["build_taken"] += isinstance(action, BuildBuilding)
                for a in actions:
                    if (
                        isinstance(a, BuildBuilding)
                        and a.building in large
                        and large[a.building]["first_offer"] is None
                    ):
                        large[a.building]["first_offer"] = round_
                if isinstance(action, BuildBuilding) and action.building in large:
                    large[action.building]["purchased"] = round_
            if round_ <= 6 and decision.kind.value == "choose_good_or_pass":
                occupied = {b.kind for b in state.players[seat].buildings if b.occupied}
                bonus = (
                    int(seat == state.phase_context["chooser"])
                    + int(BuildingKind.SMALL_MARKET in occupied)
                    + 2 * int(BuildingKind.LARGE_MARKET in occupied)
                )
                offered = [
                    a.good.value
                    for a in actions
                    if isinstance(a, SellGood) and GOODS_CATALOG[a.good].trading_price + bonus > 0
                ]
                if offered and isinstance(action, PassOptionalAction):
                    sales.append(
                        dict(round=round_, action_offset=action_offset, goods=sorted(set(offered)))
                    )
        role = (
            action.role.value
            if isinstance(action, ChooseRole)
            else (state.current_role.value if state.current_role is not None else "automatic")
        )
        before_money = state.players[seat].doubloons
        before_goods = dict(state.players[seat].goods)
        before_end = set(state.triggered_end_conditions)
        transition = apply_action(state, action)
        change = state.players[seat].doubloons - before_money
        spend = sum(
            e.cost_paid
            for e in transition.events
            if isinstance(e, BuildingBuilt) and e.player == seat
        )
        gross = change + spend
        if gross < 0:
            raise ValueError("unexplained negative gross cash")
        cards = sum(
            e.amount
            for e in transition.events
            if isinstance(e, RoleBonusCollected) and e.actor == seat
        )
        sale = sum(
            e.doubloons for e in transition.events if isinstance(e, GoodSold) and e.player == seat
        )
        counts["cash_in_total"] += gross
        counts["cash_in_role_cards"] += cards
        counts["cash_in_sales"] += sale
        remainder = gross - cards - sale
        if remainder < 0:
            raise ValueError("cash sources exceed gross income")
        counts[
            "cash_in_"
            + (
                "prospector"
                if role == "prospector"
                else "production"
                if role == "craftsman"
                else "unclassified"
            )
        ] += remainder
        counts["cash_spent_building"] += spend
        for event in transition.events:
            if getattr(event, "player", None) == seat:
                if isinstance(event, GoodSold):
                    flows.append(
                        dict(
                            round=round_,
                            action_offset=action_offset,
                            kind="sold",
                            good=event.good.value,
                            quantity=1,
                        )
                    )
                elif isinstance(event, GoodsShipped):
                    flows.append(
                        dict(
                            round=round_,
                            action_offset=action_offset,
                            kind="shipped",
                            good=event.good.value,
                            quantity=event.quantity,
                        )
                    )
        if decision.actor == seat and decision.kind.value == "storage_plan":
            for good, n in before_goods.items():
                lost = n - state.players[seat].goods[good]
                if lost > 0:
                    flows.append(
                        dict(
                            round=round_,
                            action_offset=action_offset,
                            kind="discarded",
                            good=good.value,
                            quantity=lost,
                        )
                    )
        for reason in sorted(state.triggered_end_conditions - before_end):
            end_triggers.append(dict(round=round_, reason=reason))
        for b in state.players[seat].buildings:
            if b.kind in large and b.occupied and large[b.kind]["occupied"] is None:
                large[b.kind]["occupied"] = round_
    if state_hash(state) != game["state_hash"]:
        raise ValueError("strategy replay mismatch")
    terminal = state.players[seat]
    if 3 + counts["cash_in_total"] - counts["cash_spent_building"] != terminal.doubloons:
        raise ValueError("whole game cash ledger does not reconcile")
    for kind, row in large.items():
        row["terminal_occupied"] = any(b.kind == kind and b.occupied for b in terminal.buildings)
        buildings = [
            replace(b, colonists=0) if b.kind in large and b.kind != kind else b
            for b in terminal.buildings
        ]
        row["terminal_bonus"] = large_building_bonus(replace(terminal, buildings=buildings))
    for offer in sales:
        offer["following_two_round_flows"] = [
            f
            for f in flows
            if offer["round"] <= f["round"] <= offer["round"] + 2
            and f["action_offset"] > offer["action_offset"]
            and f["good"] in offer["goods"]
        ]
    # Trajectory totals by kind are inspected over the following two complete rounds.
    # Goods are fungible; this does not assign causal outcomes to individual barrels.
    return dict(
        opportunities=dict(counts),
        large={k.value: v for k, v in large.items()},
        early_positive_passes=sales,
        end_conditions=sorted(str(x) for x in state.triggered_end_conditions),
        rounds=state.round_index,
        end_triggers=end_triggers,
        new_policy_actions=0,
    )
