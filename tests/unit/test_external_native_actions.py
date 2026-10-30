"""Native action domains preserve plans, clone isolation and semantic replays."""

import itertools
import random
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from scripts.external_native_actions import FINISH, NativeModel

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind, Good
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv


@pytest.mark.parametrize("dialect", ["competition", "tag"])
def test_full_game_macro_replay(dialect):
    env = PuertoRicoEnv()
    env.reset(seed=19931)
    model = NativeModel(env, dialect)
    rng = random.Random(93)
    for _ in range(10000):
        if env.done:
            break
        before = state_hash(env.state)
        clone = model.clone()
        clone.step(rng.choice(clone.legal_actions()))
        assert state_hash(env.state) == before
        model.step(rng.choice(model.legal_actions()))
    assert env.done
    replay = new_game(seed=19931)
    for action in env.state.semantic_actions:
        apply_action(replay, action)
    assert state_hash(replay) == state_hash(env.state)
    env.state.validate_basic_invariants()


def storage_model(counts, slots, dialect):
    env = PuertoRicoEnv()
    env.reset(seed=1)
    env.state.current_actor = 0
    env.state.players[0].goods.update(dict(zip(Good, counts, strict=True)))
    env.state.pending_decision = DecisionRequest(
        0, DecisionKind.STORAGE_PLAN, 1, context={"bulk_limit": slots}
    )
    env._micro = None
    model = NativeModel(env, dialect)
    model.prepare()
    return model


@pytest.mark.parametrize("slots", range(4))
@pytest.mark.parametrize("dialect", ["competition", "tag"])
def test_storage_reachable_plans_match_native_full_slot_contract(slots, dialect):
    # At least one multi-barrel kind; all 0/1/2 counts across three crop types.
    for prefix in itertools.product(range(3), repeat=3):
        counts = (*prefix, 2, 0)
        model = storage_model(counts, slots, dialect)
        leaves = set()
        stack = [model]
        while stack:
            current = stack.pop()
            for action in current.legal_actions():
                child = current.clone()
                if action == FINISH:
                    with patch(
                        "scripts.external_native_actions.apply_action",
                        return_value=SimpleNamespace(terminal=False),
                    ):
                        child.step_once(action)
                    kept = dict(child.completed.goods_by_type)
                    leaves.add(tuple(kept.get(g, 0) for g in Good))
                else:
                    child.step_once(action)
                    stack.append(child)
        kinds = [i for i, n in enumerate(counts) if n]
        if len(kinds) <= slots or (
            dialect == "competition"
            and len(kinds) == slots + 1
            and any(counts[i] == 1 for i in kinds)
        ):
            expected = {counts}
        else:
            expected = set()
            for bulk in itertools.combinations(kinds, slots):
                for single in set(kinds) - set(bulk):
                    expected.add(
                        tuple(n if i in bulk else int(i == single) for i, n in enumerate(counts))
                    )
        assert leaves == expected
