"""Generalist lanes and workers, reusing the frozen C1 PPO mathematics."""

from __future__ import annotations

import copy
import gc
import gzip
import os
import pickle
import types
import weakref
from pathlib import Path
from typing import Any, cast

import torch
from experiment_ops.core import checked, read

from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl import expert_pool_credit_train as base
from puerto_rico.rl import generalist_spec as spec
from puerto_rico.rl.expert_pool_p2_observation import encode

_CACHE: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()


def registry() -> dict[str, Any]:
    return cast(dict[str, Any], read(Path(os.environ["GENERALIST_REGISTRY"])))


def neural_reference(value: Any) -> dict[str, Any] | None:
    return (
        registry()["parents"][value]
        if isinstance(value, str) and value in spec.P
        else value
        if isinstance(value, dict)
        else None
    )


class Neural:
    def __init__(self, reference: dict[str, Any], rng_seed: int, seat: int):
        self.reference, self.seat = reference, seat
        if reference.get("input_contract") != credit.INPUT_CONTRACT or reference.get(
            "kind"
        ) not in ("A", "B"):
            raise ValueError("neural opponent contract mismatch")
        path = Path(reference["path"])
        checked(path, reference["sha256"])
        key = reference["sha256"]
        model = _CACHE.get(key)
        if model is None:
            from puerto_rico.bots.expert_pool.policies import _MODELS

            gc.collect()
            if len(_CACHE) + len(_MODELS) >= 12:
                raise MemoryError("twelve frozen neural weight cache limit")
            # Model construction must not perturb learner/worker global RNG.
            with torch.random.fork_rng(devices=[]):
                model = credit.ActorCritic(reference["kind"]).cpu()
            with gzip.open(path, "rb") as stream:
                payload = pickle.load(stream)
            if (
                payload["input_contract"] != credit.INPUT_CONTRACT
                or payload["kind"] != reference["kind"]
            ):
                raise ValueError("weight envelope contract mismatch")
            model.load_state_dict(payload["model"], strict=True)
            model.eval().requires_grad_(False)
            if not all(t.isfinite().all() for t in model.state_dict().values()):
                raise FloatingPointError("nonfinite opponent weights")
            _CACHE[key] = model
        self.model = model
        self.rng = torch.Generator(device="cpu").manual_seed(rng_seed)

    def act_env(self, env: Any) -> int:
        if env.agent_selection != self.seat:
            raise ValueError("neural opponent seat mismatch")
        frame = encode(env, self.seat)
        with torch.inference_mode():
            logits, _ = self.model(
                torch.from_numpy(frame.entities)[None], torch.from_numpy(frame.padding)[None]
            )
            mask = torch.from_numpy(frame.action_mask)
            return int(
                torch.multinomial(
                    torch.softmax(logits[0].masked_fill(~mask, -torch.inf), -1),
                    1,
                    generator=self.rng,
                )
            )


class Lane(credit.Lane):  # type: ignore[misc]  # Frozen adapter excluded from scoped mypy.
    def _make_bots(self) -> None:
        self.bots = {}
        for offset, value in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            reference = neural_reference(value)
            rng_seed = spec.seed("seat", self.spec["stream"], self.spec["episode"], seat)
            if reference is not None:
                bot: Any = Neural(reference, rng_seed, seat)
            elif value == "Random":
                bot = credit.RandomPolicy(rng_seed)
            elif value == "Strategic":
                from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot

                bot = StrategicHeuristicBot()
            else:
                from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State

                bot = FrozenExpert(self.assets, value, seed=rng_seed, seat=seat)
                State.compact(bot)
            self.bots[seat] = bot

    def advance(self) -> None:
        from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert

        while not self.env.done:
            self.notify()
            actor = self.env.agent_selection
            if actor == self.seat:
                return
            bot = self.bots[actor]
            action = (
                bot.act_env(self.env)
                if isinstance(bot, (Neural, FrozenExpert))
                else bot.act(
                    self.env.observe(actor), self.env.state.pending_decision, self.env.action_mask()
                )
            )
            self.step(action)
            self.expert_actions += 1

    def snapshot(self) -> dict[str, Any]:
        value = super().snapshot()
        value["generalist_contract"] = spec.CONTRACT
        value["neural_rng"] = {
            s: b.rng.get_state() for s, b in self.bots.items() if isinstance(b, Neural)
        }
        return cast(dict[str, Any], value)

    @classmethod
    def restore(cls, assets: Path, value: dict[str, Any]) -> Lane:
        if value.get("generalist_contract") != spec.CONTRACT:
            raise ValueError("generalist lane identity mismatch")
        lane = super().restore(assets, value)
        expected = {s for s, b in lane.bots.items() if isinstance(b, Neural)}
        if expected != set(value["neural_rng"]):
            raise ValueError("neural RNG seat set mismatch")
        for seat, state in value["neural_rng"].items():
            lane.bots[seat].rng.set_state(state)
        return cast(Lane, lane)


