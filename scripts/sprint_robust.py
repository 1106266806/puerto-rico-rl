"""Export a single CPU snapshot and reproduce all sealed focal actions and input invariants."""

from __future__ import annotations

import random
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any

import sprint_core as core
import sprint_play as play
from n09_random_evolver import require
from sprint_core import store

FILES = play.FILES + [
    "scripts/sprint_followup.py",
    "scripts/sprint_inference.py",
    "scripts/sprint_robust.py",
    "prompts/prompt240_CANDIDATE_EXPORT_AND_EVIDENCE.md",
]
MODEL = "candidate/inference.pt"
_policy: Any = None


def init(sha: str) -> None:
    global _policy
    core.setup()
    sys.path.insert(0, str(core.ROOT / "src"))
    import torch

    from sprint_inference import SprintPolicy

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    _policy = SprintPolicy(store.ROOTS[1] / core.RUN / MODEL, sha)


def perturb(state: Any) -> Any:
    players = [
        p
        if p.seat == state.current_actor
        else replace(p, secret_vp=p.secret_vp + 9, vp_chips_acquired=p.vp_chips_acquired + 9)
        for p in state.players
    ]
    return replace(
        state,
        players=players,
        plantation_deck=list(reversed(state.plantation_deck)),
        seed=state.seed + 7,
        rng=random.Random(92061215),
    )


def check(plan: dict) -> dict:
    import numpy as np

    from full_evolver_policy import Codec, micro_ids
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    core.guard(seconds=45)

    class Table(PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    env = Table()
    env.reset(seed=plan["seed"])
    game = store.record(f"blind/S/{plan['index']:04d}")
    require(game["spec"] == plan and game["weights"] == _policy.source["sha"], "source")
    counts = Counter()
    times = []
    trace = []
    for item in game["actions"]:
        action = action_from_dict(item)
        d = env.state.pending_decision
        macro = d.kind in (DecisionKind.COLONIST_ALLOCATION, DecisionKind.STORAGE_PLAN)
        micro = Codec.begin_micro(env.state, d) if macro else None
        for a in micro_ids(micro, action):
            mask = env.action_mask(env.agent_selection)
            require(mask[a], "replay mask")
            if d.actor == plan["seat"]:
                if len(trace) % 32 == 0:
                    core.guard()
                start = time.perf_counter_ns()
                move = _policy.act_env(env)
                elapsed = time.perf_counter_ns() - start
                require(move == a, "decision changed")
                if sum(mask) > 1:
                    times.append(elapsed)
                    original = _policy.inputs(env.state, env._micro, mask)
                    alt = perturb(env.state)
                    modified = _policy.inputs(alt, env._micro, mask)
                    require(
                        all(np.array_equal(x, y) for x, y in zip(original, modified, strict=True)),
                        "private information dependence",
                    )
                    counts[d.kind.value] += 1
                trace.append(move)
            env.step(a)
        require(env._last_action == action, "semantic action")
    require(
        env.done
        and env.terminated
        and state_hash(env.state) == game["state_hash"]
        and trace == game["focal_ids"],
        "terminal replay",
    )
    return dict(counts=dict(counts), ns=times, steps=len(trace), hash=game["state_hash"])


def main() -> None:
    core.setup()
    core.guard(seconds=60)
    sys.path.insert(0, str(core.ROOT / "src"))
    import numpy as np
    import torch

    import sprint_inference as infer

    torch.set_num_threads(1)
    policy = store.record("selection")["winner"]
    source = store.record("audit/blind/S")
    require(source and source["policy"] == dict(policy, arm="S"), "unverified candidate")
    code = core.freeze("export", FILES, dict(policy=policy, states=source["hashes"]))
    model = play.model_for(policy)
    schema = infer.sprint_features.VERSION if policy["features"] else "original"
    blob = store.pair(MODEL)
    if blob is None:
        blob = core.prev.train.pack(
            dict(
                format=infer.FORMAT,
                schema=infer.SCHEMA,
                source=policy,
                features=schema,
                model=core.prev.train.weights(model),
            )
        )
        store.pair(MODEL, blob)
    sha = store.sha(blob)
    test = infer.SprintPolicy(store.ROOTS[1] / core.RUN / MODEL, sha)
    require(
        test.source == policy
        and all(
            torch.equal(a, b)
            for a, b in zip(test.net.parameters(), model.parameters(), strict=True)
        ),
        "export mismatch",
    )
    plans = core.schedule()["blind"]
    with ProcessPoolExecutor(max_workers=4, initializer=init, initargs=(sha,)) as pool:
        data = list(pool.map(check, plans, timeout=520))
    require([d["hash"] for d in data] == source["hashes"], "replay completeness")
    times = [v / 1e6 for row in data for v in row["ns"]]
    counts = sum((Counter(r["counts"]) for r in data), Counter())
    body = dict(
        code=code,
        sha=sha,
        bytes=len(blob),
        path=MODEL,
        source=policy,
        features=schema,
        schema=list(infer.SCHEMA),
        games=len(data),
        steps=sum(r["steps"] for r in data),
        private_input_checks=len(times),
        nonforced=dict(counts),
        inference_ms_median=float(np.median(times)),
        inference_ms_p95=float(np.quantile(times, 0.95)),
        workers=4,
    )
    store.record("candidate/verified", body)
    print(body, flush=True)


if __name__ == "__main__":
    main()
