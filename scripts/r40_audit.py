"""Independent semantic replay and hidden-state perturbation."""

import time
from collections import Counter

from r40_ops import DIRS, guard
from r40_plan import require
from sprint_robust import perturb


def check(game: dict, model: tuple) -> dict:
    from sprint_inference import SprintPolicy

    _policy = SprintPolicy(DIRS[1] / model[0], model[1])
    plan = game["spec"]
    import numpy as np

    from full_evolver_policy import Codec, micro_ids
    from puerto_rico.core.enums import DecisionKind
    from puerto_rico.core.replay import action_from_dict, state_hash
    from puerto_rico.rl.env import PuertoRicoEnv

    guard(45)

    class Table(PuertoRicoEnv):
        def _metadata(self) -> dict:
            return {}

    env = Table()
    env.reset(seed=plan["seed"])
    counts: Counter[str] = Counter()
    times = []
    trace: list[int] = []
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
                    guard()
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
