"""Read-only match adapters for PR_MIX_1219. Never starts a training controller."""

from __future__ import annotations

import gc
import gzip
import json
import os
import random
import sys
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
os.environ.update(
    LAND_WINDOW="LAND_EXT_1218_1517_S",
    OMP_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    NUMEXPR_NUM_THREADS="1",
    CUDA_VISIBLE_DEVICES="",
    PYTHONDONTWRITEBYTECODE="1",
)
sys.path[:0] = [str(ROOT / x) for x in ("research/land_scale", "src", "scripts", ".")]
from members_native import encode as encode  # noqa: E402
from members_native import now as now  # noqa: E402
from members_native import once as once  # noqa: E402

ID = "PR_MIX_1219_V1"
FOCAL = ("N0", "A10", "B10", "C10")
OLD = ("First", "Legacy", "Strategic", "Quarry")
MAIN = ("EEE", "EER", "EEH", "ERH")
DIRECT = ("E6", "Random", "Old", "N0")
OUT = ROOT / "runs" / ID
MODELS: dict[str, Any] = {}
BOTS: dict[str, Any] = {}


def check(ok: bool, what: str) -> None:
    if not ok:
        raise ValueError(what)


def h(s: bytes) -> str:
    return sha256(s).hexdigest()


def key(*chunks: Any) -> str:
    return h("/".join(map(str, (ID, *chunks))).encode())