def initial_episode(index: int, run_seed: int, distribution: str) -> dict[str, Any]:
    arm, s = os.environ["GENERALIST_RUN"].split("/")
    return spec.episode(
        index,
        arm,
        int(s[1:]),
        os.environ.get("GENERALIST_DOMAIN", "train"),
        dict(current=None, history=[], version=0),
        {},
    )


def worker(*args: Any) -> None:
    function = types.FunctionType(
        base.worker.__code__,
        {**vars(base), "Lane": Lane, "training_episode": initial_episode},
        "generalist_worker",
    )
    function(*args)


class Workers(base.Workers):  # type: ignore[misc]  # Reused frozen worker implementation.
    def __init__(self, *args: Any, **kwargs: Any):
        function = types.FunctionType(
            base.Workers.__init__.__code__,
            {**vars(base), "worker": worker},
            "generalist_workers",
            base.Workers.__init__.__defaults__,
        )
        function(self, *args, **kwargs)


class Trainer(base.Trainer):  # type: ignore[misc]  # PPO mathematics inherited unchanged.
    def __init__(self, arm: str, s: int, assets: Path, saved: Any = None, domain: str = "train"):
        spec.kind(arm)
        self.arm, self.s, self.domain = arm, s, domain
        self.bindings = copy.deepcopy(saved["generalist"]["bindings"]) if saved else {}
        self.generations = (
            copy.deepcopy(saved["generalist"]["pool"])
            if saved
            else dict(current=None, history=[], version=0)
        )
        os.environ["GENERALIST_RUN"] = f"{arm}/s{s}"
        os.environ["GENERALIST_DOMAIN"] = domain
        if saved and saved["generalist"]["identity"] != (spec.CONTRACT, arm, s, domain):
            raise ValueError("generalist trainer identity mismatch")
        run_seed = spec.seed(domain, "run", s)
        function = types.FunctionType(
            base.Trainer.__init__.__code__,
            {**vars(base), "Workers": Workers, "seed": spec.seed},
            "generalist_trainer",
            base.Trainer.__init__.__defaults__,
        )
        function(
            self, spec.kind(arm), run_seed, assets, saved=saved, group="C1M", diagnostics=False
        )
        if saved is None:
            for i in range(4):
                spec.episode(i, arm, s, domain, self.generations, self.bindings)

    def assign_episodes(self, following: list[dict[str, Any]]) -> list[dict[int, Any]]:
        result: list[dict[int, Any]] = [{}, {}]
        for environment, row in enumerate(following):
            if row["done"]:
                result[environment // 2][environment % 2] = spec.episode(
                    self.next_episode,
                    self.arm,
                    self.s,
                    self.domain,
                    self.generations,
                    self.bindings,
                )
                self.next_episode += 1
        return result

    def snapshot(self) -> dict[str, Any]:
        value = super().snapshot()
        value["generalist"] = dict(
            identity=(spec.CONTRACT, self.arm, self.s, self.domain),
            bindings=copy.deepcopy(self.bindings),
            pool=copy.deepcopy(self.generations),
        )
        return cast(dict[str, Any], value)
