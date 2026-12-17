"""Frozen inference and separate semantic replay. All observations are actor-local."""

from __future__ import annotations

import hashlib
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import r40_game as rg
from members_ops import DIRS, encode, guard, require

bundle: Any = None
load_seconds = 0.0


def init() -> None:
    global bundle, load_seconds
    start = time.perf_counter()
    folder = DIRS[1] / "cold"
    sys.path.insert(0, str(folder))
    rg.init()
    import night_ensemble as ne

    for name in ["night_ensemble", "sprint_features", "sprint_inference", "full_evolver_policy"]:
        require(Path(str(sys.modules[name].__file__)).samefile(folder / (name + ".py")), name)
    bundle = ne.NightEnsemble(folder)
    load_seconds = time.perf_counter() - start


def indices(arm: str) -> list:
    return [0, 1, 2] if arm == "N" else [int(i) - 1 for i in arm[1:]]


def reference(env: Any, arm: str) -> int:
    if arm == "N":
        return bundle.act_env(env)
    if arm.startswith("L"):
        return bundle.members[indices(arm)[0]].act_env(env)
    mask = env.action_mask()
    parts = [bundle.members[i].probabilities(env.state, env._micro, mask) for i in indices(arm)]
    return max(parts[0], key=lambda i: (parts[0][i] + parts[1][i]) / 2)


def choose(env: Any, arm: str, probe: bool) -> tuple:
    global load_seconds
    from visible_encoder import encode as features
    from visible_encoder import legal_ids

    import sprint_features
    from members_pool import conn

    def inputs(st: Any, micro: Any, mask: tuple) -> tuple:
        return sprint_features.augment(st, micro, mask, ids, features(st, micro, mask, ids))

    start = time.perf_counter_ns()
    mask = env.action_mask(env.agent_selection)
    ids = legal_ids(mask)
    if len(ids) == 1:
        return ids[0], None
    data = inputs(env.state, env._micro, mask)
    conn.send((arm, ids, data))
    require(conn.poll(60), "inference timeout")
    pick, choices, load_seconds = conn.recv()
    ns = time.perf_counter_ns() - start
    h = hashlib.sha256(encode(ids))
    for x in data:
        h.update(x.tobytes())
    if probe:
        from copy import deepcopy

        st = deepcopy(env.state)
        st.plantation_deck.reverse()
        for p in st.players:
            if p.seat != env.agent_selection:
                p.secret_vp += 51
        require(
            all((x == y).all() for x, y in zip(data, inputs(st, env._micro, mask), strict=True)),
            "hidden input",
        )
    return pick, [
        env.state.pending_decision.kind.value,
        env._micro is not None,
        choices,
        pick,
        ns,
        h.hexdigest(),
    ]


