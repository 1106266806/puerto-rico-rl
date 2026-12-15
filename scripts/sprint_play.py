"""CPU workers for verified reference, prospective and on-policy sprint tables."""

from __future__ import annotations

import gc
import io
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import full_evolver_games as jobs
import sprint_core as core
import sprint_experts as experts
from n09_random_evolver import require
from sprint_core import pilot, prev, store

FILES = jobs.EXTRA + [
    "scripts/sprint_play.py",
    "scripts/sprint_experts.py",
    "scripts/sprint_features.py",
]
_context: Any = None
_models: dict = {}
_encoder: Any = None


def reference(arm: str) -> dict:
    if arm == "N":
        return dict(arm=arm, sha="N09_P", features=False)
    require(arm in {"B", "D"}, "unknown reference")
    run, sha = (prev.RUN, core.B_SHA) if arm == "B" else (prev.train.RUN, prev.BASE)
    path = "ppo/step08.pt"
    require(store.sha(prev.old_bytes(run, path)) == sha, "prior checkpoint")
    return dict(arm=arm, sha=sha, run=run, path=path, features=False)


def model_for(spec: dict) -> Any:
    import torch

    from full_evolver_policy import Policy

    raw = prev.old_bytes(spec["run"], spec["path"])
    require(store.sha(raw) == spec["sha"], "weight digest")
    state = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    net = Policy().eval()
    net.load_state_dict(state["model"])
    require(
        sum(p.numel() for p in net.parameters()) == 186562
        and all(torch.isfinite(p).all() for p in net.parameters()),
        "invalid model",
    )
    return net


@contextmanager
def features(use: bool):
    import full_evolver_policy as f

    if use:
        from sprint_features import augment

        old = f.encode

        def enhanced(state, micro, mask, ids):
            return augment(state, micro, mask, ids, old(state, micro, mask, ids))

        with patch.object(f, "encode", enhanced):
            yield
    else:
        yield


def init(nine: bool = False) -> None:
    global _context
    core.setup()
    core.guard(seconds=60)
    experts.init()
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    from experiment_ops.core import Deadline

    from puerto_rico.rl import expert_pool_storage_v2 as storage
    from puerto_rico.server import battle_evolver_policy as ui

    class Table(storage.PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    storage.PuertoRicoEnv = Table
    if nine:
        import final_noon_settler as old

        old.prepare()
        g = old.archive()
        g.n03.WORK_CUTOFF = core.STOP
        w = g.Worker(900, production=True)
        require(
            g.policy_identity(w.context) == pilot.receipt(store.ROOTS, "manifest")["policy"],
            "N09 identity",
        )
    else:
        g = None
        inner = SimpleNamespace(assets=experts.ASSETS, lease=None)
        inner.guard = lambda: inner.lease.check()
        w = SimpleNamespace(core=inner)
    _context = (g, w, ui, Deadline)
    if nine:
        check = pilot.receipt(store.ROOTS, "games/000")
        arm = "N"
    else:
        check = prev.old(prev.RUN, "test/00B")
        arm = "B"
    actual, _ = play(check["spec"], reference(arm))
    for key in ("state_hash", "actions", "rows", "rank", "win", "ranking_groups"):
        if key == "ranking_groups":
            require([list(x) for x in actual[key]] == check[key], "fixture ranking")
        else:
            require(actual[key] == check[key], "fixture " + key)


def play(plan: dict, spec: dict, sample: bool = False) -> tuple:
    core.guard(seconds=45)
    g, w, ui, deadline = _context
    w.core.lease = deadline(core.STOP, 240)
    tag = spec["sha"]
    if tag != "N09_P" and tag not in _models:
        if len(_models) >= 6:
            _models.clear()
        _models[tag] = model_for(spec)
    enabled = gc.isenabled()
    gc.disable()
    try:
        if tag == "N09_P":
            require(g is not None and not sample, "N09 context")
            game = pilot.play(g, w, ui, experts.ASSETS, plan)
            batch = None
        else:
            with features(spec["features"]):
                game, batch = jobs.full_game(w, ui, experts.ASSETS, plan, _models[tag], sample)
        game.update(arm=spec["arm"], weights=tag)
        return game, batch
    finally:
        if enabled:
            gc.enable()
        gc.collect()


def evaluate(arg: tuple) -> dict:
    return play(*arg)[0]
