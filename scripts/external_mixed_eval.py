"""Bounded, replay-checked mixed-table evaluation; no training or promotion."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from itertools import permutations
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, checked, publish, read, sha

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.core.visibility import rules_visible_observation
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import PPOConfig, build_policy, configure_torch_threads
from scripts.evolver_port.adapter import EvolverPolicy
from scripts.external_search_bridge import CompetitionPolicy, advance
from scripts.external_tag_bridge import TagPolicy

LABELS = ("F21M_s0_u64", "Evolver_row6", "Competition_shared", "TAG_shared")


def schedule(index: int, *, engineering: bool = False) -> dict[str, Any]:
    """25 independent seeds, four cyclic rotations per seed, 100 total games."""
    if index not in range(100):
        raise ValueError("game index must be 0..99")
    block, rotation = divmod(index, 4)
    others = tuple(permutations(LABELS[1:]))[block % 6]
    base = (LABELS[0], *others)
    order = base[-rotation:] + base[:-rotation] if rotation else base
    return {
        "index": index,
        "block": block,
        "rotation": rotation,
        "seed": (9100300 if engineering else 9200300) + block,
        "order": list(order),
        "engineering": engineering,
    }


def load_f21(config: dict[str, Any]) -> PPOModelPolicy:
    """Load only the pinned s0M endpoint; optimizer is never constructed."""
    import torch

    path = checked(Path(config["checkpoint"]), config["checkpoint_sha256"])
    payload = torch.load(path, map_location="cpu", weights_only=False)
    if (payload["arm"], payload["replicate"], payload["updates"], payload["samples"]) != (
        "M",
        0,
        64,
        131072,
    ):
        raise ValueError("wrong F21M endpoint identity")
    parameters = dict(payload["config"])
    parameters["hidden_dims"] = tuple(parameters["hidden_dims"])
    parameters["eval_seeds"] = tuple(parameters["eval_seeds"])
    ppo = PPOConfig(**parameters)
    ppo.validate()
    configure_torch_threads(1)
    torch.use_deterministic_algorithms(True)
    model = build_policy(ppo).to("cpu")
    model.load_state_dict(payload["model"], strict=True)
    for tensor in model.state_dict().values():
        if not torch.isfinite(tensor).all():
            raise ValueError("nonfinite checkpoint weights")
    model.requires_grad_(False)
    return PPOModelPolicy(model, "cpu")


def play(
    config: dict[str, Any], index: int, deadline: float, *, engineering: bool = False
) -> dict[str, Any]:
    """Complete one game or raise; partial games never produce scored receipts."""
    lease = Deadline(deadline, 900)
    for path, fingerprint in config.get("assets", {}).items():
        checked(Path(path), fingerprint)
    for relative, fingerprint in config.get("source_files", {}).items():
        checked(Path(config["repository"]) / relative, fingerprint)
    task = schedule(index, engineering=engineering)
    sys.path.insert(0, config["jpype_path"])
    started = time.perf_counter()
    env = PuertoRicoEnv()
    env.reset(seed=task["seed"])
    seed = task["seed"] * 100 + index
    policies: dict[str, Any] = {
        LABELS[0]: load_f21(config),
        LABELS[1]: EvolverPolicy(Path(config["evolver_build"]), seed % (2**24), row=6),
        LABELS[2]: CompetitionPolicy(
            Path(config["competition_source"]), seed + 1, config["iterations"], config["depth"]
        ),
        LABELS[3]: TagPolicy(
            Path(config["jar"]),
            Path(config["classes"]),
            Path(config["jvm"]),
            seed + 2,
            config["iterations"],
            config["depth"],
        ),
    }
    timings = {label: 0.0 for label in LABELS}
    counts = {label: 0 for label in LABELS}
    steps = 0
    while not env.done:
        lease.check()
        if steps >= 10000:
            raise RuntimeError("game exceeded decision limit")
        assert env.state is not None and env.state.pending_decision is not None
        seat = env.agent_selection
        label = task["order"][seat]
        policy = policies[label]
        mask = env.action_mask()
        decision = env.state.pending_decision
        if decision.kind == DecisionKind.CHOOSE_ROLE:
            evolver = policies[LABELS[1]]
            evolver.observe_role_boundary(rules_visible_observation(env.state, seat), seat)
        before = time.perf_counter()
        if isinstance(policy, PPOModelPolicy):
            action_id = policy.act(env.observe(seat), decision, mask)
        elif isinstance(policy, EvolverPolicy):
            action_id = policy.act(rules_visible_observation(env.state, seat), decision, mask)
        else:
            action_id = policy.act(env)
        timings[label] += time.perf_counter() - before
        counts[label] += 1
        lease.check()
        advance(env, action_id)
        steps += 1
    lease.check()
    assert env.state is not None
    replay = new_game(config=env.config, seed=task["seed"])
    for action in env.state.semantic_actions:
        lease.check()
        apply_action(replay, action)
    if state_hash(replay) != state_hash(env.state):
        raise RuntimeError("semantic replay differs")
    env.state.validate_basic_invariants()
    return {
        **task,
        "config_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        "scores": env.final_scores,
        "ranking_groups": env.ranking_groups,
        "steps": steps,
        "rounds": env.state.round_index,
        "decision_seconds": timings,
        "decision_counts": counts,
        "elapsed_seconds": time.perf_counter() - started,
        "state_hash": state_hash(env.state),
        "replay_verified": True,
        "actions": [action_to_dict(action) for action in env.state.semantic_actions],
        "training_pool_admitted": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--engineering", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = play(read(args.config), args.index, args.deadline, engineering=args.engineering)
    publish(args.output, result)
    print(json.dumps({k: v for k, v in result.items() if k != "actions"}), flush=True)
    print("receipt_sha256=" + sha(args.output), flush=True)


if __name__ == "__main__":
    main()
