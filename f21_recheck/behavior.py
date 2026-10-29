"""Read-only public-event diagnostics; these counters are not action labels."""

from __future__ import annotations

from collections import Counter
from typing import Any

from experiment_ops.core import Refused


class Recorder:
    """Observe focal legal role opportunities and immutable public consequences."""

    def __init__(self, seat: int) -> None:
        self.seat = seat
        self.counts: Counter[str] = Counter()

    def before(self, env: Any, actor: int, action: int) -> None:
        if actor != self.seat:
            return
        state = env.state
        self.counts["learner_actions"] += 1
        if state.pending_decision.kind.value == "choose_role":
            selected = env.codec.decode(action, state)
            self.counts["role_decisions"] += 1
            for role in state.available_roles:
                self.counts["role_opportunity/" + role.value] += 1
            self.counts["role_chosen/" + selected.role.value] += 1
            player = state.players[self.seat]
            self.counts["role_boundary_cash_sum"] += player.doubloons
            self.counts["role_boundary_goods_sum"] += player.total_goods
            self.counts["role_boundary_empty_building_slots_sum"] += player.empty_building_slots
            self.counts["role_boundary_total_building_slots_sum"] += sum(
                b.colonist_slots for b in player.buildings
            )

    def finish(self, env: Any) -> dict[str, Any]:
        from puerto_rico.core.catalog import BUILDING_CATALOG
        from puerto_rico.core.scoring import large_building_bonus

        state = env.state
        if not env.done or state is None:
            raise Refused("behavior requires exact completed game")
        c = self.counts.copy()
        for e in state.events:
            if getattr(e, "player", None) != self.seat:
                continue
            kind = e.event_type.value
            if kind == "goods_produced":
                c["produced_barrels"] += sum(n for _, n in e.goods)
            elif kind == "good_sold":
                c["sold_barrels"] += 1
                c["trade_doubloons"] += e.doubloons
            elif kind == "goods_shipped":
                c["shipped_barrels"] += e.quantity
                c["shipping_vp"] += e.victory_points
            elif kind == "building_built":
                c["building_purchases"] += 1
                c["building_spend"] += e.cost_paid
                c["building/" + e.building.value] += 1
                if e.round_index <= 8:
                    c["early_building/" + e.building.value] += 1
        p = state.players[self.seat]
        c.update(
            {
                "games": 1,
                "terminal_round": state.round_index,
                "terminal_goods": p.total_goods,
                "terminal_cash": p.doubloons,
                "building_vp": sum(BUILDING_CATALOG[b.kind].vp for b in p.buildings),
                "large_building_bonus": large_building_bonus(p),
                "chip_vp": p.secret_vp,
            }
        )
        if (
            c["building_vp"] + c["large_building_bonus"] + c["chip_vp"]
            != env.final_scores[self.seat]
        ):
            raise Refused("diagnostic scoring decomposition differs")
        for role in state.role_cards:
            if c["role_chosen/" + role.value] > c["role_opportunity/" + role.value]:
                raise Refused("role denominator differs")
        return {
            "schema": 1,
            "counts": dict(c),
            "end_conditions": sorted(state.triggered_end_conditions),
        }


def replay_row(row: dict[str, Any], lease: Any) -> dict[str, Any]:
    from puerto_rico.core.replay import state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    env = PuertoRicoEnv()
    env.reset(seed=row["seed"])
    recorder = Recorder(row["seat"])
    for actor, action in row["actions"]:
        lease.check()
        if env.done or env.agent_selection != actor:
            raise Refused("replay actor/terminal differs")
        env.observe(actor)
        if not env.action_mask(actor)[action]:
            raise Refused("replay illegal action")
        recorder.before(env, actor, action)
        env.step(action)
    if (
        not env.done
        or env.state is None
        or state_hash(env.state) != row["state_hash"]
        or {str(k): v for k, v in env.final_scores.items()} != row["scores"]
    ):
        raise Refused("replay exact state/score differs")
    result = recorder.finish(env)
    if "behavior" in row and row["behavior"] != result:
        raise Refused("online and replay behavioral extraction differ")
    return result


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, Counter[str]] = {}
    examples = []
    for row in sorted(rows, key=lambda r: (r["table"], r["model"], r["seed_index"], r["seat"])):
        for label in (
            f"{row['model']}/{row['table']}/all",
            f"{row['model']}/{row['table']}/seat{row['seat']}",
        ):
            groups.setdefault(label, Counter()).update(row["behavior"]["counts"])
        # Fixed first seed at each seat for every model/table; no outcome selection.
        if row["seed_index"] == 0:
            examples.append(
                {
                    k: row[k]
                    for k in (
                        "model",
                        "table",
                        "seed_index",
                        "seat",
                        "rank",
                        "state_hash",
                        "behavior",
                    )
                }
            )
    return {
        "games": len(rows),
        "groups": {k: dict(v) for k, v in groups.items()},
        "examples": examples,
        "interpretation": (
            "Exploratory public-event associations; opportunities are denominators; "
            "no causal or correct-action labels"
        ),
    }
