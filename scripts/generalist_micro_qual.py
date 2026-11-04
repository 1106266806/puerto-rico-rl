"""Actual Mayor/storage micro-cursor recovery with new and legacy opponents."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from puerto_rico.core.replay import state_hash
from puerto_rico.rl import generalist_spec as spec
from puerto_rico.rl.expert_pool_credit_train import Resources
from puerto_rico.rl.generalist_runtime import Lane, Neural
from scripts import generalist_ops as ops
from scripts.generalist_work import setup
from scripts.qualify_expert_pool_p2 import equal


def main() -> None:
    lease = setup("Q-micro", 600)
    resource = Resources("cpu")
    wanted = {"colonist_allocation", "storage_plan"}
    found = {}
    seeds = {str(i): spec.seed("Q-micro", i) for i in range(4)}
    ops.put("qualification/micro/seeds.json", dict(seeds=seeds, production_games=0))
    for game_index in range(4):
        scenario = dict(
            table="Q-micro",
            episode=game_index,
            seat=game_index % 4,
            opponents=["P1", "E6", "Random"],
            seed=seeds[str(game_index)],
            stream="generalist/Q-micro",
        )
        lane = Lane(Path(ops.get("control/manifest.json")["expert_backup"]), scenario)
        focal = Neural(
            ops.registry()["parents"]["P0"], spec.seed("Q-micro-focal", game_index), lane.seat
        )
        for step in range(4000):
            lease.check()
            if step % 16 == 0:
                resource.check()
                ops.guard()
            if lane.env.done:
                break
            frame = lane.frame()
            kind = frame["decision"]
            action = focal.act_env(lane.env)
            if kind in wanted and kind not in found and frame["micro_index"] > 0:
                path = f"qualification/micro/{kind}.pkl.gz"
                digest = ops.save(path, lane.snapshot())
                restored = Lane.restore(lane.assets, ops.load(path, digest))
                equal(frame, restored.frame())
                lane.transition(action)
                restored.transition(action)
                if state_hash(lane.env.state) != state_hash(restored.env.state):
                    raise ValueError("micro-cursor resumed into a different state")
                equal(lane.snapshot(), restored.snapshot())
                found[kind] = dict(
                    sha256=digest, micro_index=frame["micro_index"], game=game_index, step=step
                )
                if set(found) == wanted:
                    ops.put(
                        "qualification/micro/result.json",
                        dict(
                            status="PASS",
                            cases=found,
                            production_samples=0,
                            resources=resource.check(),
                        ),
                    )
                    return
            else:
                lane.transition(action)
    raise ValueError("real Mayor/storage mid-cursor coverage incomplete")


if __name__ == "__main__":
    main()
