"""Isolated timed factorial policy; prior frozen implementation remains unchanged."""

from __future__ import annotations

import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.core.actions import SubmitColonistAllocation, SubmitStoragePlan
from puerto_rico.rl.action_codec import MayorAllocationMicroState, StorageMicroState
from puerto_rico.rl.env import PuertoRicoEnv
from scripts.external_native_actions import NativeModel
from scripts.external_search_bridge import determinize, load_competition_agent
from scripts.external_stage_model import StageModel
from scripts.external_tag_bridge import TagCallbacks


def timed_agent(source: Path) -> Any:
    """Retain upstream search verbatim except its iteration stopping condition."""
    load_competition_agent(source)
    namespace = dict(sys.modules["agents.mcts_agent"].__dict__)
    original = (source / "agents/mcts_agent.py").read_text(encoding="utf-8")
    needle = "for _ in range(self.num_simulations):"
    if original.count(needle) != 1:
        raise ValueError("unrecognized upstream search loop")
    exec(
        compile(
            original.replace(needle, "for _ in self.simulation_indices():"),
            str(source / "agents/mcts_agent.py"),
            "exec",
        ),
        namespace,
    )
    cls = namespace["MctsAgent"]
    rollout = namespace["_random_rollout"]
    stats: dict[str, int] = {}

    def measured_rollout(model: Any, depth: int, rng: Any) -> Any:
        initial_round = model.env.state.round_index
        result = rollout(model, depth, rng)
        stats["rollouts"] = stats.get("rollouts", 0) + 1
        stats["terminal_rollouts"] = stats.get("terminal_rollouts", 0) + int(model.is_terminal())
        stats["rollout_rounds"] = (
            stats.get("rollout_rounds", 0) + model.env.state.round_index - initial_round
        )
        return result

    namespace["_random_rollout"] = measured_rollout
    cls.rollout_stats = stats

    def simulation_indices(self: Any) -> Any:
        self.completed_iterations = 0
        while self.completed_iterations == 0 or time.perf_counter() < self.deadline:
            self.completed_iterations += 1
            yield self.completed_iterations

    cls.simulation_indices = simulation_indices
    return cls


class NativeCallbacks(TagCallbacks):
    def actionValue(self, handle: int, action: int) -> float:
        model = self.models[handle]
        return (
            model.action_value(action)
            if isinstance(model, NativeModel)
            else super().actionValue(handle, action)
        )


class StageTimedPolicy:
    """Plan an entire semantic decision before returning its schema-3 sequence.

    The allowance is divided over remaining micro choices, not granted afresh
    for each worker/target. One indivisible rollout can overrun; record actuals.
    """

    def __init__(
        self, config: dict[str, Any], algorithm: str, native: bool, seed: int, seconds: float = 0.3
    ) -> None:
        self.algorithm, self.native, self.seconds = algorithm, True, seconds
        self.repaired = native
        self.depth = int(config.get("search_depth", 40))
        self.search_calls: list[dict[str, Any]] = []
        self.rng = random.Random(seed)
        self.queue: list[int] = []
        self.records: list[dict[str, Any]] = []
        if algorithm == "competition":
            self.agent = timed_agent(Path(config["competition_source"]))(
                max_rollout_depth=self.depth, seed=seed
            )
        else:
            import jpype  # type: ignore[import-not-found]

            if not jpype.isJVMStarted():
                jpype.startJVM(
                    config["jvm"],
                    classpath=[config["jar"], config["candidate_classes"]],
                    convertStrings=True,
                )
            self.bridge = jpype.JClass("NativeSearchBridge")
            self.proxy = jpype.JProxy

    def choose(self, model: Any, seconds: float) -> int:
        legal = model.legal_actions()
        if len(legal) == 1:
            return int(legal[0])
        if self.algorithm == "competition":
            self.agent.on_game_start(model)
            self.agent.rollout_stats.clear()
            self.agent.deadline = time.perf_counter() + max(0, seconds)
            mask = np.zeros(max(legal) + 1)
            mask[legal] = 1
            result = int(self.agent.act(np.empty(0), mask))
            self.search_calls.append(
                {"iterations": self.agent.completed_iterations, **self.agent.rollout_stats}
            )
            return result
        callbacks = NativeCallbacks(model.env)
        callbacks.models[0] = model
        proxy = self.proxy("NativeSearchBridge$Callbacks", inst=callbacks)
        try:
            return int(
                self.bridge.choose(
                    proxy, 0, self.rng.randrange(2**63), -max(1, int(seconds * 1000)), self.depth
                )
            )
        finally:
            self.search_calls.append({"clones": len(callbacks.models)})
            callbacks.models.clear()

    def act(self, env: PuertoRicoEnv) -> int:
        if self.queue:
            queued = self.queue.pop(0)
            if not env.action_mask()[queued]:
                raise ValueError("queued native translation is illegal")
            return queued
        started = time.perf_counter()
        sampled = determinize(env, self.rng.randrange(2**63))
        model: Any = (StageModel if self.repaired else NativeModel)(sampled, self.algorithm)
        assert sampled.state is not None and sampled.state.pending_decision is not None
        decision = sampled.state.pending_decision
        boundary = len(sampled.state.semantic_actions)
        for _ in range(150):
            micro: Any = sampled._micro
            if isinstance(micro, MayorAllocationMicroState):
                if self.native:
                    model.prepare()
                    left = max(1, micro.expected_total - sum(model.partial["values"]))
                else:
                    left = max(1, len(micro.targets) - micro.index)
            elif isinstance(micro, StorageMicroState):
                left = (
                    max(
                        1,
                        (
                            decision.context["bulk_limit"]
                            + 1
                            - len(model.partial["bulk"])
                            - int(model.partial["single"] is not None)
                        ),
                    )
                    if self.native and model.partial
                    else max(1, len(micro.goods) - micro.index)
                )
            else:
                left = 1
            remaining = self.seconds - (time.perf_counter() - started)
            chosen = self.choose(model, max(0, remaining) / left)
            if self.native:
                model.step_once(chosen)
            else:
                self.queue.append(chosen)
                model.step(chosen)
            if len(sampled.state.semantic_actions) > boundary:
                break
        else:
            raise RuntimeError("planning exceeded decision bound")
        if self.native:
            action = sampled._last_action
            micro = env._micro
            if isinstance(action, SubmitColonistAllocation):
                values = dict(action.placements)
                self.queue = [
                    env.codec.mayor_set_base + i * env.codec.mayor_value_range + values.get(t, 0)
                    for i, (t, _) in enumerate(micro.targets)
                ] + [env.codec.mayor_confirm_id]
            elif isinstance(action, SubmitStoragePlan):
                values = dict(action.goods_by_type)
                self.queue = [
                    env.codec.storage_set_base
                    + i * env.codec.storage_value_range
                    + values.get(g, 0)
                    for i, g in enumerate(micro.goods)
                ] + [env.codec.storage_confirm_id]
            else:
                assert action is not None
                self.queue = [env.codec.encode(action)]
        self.records.append(
            {
                "kind": decision.kind.value,
                "seconds": time.perf_counter() - started,
                "allowance": self.seconds,
            }
        )
        result = self.queue.pop(0)
        if not env.action_mask()[result]:
            raise ValueError("illegal planned action")
        return result
