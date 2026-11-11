"""Synthetic trajectories verify gate ownership without real policy inference."""

import pickle
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from scripts import e6_advice_selection_work as work


class FakeEnv:
    def __init__(self):
        self.state = SimpleNamespace(
            round_index=1,
            pending_decision=SimpleNamespace(kind=SimpleNamespace(value="choose_role")),
            position=0,
            history=[],
        )
        self.done = False
        self._last_action = None


class FakeQuery:
    def __init__(self):
        self.count = 0

    def peek(self, env, _check):
        self.count += 1
        return dict(uid=f"query-{self.count}", action=dict(role="trader"), micro=[dict(action=1)])

    def resolve(self, env, _uid):
        return dict(accepted=env._last_action == dict(role="trader"))


class FakeLane:
    def __init__(self, scene, teacher):
        self.spec = scene
        self.env = FakeEnv()
        self.actions = self.env.state.history
        self.query = FakeQuery() if teacher else None
        self.bots = {}
        self.last_semantic_commit = False

    def notify(self):
        pass

    def step(self, action):
        self.env._last_action = dict(role="trader" if action else "builder")
        self.actions.append(deepcopy(self.env._last_action))
        self.env.state.position += 1
        self.env.done = self.env.state.position == 3
        self.last_semantic_commit = True

    def advance(self):
        pass

    def snapshot(self):
        # Deliberately expose the same alias as the production storage lane.
        return dict(spec=self.spec, actions=self.actions)

    def result(self):
        return dict(spec=self.spec, actions=self.actions, replay_verified=True)


class FakePreview:
    def __init__(self, env):
        self.env = deepcopy(env)


def fake_actor(lane, _model, rng, _mode, check):
    check()
    torch.randint(100, (1,), generator=rng)
    if isinstance(lane, FakePreview):
        lane.env._last_action = dict(role="builder")
        lane.env.state.history.append(dict(role="builder"))
        lane.env.state.position += 1
    else:
        lane.step(0)
    return [0]


@pytest.fixture
def trajectory(monkeypatch):
    monkeypatch.setattr(work, "SelectionLane", FakeLane)
    monkeypatch.setattr(work, "Preview", FakePreview)
    monkeypatch.setattr(work, "actor_semantic", fake_actor)
    monkeypatch.setattr(work, "committed", lambda env: deepcopy(env._last_action))
    monkeypatch.setattr(work, "state_hash", lambda state: repr((state.position, state.history)))
    monkeypatch.setattr(work, "teacher_labels", lambda _env, _advice: {})
    monkeypatch.setattr(work, "eligible", lambda _env, _label: True)
    monkeypatch.setattr(work, "verify_root", lambda _root: None)
    monkeypatch.setattr(work.gate_model, "feature_blocks", lambda *_args: (np.array([1.0]),) * 3)
    monkeypatch.setattr(work.gate_model, "predict", lambda model, _blocks: model["score"])
    monkeypatch.setattr(
        work.runner,
        "evidence",
        lambda: dict(parents={f"P{p}": dict(sha256="parent-sha") for p in range(3)}),
    )
    return dict(focal_seed=19, seat=0, seed=101)


def test_first_opportunity_gate_rejection_is_exact_parent_and_stops_query(trajectory):
    base = work.run(trajectory, None, 0, "P", lambda: None)
    rejected = work.run(trajectory, None, 0, "G", lambda: None, gate=dict(score=0.4999))
    observer = work.run(trajectory, None, 0, "O", lambda: None)
    work.validate_pair(base, rejected)
    work.validate_pair(base, observer)
    assert rejected["queries"] == observer["queries"] == 1
    assert rejected["opportunity"]["accepted"] is False
    assert rejected["trigger"] is None
    assert rejected["result"] == base["result"]
    assert rejected["final_rng"] == base["final_rng"]


def test_half_point_gate_accepts_same_single_action_without_changing_parent_clock(trajectory):
    base = work.run(trajectory, None, 0, "P", lambda: None)
    always = work.run(trajectory, None, 0, "E", lambda: None)
    gated = work.run(trajectory, None, 0, "G", lambda: None, gate=dict(score=0.5))
    work.validate_triple(base, always, gated)
    assert gated["queries"] == 1
    assert gated["result"] == always["result"]
    assert gated["result"]["actions"] == [dict(role="trader")] + [dict(role="builder")] * 2
    assert gated["final_rng"] == base["final_rng"]
    assert gated["trigger"]["action_index"] == 0
    assert gated["root"] is None


