"""Paired semantic GAE over the existing four-lane PPO runtime."""

from __future__ import annotations

import copy
import dataclasses
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from experiment_ops.core import Refused, read
from f21_lr_retention.science import StrategicSeats, batch_hash
from ops_reliability.training import (
    collector_snapshot,
    config_from,
    decoded_state,
    equal,
    finite,
    restore_collector,
)

from puerto_rico.rl.final_night01_contract import (
    ENGINE_VERSION,
    GAME_SEED_BASES,
    LEARNER_MICROSTEPS,
    QUALIFICATION_SEED,
    RULESET,
    SEMANTIC_LAMBDAS,
    TRAINING_SEEDS,
    UPDATES_PER_ARM,
)
from puerto_rico.rl.ppo import (
    PPOConfig,
    PPOUpdater,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    seed_everything,
)
from puerto_rico.rl.ppo_runner import Lane, SharedPPORollout, _advance_opponents
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state


@dataclasses.dataclass(slots=True)
class FixedLane(Lane):
    lane_index: int = 0
    episodes_started: int = 0


class StrategicSemanticRollout(SharedPPORollout):
    """One learning seat; the same three fixed Strategic policies on every lane."""

    def __init__(self, model: Any, config: PPOConfig, domain: str, replicate: int):
        super().__init__(model, config, semantic_gae=True)
        self.domain = domain
        self.replicate = replicate
        if (self.game_config.ruleset_version, self.game_config.engine_version) != (
            RULESET,
            ENGINE_VERSION,
        ):
            raise Refused("current Basic Game rules identity differs")
        self.lanes = [
            FixedLane(lane.env, StrategicSeats(), lane_index=i) for i, lane in enumerate(self.lanes)
        ]

    def _start_lane(self, lane: Lane) -> None:
        if not isinstance(lane, FixedLane) or not 0 <= lane.episodes_started < 100_000:
            raise Refused("fixed lane identity/cursor differs")
        episode = lane.episodes_started
        lane.episodes_started += 1
        lane.episode_id = self._next_episode_id
        self._next_episode_id += 1
        self.episodes_started += 1
        lane.ppo_seat = (episode + lane.lane_index) % 4
        seed = GAME_SEED_BASES[self.domain] + self.replicate * 400_000 + lane.lane_index * 100_000
        lane.env.reset(seed=seed + episode)
        _advance_opponents(lane)


