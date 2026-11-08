"""Public-history observer and disposable complete-semantic E6 suggestions."""

from __future__ import annotations

import hashlib
import json
import pickle

from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts.p2_transactions import fingerprint

TASK = "EXPERT_POOL_E6_STUDENT_IMITATION_01"


def seed(*labels):
    raw = json.dumps([TASK, 10600000, *labels], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") & 0x7FFFFFFF


class SemanticQuery:
    """Only actual public role boundaries change the persistent teacher observer."""

    def __init__(self, assets, seat, initial_seed):
        self.assets, self.seat = assets, seat
        self.observer = FrozenExpert(assets, "E6", initial_seed, seat)
        State.compact(self.observer)
        self.scratch = FrozenExpert(assets, "E6", initial_seed, seat)
        State.compact(self.scratch)

    def notify(self, state):
        self.observer.notify(state)

    def suggest(self, env, check=lambda: None):
        if env.agent_selection != self.seat or env.done or env._micro is not None:
            raise ValueError("query requires focal semantic start")
        observer_state = State.dumps(self.observer)
        before = fingerprint(observer_state)
        environment = pickle.dumps(env, protocol=5)
        shadow = pickle.loads(environment)
        State.restore(self.scratch, State.loads(observer_state))
        steps = []
        while True:
            check()
            mask = shadow.action_mask()
            selected = self.scratch.act_env(shadow)
            if not mask[selected]:
                raise ValueError("illegal teacher suggestion")
            steps.append(dict(action=selected, forced=sum(mask) == 1))
            _, _, _, _, info = shadow.step(selected)
            if not info["micro_step"]:
                break
            if len(steps) > shadow._micro.max_steps:
                raise ValueError("query micro-plan safety bound")
        if fingerprint(State.dumps(self.observer)) != before:
            raise ValueError("query changed persistent observer")
        if pickle.dumps(env, protocol=5) != environment:
            raise ValueError("query changed live environment")
        return dict(
            action=action_to_dict(shadow._last_action),
            micro=steps,
            observer_sha256=hashlib.sha256(observer_state).hexdigest(),
            query_state=State.dumps(self.scratch),
        )
