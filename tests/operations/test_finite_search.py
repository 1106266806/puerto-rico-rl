"""Rule equivalence and public-information search boundaries, no weight training."""

from __future__ import annotations

import random

import pytest
from finite_search.public import PublicMemory, SearchContext, world
from finite_search.search import SearchBudget, candidates

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.env import PuertoRicoEnv


def contexts(seed: int):
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    memory = PublicMemory(env.observe_structured(0))
    bot = StrategicHeuristicBot()
    count = 0
    while not env.done:
        actor = env.agent_selection
        decision = env.state.pending_decision
        if decision.kind in (DecisionKind.CHOOSE_ROLE, DecisionKind.CHOOSE_BUILDING_OR_PASS):
            yield env, memory, SearchContext.capture(memory, env.action_mask(), decision.kind.value)
        action = bot.act(env.observe(actor), decision, env.action_mask())
        env.step(action)
        memory.update(env.observe_structured(0))
        count += 1
        assert count < 10000


@pytest.mark.parametrize("seed", [0, 1, 7, 19])
def test_public_multiset_and_masks_through_full_game(seed):
    count = 0
    for env, memory, context in contexts(seed):
        from collections import Counter

        assert Counter(memory.unseen) == Counter(k.value for k in env.state.plantation_deck)
        assert Counter(memory.discard) == Counter(k.value for k in env.state.plantation_discard)
        hypothetical = world(context, 876)
        assert hypothetical.action_mask() == env.action_mask()
        assert hypothetical.observe_structured(0) == env.observe_structured(0)
        count += 1
    assert count > 20


def test_missing_history_refused():
    env = PuertoRicoEnv()
    env.reset(seed=5)
    env.step(next(i for i, yes in enumerate(env.action_mask()) if yes))
    with pytest.raises(ValueError):
        PublicMemory(env.observe_structured(0))


def test_hidden_input_invariance_and_isolation():
    env, memory, context = next(contexts(4))
    before = env.replay_id
    a = world(context, 99)
    env.state.seed = 123456
    env.state.rng = random.Random(993)
    env.state.plantation_deck.reverse()
    same = SearchContext.capture(memory, env.action_mask(), context.kind)
    b = world(same, 99)
    assert a.replay_id == b.replay_id
    a.state.players[0].doubloons += 100
    assert b.state.players[0].doubloons != a.state.players[0].doubloons
    assert env.state.players[0].doubloons != a.state.players[0].doubloons
    assert before != env.replay_id  # deliberate hidden-state perturbation affected only fixture


def test_root_candidates_keep_original_and_pass():
    for env, _, context in contexts(2):
        scores = [float(i) for i in range(len(context.legal))]
        options = candidates(context, scores, 81)
        assert max(i for i, yes in enumerate(context.legal) if yes) in options
        assert all(context.legal[i] for i in options)
        if context.kind == "choose_building_or_pass":
            from puerto_rico.core.actions import PassOptionalAction

            passes = [
                i
                for i, yes in enumerate(context.legal)
                if yes and isinstance(env.codec.decode(i, env.state), PassOptionalAction)
            ]
            assert set(passes) <= set(options)
            assert len(options) <= 6
            return
    pytest.fail("fixture had no building root")


@pytest.mark.parametrize("seconds,batches", [(10, 8), (30, 32)])
def test_registered_profiles(seconds, batches):
    SearchBudget(seconds, batches).validate()


def test_unregistered_profile_refused():
    with pytest.raises(ValueError):
        SearchBudget(60, 64).validate()


def test_full_continuation_rule_equivalence():
    env, _, context = next(contexts(8))
    sim = world(context, 33)
    # Only this omniscient test fixture aligns hidden future; production never receives it.
    sim.state.plantation_deck = list(env.state.plantation_deck)
    sim.state.rng.setstate(env.state.rng.getstate())
    bot = StrategicHeuristicBot()
    while not env.done:
        assert env.action_mask() == sim.action_mask()
        actor = env.agent_selection
        move = bot.act(env.observe(actor), env.state.pending_decision, env.action_mask())
        env.step(move)
        sim.step(move)
        assert env.observe_structured(0) == sim.observe_structured(0)
    assert env.final_scores == sim.final_scores


def test_search_discards_partial_batch_and_replays(monkeypatch):
    from finite_search import search

    env, _, context = next(contexts(3))
    scores = [float(i) for i in range(len(context.legal))]
    monkeypatch.setattr(search, "logits", lambda *_: scores)
    options = search.candidates(context, scores, 2)
    calls = []

    def fake_rollout(ctx, action, policy, seed, cutoff):
        calls.append(action)
        if len(calls) > 2 * len(options) + 1:
            raise search.BudgetExpired
        return 1 if action == options[-1] else 4

    monkeypatch.setattr(search, "rollout", fake_rollout)
    decision = search.choose(context, env.observe(0), None, 2)
    assert decision.batches == 2
    assert decision.action == options[-1]
    assert decision.fallback is None
    calls.clear()
    replay = search.choose(context, env.observe(0), None, 2, replay_batches=2)
    assert replay.rank_sums == decision.rank_sums
    assert replay.action == decision.action


def test_search_insufficient_budget_is_explicit(monkeypatch):
    from finite_search import search

    env, _, context = next(contexts(3))
    monkeypatch.setattr(search, "logits", lambda *_: [0.0] * len(context.legal))
    decision = search.choose(context, env.observe(0), None, 2, replay_batches=0)
    assert decision.action == decision.original
    assert decision.fallback == "INSUFFICIENT_COMPLETE_BATCHES"


