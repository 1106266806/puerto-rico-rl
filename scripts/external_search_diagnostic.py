"""Isolated native-style forced-action compression; old screening stays unchanged."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_search_bridge import (
    ForwardModel,
    determinize,
    load_competition_agent,
)
from scripts.external_tag_bridge import TagCallbacks, TagPolicy


class CompressedModel(ForwardModel):
    """Same authoritative actions; unique continuations do not consume a search ply."""

    def clone(self) -> CompressedModel:
        return CompressedModel(super().clone().env)

    def step(self, action_id: int) -> None:
        super().step(action_id)
        for _ in range(10000):
            if self.is_terminal():
                return
            legal = self.legal_actions()
            if len(legal) != 1:
                return
            super().step(legal[0])
        raise RuntimeError("forced continuation exceeded bound")


def probe(config: dict[str, Any], replay_path: Path, output: Path, cutoff: float) -> None:
    """Diagnostic paired positions, never scored as new competitive games."""
    replay = json.loads(replay_path.read_text(encoding="utf-8"))
    env = PuertoRicoEnv()
    env.reset(seed=replay["seed"])
    agent_type = load_competition_agent(Path(config["competition_source"]))
    sys.path.insert(0, config["jpype_path"])
    tag = TagPolicy(Path(config["jar"]), Path(config["classes"]), Path(config["jvm"]), 1)
    rows: list[dict[str, Any]] = []
    sampled = set()
    for index, payload in enumerate(replay["actions"]):
        assert env.state is not None and env.state.pending_decision is not None
        decision = env.state.pending_decision
        # Start-of-decision micro state is initialized by action_mask.
        mask = env.action_mask()
        key = (decision.kind.value, min(env.state.round_index // 5, 3))
        if key not in sampled and sum(mask) > 1 and len(rows) < 24:
            sampled.add(key)
            row: dict[str, Any] = {
                "action_index": index,
                "kind": decision.kind.value,
                "round": env.state.round_index,
                "legal": sum(mask),
            }
            for label, model_type, iterations in (
                ("baseline60", ForwardModel, 60),
                ("compressed60", CompressedModel, 60),
                ("compressed240", CompressedModel, 240),
            ):
                if time.time() >= cutoff:
                    raise TimeoutError("diagnostic cutoff")
                model = model_type(determinize(env, 81000 + index))
                agent = agent_type(
                    num_simulations=iterations, max_rollout_depth=40, seed=71000 + index
                )
                agent.on_game_start(model)
                start = time.perf_counter()
                chosen = int(agent.act(np.empty(0), np.asarray(mask)))
                if not mask[chosen]:
                    raise ValueError("illegal diagnostic choice")
                row[label] = {"action": chosen, "seconds": time.perf_counter() - start}
            for label, model_type, depth in (
                ("tag_baseline60", ForwardModel, 40),
                ("tag_compressed60", CompressedModel, 40),
                ("tag_compressed_depth100", CompressedModel, 100),
            ):
                if time.time() >= cutoff:
                    raise TimeoutError("diagnostic cutoff")
                callbacks = TagCallbacks(determinize(env, 81000 + index))
                callbacks.models[0] = model_type(callbacks.models[0].env)
                proxy = tag.proxy("SharedCoreBridge$Callbacks", inst=callbacks)
                start = time.perf_counter()
                try:
                    chosen = int(tag.bridge.choose(proxy, 0, 71000 + index, 60, depth))
                finally:
                    callbacks.models.clear()
                if not mask[chosen]:
                    raise ValueError("illegal TAG diagnostic choice")
                row[label] = {"action": chosen, "seconds": time.perf_counter() - start}
            rows.append(row)
            print(json.dumps(row), flush=True)
        # Replay the original semantic action, not any diagnostic suggestion.
        from puerto_rico.core.engine import apply_action

        apply_action(env.state, action_from_dict(payload))
        env._micro = None
        env.terminated = env.state.game_over
    assert env.state is not None
    if state_hash(env.state) != replay["state_hash"]:
        raise ValueError("diagnostic replay changed")
    with output.open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "scope": "paired_position_diagnostic_not_strength_test",
                "rows": rows,
                "replay_verified": True,
                "source_replay": str(replay_path),
            },
            stream,
            indent=2,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("replay", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cutoff", type=float, required=True)
    args = parser.parse_args()
    probe(json.loads(args.config.read_text()), args.replay, args.output, args.cutoff)


if __name__ == "__main__":
    main()
