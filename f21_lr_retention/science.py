"""Unchanged PPO update with a frozen Strategic curriculum and complete state."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import torch
from experiment_ops.core import Deadline, Refused, publish, read, sha
from ops_reliability.training import (
    collector_snapshot,
    config_from,
    decoded_state,
    finite,
    restore_collector,
)
from ops_reliability.training import (
    equal as equal,
)

from f21_lr_retention import storage
from f21_lr_retention.protocol import SCIENCE, game_seed, training_seed
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.crossplay import PPOModelPolicy
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    seed_everything,
)
from puerto_rico.rl.ppo_runner import SharedPPORollout
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state


class StrategicSeats:
    """Separate fixed policy state per seat; only the three opponent seats act."""

    def __init__(self) -> None:
        self.bots = {seat: StrategicHeuristicBot() for seat in range(4)}

    def act(self, observation: Any, decision: Any, legal_action_mask: Any) -> int:
        return self.bots[decision.actor].act(observation, decision, legal_action_mask)


class StrategicRollout(SharedPPORollout):
    """Use the original collector semantics with its three fixed opponent seats."""

    def __init__(self, model: Any, config: PPOConfig) -> None:
        super().__init__(model, config)
        for lane in self.lanes:
            lane.opponent = StrategicSeats()


def batch_hash(value: Any) -> str:
    h = hashlib.sha256()

    def add(item: Any) -> None:
        if isinstance(item, np.ndarray):
            h.update(str((item.dtype.str, item.shape)).encode())
            h.update(item.tobytes(order="C"))
        elif isinstance(item, dict):
            for key in sorted(item):
                h.update(key.encode())
                add(item[key])
        else:
            h.update(repr(item).encode())

    add(value)
    return h.hexdigest()


def runtime(
    m: dict[str, Any], arm: str, rep: int, state: dict[str, Any] | None = None
) -> tuple[Any, PPOUpdater, StrategicRollout, PPOConfig]:
    if arm not in SCIENCE["arms"] or rep not in range(3):
        raise Refused("unregistered training arm/replicate")
    configure_torch_threads(1)
    torch.use_deterministic_algorithms(True)
    inputs = Path(m["primary"]) / "inputs"
    original = config_from(read(inputs / "ppo_config.json"))
    model = build_policy(original).to("cpu")
    updater = PPOUpdater(model, original)
    load_checkpoint(inputs / "f21.pt", model, updater.optimizer, original)
    config = dataclasses.replace(
        original, seed=training_seed(m["domain"], rep), learning_rate=SCIENCE["arms"][arm]
    )
    updater.config = config
    for group in updater.optimizer.param_groups:
        group["lr"] = config.learning_rate
    seed_everything(config.seed)
    collector = StrategicRollout(model, config)
    if state is not None:
        if (state["binding"], state["arm"], state["replicate"], state["config"]) != (
            m["binding"],
            arm,
            rep,
            config.to_dict(),
        ):
            raise Refused("checkpoint execution/config identity differs")
        if state["samples"] != state["updates"] * 2048:
            raise Refused("checkpoint sample cursor differs")
        finite(state["model"])
        finite(state["optimizer"])
        model.load_state_dict(state["model"], strict=True)
        updater.optimizer.load_state_dict(state["optimizer"])
        restore_collector(collector, state["collector"])
        restore_rng_state(state["rng"])
        model.train(state["training_mode"])
        equal(
            decoded_state(
                snapshot(m, arm, rep, model, updater, collector, config, state["updates"])
            ),
            decoded_state(state),
        )
    if any(g["lr"] != SCIENCE["arms"][arm] for g in updater.optimizer.param_groups):
        raise Refused("actual Adam learning rate differs")
    if any(
        type(lane.opponent) is not StrategicSeats
        or any(type(bot) is not StrategicHeuristicBot for bot in lane.opponent.bots.values())
        for lane in collector.lanes
    ):
        raise Refused("actual curriculum is not frozen Strategic")
    from f21_lr_retention.guard import ready

    ready()
    return model, updater, collector, config


def snapshot(
    m: dict[str, Any],
    arm: str,
    rep: int,
    model: Any,
    updater: PPOUpdater,
    collector: StrategicRollout,
    config: PPOConfig,
    update: int,
) -> dict[str, Any]:
    return {
        "binding": m["binding"],
        "arm": arm,
        "replicate": rep,
        "config": config.to_dict(),
        "updates": update,
        "samples": update * 2048,
        "model": copy.deepcopy(model.state_dict()),
        "optimizer": copy.deepcopy(updater.optimizer.state_dict()),
        "rng": capture_rng_state(),
        "collector": collector_snapshot(collector),
        "training_mode": model.training,
    }


def train(
    m: dict[str, Any], label: str, arm: str, rep: int, target: int, *, fail_at: str = ""
) -> dict[str, Any]:
    maximum = 9 if m["domain"] == "qualification" else 512
    completed, checkpoint = storage.progress(m, label)
    if not completed <= target <= maximum or target - completed > 9:
        raise Refused("invalid bounded training target/cursor")
    lease = Deadline(float(m["window"]["compute_end"]) - 30, 870)
    started = time.time()
    state = torch.load(checkpoint, map_location="cpu", weights_only=False) if checkpoint else None
    model, updater, collector, config = runtime(m, arm, rep, state)
    last = None
    # A checkpoint is under updates/uNNNN/attempts/id/state.pt.
    if completed:
        last = sha(storage.case(m, label) / "updates" / f"u{completed:04}" / "receipt.json")
    for update in range(completed + 1, target + 1):
        lease.check()
        directory = storage.case(m, label) / "updates" / f"u{update:04}"
        attempt = directory / "attempts" / uuid.uuid4().hex
        attempt.mkdir(parents=True, exist_ok=False)
        buffer, timing = collector.collect()
        finite(vars(buffer))
        metrics = updater.update(buffer)
        finite(metrics)
        current = snapshot(m, arm, rep, model, updater, collector, config, update)
        finite(current["model"])
        finite(current["optimizer"])
        name = (attempt.relative_to(directory) / "state.pt").as_posix()
        torch.save(current, directory / name)
        equal(
            decoded_state(current),
            decoded_state(torch.load(directory / name, map_location="cpu", weights_only=False)),
        )
        details = {
            "metrics": metrics,
            "timing": timing,
            "batch_sha256": batch_hash(vars(buffer)),
            "actual_lr": [g["lr"] for g in updater.optimizer.param_groups],
            "episodes_started": collector.episodes_started,
            "episodes_completed": collector.episodes_completed,
        }
        publish(attempt / "metrics.json", details)
        files = {
            name: directory / name,
            (attempt.relative_to(directory) / "metrics.json").as_posix(): attempt / "metrics.json",
        }
        if m["domain"] == "qualification" and update == 9:
            torch.save(vars(buffer), attempt / "ninth_batch.pt")
            files[(attempt.relative_to(directory) / "ninth_batch.pt").as_posix()] = (
                attempt / "ninth_batch.pt"
            )
        if fail_at == "before_commit":
            raise RuntimeError("INJECTED_BEFORE_COMMIT")
        storage.commit(
            m,
            directory,
            files,
            {
                "case": label,
                "arm": arm,
                "replicate": rep,
                "update": update,
                "samples": update * 2048,
                "previous_receipt": last,
                "state_file": name,
            },
            lease,
        )
        last = sha(directory / "receipt.json")
        if fail_at == "after_commit":
            raise RuntimeError("INJECTED_AFTER_COMMIT")
    return {
        "status": "PASS",
        "updates": target,
        "samples": target * 2048,
        "wall_seconds": time.time() - started,
    }


def compare(m: dict[str, Any], labels: list[str]) -> dict[str, Any]:
    states = []
    batches = []
    for label in labels:
        count, checkpoint = storage.progress(m, label, full=True)
        if count != 9 or checkpoint is None:
            raise Refused("nine actual committed qualification updates required")
        states.append(decoded_state(torch.load(checkpoint, map_location="cpu", weights_only=False)))
        row = storage.verify(m, checkpoint.parents[2])
        names = [n for n in row["files"] if n.endswith("ninth_batch.pt")]
        if len(names) != 1:
            raise Refused("actual ninth rollout missing")
        batches.append(
            torch.load(checkpoint.parents[2] / names[0], map_location="cpu", weights_only=False)
        )
    for state, batch in zip(states[1:], batches[1:], strict=True):
        equal(states[0], state)
        equal(batches[0], batch)
    return {
        "status": "PASS",
        "cases": labels,
        "updates_each": 9,
        "decoded_full_state_exact": True,
        "next_batch_exact": True,
        "next_gradient_update_exact": True,
    }


def policy(m: dict[str, Any], name: str) -> Any:
    if name == "F21":
        original = config_from(read(Path(m["primary"]) / "inputs/ppo_config.json"))
        configure_torch_threads(1)
        model = build_policy(original).to("cpu")
        updater = PPOUpdater(model, original)
        load_checkpoint(Path(m["primary"]) / "inputs/f21.pt", model, updater.optimizer, original)
    else:
        rep, arm = int(name[1]), name[2]
        count, checkpoint = storage.progress(m, name)
        if count != 512 or checkpoint is None:
            raise Refused("only the frozen final endpoint can be evaluated")
        state = torch.load(checkpoint, map_location="cpu", weights_only=False)
        model, _, _, _ = runtime(m, arm, rep, state)
    model.eval()
    from f21_lr_retention.guard import ready

    ready()
    return PPOModelPolicy(model, "cpu")


def evaluate(m: dict[str, Any], split: str, name: str, table: str, index: int) -> dict[str, Any]:
    from puerto_rico.rl.env import PuertoRicoEnv

    directory = storage.run_root(m) / "evaluation" / split / f"{name}_{table}_{index:03}"
    if (directory / "receipt.json").exists():
        storage.verify(m, directory)
        return {"status": "INHERITED"}
    if table not in SCIENCE["tables"]:
        raise Refused("unregistered evaluation table")
    lease = Deadline(float(m["window"]["compute_end"]) - 30, 870)
    focal = policy(m, name)
    rows = []
    for seat in range(4):
        env = PuertoRicoEnv()
        seed = game_seed(split, index)
        env.reset(seed=seed)
        opponents = (
            [StrategicHeuristicBot() for _ in range(3)]
            if table == "strategic"
            else [expert_bot_for_label(x) for x in SCIENCE["experts"]]
        )
        policies = {seat: focal, **{(seat + k) % 4: bot for k, bot in enumerate(opponents, 1)}}
        actions: list[list[int]] = []
        while not env.done:
            lease.check()
            actor = env.agent_selection
            observation = env.observe(actor)
            if env.state is None or env.state.pending_decision is None:
                raise Refused("missing active decision")
            mask = env.action_mask(actor)
            action = policies[actor].act(observation, env.state.pending_decision, mask)
            if not 0 <= action < len(mask) or not mask[action] or len(actions) >= 100000:
                raise Refused("illegal or unbounded action sequence")
            actions.append([actor, action])
            env.step(action)
        rank = 1
        for group in env.ranking_groups:
            if seat in group:
                break
            rank += len(group)
        if env.state is None:
            raise Refused("missing terminal state")
        rows.append(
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
            }
        )
    attempt = directory / "attempts" / uuid.uuid4().hex
    publish(attempt / "games.json", {"rows": rows})
    name_in_txn = (attempt.relative_to(directory) / "games.json").as_posix()
    storage.commit(
        m,
        directory,
        {name_in_txn: attempt / "games.json"},
        {
            "split": split,
            "model": name,
            "table": table,
            "seed_index": index,
            "games": 4,
            "data_file": name_in_txn,
        },
        lease,
    )
    return {"status": "COMMITTED", "games": 4}
