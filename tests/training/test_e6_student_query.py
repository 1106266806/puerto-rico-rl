"""Check semantic shadow isolation without running any real policies."""

from types import SimpleNamespace

import pytest
from scripts import e6_student_query as q

from puerto_rico.core.actions import PassOptionalAction


class Env:
    agent_selection = 0
    done = False
    _micro = None

    def __init__(self):
        self.n = 0

    def action_mask(self):
        return (True, True)

    def step(self, action):
        self.n += 1
        self._micro = SimpleNamespace(max_steps=2) if self.n == 1 else None
        self._last_action = PassOptionalAction()
        return None, None, None, None, dict(micro_step=self.n == 1)


def query(monkeypatch):
    x = q.SemanticQuery.__new__(q.SemanticQuery)
    x.seat = 0
    x.observer = SimpleNamespace(cursor=7)
    x.scratch = SimpleNamespace(cursor=99)

    def act(env):
        x.scratch.cursor += 1
        return 1

    x.scratch.act_env = act
    monkeypatch.setattr(
        q,
        "State",
        SimpleNamespace(
            dumps=lambda bot: bytes([bot.cursor]),
            loads=lambda raw: raw[0],
            restore=lambda bot, value: setattr(bot, "cursor", value),
        ),
    )
    return x


def test_complete_plan_isolated_and_repeated_query_reproducible(monkeypatch):
    x, env = query(monkeypatch), Env()
    first = x.suggest(env)
    second = x.suggest(env)
    assert first == second
    assert [r["action"] for r in first["micro"]] == [1, 1]
    assert first["query_state"] == bytes([9])
    assert env.n == 0 and env._micro is None and x.observer.cursor == 7


def test_observer_leak_is_rejected(monkeypatch):
    x, env = query(monkeypatch), Env()

    def leaking_action(shadow):
        x.observer.cursor += 1
        return 1

    x.scratch.act_env = leaking_action
    with pytest.raises(ValueError, match="persistent observer"):
        x.suggest(env)


def test_reject_partial_student_prefix(monkeypatch):
    x, env = query(monkeypatch), Env()
    env._micro = SimpleNamespace(max_steps=2)
    with pytest.raises(ValueError, match="semantic start"):
        x.suggest(env)
