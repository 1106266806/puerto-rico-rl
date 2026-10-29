"""Bounded standalone smoke; upstream engine only, never a training admission."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mcts", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.source.resolve()))
    import numpy as np
    from agents import (
        ActionValueAgent,
        FactoryAgent,
        MctsAgent,
        ShippingRushAgent,
        TradeBuildingAgent,
    )
    from puerto_rico.records import build_record, replays_exactly

    from puerto_rico import ForwardModel, flatten_observation, make_env

    seed = 20261030
    env = make_env(seed=seed, num_players=4)
    game = env.unwrapped.game
    assert [p.doubloons for p in game.players] == [3] * 4
    assert [s.capacity for s in game.cargo_ships] == [5, 6, 7]
    assert game.vp_chips == 100
    agents = [ActionValueAgent(), ShippingRushAgent(), TradeBuildingAgent(), FactoryAgent()]
    if args.mcts:
        agents[0] = MctsAgent(num_simulations=12, max_rollout_depth=20, seed=seed)
    for agent in agents:
        agent.on_game_start(ForwardModel(env))
    actions, times = [], []
    start = time.monotonic()
    while env.agents:
        if len(actions) >= 4000 or time.monotonic() - start > 120:
            raise RuntimeError("Smoke budget exceeded; not a completed game")
        name = env.agent_selection
        if env.terminations.get(name, False) or env.truncations.get(name, False):
            env.step(None)
            continue
        seat = env.unwrapped.agent_name_mapping[name]
        raw = env.observe(name)
        obs = flatten_observation(raw["observation"])
        mask = np.asarray(raw["action_mask"], dtype=np.int8)
        tick = time.perf_counter()
        action = int(agents[seat].act(obs, mask))
        times.append(time.perf_counter() - tick)
        if not 0 <= action < len(mask) or mask[action] != 1:
            raise ValueError(f"Illegal action from {agents[seat].name}: {action}")
        env.step(action)
        actions.append((seat, action))
    record = build_record(env, seed, actions, player_types=[a.name for a in agents])
    assert replays_exactly(record)
    result = {
        "status": "PASS",
        "scope": "upstream_engine_smoke_only",
        "players": 4,
        "initial_money": [3] * 4,
        "agents": [a.name for a in agents],
        "steps": len(actions),
        "elapsed_seconds": time.monotonic() - start,
        "max_action_seconds": max(times),
        "p95_action_seconds": float(np.quantile(times, 0.95)),
        "replay_exact": True,
        "scores": game.get_scores(),
        "record": record,
        "training_pool_admitted": False,
    }
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "record"}))


if __name__ == "__main__":
    main()
