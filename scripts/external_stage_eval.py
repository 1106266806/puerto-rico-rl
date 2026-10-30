"""Single-target 2x2 adaptation by search-budget full-game comparison."""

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
from scripts.external_stage_policy import StageTimedPolicy


def task(index: int, engineering: bool = False) -> dict[str, Any]:
    """Two seed blocks, single-policy replacement, complete 2x2 factorial cells."""
    if index in (16, 17):
        result = task(5 if index == 16 else 14, engineering)
        return {**result, "index": index, "target_depth": 100, "supplemental": True}
    if index not in range(16):
        raise ValueError("index outside fixed 18-game population")
    block, cell = divmod(index, 4)
    replicate, algorithm_index = divmod(block, 2)
    cells = [(False, 0.3), (True, 1.2), (False, 1.2), (True, 0.3)]
    if replicate:
        cells.reverse()
    repaired, seconds = cells[cell]
    order = LABELS[-replicate:] + LABELS[:-replicate] if replicate else LABELS
    return {
        "index": index,
        "seed": (9600300 if engineering else 9500300) + replicate,
        "target": LABELS[2 + algorithm_index],
        "repaired": repaired,
        "seconds": seconds,
        "order": order,
        "engineering": engineering,
        "target_depth": 40,
        "supplemental": False,
    }


def play(
    config: dict[str, Any], index: int, cutoff: float, engineering: bool = False
) -> dict[str, Any]:
    lease = Deadline(cutoff, 420)
    for path, fingerprint in config["assets"].items():
        checked(Path(path), fingerprint)
    for relative, fingerprint in config["source_files"].items():
        checked(Path(config["repository"]) / relative, fingerprint)
    specification = task(index, engineering)
    seed = specification["seed"]
    order = specification["order"]
    sys.path.insert(0, config["jpype_path"])
    policies: dict[str, Any] = {
        LABELS[0]: load_f21(config),
        LABELS[1]: EvolverPolicy(Path(config["evolver_build"]), seed % 2**24, row=6),
        LABELS[2]: StageTimedPolicy(
            {
                **config,
                "search_depth": specification["target_depth"]
                if specification["target"] == LABELS[2]
                else 40,
            },
            "competition",
            specification["repaired"] if specification["target"] == LABELS[2] else False,
            seed + 1,
            specification["seconds"] if specification["target"] == LABELS[2] else 0.3,
        ),
        LABELS[3]: StageTimedPolicy(
            {
                **config,
                "search_depth": specification["target_depth"]
                if specification["target"] == LABELS[3]
                else 40,
            },
            "tag",
            specification["repaired"] if specification["target"] == LABELS[3] else False,
            seed + 2,
            specification["seconds"] if specification["target"] == LABELS[3] else 0.3,
        ),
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
        **specification,
        "seed": seed,
        "order": order,
        "scores": env.final_scores,
        "ranking_groups": env.ranking_groups,
        "rounds": env.state.round_index,
        "decision_counts": counts,
        "decision_seconds": timings,
        "search_records": {
            k: v.records for k, v in policies.items() if isinstance(v, StageTimedPolicy)
        },
        "search_calls": {
            k: v.search_calls for k, v in policies.items() if isinstance(v, StageTimedPolicy)
        },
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
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--engineering", action="store_true")
    parser.add_argument("--cutoff", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = play(config, args.index, args.cutoff, args.engineering)
    publish(args.output, result)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("actions", "search_records", "search_calls")
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