def test_search_does_not_hide_rule_errors(monkeypatch):
    from finite_search import search

    env, _, context = next(contexts(3))
    monkeypatch.setattr(search, "logits", lambda *_: [0.0] * len(context.legal))

    def bad(*args):
        raise ValueError("illegal simulation")

    monkeypatch.setattr(search, "rollout", bad)
    with pytest.raises(ValueError, match="illegal simulation"):
        search.choose(context, env.observe(0), None, 2)


@pytest.mark.parametrize("seed", [21, 22, 23])
def test_random_public_history_handles_hacienda_and_reshuffles(seed):
    from collections import Counter

    from puerto_rico.bots.random_bot import RandomBot

    env = PuertoRicoEnv()
    env.reset(seed=seed)
    memory = PublicMemory(env.observe_structured(0))
    bot = RandomBot(seed)
    count = 0
    while not env.done:
        actor = env.agent_selection
        decision = env.state.pending_decision
        move = bot.act(env.observe(actor), decision, env.action_mask())
        env.step(move)
        memory.update(env.observe_structured(0))
        assert Counter(memory.unseen) == Counter(k.value for k in env.state.plantation_deck)
        count += 1
        assert count < 100000


def test_projection_never_forwards_secret_fields():
    for env, memory, context in contexts(0):
        assert all(p["secret_vp"] is None for p in context.visible["players"])
        assert not {"seed", "rng", "plantation_deck", "plantation_discard"} & set(context.visible)
        if any(p.secret_vp for p in env.state.players):
            before = SearchContext.capture(memory, env.action_mask(), context.kind)
            for p in env.state.players:
                p.secret_vp += 17
            assert SearchContext.capture(memory, env.action_mask(), context.kind) == before
            return
    pytest.fail("fixture never scored")


def test_transaction_interruption_and_duplicate_publish(tmp_path, monkeypatch):
    import time

    from experiment_ops.core import Deadline
    from f21_lr_retention import storage
    from finite_search import work

    m = {"primary": str(tmp_path / "P"), "backup": str(tmp_path / "B"), "binding": "test"}
    original = storage.copy_verified

    def fail(*args):
        raise OSError("injected backup interruption")

    monkeypatch.setattr(storage, "copy_verified", fail)
    with pytest.raises(OSError, match="injected"):
        work.transaction(m, "fixture", {"data": 1}, Deadline(time.time() + 60))
    assert work.existing(m, "fixture") is None
    monkeypatch.setattr(storage, "copy_verified", original)
    work.transaction(m, "fixture", {"data": 1}, Deadline(time.time() + 60))
    work.transaction(m, "fixture", {"data": 1}, Deadline(time.time() + 60))
    assert work.required(m, "fixture") == {"data": 1}
    with pytest.raises(Exception, match="immutable content conflict"):
        work.transaction(m, "fixture", {"data": 2}, Deadline(time.time() + 60))


def test_wrong_manifest_sha_is_refused_before_dispatch(tmp_path):
    from experiment_ops.core import Refused
    from finite_search.runtime import load

    p = tmp_path / "manifest.json"
    p.write_text("{}")
    with pytest.raises(Refused):
        load(p, "0" * 64)


def test_controller_event_does_not_forge_terminal_state(tmp_path):
    import json

    from finite_search.control import event

    (tmp_path / "manifest.json").write_text("{}")
    event(
        {"evidence": str(tmp_path), "protocol": "F21_FINITE_SEARCH_01", "window": {}},
        "UNIT_FINISHED",
        result={"exit_code": 0},
    )
    index = json.loads((tmp_path / "control_index.json").read_text(encoding="utf-8"))
    assert index["status"] == "FORMAL_RUNNING"
    assert index["phase"] == "UNIT_FINISHED"


def test_absolute_clock_forward_and_monotonic_limit(monkeypatch):
    from experiment_ops import core

    wall, monotonic = [100.0], [50.0]
    monkeypatch.setattr(core.time, "time", lambda: wall[0])
    monkeypatch.setattr(core.time, "monotonic", lambda: monotonic[0])
    lease = core.Deadline(150, 100)
    wall[0] = 151
    with pytest.raises(TimeoutError):
        lease.check()
    wall[0], monotonic[0] = 90, 101
    with pytest.raises(TimeoutError):
        lease.check()


def test_local_supervision_records_lost_without_claiming_notification(tmp_path):
    import time

    from finite_search.control import supervision

    data = supervision({"evidence": str(tmp_path)}, time.time() - 3700)
    assert data["status"] == "LOST"
    assert data["notification_delivery"] == "NOT_INDEPENDENTLY_VERIFIED"


def test_new_observer_envelope_reclaims_real_child(tmp_path, monkeypatch):
    import sys
    import time

    from finite_search import control

    monkeypatch.setattr(
        control, "command", lambda *args: [sys.executable, "-B", "-c", "import time;time.sleep(20)"]
    )
    result = control.envelope(
        {
            "evidence": str(tmp_path),
            "repository": str(tmp_path),
            "window": {"writer_end": time.time() + 0.5},
        },
        tmp_path / "manifest.json",
        "0" * 64,
    )
    assert result["all_job_processes_exited"]
    assert result["exit_code"] is None
    assert "absolute writer deadline" in result["error"]


def test_native_memory_query_preserves_win64_pseudo_handle():
    import ctypes

    from finite_search.runtime import query_memory

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t)
            for n in (
                "peak_rss",
                "rss",
                "peak_paged",
                "paged",
                "peak_nonpaged",
                "nonpaged",
                "page",
                "peak_page",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    assert query_memory(counters)
    assert counters.rss > 0
