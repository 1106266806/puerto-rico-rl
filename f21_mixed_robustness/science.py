"""Frozen inference only; no optimizer construction or training dispatch."""

from __future__ import annotations

import hashlib
import time
import uuid
from pathlib import Path
from typing import Any

import torch
from experiment_ops.core import Deadline, Refused, checked, publish, sha
from f21_lr_retention.guard import ready
from ops_reliability.training import config_from, finite

from f21_mixed_robustness import storage
from f21_mixed_robustness.protocol import MODELS, game_seed, order, random_seed
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import build_policy, configure_torch_threads


def weight_hash(model: Any) -> str:
    h = hashlib.sha256()
    for key, tensor in sorted(model.state_dict().items()):
        h.update(key.encode())
        h.update(str((tensor.dtype, tuple(tensor.shape))).encode())
        h.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def policy(m: dict[str, Any], name: str, *, input_root: Path | None = None) -> PPOModelPolicy:
    from experiment_ops.core import read

    if name not in MODELS:
        raise Refused("unregistered model")
    configure_torch_threads(1)
    torch.use_deterministic_algorithms(True)
    root = input_root or Path(m["primary"]) / "inputs"
    path = checked(root / (name + ".pt"), m["inputs"][name + ".pt"])
    payload = torch.load(path, map_location="cpu", weights_only=False)
    original = config_from(read(checked(root / "ppo_config.json", m["inputs"]["ppo_config.json"])))
    if name == "F21":
        from puerto_rico.rl.action_codec import ActionCodec
        from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
        from puerto_rico.rl.ppo import PPO_SCHEMA_VERSION

        expected = {
            "ppo_schema_version": PPO_SCHEMA_VERSION,
            "action_schema_version": ActionCodec.schema_version,
            "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
            "ruleset_version": "basic-4p-v1",
        }
        if (
            any(payload.get(k) != v for k, v in expected.items())
            or config_from(payload["config"]).to_dict() != original.to_dict()
        ):
            raise Refused("original F21 schema/rules/config differs")
        weights = payload["model_state"]
        finite(payload["optimizer_state"])
    else:
        source = m["asset_sources"][name]
        if (
            payload["binding"],
            payload["updates"],
            payload["samples"],
            payload["arm"],
            payload["replicate"],
        ) != (source["binding"], 512, 1048576, name[2], int(name[1])):
            raise Refused("fixed endpoint identity/cursor differs")
        config = config_from(payload["config"])
        a, b = config.to_dict(), original.to_dict()
        if {k: v for k, v in a.items() if k not in ("seed", "learning_rate")} != {
            k: v for k, v in b.items() if k not in ("seed", "learning_rate")
        }:
            raise Refused("endpoint model/config schema differs")
        weights = payload["model"]
        finite(payload["optimizer"])
    finite(weights)
    model = build_policy(original).to("cpu")
    model.load_state_dict(weights, strict=True)
    model.requires_grad_(False)
    model.eval()
    ready()
    return PPOModelPolicy(model, "cpu")


def opponents(
    split: str, table: str, index: int, seat: int
) -> tuple[list[Any], list[dict[str, Any]]]:
    bots, identities = [], []
    for slot, label in enumerate(order(table, index)):
        seed = random_seed(split, table, index, seat, slot) if label == "Random" else None
        bot = (
            RandomBot(seed)
            if label == "Random"
            else StrategicHeuristicBot()
            if label == "Strategic"
            else expert_bot_for_label(label)
        )
        bots.append(bot)
        identities.append(
            {
                "label": label,
                "class": type(bot).__name__,
                "slot": slot,
                "seat": (seat + slot + 1) % 4,
                "rng_seed": str(seed) if seed else None,
            }
        )
    return bots, identities


def play(
    m: dict[str, Any],
    focal: PPOModelPolicy,
    split: str,
    name: str,
    table: str,
    index: int,
    lease: Deadline,
) -> list[dict[str, Any]]:
    from puerto_rico.rl.env import PuertoRicoEnv

    result = []
    for seat in range(4):
        env = PuertoRicoEnv()
        seed = game_seed(split, index)
        env.reset(seed=seed)
        bots, identities = opponents(split, table, index, seat)
        policies = {seat: focal, **{(seat + k) % 4: bot for k, bot in enumerate(bots, 1)}}
        actions: list[list[int]] = []
        while not env.done:
            lease.check()
            actor = env.agent_selection
            observation = env.observe(actor)
            if env.state is None or env.state.pending_decision is None:
                raise Refused("missing decision")
            mask = env.action_mask(actor)
            action = policies[actor].act(observation, env.state.pending_decision, mask)
            if not 0 <= action < len(mask) or not mask[action] or len(actions) >= 100000:
                raise Refused("illegal/unbounded action")
            actions.append([actor, action])
            env.step(action)
        rank = 1
        for group in env.ranking_groups:
            if seat in group:
                break
            rank += len(group)
        if env.state is None:
            raise Refused("missing terminal state")
        result.append(
            {
                "model": name,
                "table": table,
                "split": split,
                "seed_index": index,
                "seed": seed,
                "seat": seat,
                "rank": rank,
                "joint_first": int(seat in env.ranking_groups[0]),
                "score_margin": env.final_scores[seat] - max(env.final_scores.values()),
                "scores": {str(k): v for k, v in env.final_scores.items()},
                "state_hash": state_hash(env.state),
                "actions": actions,
                "opponents": identities,
            }
        )
    return result


def evaluate(
    m: dict[str, Any], split: str, name: str, table: str, index: int, *, fail_at: str = ""
) -> dict[str, Any]:
    target = storage.directory(m, split, name, table, index)
    if (target / "receipt.json").exists():
        storage.verify(m, target)
        return {"status": "INHERITED", "receipt_sha256": sha(target / "receipt.json")}
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    focal = policy(m, name)
    before = weight_hash(focal.model)
    started = time.time()
    data = play(m, focal, split, name, table, index, lease)
    if weight_hash(focal.model) != before or any(p.requires_grad for p in focal.model.parameters()):
        raise Refused("inference changed weights/gradient eligibility")
    attempt = target / "attempts" / uuid.uuid4().hex
    publish(
        attempt / "games.json",
        {
            "rows": data,
            "weights_sha256": before,
            "elapsed_seconds": time.time() - started,
            "optimizer_steps": 0,
        },
    )
    relative = (attempt / "games.json").relative_to(target).as_posix()
    if fail_at == "before_commit":
        raise Refused("qualification planned before-commit interruption")
    storage.commit(
        m,
        target,
        {relative: attempt / "games.json"},
        {
            "split": split,
            "model": name,
            "table": table,
            "seed_index": index,
            "games": 4,
            "data_file": relative,
        },
        lease,
    )
    if fail_at == "after_commit":
        raise Refused("qualification planned after-commit interruption")
    return {
        "status": "COMMITTED",
        "games": 4,
        "weights_sha256": before,
        "receipt_sha256": sha(target / "receipt.json"),
    }
