"""Independent replay rejects corrupted prefix, terminal and half-pair claims."""

import pickle
import stat
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import pytest
from scripts import e6_advice_precision_closeout as audit
from scripts.p2_transactions import fingerprint


@pytest.fixture
def replay(monkeypatch):
    scene = dict(seed=19, seat=0)
    actions = [dict(n=i) for i in range(3)]
    scores, groups = {0: 3, 1: 4, 2: 1, 3: 0}, [[1], [0], [2], [3]]

    def new_game(seed):
        assert seed == 19
        return SimpleNamespace(actions=[], game_over=False, players="players", seed=seed)

    def apply(state, action):
        state.actions.append(action)
        state.game_over = len(state.actions) == 3

    def state_hash(state):
        return fingerprint(state.actions)

    state = new_game(19)
    for action in actions:
        apply(state, action)
    saved = SimpleNamespace(
        state=state,
        terminated=True,
        truncated=False,
        final_scores=scores,
        ranking_groups=groups,
        config=SimpleNamespace(engine_version=1, ruleset_version=1),
        action_schema_version=2,
        observation_schema_version=3,
    )
    first_core = dict(
        actions=actions, spec=scene, state_hash=state_hash(state), env=pickle.dumps(saved)
    )
    outcome = dict(
        contract="label-continuation-core-v1",
        arbitrary_midgame_resume=False,
        terminal_core=first_core
        | dict(
            engine_version=1,
            ruleset_version=1,
            action_schema_version=2,
            observation_schema_version=3,
            micro_actions=0,
            expert_actions=0,
        ),
        result=dict(
            spec=scene,
            actions=actions,
            state_hash=state_hash(state),
            replay_verified=True,
            scores=scores,
            ranking_groups=groups,
            micro_actions=0,
            expert_actions=0,
        ),
        first=dict(core=first_core, micro=[1], action=actions[-1]),
    )
    source = dict(
        root=dict(lane=dict(actions=actions[:1]), P=actions[1], E=dict(n=99)),
        result=dict(spec=scene),
    )
    monkeypatch.setattr(audit, "new_game", new_game)
    monkeypatch.setattr(audit, "apply_action", apply)
    monkeypatch.setattr(audit, "action_from_dict", lambda x: x)
    monkeypatch.setattr(audit, "state_hash", state_hash)
    monkeypatch.setattr(audit.scoring, "final_scores", lambda _players: scores)
    monkeypatch.setattr(audit.scoring, "ranking_groups", lambda _players, _scores: groups)
    return deepcopy(outcome), deepcopy(source)


def test_independent_replay_rebuilds_every_action_and_margin(replay):
    value, source = replay
    calls = []
    assert audit.replay_terminal(value, source, "P", lambda: calls.append(True)) == 4
    assert calls


@pytest.mark.parametrize(
    "mutation",
    [
        lambda x: x.update(arbitrary_midgame_resume=True),
        lambda x: x["result"].update(replay_verified=1),
        lambda x: x["terminal_core"].update(action_schema_version=999),
        lambda x: x["terminal_core"].update(state_hash="wrong"),
        lambda x: x["result"].update(scores={0: 999}),
        lambda x: x["first"].update(action=dict(n=123)),
        lambda x: x["first"]["core"].update(state_hash="wrong"),
    ],
)
def test_saved_flags_do_not_replace_independent_replay_and_scoring(replay, mutation):
    value, source = replay
    mutation(value)
    with pytest.raises(ValueError):
        audit.replay_terminal(value, source, "P", lambda: None)


def test_valid_terminal_from_different_root_action_is_refused(replay):
    value, source = replay
    with pytest.raises(ValueError, match="source, action prefix"):
        audit.replay_terminal(value, source, "E", lambda: None)


def test_complete_pair_requires_both_receipts_and_independent_terminal_contrast():
    p, e = dict(payload="P", sha256="p"), dict(payload="E", sha256="e")
    record = dict(arms=dict(P=p, E=e), delta_thirds=-9)
    branches = dict(P=dict(receipt=p, margin=6), E=dict(receipt=e, margin=-3))
    audit.check_pair(record, branches)
    with pytest.raises(ValueError, match="physical branches"):
        audit.check_pair(record, dict(P=branches["P"]))
    record["delta_thirds"] = 9
    with pytest.raises(ValueError, match="independently reconstructed"):
        audit.check_pair(record, branches)


def test_inventory_rejects_reparse_entries_without_following_them(monkeypatch, tmp_path):
    @contextmanager
    def entries(_root):
        yield [
            SimpleNamespace(
                path=str(tmp_path / "junction"),
                stat=lambda **_kwargs: SimpleNamespace(st_mode=0, st_file_attributes=0x400),
            )
        ]

    monkeypatch.setattr(audit.os, "scandir", entries)
    with pytest.raises(ValueError, match="reparse"):
        audit.listing(tmp_path, lambda: None)


def test_inventory_rejects_a_windows_root_junction_even_when_not_a_symlink():
    root = SimpleNamespace(
        is_dir=lambda: True,
        is_symlink=lambda: False,
        lstat=lambda: SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x410),
    )
    with pytest.raises(ValueError, match="root is a reparse"):
        audit.listing(root, lambda: None)


def test_production_closeout_refuses_an_unsealed_live_task(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "BASE", tmp_path / "audit")
    monkeypatch.setattr(audit.sys, "argv", ["audit"])
    monkeypatch.setattr(audit.runner.ops, "exists", lambda _name: False)
    with pytest.raises(ValueError, match="original sealed scope"):
        audit.main()