def plans(i: int, domain: str = "cup") -> list[dict[str, Any]]:
    """A matched set has the same initial state and policy namespaces for all cells."""
    ns = key(domain, i, "pool")
    spin = i % 4
    setup = dict(
        i=i,
        domain=domain,
        seed=int(key(domain, i, "deck")[:15], 16),
        namespace=ns,
        random_seed=int(key(domain, i, "random")[:15], 16),
    )
    old = OLD[(i + i // 4) % 4]
    other = [(spin + j) % 4 for j in (1, 2, 3)]
    random.Random(key(domain, i, "perm")).shuffle(other)
    out = []
    for group in MAIN:
        for candidate in FOCAL:
            seats = [""] * 4
            seats[spin] = candidate
            for j, b in zip(other, group, strict=True):
                seats[j] = {"R": "Random", "E": "E", "H": old}[b]
            out.append(
                dict(
                    **setup,
                    uid=f"{domain}-{i:04d}-{group}-{candidate}",
                    group=group,
                    candidate=candidate,
                    seat=spin,
                    seats=seats,
                )
            )
    # A different, independent deck for the simultaneous contest. Balance
    # all absolute seats within a block and vary relative order between blocks.
    order = list(FOCAL[1:])
    random.Random(key(domain, i // 4, "order")).shuffle(order)
    for guest in DIRECT:
        seats = [""] * 4
        for j, b in enumerate([*order, old if guest == "Old" else guest]):
            seats[(spin + j) % 4] = b
        p = dict(
            setup,
            seed=int(key(domain, i, "joint")[:15], 16),
            namespace=key(domain, i, "jointpool"),
            random_seed=int(key(domain, i, "jointR")[:15], 16),
        )
        out.append(
            dict(
                **p,
                uid=f"{domain}-{i:04d}-joint-{guest}",
                group="J" + guest,
                candidate="joint",
                seat=-1,
                seats=seats,
            )
        )
    return out


def init() -> None:
    import actor

    import land_ops as op
    import r40_game as rg
    from night_ensemble import HASHES
    from puerto_rico.bots.expert_bots import QuarryBuildingBot
    from puerto_rico.bots.heuristic_bot import HeuristicBot
    from puerto_rico.bots.random_bot import RandomBot
    from puerto_rico.bots.strategic_heuristic_bot import (
        LegacyStrategicHeuristicBot,
        StrategicHeuristicBot,
    )

    actor.init()
    op.rules()
    lock = op.read("locked.json")
    check(lock == (ROOT / "reports/evidence/land317/locked.json").read_bytes(), "lock file")
    locked = json.loads(lock)
    for j, digest in enumerate(HASHES, 1):
        check(h(op.read(f"cold/L{j}.pt")) == digest, "N0 weights")
    for label in FOCAL:
        spec = ("N0",) if label == "N0" else tuple(map(tuple, locked[label]))
        nets = actor.models(spec, actor.channel(label, False))
        check(len(nets) == 3 and all(not net.training for net in nets), label)
        MODELS[label] = nets
    BOTS.update(
        Random=RandomBot,
        First=HeuristicBot,
        Legacy=LegacyStrategicHeuristicBot,
        Strategic=StrategicHeuristicBot,
        Quarry=QuarryBuildingBot,
    )
    check(rg.experts._digest is not None, "Evolver missing")


def predict(env: Any, mem: Any, who: str, mask: tuple[bool, ...]) -> int:
    import actor
    import numpy as np
    import torch

    import full_evolver_policy as f
    from sprint_features import augment

    ids = f.legal_ids(mask)
    if len(ids) == 1:
        return int(ids[0])
    data = augment(env.state, env._micro, mask, ids, f.encode(env.state, env._micro, mask, ids))
    x = [torch.from_numpy(t[None]) for t in data]
    raw = np.zeros((14, 4), np.float32) if who in ("A10", "N0") else mem.features(who[0])
    m = None if who == "N0" else torch.from_numpy(raw[None])
    prob = actor.probs(MODELS[who], x, m, len(ids))
    return int(ids[int(prob.argmax())])


def play(p: dict[str, Any]) -> dict[str, Any]:
    import torch

    import r40_game as rg
    from land_memory import Memory, projection
    from puerto_rico.core.replay import action_to_dict
    from puerto_rico.core.scoring import large_building_bonus
    from puerto_rico.rl.expert_pool_storage_v2 import Lane, PuertoRicoEnv

    start = time.monotonic()
    roster = p["seats"]
    es = tuple(j for j, x in enumerate(roster) if x in ("E", "E6"))
    plan = dict(p, lineup=None, seat=0)
    if "E6" in roster:
        plan.update(lineup=[6] * 3, seat=(roster.index("E6") + 1) % 4)
    pool, rows, seeds = rg.opponents(plan, es)
    check(len(set(rows.values())) == len(es), "repeated Evolver row")
    bots = {
        j: BOTS[x](p["random_seed"]) if x == "Random" else BOTS[x]()
        for j, x in enumerate(roster)
        if x in BOTS
    }
    env = PuertoRicoEnv()
    obs, _ = env.reset(seed=p["seed"])
    check(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "rules",
    )
    mem = Memory(projection(env.state, 0))
    trace = []
    actions = []
    with torch.inference_mode():
        while not env.done:
            who = env.agent_selection
            m = env.action_mask()
            a = pool.apply(rg.ui.make_frame(env, es)) if es else None
            if who not in es:
                check(a is None, "unexpected Evolver decision")
                if who in bots:
                    a = bots[who].act(obs, env.state.pending_decision, m)
                else:
                    a = predict(env, mem, roster[who], m)
            check(type(a) is int and 0 <= a < len(m) and m[a], "illegal action")
            trace.append(a)
            obs, _, _, _, info = env.step(a)
            if not info["micro_step"]:
                actions.append(action_to_dict(env._last_action))
            mem.update(projection(env.state, mem.seq))
            if len(trace) % 100 == 0:
                check(len(trace) < 10000 and time.monotonic() - start < 90, "table limit")
    # Use the existing semantic replay validator for all seats and terminal hash.
    table = Lane.__new__(Lane)
    table.spec, table.env, table.seat, table.actions = plan, env, 0, actions
    table.micro_actions, table.expert_actions = len(trace), 0
    rec = table.result()
    s = env.state
    board = []
    for player in s.players:
        chips = player.secret_vp
        bonus = large_building_bonus(player)
        score = env.final_scores[player.seat]
        board.append(
            [score, chips, score - chips - bonus, bonus, player.doubloons + player.total_goods]
        )
    return dict(
        spec=p,
        rows=rows,
        streams=seeds,
        rounds=s.round_index,
        governor=s.initial_governor,
        board=board,
        groups=rec["ranking_groups"],
        terminal=rec["state_hash"],
        actions=trace,
        verified=rec["replay_verified"],
        seconds=round(time.monotonic() - start, 4),
    )


def task(p: dict[str, Any]) -> dict[str, Any]:
    gc.disable()
    try:
        row = play(p)
    finally:
        gc.enable()
        gc.collect()
    return row


def save(folder: Path, row: dict[str, Any]) -> str:
    raw = gzip.compress(encode(row), compresslevel=2, mtime=0)
    name = row["spec"]["uid"]
    path = folder / (name + ".json.gz")
    once(path, raw)
    check(json.loads(gzip.decompress(path.read_bytes())) == json.loads(encode(row)), name)
    return h(raw)