def table(p: dict) -> tuple:
    from n09_random_evolver_audit import strategy
    from puerto_rico.core.replay import action_to_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    seat = p["seat"]
    others = tuple(i for i in range(4) if i != seat)
    pool, rows, seeds = rg.opponents(p, others)
    for j in others:
        require(rows[str(j)] == (6 if p["lineup"] else strategy(p["namespace"], j)), "row")

    class Env(PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    class Live:
        def __init__(self) -> None:
            self.env = Env()
            self.env.reset(seed=p["seed"])
            self.actions: list = []
            self.prefix = hashlib.sha256()
            self.micro_actions = self.expert_actions = 0
            self.advance()

        def step(self, move: int) -> None:
            require(self.env.action_mask()[move] and self.micro_actions < 10000, "illegal")
            self.prefix.update(move.to_bytes(8, "little"))
            info = self.env.step(move)[-1]
            self.micro_actions += 1
            if not info["micro_step"]:
                self.actions.append(action_to_dict(self.env._last_action))

        def result(self) -> dict:
            require(self.env.terminated and not self.env.truncated, "terminal")
            groups = self.env.ranking_groups
            j = next(i for i, g in enumerate(groups) if seat in g)
            return dict(
                spec=p,
                actions=self.actions,
                state_hash=state_hash(self.env.state),
                scores=self.env.final_scores,
                ranking_groups=groups,
                rank=1 + sum(map(len, groups[:j])),
                win=1 / len(groups[0]) if j == 0 else 0,
                micro_actions=self.micro_actions,
                expert_actions=self.expert_actions,
            )

        def advance(self) -> None:
            while not self.env.done:
                a = pool.apply(rg.ui.make_frame(self.env, others))
                if self.env.agent_selection == seat:
                    require(a is None, "actor")
                    return
                require(a is not None, "missing")
                self.step(a)
                self.expert_actions += 1

    return Live(), rows, seeds


def audit(g: dict) -> dict:
    from puerto_rico.core.actions import ChooseRole
    from puerto_rico.core.catalog import BUILDING_CATALOG
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.events import GoodsShipped
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.core.scoring import large_building_bonus
    from r40_stats import units

    p = g["spec"]
    seat = p["seat"]
    st = new_game(seed=p["seed"])
    me = st.players[seat]
    c: Counter = Counter()
    for raw in g["actions"]:
        a = action_from_dict(raw)
        if st.current_actor == seat and isinstance(a, ChooseRole) and a.role.value == "captain":
            c["captain"] += 1
        start = len(st.events)
        apply_action(st, a)
        for event in st.events[start:]:
            if isinstance(event, GoodsShipped) and event.player == seat:
                c["ships"] += 1
                c["shipping"] += event.victory_points
                c["harbor_bonus"] += int(
                    any(b.kind.value == "harbor" and b.occupied for b in me.buildings)
                )
    groups = st.ranking_groups
    rank = 1
    for group in groups:
        if seat in group:
            break
        rank += len(group)
    require(
        st.game_over
        and state_hash(st) == g["state_hash"]
        and groups == g["ranking_groups"]
        and st.final_scores == {int(k): v for k, v in g["scores"].items()}
        and rank == g["rank"]
        and c["shipping"] == me.secret_vp,
        "replay",
    )
    own = st.final_scores[seat]
    rivals = [v for k, v in st.final_scores.items() if k != seat]
    builds = [b.kind.value for b in me.buildings]
    face = sum(BUILDING_CATALOG[b.kind].vp for b in me.buildings)
    large = large_building_bonus(me)
    require(own == face + large + c["shipping"] and units(g) == g["win"] * 12, "score")
    return dict(
        units=units(g),
        solo=int(units(g) == 12),
        rank=rank,
        last=int(seat in groups[-1]),
        score=own,
        margin=own - sum(rivals) / 3,
        best_gap=own - max(rivals),
        harbor=int("harbor" in builds),
        early=int("harbor" in builds[:4]),
        face=face,
        large=large,
        relative=(seat - st.initial_governor) % 4,
        **{k: c[k] for k in ("captain", "ships", "shipping", "harbor_bonus")},
    )


def run(arg: tuple) -> dict:

    p, arm, probe = arg
    guard()
    start = time.perf_counter()
    lane, rows, seeds = table(p)
    env = lane.env
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "schema",
    )
    decisions = []
    trace = []
    while not env.done:
        move, item = choose(env, arm, probe)
        if item:
            decisions.append([lane.micro_actions, *item[:-1], lane.prefix.hexdigest() + item[-1]])
        trace.append(move)
        lane.step(move)
        lane.advance()
    elapsed = time.perf_counter() - start
    g = lane.result()
    g.update(
        rows=rows,
        streams=seeds,
        arm=arm,
        trace=trace,
        choices=decisions,
        seconds=elapsed,
        load=load_seconds,
        forwards=len(decisions) * len(indices(arm)),
    )
    g["metrics"] = audit(g)
    g["replay_verified"] = True
    return g


def cold(g: dict) -> None:
    from full_evolver_policy import micro_ids
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.expert_pool_storage_v2 import PuertoRicoEnv

    p = g["spec"]
    seat = p["seat"]
    other = tuple(i for i in range(4) if i != seat)
    pool, rows, seeds = rg.opponents(p, other)
    require((rows, seeds) == (g["rows"], g["streams"]), "cold rivals")
    env = PuertoRicoEnv()
    env.reset(seed=p["seed"])
    trace = []
    for raw in g["actions"]:
        a = action_from_dict(raw)
        env.action_mask()
        for move in micro_ids(env._micro, a):
            observed = pool.apply(rg.ui.make_frame(env, other))
            if env.agent_selection == seat:
                require(observed is None and reference(env, g["arm"]) == move, "cold focal")
                trace.append(move)
            else:
                require(observed == move, "cold rival")
            env.step(move)
        require(env._last_action == a, "action")
    require(
        trace == g["trace"] and env.terminated and state_hash(env.state) == g["state_hash"],
        "cold end",
    )
