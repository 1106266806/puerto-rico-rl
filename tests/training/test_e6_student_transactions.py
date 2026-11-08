"""Regression cases for effects and exactly-once E6 semantic settlement."""

import copy
import pickle
from types import SimpleNamespace

import pytest
from scripts import e6_student_query_v2 as q
from scripts.e6_student_effects import INTENT, EffectAudit, rejected


def vm(intent="6", men=3, rng=7):
    return dict(
        vm=dict(
            globals={
                INTENT: dict(data=("str", intent)),
                "intbuildings_manned": dict(data=("int", men)),
                "intnext_production": dict(data=("int", men)),
            },
            rng=("int", rng),
            queue=("list", []),
        ),
        queue_decision=None,
    )


def row(category, name, after="", source="strcomputer_selects_role"):
    return dict(category=category, path=("global", name), after=("str", after), source=source)


def test_rejected_role_does_not_install_new_or_same_value_intent():
    pre, synced, post = vm(""), vm(""), vm("6", rng=11)
    result = rejected(pre, synced, post, [row("intent", INTENT, "6")], "choose_role")
    assert result["vm"]["globals"][INTENT]["data"] == ("str", "")
    assert result["vm"]["rng"] == ("int", 11)
    pre = vm("6")
    result = rejected(pre, synced, post, [row("intent", INTENT, "6")], "choose_role")
    assert result["vm"]["globals"][INTENT] == pre["vm"]["globals"][INTENT]


@pytest.mark.parametrize("kind", ["choose_plantation_or_quarry", "choose_building_or_pass"])
def test_old_consumed_or_skipped_intent_is_not_resurrected(kind):
    result = rejected(vm(), vm(), vm("", rng=19), [], kind)
    assert result["vm"]["globals"][INTENT]["data"] == ("str", "")
    assert result["vm"]["rng"] == ("int", 19)


def test_hacienda_rejection_preserves_unconsumed_plan():
    result = rejected(vm(), vm(), vm(), [], "hacienda_option")
    assert result["vm"]["globals"][INTENT]["data"] == ("str", "6")


def test_mayor_rejection_restores_synced_world_not_stale_pre():
    pre, synced, post = vm(men=1), vm(men=4), vm(men=9, rng=23)
    post["vm"]["queue"] = ("list", [("int", 18)])
    result = rejected(pre, synced, post, [row("simulation", "intbuildings_manned")], "mayor")
    assert result["vm"]["globals"]["intbuildings_manned"]["data"] == ("int", 4)
    assert result["vm"]["globals"]["intnext_production"]["data"] == ("int", 4)
    assert result["vm"]["rng"] == ("int", 23)
    assert result["vm"]["queue"] == ("list", [])
    assert post["vm"]["globals"]["intbuildings_manned"]["data"] == ("int", 9)


def test_audit_records_same_value_assignment_through_alias_without_global_patch():
    class Ref:
        def __init__(self, value):
            self.value = value

        def set(self, value):
            self.value = value

    audit = EffectAudit.__new__(EffectAudit)
    audit.runtime = SimpleNamespace(Single=type("Single", (float,), {}))
    audit.stage, audit.stack, audit.journal, audit.replacements = "decision", [], [], []
    audited, untouched = Ref("6"), Ref("6")
    audit._ref(audited, ("global", INTENT))
    alias = audited
    audit.stack.append("strcomputer_selects_role")
    alias.set("6")
    assert len(audit.journal) == 1
    assert audit.journal[0]["before"] == audit.journal[0]["after"] == ("str", "6")
    assert type(untouched) is Ref
    audit.stack[:] = ["unexpected_writer"]
    with pytest.raises(ValueError, match="UNCLASSIFIED"):
        alias.set("X")


def transaction(monkeypatch):
    x = q.SemanticQuery.__new__(q.SemanticQuery)
    x.seat, x.sequence, x.generation = 0, 0, 0
    x.observer, x.scratch = SimpleNamespace(boundary=(1, 0, 0)), SimpleNamespace()
    x.intent_owner, x.last = None, None
    x.pending = dict(
        uid="u",
        kind="choose_role",
        suggestion=dict(action={"role": "settler"}),
        pre=vm(""),
        synced=vm(""),
        post=vm("6", rng=21),
        journal=[row("intent", INTENT, "6")],
        before_hash="before",
        before_events=0,
        owner=None,
        before_state=pickle.dumps(SimpleNamespace(hash="before")),
    )
    monkeypatch.setattr(
        q.typed, "restore", lambda bot, value: setattr(bot, "state", copy.deepcopy(value))
    )
    monkeypatch.setattr(q, "action_to_dict", lambda action: action)
    monkeypatch.setattr(q, "state_hash", lambda state: state.hash)
    monkeypatch.setattr(q, "typed_digest", q.fingerprint)
    monkeypatch.setattr(q, "action_from_dict", lambda action: action)
    monkeypatch.setattr(q, "apply_action", lambda state, action: setattr(state, "hash", "after"))
    env = SimpleNamespace(
        _micro=None,
        _last_action={"role": "settler"},
        state=SimpleNamespace(hash="after", events=[1], round_index=1),
    )
    return x, env


def test_same_settler_commits_future_plan_exactly_once(monkeypatch):
    x, env = transaction(monkeypatch)
    first = x.resolve(env, "u")
    assert first["accepted"] and x.sequence == 1
    assert x.intent_owner["target"] == "choose_plantation_or_quarry"
    assert x.observer.state["vm"]["globals"][INTENT]["data"] == ("str", "6")
    assert x.resolve(env, "u") == first and x.sequence == 1
    env._last_action = {"role": "builder"}
    with pytest.raises(ValueError, match="conflicting"):
        x.resolve(env, "u")


def test_rejected_settler_never_invents_builder_intent(monkeypatch):
    x, env = transaction(monkeypatch)
    env._last_action = {"role": "builder"}
    result = x.resolve(env, "u")
    assert not result["accepted"] and x.intent_owner is None
    assert x.observer.state["vm"]["globals"][INTENT]["data"] == ("str", "")
    assert x.observer.state["vm"]["rng"] == ("int", 21)


def test_uncommitted_or_wrong_transaction_cannot_mutate_teacher(monkeypatch):
    x, env = transaction(monkeypatch)
    with pytest.raises(ValueError, match="stale"):
        x.resolve(env, "different")
    env._micro = object()
    with pytest.raises(ValueError, match="not committed"):
        x.resolve(env, "u")
    assert not hasattr(x.observer, "state") and x.sequence == 0


def test_eager_next_micro_state_is_a_semantic_boundary():
    env = SimpleNamespace(_micro=SimpleNamespace(index=0))
    assert q.semantic_start(env)
    env._micro.index = 1
    assert not q.semantic_start(env)


def test_committed_action_can_resolve_before_next_micro_plan(monkeypatch):
    x, env = transaction(monkeypatch)
    env._micro = SimpleNamespace(index=0)
    assert x.resolve(env, "u")["accepted"]


def test_later_unrelated_engine_state_cannot_settle_old_suggestion(monkeypatch):
    x, env = transaction(monkeypatch)
    env.state.hash = "later-unrelated-action"
    with pytest.raises(ValueError, match="single real action"):
        x.resolve(env, "u")
    assert not hasattr(x.observer, "state") and x.sequence == 0


def test_valid_core_transition_does_not_require_a_new_public_event(monkeypatch):
    x, env = transaction(monkeypatch)
    x.pending["before_events"] = len(env.state.events)
    assert x.resolve(env, "u")["accepted"]