def test_captured_root_freezes_preaction_replay_list_and_rng(trajectory):
    observer = work.run(trajectory, None, 1, "O", lambda: None, capture_root=True)
    root = observer["root"]
    assert root["lane"]["actions"] == []
    assert observer["result"]["actions"] == [dict(role="builder")] * 3
    assert root["lane"]["actions"] is not observer["result"]["actions"]
    rng = torch.Generator().manual_seed(trajectory["focal_seed"])
    assert torch.equal(root["rng_before"], rng.get_state())
    torch.randint(100, (1,), generator=rng)
    assert torch.equal(root["rng_after"], rng.get_state())


def test_pair_validation_rejects_changed_parent_clock_and_second_opportunity(trajectory):
    base = work.run(trajectory, None, 0, "P", lambda: None)
    alternative = work.run(trajectory, None, 0, "E", lambda: None)
    modified = deepcopy(alternative)
    modified["probes"][0]["rng_after"] = "wrong"
    with pytest.raises(ValueError, match="prefix|clock"):
        work.validate_pair(base, modified)
    modified = deepcopy(alternative)
    modified["teacher_trace"].append(dict(action_index=1, disagreed=True))
    modified["queries"] += 1
    with pytest.raises(ValueError, match="first eligible"):
        work.validate_pair(base, modified)


def test_triple_validation_rejects_threshold_tampering_and_mismatched_opportunity(trajectory):
    base = work.run(trajectory, None, 0, "P", lambda: None)
    always = work.run(trajectory, None, 0, "E", lambda: None)
    gated = work.run(trajectory, None, 0, "G", lambda: None, gate=dict(score=0.7))
    gated["opportunity"]["score"] = 0.4
    with pytest.raises(ValueError, match="half-point"):
        work.validate_triple(base, always, gated)
    gated["opportunity"]["score"] = 0.7
    gated["opportunity"]["teacher_uid"] = "other"
    with pytest.raises(ValueError, match="share"):
        work.validate_triple(base, always, gated)


def test_missing_gate_and_unregistered_mode_fail_before_a_game():
    for mode, gate in (("unknown", None), ("G", None)):
        with pytest.raises(ValueError, match="mode and gate"):
            work.run({}, None, 0, mode, lambda: None, gate=gate)


def test_changed_untriggered_terminal_is_rejected(trajectory):
    base = work.run(trajectory, None, 0, "P", lambda: None)
    observer = work.run(trajectory, None, 0, "O", lambda: None)
    observer["final_opponents"] = {1: "changed"}
    with pytest.raises(ValueError, match="zero trajectory"):
        work.validate_pair(base, observer)


def test_parent_proposal_reconstruction_checks_full_rng_state(trajectory, monkeypatch):
    observer = work.run(trajectory, None, 0, "O", lambda: None, capture_root=True)
    root = observer["root"]
    monkeypatch.setattr(work, "restore_lane", lambda snapshot: FakeLane(snapshot["spec"], False))
    proof = work.verify_parent_proposal(root, None, lambda: None)
    assert proof["post_hash"] == root["original_post_hash"]
    root["rng_after"] = root["rng_before"]
    with pytest.raises(ValueError, match="proposal and RNG"):
        work.verify_parent_proposal(root, None, lambda: None)


class MemoryOps:
    def __init__(self, scene):
        self.records = {}
        self.reservations = []
        self.case = dict(scene=scene, parent=0)

    def schedule(self):
        return dict(collection=[self.case])

    def authority_sha(self, _kind):
        return "manifest"

    def exists(self, name):
        return name in self.records

    def get(self, name):
        return deepcopy(self.records[name])

    def put(self, name, value):
        assert name not in self.records
        self.records[name] = deepcopy(value)

    def reserve(self, kind, logical):
        self.reservations.append((kind, logical))

    def seed(self, *labels):
        return sum(ord(c) for c in repr(labels))


