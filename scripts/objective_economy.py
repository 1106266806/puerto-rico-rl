"""Replay already chosen actions to summarize economic opportunities."""

from collections import Counter, defaultdict
from typing import Any

from puerto_rico.core.actions import BuildBuilding, ChooseRole, PassOptionalAction, SellGood
from puerto_rico.core.catalog import BUILDING_CATALOG, GOODS_CATALOG
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import BuildingKind
from puerto_rico.core.replay import action_from_dict, state_hash
from scripts.role_ident_replay import add_events, counters_new, economic


def summarize(game: Any) -> Any:
    state = new_game(seed=game["spec"]["seed"])
    seat = game["spec"]["seat"]
    counts = counters_new()
    opportunities: Any = defaultdict(Counter)
    rounds = []
    for offset, raw in enumerate(game["actions"]):
        action = action_from_dict(raw)
        decision = state.pending_decision
        rnd = state.round_index
        row = opportunities[str(rnd)]
        if rnd <= 6:
            if isinstance(action, ChooseRole):
                row["phase_" + action.role.value] += 1
            if decision.actor == seat:
                if isinstance(action, ChooseRole):
                    for option in legal_actions(state, seat):
                        row["available_" + option.role.value] += 1
                    row["chosen_" + action.role.value] += 1
                elif decision.kind.value == "choose_building_or_pass":
                    row["build_offer"] += 1
                    row["build_taken"] += isinstance(action, BuildBuilding)
                elif decision.kind.value == "colonist_allocation":
                    row["received_colonists"] += decision.context["received"]
                elif decision.kind.value == "choose_good_or_pass":
                    row["sale_offer"] += 1
                    row["sale_taken"] += isinstance(action, SellGood)
                    occupied = {b.kind for b in state.players[seat].buildings if b.occupied}
                    bonus = (
                        int(seat == state.phase_context["chooser"])
                        + int(BuildingKind.SMALL_MARKET in occupied)
                        + 2 * int(BuildingKind.LARGE_MARKET in occupied)
                    )
                    price = max(
                        GOODS_CATALOG[a.good].trading_price + bonus
                        for a in legal_actions(state, seat)
                        if isinstance(a, SellGood)
                    )
                    row["positive_cash_offer"] += price > 0
                    row["positive_cash_pass"] += price > 0 and isinstance(
                        action, PassOptionalAction
                    )
        transition = apply_action(state, action)
        add_events(counts, transition.events)
        if rnd <= 6 and (state.round_index != rnd or state.game_over):
            snapshot = economic(state, counts, offset + 1, rnd)["players"][seat]
            metrics = snapshot["metrics"]
            crops: Any = Counter(t["kind"] for t in snapshot["plantations"] if t["colonists"])
            capacity: Any = Counter()
            for b in snapshot["buildings"]:
                good = BUILDING_CATALOG[BuildingKind(b["kind"])].production_good
                if good is not None:
                    capacity[good.value] += b["colonists"]
            metrics["productive_capacity"] = crops["corn"] + sum(
                min(n, capacity[k]) for k, n in crops.items() if k != "corn"
            )
            metrics["total_cash_in"] = metrics["money"] + metrics["build_spend"] - 3
            rounds.append(dict(round=rnd, metrics=metrics, opportunities=dict(row)))
    if not state.game_over or state_hash(state) != game["state_hash"]:
        raise ValueError("economic diagnostic replay differs")
    return dict(first_six_rounds=rounds, new_policy_actions=0)
