"""Warm-started objectives over the frozen collector and PPO implementation."""

from __future__ import annotations

import copy
import gzip
import os
import pickle
import types
from pathlib import Path
from typing import Any

from scripts.objective_binding import adapted, bind

from puerto_rico.rl import expert_pool_credit_train as base
from puerto_rico.rl import generalist_runtime as old
from puerto_rico.rl import objective_spec as spec

_old = bind(old, spec=spec)
Neural = old.Neural
registry = old.registry


class Lane(old.Lane):
    _make_bots = _old.Lane._make_bots

    def transition(self, action: int) -> Any:
        value, done = super().transition(action)
        if done:
            arm = os.environ["GENERALIST_RUN"].split("/")[0]
            value = spec.reward(arm, self.env.ranking_groups, self.env.final_scores, self.seat)
        return value, done

    def result(self) -> dict[str, Any]:
        result = super().result()
        from scripts.objective_economy import summarize

        result["economy_diagnostic"] = summarize(result)
        result["training_reward"] = spec.reward(
            os.environ["GENERALIST_RUN"].split("/")[0],
            result["ranking_groups"],
            result["scores"],
            self.seat,
        )
        return result


# Bind methods that refer to module globals without changing the original class.
Lane._make_bots = types.FunctionType(
    old.Lane._make_bots.__code__, {**vars(old), "spec": spec}, "_make_bots"
)


def initial_episode(index: int, run_seed: int, distribution: str) -> Any:
    arm, s = os.environ["GENERALIST_RUN"].split("/")
    return spec.episode(
        index,
        arm,
        int(s[1:]),
        os.environ["GENERALIST_DOMAIN"],
        dict(current=None, history=[], version=0),
        {},
    )


def worker(*args: Any) -> None:
    fn = types.FunctionType(
        base.worker.__code__, {**vars(base), "Lane": Lane, "training_episode": initial_episode}
    )
    fn(*args)


class Workers(base.Workers):
    def __init__(self, *args: Any, **kwargs: Any):
        fn = types.FunctionType(
            base.Workers.__init__.__code__,
            {**vars(base), "worker": worker},
            argdefs=base.Workers.__init__.__defaults__,
        )
        fn(self, *args, **kwargs)


class Trainer(old.Trainer):
    def __init__(
        self,
        arm: str,
        s: int,
        assets: Path,
        saved: Any = None,
        domain: str = "train",
        diagnostics: bool = True,
    ):
        self.objective = spec.objective(arm)
        self.objective_diagnostics = diagnostics
        self.arm, self.s, self.domain = arm, s, domain
        self.bindings = copy.deepcopy(saved["generalist"]["bindings"]) if saved else {}
        self.generations = dict(current=None, history=[], version=0)
        if saved and (
            saved.get("objective") != self.objective
            or saved["generalist"]["identity"] != (spec.CONTRACT, arm, s, domain)
        ):
            raise ValueError("objective/parent/run checkpoint identity mismatch")
        os.environ["GENERALIST_RUN"] = f"{arm}/s{s}"
        os.environ["GENERALIST_DOMAIN"] = domain
        run_seed = spec.seed(domain, "run", s)
        fn = types.FunctionType(
            base.Trainer.__init__.__code__,
            {**vars(base), "Workers": Workers, "seed": spec.seed},
            argdefs=base.Trainer.__init__.__defaults__,
        )
        fn(self, "A", run_seed, assets, saved=saved, group="C1M", diagnostics=False)
        parent = registry()["parents"][f"P{s}"]
        from experiment_ops.core import checked

        checked(Path(parent["path"]), parent["sha256"])
        if saved is None:
            with gzip.open(parent["path"], "rb") as stream:
                self.model.load_state_dict(pickle.load(stream)["model"], strict=True)
            if self.optimizer.state:
                raise ValueError("new objective optimizer must be empty")
            for i in range(4):
                spec.episode(i, arm, s, domain, self.generations, self.bindings)
        elif saved.get("parent_sha256") != parent["sha256"]:
            raise ValueError("parent weight identity changed")
        self.parent_sha256 = parent["sha256"]

    def assign_episodes(self, following: Any) -> Any:
        fn = types.FunctionType(old.Trainer.assign_episodes.__code__, {**vars(old), "spec": spec})
        return fn(self, following)

    def snapshot(self) -> Any:
        value = base.Trainer.snapshot(self)
        value.update(
            objective=self.objective,
            parent_sha256=self.parent_sha256,
            generalist=dict(
                identity=(spec.CONTRACT, self.arm, self.s, self.domain),
                bindings=copy.deepcopy(self.bindings),
                pool=copy.deepcopy(self.generations),
            ),
        )
        return value

    def _unit(self, lease: Any, steps: int = 512) -> Any:
        from puerto_rico.rl.objective_diagnostics import Diagnostics

        self.objective_record = Diagnostics(self)
        result = _objective_unit(self, lease, steps)
        if self.objective_diagnostics:
            result["decision_diagnostics"] = self.objective_record.finish()
        return result

    def observe_batch(self, data: Any) -> None:
        if self.objective_diagnostics:
            self.objective_record.batch(data)


_objective_unit = adapted(
    base.Trainer._unit,
    dict(vars(base)),
    [
        (
            '0.99 ** int(v["semantic_commit"]) if self.group[1] == "1" else 0.99',
            'self.objective["gamma"] ** int(v["semantic_commit"])',
        ),
        (
            "entropy = distribution.entropy().mean()",
            "entropy = distribution.entropy().mean()\n            self.observe_batch(locals())",
        ),
    ],
)
