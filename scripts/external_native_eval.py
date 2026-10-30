"""Paired complete games at equal semantic-decision time allowances."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, checked, publish

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.core.visibility import rules_visible_observation
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.evolver_port.adapter import EvolverPolicy
from scripts.external_mixed_eval import LABELS, load_f21
from scripts.external_search_bridge import advance
from scripts.external_timed_policy import TimedPolicy


def play(
    config: dict[str, Any], pair: int, native: bool, cutoff: float, engineering: bool = False
) -> dict[str, Any]:
    lease = Deadline(cutoff, 600)
    for path, fingerprint in config["assets"].items():
        checked(Path(path), fingerprint)
    for relative, fingerprint in config["source_files"].items():
        checked(Path(config["repository"]) / relative, fingerprint)
    seed = (9300300 if engineering else 9400300) + pair // 4
    rotation = pair % 4
    order = LABELS[-rotation:] + LABELS[:-rotation] if rotation else LABELS
    sys.path.insert(0, config["jpype_path"])
    policies: dict[str, Any] = {
        LABELS[0]: load_f21(config),
        LABELS[1]: EvolverPolicy(Path(config["evolver_build"]), seed % 2**24, row=6),
        LABELS[2]: TimedPolicy(config, "competition", native, seed + pair, config["seconds"]),
        LABELS[3]: TimedPolicy(config, "tag", native, seed + pair + 1, config["seconds"]),
    }
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    started = time.perf_counter()
    counts = dict.fromkeys(LABELS, 0)
    timings = dict.fromkeys(LABELS, 0.0)
    for _ in range(10000):
        lease.check()
        if env.done:
            break
        assert env.state is not None and env.state.pending_decision is not None
        seat = env.agent_selection
        label = order[seat]
        policy = policies[label]
        mask = env.action_mask()
        decision = env.state.pending_decision
        if decision.kind == DecisionKind.CHOOSE_ROLE:
            policies[LABELS[1]].observe_role_boundary(
                rules_visible_observation(env.state, seat), seat
            )
        before = time.perf_counter()
        if isinstance(policy, PPOModelPolicy):
            action = policy.act(env.observe(seat), decision, mask)
        elif isinstance(policy, EvolverPolicy):
            action = policy.act(rules_visible_observation(env.state, seat), decision, mask)
        else:
            action = policy.act(env)
        timings[label] += time.perf_counter() - before
        counts[label] += 1
        lease.check()
        advance(env, action)
    if not env.done:
        raise RuntimeError("game did not complete")
    assert env.state is not None
    replay = new_game(seed=seed)
    for semantic in env.state.semantic_actions:
        lease.check()
        apply_action(replay, semantic)
    assert state_hash(replay) == state_hash(env.state)
    env.state.validate_basic_invariants()
    return {
        "pair": pair,
        "native": native,
        "engineering": engineering,
        "seed": seed,
        "order": order,
        "scores": env.final_scores,
        "ranking_groups": env.ranking_groups,
        "rounds": env.state.round_index,
        "decision_counts": counts,
        "decision_seconds": timings,
        "search_records": {k: v.records for k, v in policies.items() if isinstance(v, TimedPolicy)},
        "elapsed_seconds": time.perf_counter() - started,
        "actions": [action_to_dict(a) for a in env.state.semantic_actions],
        "replay_verified": True,
        "state_hash": state_hash(env.state),
        "config_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        "training_pool_admitted": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--pair", type=int, required=True)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--engineering", action="store_true")
    parser.add_argument("--cutoff", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = play(config, args.pair, args.native, args.cutoff, args.engineering)
    publish(args.output, result)
    print(
        json.dumps({k: v for k, v in result.items() if k not in ("actions", "search_records")}),
        flush=True,
    )


if __name__ == "__main__":
    main()
