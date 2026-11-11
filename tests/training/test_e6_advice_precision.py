"""Prospective random split, source ownership and fail-closed precision stages."""

import json
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
from scripts import e6_advice_precision as runner
from scripts import e6_advice_precision_work as work
from scripts import e6_advice_selection_work as original


@pytest.fixture
def schedule(monkeypatch):
    monkeypatch.setattr(runner.source.ops, "schedule", lambda: dict(seed_table=[]))
    monkeypatch.setattr(runner.source.ops, "authority_sha", lambda _name: "source-manifest")
    monkeypatch.setattr(runner.source, "inherited_games", set)
    return runner.plan()


def test_new_scenes_keep_all_seats_and_frozen_training_pool(schedule):
    assert len(schedule["evaluation"]) == 48
    assert schedule["triples"] == 576 and schedule["roots"] == 384
    assert schedule["inherited_repeats"] == [0, 1]
    assert schedule["new_repeats"] == list(range(2, 8))
    for block in schedule["evaluation"]:
        assert [row["seat"] for row in block] == [0, 1, 2, 3]
        assert len({row["seed"] for row in block}) == 1
        assert len({row["focal_seed"] for row in block}) == 4
        assert all(row["stream"].startswith(runner.TASK + "/confirmation/") for row in block)
        assert not {"E59", "E469", "E1611", "E1239"} & set(block[0]["opponents"])
    labels = {tuple(row["labels"]): row["seed"] for row in schedule["seed_table"]}
    assert len(labels) == len(set(labels.values()))
    assert len([key for key in labels if key[0] == "continuation"]) == 384 * 6
    assert all(("continuation", 0, old) not in labels for old in (0, 1))


def test_source_random_collision_refused(monkeypatch, schedule):
    old = schedule["seed_table"][0]["seed"]
    monkeypatch.setattr(runner.source.ops, "schedule", lambda: dict(seed_table=[dict(seed=old)]))
    with pytest.raises(ValueError, match="collide"):
        runner.plan()


@pytest.mark.parametrize(
    "stage,indices",
    [
        ("collect", [0]),
        ("test", []),
        ("labels", [0, 0]),
        ("labels", [0, 1]),
        ("labels", [384, 2]),
        ("labels", [0, True]),
        ("labels", [0, 8]),
        ("evaluate", [0, 0]),
        ("evaluate", [0, 0, 4]),
        ("q_compact", [4]),
    ],
)
def test_unregistered_units_refused(stage, indices):
    with pytest.raises(ValueError, match="Unregistered"):
        runner.validity(stage, indices)


def test_fit_and_confirmation_require_all_fixed_rows_and_real_qualification(monkeypatch):
    rows = {
        "qualification/native.json": dict(status="PASS"),
        runner.QUAL: dict(status="PASS", manifest="current"),
        "labels/complete.json": dict(roots=384, repeats=8, new_pairs=2304),
        "learning/gate8.json": dict(status="PASS"),
        "qualification/gate.json": dict(status="PASS"),
        "evaluation/complete.json": dict(triples=576),
    }
    monkeypatch.setattr(runner.ops, "get", lambda name: rows[name])
    monkeypatch.setattr(runner.ops, "authority_sha", lambda _name: "current")
    runner.gates("score", [])
    for key, replacement, stage in [
        (runner.QUAL, dict(status="PASS", manifest="stale"), "labels"),
        ("labels/complete.json", dict(roots=383, repeats=8, new_pairs=2298), "fit"),
        ("qualification/gate.json", dict(status="FAIL"), "evaluate"),
        ("evaluation/complete.json", dict(triples=575), "score"),
    ]:
        prior = rows[key]
        rows[key] = replacement
        with pytest.raises(ValueError):
            runner.gates(stage, [0, 2] if stage == "labels" else [])
        rows[key] = prior


def test_new_namespace_uses_new_opponent_seed_provider():
    scene = runner.scene("Q", "T_X", 0, 0)
    assert work.scene_ops(scene, runner) is runner.ops
    changed = deepcopy(scene)
    changed["teacher_seed"] = runner.source.ops.seed("teacher", "Q", "T_X", 0, 0)
    with pytest.raises(ValueError, match="random stream"):
        work.scene_ops(changed, runner)
    changed["stream"] = runner.TASK + "/train/T_X"
    with pytest.raises(ValueError, match="random domain"):
        work.scene_ops(changed, runner)


def test_work_run_constructs_explicit_new_lane_and_keeps_original_unchanged(monkeypatch):
    observed = []

    def code(scene, *_args):
        return observed.append(SelectionLane)  # noqa: F821

    monkeypatch.setattr(original, "run", code)
    instance = work.Work(runner)
    scene = runner.scene("confirmation", "T_S", 0, 0)
    instance.run(scene, None, 0, "P", lambda: None)
    assert observed == [instance.lane_type]
    assert instance.lane_type is not original.SelectionLane
    assert instance.lane_type.bound_runner is runner


def test_source_r0_r1_always_use_source_reader_and_source_seed(monkeypatch):
    calls = []
    root = dict(parent=1, x=(np.array([1.0]),), P={}, E={})
    receipt = dict(sha256="root-sha", identity=dict(parent=1, model="parent-sha"))
    source_runner = SimpleNamespace(
        TASK="old",
        ops=SimpleNamespace(
            seed=lambda *_args: 901,
            get=lambda _name: dict(arms={}),
            authority_sha=lambda _name: "old-manifest",
        ),
    )
    source_work = SimpleNamespace(
        collection_value=lambda i: (receipt, dict(root=root)),
        verified_label=lambda *args: calls.append(args) or 9,
    )
    adapter = work.SourceAdapter(source_runner, source_work)
    ref = adapter.label_ref(0, 1)
    assert ref["seed"] == 901 and ref["delta_thirds"] == 9
    assert calls[0][:2] == (0, 1)
    assert ref["source_manifest"] == "old-manifest" and ref["source_collection_sha"] == "root-sha"
    with pytest.raises(ValueError, match="r0/r1"):
        adapter.label_ref(0, 2)


def test_production_gate_conditions_cannot_lose_their_explicit_gate_sha():
    instance = work.Work(runner)
    with pytest.raises(ValueError, match="explicit frozen gate"):
        instance.arm("x", {}, 0, None, "sha", "G8", "evaluation", [], lambda: None)
    with pytest.raises(ValueError, match="condition"):
        instance.arm("x", {}, 0, None, "sha", "G", "evaluation", [], lambda: None)


def test_actual_context_binds_current_xhigh_without_mutating_legacy_ultra(monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_THREAD_ID", "test-precision-thread")
    monkeypatch.setitem(runner.actual_context.__globals__, "SESSION_ROOT", tmp_path)
    path = tmp_path / "test-precision-thread.jsonl"
    payload = dict(model="gpt-6.1-sol", effort="xhigh", turn_id="actual-user-turn")
    path.write_text(
        json.dumps(dict(type="turn_context", timestamp="2026-11-12", payload=payload)),
        encoding="utf8",
    )
    assert runner.actual_context() == payload
    payload["effort"] = "ultra"
    path.write_text(
        json.dumps(dict(type="turn_context", timestamp="2026-11-12", payload=payload)),
        encoding="utf8",
    )
    with pytest.raises(ValueError, match="Sol/xhigh"):
        runner.actual_context()
    assert ("gpt-6.1-sol", "ultra") in runner.source.actual_context.__code__.co_consts
    assert ("gpt-6.1-sol", "xhigh") not in runner.source.actual_context.__code__.co_consts
