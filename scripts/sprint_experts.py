"""CPU-only four-Evolver tables with the verified battle UI decision adapter."""

from __future__ import annotations

import gc
import os
import sys
import time
from pathlib import Path
from typing import Any

import n09_random_evolver as pilot
from n09_random_evolver import ROOT, UX, UX_COMMIT, require
from n09_random_evolver_audit import ROOTS, strategy

SEATS = (0, 1, 2, 3)
ASSETS = UX / "runs/battle_evolver/package/assets"
_digest: str | None = None


def init() -> str:
    """Pin the UI, native workbook adapter and local environment once per process."""
    global _digest
    os.environ.update(
        CUDA_VISIBLE_DEVICES="",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
    )
    sys.path.insert(0, str(ROOT / "src"))
    import puerto_rico.server as srv
    from puerto_rico.rl import env

    require(Path(env.__file__).resolve().is_relative_to(ROOT / "src"), "environment path")
    server = "src/puerto_rico/server"
    files = [server + "/battle_evolver_" + m + ".py" for m in ("assets", "policy")]
    require(pilot.source(UX, files) == UX_COMMIT, "battle adapter identity")
    if str(UX / server) not in srv.__path__:
        srv.__path__.append(str(UX / server))
    from puerto_rico.server import battle_evolver_assets as loader
    from puerto_rico.server import battle_evolver_policy as ui

    require(all(Path(m.__file__).parent == UX / server for m in (loader, ui)), "UI path")
    digest = loader.verify_evolver_assets(ASSETS)
    prior = pilot.receipt(ROOTS, "manifest")
    require(prior["ui"] == UX_COMMIT and prior["assets"] == digest, "Evolver identity")
    _digest = digest
    return digest


def play(plan: dict) -> dict:
    """Run one new four-seat table and verify all semantic actions against the engine."""
    require(_digest is not None, "call init() before play()")
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv
    from puerto_rico.server import battle_evolver_policy as ui

    class Table(PuertoRicoEnv):
        def _metadata(self) -> dict[str, Any]:
            # Only the final state hash is used. Avoid hashing growing logs on every step.
            return {}

    seat = plan["seat"]
    require(seat in SEATS, "seat")
    env = Table()
    env.reset(seed=plan["seed"])
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "environment identity",
    )
    end = time.monotonic() + 240
    # Workbook bridges close over native methods. Collect their cycles between
    # games instead of scanning every cell repeatedly during initialization.
    enabled = gc.isenabled()
    gc.disable()
    try:
        pool = ui.EvolverPolicyState(ASSETS, SEATS, plan["namespace"])
        actions = []
        steps = 0
        while not env.done:
            require(steps < 10000 and time.monotonic() < end, "game safety limit")
            action_id = pool.apply(ui.make_frame(env, SEATS))
            require(action_id is not None, "missing expert decision")
            *_, info = env.step(action_id)
            steps += 1
            if not info["micro_step"]:
                actions.append(action_to_dict(env._last_action))
        del pool
    finally:
        if enabled:
            gc.enable()
        gc.collect()
    require(env.terminated and not env.truncated, "incomplete game")
    replay = new_game(seed=plan["seed"])
    for action in actions:
        apply_action(replay, action_from_dict(action))
    digest = state_hash(env.state)
    require(replay.game_over and state_hash(replay) == digest, "replay divergence")
    groups = env.ranking_groups
    index = next(i for i, group in enumerate(groups) if seat in group)
    return dict(
        spec=plan,
        actions=actions,
        state_hash=digest,
        replay_verified=True,
        scores=env.final_scores,
        ranking_groups=groups,
        rank=1 + sum(len(group) for group in groups[:index]),
        win=1 / len(groups[0]) if index == 0 else 0,
        micro_actions=steps,
        expert_actions=steps,
        rows={str(i): strategy(plan["namespace"], i) for i in SEATS},
    )