def test_absent_training_opportunities_are_explicit_and_cannot_trigger_fit(trajectory, monkeypatch):
    memory = MemoryOps(trajectory)
    monkeypatch.setattr(work, "ops", memory)
    identity = dict(
        scene=trajectory,
        parent=0,
        model="parent-sha",
        mode="O",
        capture_root=True,
        gate=None,
        manifest="manifest",
    )
    source = dict(identity=identity, sha256="collection-sha")
    value = dict(
        result=dict(spec=trajectory, replay_verified=True),
        trigger=None,
        opportunity=None,
        root=None,
    )
    monkeypatch.setattr(work, "loaded", lambda _name: (deepcopy(source), deepcopy(value)))
    monkeypatch.setattr(work.runner, "COLLECTION", 1)
    monkeypatch.setattr(work.runner, "REPEATS", 2)
    monkeypatch.setattr(work.runner, "PARENTS", 3)
    monkeypatch.setattr(work.runner, "MIN_ROOTS", 128)
    monkeypatch.setattr(work.runner, "MIN_PARENT_ROOTS", 32)
    monkeypatch.setattr(work.gate_model, "fit", lambda *_args: pytest.fail("Unexpected fitting"))
    for repeat in range(2):
        work.labels(0, repeat, lambda: None)
        work.labels(0, repeat, lambda: None)
    assert memory.reservations == []
    work.fit(lambda: None)
    assert memory.records[work.GATE_PATH]["status"] == "TRAINING_COVERAGE_INSUFFICIENT"
    assert memory.records[work.GATE_PATH]["roots_by_parent"] == [0, 0, 0]
    assert memory.reservations == []
    source["sha256"] = "changed-source"
    with pytest.raises(ValueError, match="another collection root"):
        work.labels(0, 0, lambda: None)


def test_training_collection_identity_cannot_silently_change(trajectory, monkeypatch):
    memory = MemoryOps(trajectory)
    monkeypatch.setattr(work, "ops", memory)
    identity = dict(
        scene=trajectory,
        parent=0,
        model="parent-sha",
        mode="E",
        capture_root=True,
        gate=None,
        manifest="manifest",
    )
    monkeypatch.setattr(
        work,
        "loaded",
        lambda _name: (
            dict(identity=identity),
            dict(result=dict(spec=trajectory, replay_verified=True), trigger=None),
        ),
    )
    with pytest.raises(ValueError, match="registered parent scene"):
        work.collection_value(0)


def test_training_label_is_recomputed_from_two_hashed_terminal_payloads(trajectory, monkeypatch):
    memory = MemoryOps(trajectory)
    monkeypatch.setattr(work, "ops", memory)
    source = dict(
        sha256="collection-sha", identity=dict(scene=trajectory, parent=0, model="parent-sha")
    )
    root = dict(parent=0)
    identity = dict(index=0, repeat=1, collection="collection-sha")
    seed = memory.seed("continuation", 0, 1)
    branches = {}
    for side, score in (("P", 5), ("E", 8)):
        env = FakeEnv()
        env.state.seed = trajectory["seed"]
        env.terminated, env.truncated = True, False
        env.final_scores = {0: score, 1: 6, 2: 7, 3: 8}
        env.ranking_groups = [[3], [2], [1], [0]]
        value = dict(
            result=dict(
                spec=trajectory,
                replay_verified=True,
                state_hash=work.state_hash(env.state),
                scores=env.final_scores,
                ranking_groups=env.ranking_groups,
            ),
            lane=dict(spec=trajectory, env=pickle.dumps(env)),
        )
        receipt = dict(
            identity=identity | dict(side=side, seed=seed, model="parent-sha"),
            sha256="branch-" + side,
        )
        branches[f"labels/000_1_{side}.json"] = (receipt, value)
    record = dict(
        status="PASS",
        **identity,
        seed=seed,
        delta_thirds=9,
        arms={side: branches[f"labels/000_1_{side}.json"][0] for side in ("P", "E")},
    )
    monkeypatch.setattr(work, "loaded", lambda name: deepcopy(branches[name]))
    assert work.verified_label(0, 1, source, root, record) == 9
    record["delta_thirds"] = 12
    with pytest.raises(ValueError, match="terminal score contrast"):
        work.verified_label(0, 1, source, root, record)
    record["delta_thirds"] = 9
    branches["labels/000_1_E.json"][1]["result"]["scores"] = {0: 100, 1: 6, 2: 7, 3: 8}
    with pytest.raises(ValueError, match="real terminal branches"):
        work.verified_label(0, 1, source, root, record)