class Runtime:
    """Own the complete mutable state of one paired arm."""

    def __init__(
        self,
        inputs: Path,
        binding: str,
        domain: str,
        arm: str,
        replicate: int,
        state: dict[str, Any] | None = None,
    ) -> None:
        if arm not in SEMANTIC_LAMBDAS:
            raise Refused("unknown arm")
        if domain == "qualification" and replicate == 0:
            seed = QUALIFICATION_SEED
        elif domain == "training" and replicate in range(len(TRAINING_SEEDS)):
            seed = TRAINING_SEEDS[replicate]
        else:
            raise Refused("unknown training domain/replicate")
        original = config_from(read(inputs / "ppo_config.json"))
        if (original.device, original.num_envs, original.rollout_steps, original.reward_type) != (
            "cpu",
            4,
            512,
            "terminal_rank",
        ):
            raise Refused("parent PPO config outside registered CPU experiment")
        configure_torch_threads(1)
        torch.use_deterministic_algorithms(True)
        self.model = build_policy(original)
        self.updater = PPOUpdater(self.model, original)
        parent = load_checkpoint(inputs / "f21.pt", self.model, self.updater.optimizer, original)
        if not self.updater.optimizer.state:
            raise Refused("parent Adam state is empty")
        equal(parent["model_state"], self.model.state_dict())
        equal(parent["optimizer_state"], self.updater.optimizer.state_dict())
        self.identity = {
            "binding": binding,
            "domain": domain,
            "arm": arm,
            "replicate": replicate,
            "ruleset_version": RULESET,
            "engine_version": ENGINE_VERSION,
            "parent_ruleset_version": parent["ruleset_version"],
            "parent_global_env_steps": parent["global_env_steps"],
            "parent_update_count": parent["update_count"],
            "action_schema_version": parent["action_schema_version"],
            "observation_schema_version": parent["observation_schema_version"],
        }
        self.config = dataclasses.replace(
            original, seed=seed, gamma=1.0, gae_lambda=SEMANTIC_LAMBDAS[arm]
        )
        self.updater.config = self.config
        seed_everything(seed)
        self.collector = StrategicSemanticRollout(self.model, self.config, domain, replicate)
        self.updates = 0
        if state is not None:
            self._restore(state)

    def _restore(self, state: dict[str, Any]) -> None:
        equal(state["identity"], self.identity)
        equal(state["config"], self.config.to_dict())
        self.updates = state["updates"]
        if not 0 <= self.updates <= UPDATES_PER_ARM:
            raise Refused("update cursor exceeds the fixed budget")
        self.model.load_state_dict(state["model"], strict=True)
        self.updater.optimizer.load_state_dict(state["optimizer"])
        restore_collector(self.collector, state["collector"])
        restore_rng_state(state["rng"])
        self.model.train(state["training_mode"])
        equal(decoded_state(self.snapshot()), decoded_state(state))

    def snapshot(self) -> dict[str, Any]:
        return {
            "identity": self.identity,
            "config": self.config.to_dict(),
            "updates": self.updates,
            "samples": self.updates * LEARNER_MICROSTEPS,
            "model": copy.deepcopy(self.model.state_dict()),
            "optimizer": copy.deepcopy(self.updater.optimizer.state_dict()),
            "rng": capture_rng_state(),
            "collector": collector_snapshot(self.collector),
            "training_mode": self.model.training,
        }

    def train_update(self) -> dict[str, Any]:
        if self.updates >= UPDATES_PER_ARM:
            raise Refused("attempted update past fixed budget")
        before = [int(state["step"].item()) for state in self.updater.optimizer.state.values()]
        original = [parameter.detach().clone() for parameter in self.model.parameters()]
        buffer, timing = self.collector.collect()
        finite(vars(buffer))
        if buffer.index * buffer.num_envs != LEARNER_MICROSTEPS:
            raise Refused("learner microstep budget differs")
        if not np.take_along_axis(buffer.action_masks, buffer.actions[..., None], -1).all():
            raise Refused("illegal sampled action")
        gae_components = {"advantages": buffer.advantages, "returns": buffer.returns}
        pre_gae = {
            name: value for name, value in vars(buffer).items() if name not in gae_components
        }
        start = time.monotonic()
        metrics = self.updater.update(buffer)
        optimization_seconds = time.monotonic() - start
        after = [int(state["step"].item()) for state in self.updater.optimizer.state.values()]
        expected = self.config.update_epochs * (LEARNER_MICROSTEPS // self.config.minibatch_size)
        if {b - a for a, b in zip(before, after, strict=True)} != {expected}:
            raise Refused("Adam steps differ from full PPO updates")
        if all(torch.equal(a, b) for a, b in zip(original, self.model.parameters(), strict=True)):
            raise Refused("PPO did not update any parameters")
        finite(metrics)
        finite(self.model.state_dict())
        finite(self.updater.optimizer.state_dict())
        self.updates += 1
        return {
            **timing,
            "optimization_seconds": optimization_seconds,
            "pre_gae_batch_sha256": batch_hash(pre_gae),
            "post_gae_sha256": batch_hash(gae_components),
            "metrics": metrics,
            "adam_steps": expected,
            "model_changed": True,
            "sampled_illegal_actions": 0,
            "torch_num_threads": torch.get_num_threads(),
            "cumulative_games_completed": self.collector.episodes_completed,
            "episodes_started": self.collector.episodes_started,
        }
