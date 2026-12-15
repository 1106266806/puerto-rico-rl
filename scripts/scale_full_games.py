"""Matched 32/128-game PPO checkpoints against the frozen Report301 endpoint."""

from __future__ import annotations

import io
import sys
import time
from typing import Any

import full_evolver_games as jobs
import scale_full_evolver as scale
from full_evolver_train import ROOT, restore, store
from n09_random_evolver import require


def reference() -> dict:
    import torch

    raw = scale.old_bytes(scale.train.RUN, "ppo/step08.pt")
    require(store.sha(raw) == scale.BASE, "old checkpoint")
    return torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)["model"]


class Comparison:
    bc_files = scale.FILES
    files = ["scripts/scale_full_games.py"]

    def plans(self) -> dict:
        data = scale.Expanded()
        require(
            store.record("bc/sources")["sources"] == [list(s) for s in data.sources],
            "dataset order",
        )
        return data.plans()

    def evaluate(self, ctx: tuple, final: Any, tag: str, schedule: dict, start: float) -> None:
        from full_evolver_policy import Policy

        intermediate = store.record("ppo/step08")["sha"]
        old = Policy().eval()
        old.load_state_dict(reference())
        early = Policy().eval()
        early.load_state_dict(restore("ppo/step08.pt", intermediate)["model"])
        require(len({scale.BASE, intermediate, tag}) == 3, "distinct endpoints")
        store.record("test/identities", dict(D=scale.BASE, B=intermediate, C=tag))
        for i, plan in enumerate(schedule["test"]):
            rows = []
            for arm, net, weight in (
                ("D", old, scale.BASE),
                ("B", early, intermediate),
                ("C", final, tag),
            ):
                game, _ = jobs.collect(ctx, plan, arm, net, weight)
                rows.append(game["rows"])
            require(rows[0] == rows[1] == rows[2], "unmatched expert draws")
            print("test triples", i + 1, "seconds", round(time.monotonic() - start), flush=True)


def main() -> None:
    store.low_priority(gpu=True)
    store.RUN = scale.RUN
    sys.path.insert(0, str(ROOT))
    import final_noon_settler as old

    old.archive()
    from experiment_ops.native import controller_lock

    with controller_lock(store.ROOTS[1] / scale.RUN):
        jobs.launch(old, Comparison())


if __name__ == "__main__":
    main()
