"""Replay saved semantic actions, extract economic boundaries, never call a policy."""

from __future__ import annotations

from typing import Any

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import Role
from puerto_rico.core.events import (
    BuildingBuilt,
    GoodSold,
    GoodsProduced,
    GoodsShipped,
    VictoryPointsEarned,
)
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.core.scoring import final_scores, large_building_bonus, ranking_groups
from scripts.role_ident_stats import reward


def add_events(counters: list[dict[str, int]], events: Any) -> None:
    """VP is counted only from VP events; shipment VP is a separate diagnostic."""
    for e in events:
        player = getattr(e, "player", None)
        if player is None:
            continue
        row = counters[player]
        if isinstance(e, BuildingBuilt):
            row["builds"] += 1
            row["build_spend"] += e.cost_paid
        elif isinstance(e, GoodsProduced):
            row["produced"] += sum(v for _, v in e.goods)
        elif isinstance(e, GoodSold):
            row["sold"] += 1
            row["sale_income"] += e.doubloons
        elif isinstance(e, GoodsShipped):
            row["shipped"] += e.quantity
            row["shipment_vp"] += e.victory_points
        elif isinstance(e, VictoryPointsEarned):
            row["public_vp"] += e.amount


def counters_new() -> list[dict[str, int]]:
    return [
        dict.fromkeys(
            (
                "builds",
                "build_spend",
                "produced",
                "sold",
                "sale_income",
                "shipped",
                "shipment_vp",
                "public_vp",
            ),
            0,
        )
        for _ in range(4)
    ]


def economic(state: Any, counters: Any, action_offset: int, completed_round: int) -> Any:
    players = []
    for p in state.players:
        metrics = dict(
            money=p.doubloons,
            goods=p.total_goods,
            vp=p.secret_vp,
            building_points=sum(BUILDING_CATALOG[b.kind].vp for b in p.buildings),
            large_bonus=large_building_bonus(p),
            buildings=len(p.buildings),
            occupied_buildings=sum(b.occupied for b in p.buildings),
            city_spaces=p.city_spaces_used,
            island_spaces=p.island_spaces_used,
            colonists=p.total_colonists,
            san_juan=p.san_juan_colonists,
            **counters[p.seat],
        )
        metrics["score"] = metrics["vp"] + metrics["building_points"] + metrics["large_bonus"]
        players.append(
            dict(
                seat=p.seat,
                metrics=metrics,
                goods={g.value: n for g, n in p.goods.items()},
                buildings=[dict(kind=b.kind.value, colonists=b.colonists) for b in p.buildings],
                plantations=[dict(kind=b.kind.value, colonists=b.colonists) for b in p.plantations],
                quarries=[b.colonists for b in p.quarries],
            )
        )
    return dict(
        action_offset=action_offset,
        completed_round=completed_round,
        terminal=state.game_over,
        players=players,
    )


def validate_terminal(state: Any, game: Any) -> Any:
    if not state.game_over or state_hash(state) != game["state_hash"]:
        raise ValueError("terminal hash mismatch")
    scores = final_scores(state.players)
    groups = ranking_groups(state.players, scores)
    seat = game["spec"]["seat"]
    pos = next(i for i, g in enumerate(groups) if seat in g)
    rank = 1 + sum(len(g) for g in groups[:pos])
    win = 1 / len(groups[0]) if pos == 0 else 0
    if (
        {str(k): v for k, v in scores.items()} != game["scores"]
        or groups != game["ranking_groups"]
        or rank != game["rank"]
        or win != game["win"]
        or abs(float(reward(groups, seat)) - game["terminal_rank"]) > 1e-12
    ):
        raise ValueError("terminal score/rank/win/reward mismatch")
    own = scores[seat]
    other = [v for k, v in scores.items() if k != seat]
    return dict(
        rank=rank,
        win=win,
        score=own,
        reward=float(reward(groups, seat)),
        margin_best=own - max(other),
        margin_lowest=own - min(other),
        tie_resources=[p.doubloons + p.total_goods for p in state.players],
        ranking_groups=groups,
        state_hash=game["state_hash"],
    )


def replay(game: Any, root: Any | None, role: int | None, check: Any) -> Any:
    actions = game["actions"]
    prefix = root["snapshot"]["actions"] if root else []
    offset = len(prefix)
    if root:
        if actions[:offset] != prefix:
            raise ValueError("root action prefix mismatch")
        if role is not None:
            expected = dict(action_type="choose_role", role=list(Role)[role].value)
            if len(actions) <= offset or actions[offset] != expected:
                raise ValueError("wrong first intervention role")
    state = new_game(seed=game["spec"]["seed"])
    counts = counters_new()
    rounds: list[Any] = []
    boundaries: dict[str, Any] = {}
    root_round: int | None = None
    root_snapshot = None
    phase_done = False
    for j, raw in enumerate(actions):
        if j % 32 == 0:
            check()
        if root and j == offset:
            if (
                state.pending_decision is None
                or state.pending_decision.kind.value != "choose_role"
                or state.pending_decision.actor != root["seat"]
                or sorted(r.value for r in state.available_roles)
                != sorted(list(Role)[a].value for a in root["legal"])
            ):
                raise ValueError("root role domain mismatch")
            root_round = state.round_index
            root_snapshot = economic(state, counts, j, root_round - 1)
        old_round = state.round_index
        tr = apply_action(state, action_from_dict(raw))
        if j >= offset:
            add_events(counts, tr.events)
        if root_round is not None and not phase_done and state.current_role is None:
            boundaries["phase_end"] = economic(state, counts, j + 1, old_round)
            phase_done = True
        if state.round_index != old_round or state.game_over:
            snap = economic(state, counts, j + 1, old_round)
            rounds.append(snap)
            if root_round is not None:
                if old_round == root_round:
                    boundaries["round_end"] = snap
                if old_round == root_round + 1:
                    boundaries["next_round_end"] = snap
    end = validate_terminal(state, game)
    final = economic(state, counts, len(actions), state.round_index)
    boundaries["terminal"] = final
    if root and (root_snapshot is None or not phase_done):
        raise ValueError("root/phase boundary missing")
    for key in ("phase_end", "round_end", "next_round_end"):
        boundaries.setdefault(key, None)
    return dict(
        terminal=end,
        root_round=root_round,
        root=root_snapshot,
        boundaries=boundaries,
        rounds=rounds,
    )
