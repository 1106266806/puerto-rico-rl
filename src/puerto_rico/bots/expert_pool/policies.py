"""Strictly loaded frozen policies with explicit per-seat mutable state."""

from __future__ import annotations

import importlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_pool.assets import sha, verify
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.model import GameState
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.crossplay import PPOModelPolicy, load_ppo_config
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import build_policy, configure_torch_threads

_MODELS: dict[tuple[str, str], Any] = {}


def vendor(root: Path) -> Any:
    name = "_puerto_rico_evolver_" + sha(root / "inputs/evolver_adapter/runtime.py")[:16]
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name,
            root / "inputs/evolver_adapter/__init__.py",
            submodule_search_locations=[str(root / "inputs/evolver_adapter")],
        )
        if spec is None or spec.loader is None:
            raise ImportError("Evolver adapter package unavailable")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        runtime = importlib.import_module(name + ".runtime")
        # The unmodified generated source imports this original package name.
        sys.modules["scripts.evolver_port"] = module
        sys.modules["scripts.evolver_port.runtime"] = runtime
    return importlib.import_module(name + ".adapter")


class FrozenExpert:
    """One instance belongs to one environment/seat, never shared mutable state."""

    def __init__(self, root: Path, policy_id: str, seed: int = 0, seat: int = 0) -> None:
        self.root, self.policy_id, self.seat = root, policy_id, seat
        manifest = verify(root)
        self.entry = next(p for p in manifest["profiles"] if p["policy_id"] == policy_id)
        self.boundary: tuple[Any, ...] | None = None
        self.queue_decision: tuple[Any, ...] | None = None
        if self.entry["row"] is not None:
            self.policy = vendor(root).EvolverPolicy(
                root / "inputs/evolver_model", seed % 2**24, self.entry["row"]
            )
        else:
            import torch

            configure_torch_threads(1)
            cache_key = (
                sha(root / f"inputs/{policy_id}.pt") + sha(root / "inputs/ppo_config.json"),
                policy_id,
            )
            if cache_key not in _MODELS:
                config = load_ppo_config(root / "inputs/ppo_config.json")
                model = build_policy(config).to("cpu")
                payload = torch.load(
                    root / f"inputs/{policy_id}.pt", map_location="cpu", weights_only=False
                )
                model.load_state_dict(payload["model"], strict=True)
                if not all(torch.isfinite(p).all() for p in model.parameters()):
                    raise ValueError("nonfinite frozen weights")
                model.requires_grad_(False)
                _MODELS[cache_key] = PPOModelPolicy(model, "cpu")
            self.policy = _MODELS[cache_key]

    def notify(self, state: GameState) -> None:
        """Advance legacy DNA phases exactly once per public role-choice boundary."""
        decision = state.pending_decision
        if decision is None or decision.kind.value != "choose_role":
            return
        key = (state.round_index, decision.actor, len(state.events))
        if self.boundary != key:
            if self.entry["row"] is not None:
                view = serialize_view(state, self.seat)
                for player in view["players"]:
                    player["secret_vp"] = None
                self.policy.observe_role_boundary(view, decision.actor)
            self.boundary = key

    def reset(self, seed: int, seat: int) -> None:
        FrozenExpert.__init__(self, self.root, self.policy_id, seed, seat)

    def act_env(self, env: PuertoRicoEnv) -> int:
        state = env.state
        if state is None or state.pending_decision is None:
            raise ValueError("expert requires a live decision")
        decision = state.pending_decision
        observation = (
            env.observe(decision.actor)
            if self.entry["row"] is None
            else serialize_view(state, decision.actor)
        )
        return self.act(observation, decision, env.action_mask(decision.actor))

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: tuple[bool, ...],
    ) -> int:
        """Compatible Policy.act contract; consumes only filtered input."""
        if decision.actor != self.seat:
            raise ValueError("expert bound to a different seat")
        if self.entry["row"] is not None:
            key = (
                observation["round"],
                decision.actor,
                decision.kind.value,
                len(observation["events"]),
            )
            if self.policy.queue and self.queue_decision != key:
                raise ValueError("queued Evolver actions belong to a different decision")
        result = self.policy.act(observation, decision, legal_action_mask)
        if self.entry["row"] is not None:
            self.queue_decision = key if self.policy.queue else None
        if result not in range(len(legal_action_mask)) or not legal_action_mask[result]:
            raise ValueError("expert emitted illegal action")
        return int(result)

    def snapshot(self) -> dict[str, Any]:
        result = {
            "policy_id": self.policy_id,
            "asset_manifest_sha256": sha(self.root / "control/expert_manifest.json"),
            "seat": self.seat,
            "boundary": self.boundary,
            "queue_decision": self.queue_decision,
        }
        if self.entry["row"] is not None:
            engine = self.policy.engine
            result.update(
                queue=list(self.policy.queue),
                calls=dict(self.policy.calls),
                rng=engine.rng.state,
                draws=list(engine.draws),
                iterations=engine.iterations,
                globals={
                    k: [[list(i), r.value] for i, r in v.data.items()]
                    if hasattr(v, "data")
                    else v.value
                    for k, v in engine.globals.items()
                },
                cells=[[list(k), v.value] for k, v in engine.cells.items()],
            )
        # Own the returned state; it can safely be JSON serialized and mutated.
        return dict(json.loads(json.dumps(result)))

    def restore(self, snapshot: dict[str, Any]) -> None:
        if (
            snapshot["policy_id"] != self.policy_id
            or snapshot["seat"] != self.seat
            or snapshot["asset_manifest_sha256"] != sha(self.root / "control/expert_manifest.json")
        ):
            raise ValueError("expert snapshot identity mismatch")
        self.boundary = tuple(snapshot["boundary"]) if snapshot["boundary"] else None
        self.queue_decision = (
            tuple(snapshot["queue_decision"]) if snapshot["queue_decision"] else None
        )
        if self.entry["row"] is not None:
            engine = self.policy.engine
            self.policy.queue = list(snapshot["queue"])
            self.policy.calls.clear()
            self.policy.calls.update(snapshot["calls"])
            engine.rng.state = snapshot["rng"]
            engine.draws = list(snapshot["draws"])
            engine.iterations = snapshot["iterations"]
            for key, value in snapshot["globals"].items():
                target = engine.globals[key]
                if hasattr(target, "data"):
                    for index, item in value:
                        target.data[tuple(index)].set(item)
                else:
                    target.set(value)
            for index, value in snapshot["cells"]:
                engine.cells[tuple(index)].set(value)
