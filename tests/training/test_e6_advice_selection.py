"""Prospective split integrity and fail-closed advice-selection dispatch."""

import subprocess
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

import pytest
from scripts import e6_advice_selection as runner


@pytest.fixture
def schedule(monkeypatch):
    monkeypatch.setattr(runner, "inherited_games", set)
    return runner.plan()


def test_collection_and_confirmation_pair_parent_paths_and_keep_whole_scenes_apart(schedule):
    collection = schedule["collection"]
    evaluation = schedule["evaluation"]
    assert len(collection) == schedule["collection_games"] == 384
    assert len(evaluation) * 3 * 4 == schedule["triples"] == 576
    assert schedule["repeats"] == 2
    assert Counter((row["parent"], row["scene"]["table"]) for row in collection) == {
        (parent, table): 32 for parent in range(3) for table in ("T_E", "T_M", "T_X", "T_S")
    }
    grouped = defaultdict(list)
    for row in collection:
        scene = row["scene"]
        grouped[(scene["table"], scene["episode"])].append(row)
    for group in grouped.values():
        assert {row["parent"] for row in group} == {0, 1, 2}
        assert all(row["scene"] == group[0]["scene"] for row in group)
    for table in runner.TABLES:
        train = [
            row["scene"]
            for row in collection
            if row["parent"] == 0 and row["scene"]["table"] == table
        ]
        assert Counter(scene["seat"] for scene in train) == dict.fromkeys(range(4), 8)
        blocks = [block for block in evaluation if block[0]["table"] == table]
        assert len(blocks) == 12
        for block in blocks:
            assert [scene["seat"] for scene in block] == [0, 1, 2, 3]
            assert len({scene["seed"] for scene in block}) == 1
            assert len({scene["focal_seed"] for scene in block}) == 4
            assert len({scene["teacher_seed"] for scene in block}) == 4
    train_games = {row["scene"]["seed"] for row in collection}
    confirmation_games = {scene["seed"] for block in evaluation for scene in block}
    qualification_games = {row["scene"]["seed"] for row in schedule["qualification"]}
    assert (
        len(train_games) == 32 and len(confirmation_games) == 48 and len(qualification_games) == 4
    )
    assert not train_games & confirmation_games
    assert not train_games & qualification_games
    assert not confirmation_games & qualification_games


def test_original_training_pool_is_preserved_and_heldout_experts_never_enter(schedule):
    experts = {"E6", "E1973", "E1996", "E1910"}
    models = {"s0M", "s1M", "s2M"}
    forbidden = {"E59", "E469", "E1611", "E1239"}
    scenes = [row["scene"] for row in schedule["collection"] + schedule["qualification"]]
    scenes += [scene for block in schedule["evaluation"] for scene in block]
    for scene in scenes:
        opponents = scene["opponents"]
        assert not forbidden & set(opponents)
        if scene["table"] == "T_E":
            assert len(set(opponents)) == 3 and set(opponents) <= experts
        elif scene["table"] == "T_M":
            assert set(opponents) == models
        elif scene["table"] == "T_X":
            assert len(set(opponents) & experts) == len(set(opponents) & models) == 1
            assert opponents.count("Strategic") == 1
        else:
            assert scene["table"] == "T_S" and opponents == ["Strategic"] * 3
    confirmation_mixed = {
        tuple(sorted(block[0]["opponents"]))
        for block in schedule["evaluation"]
        if block[0]["table"] == "T_X"
    }
    assert len(confirmation_mixed) == 12
    assert {row["scene"]["table"] for row in schedule["qualification"]} == set(runner.TABLES)


def test_every_registered_random_unit_is_unique_and_old_game_reuse_is_refused(
    monkeypatch, schedule
):
    rows = schedule["seed_table"]
    labels = [tuple(row["labels"]) for row in rows]
    values = [row["seed"] for row in rows]
    assert len(values) == len(set(values)) == len(set(labels)) == 2477
    assert len([label for label in labels if label[0] == "continuation"]) == 768
    assert all(isinstance(value, int) and 2**31 < value < 2**63 for value in values)
    monkeypatch.setattr(
        runner, "inherited_games", lambda: {schedule["collection"][0]["scene"]["seed"]}
    )
    with pytest.raises(ValueError, match="collision"):
        runner.plan()
    monkeypatch.setattr(runner, "inherited_games", set)
    monkeypatch.setattr(runner.ops, "seed", lambda *labels: 17)
    with pytest.raises(ValueError, match="collision"):
        runner.plan()


@pytest.mark.parametrize(
    ("stage", "indices"),
    [
        ("dev", []),
        ("test", []),
        ("fit", [0]),
        ("collect", [-1]),
        ("collect", [384]),
        ("collect", [True]),
        ("labels", [0, 2]),
        ("labels", [1, False]),
        ("evaluate", [48, 0]),
        ("evaluate", [0, 3]),
        ("evaluate", [1.0, 0]),
        ("q_live", [4]),
    ],
)
def test_unregistered_work_cannot_be_dispatched(stage, indices):
    with pytest.raises(ValueError, match="Unregistered"):
        runner.validity(stage, indices)


def test_prerequisites_reject_stale_qualification_partial_data_and_unqualified_gate(monkeypatch):
    complete = {
        "qualification/native.json": dict(status="PASS"),
        runner.QUAL: dict(status="PASS", manifest="this-window"),
        "collection/complete.json": dict(games=384),
        "labels/complete.json": dict(games=384),
        "learning/gate.json": dict(status="PASS"),
        "qualification/gate.json": dict(status="PASS"),
        "evaluation/complete.json": dict(triples=576),
    }
    state = deepcopy(complete)
    monkeypatch.setattr(runner.ops, "get", lambda name: state[name])
    monkeypatch.setattr(runner.ops, "authority_sha", lambda name: "this-window")
    monkeypatch.setattr(runner.ops, "exists", lambda name: False)
    for stage, indices in (
        ("collect", [0]),
        ("labels", [0, 0]),
        ("fit", []),
        ("q_gate", []),
        ("evaluate", [0, 0]),
        ("score", []),
    ):
        runner.gates(stage, indices)
    cases = (
        (runner.QUAL, dict(status="PASS", manifest="old-window"), "collect", [0], "interfaces"),
        (runner.QUAL, dict(status="FAIL", manifest="this-window"), "collect", [0], "interfaces"),
        ("collection/complete.json", dict(games=383), "labels", [0, 0], "collection"),
        ("labels/complete.json", dict(games=383), "fit", [], "prescribed labels"),
        ("learning/gate.json", dict(status="FAIL"), "q_gate", [], "unique frozen gate"),
        ("qualification/gate.json", dict(status="FAIL"), "evaluate", [0, 0], "F-restored"),
        ("evaluation/complete.json", dict(triples=575), "score", [], "Incomplete"),
        ("qualification/native.json", dict(status="FAIL"), "q_live", [0], "Native safety"),
    )
    for name, value, stage, indices, error in cases:
        state.clear()
        state.update(deepcopy(complete))
        state[name] = value
        with pytest.raises(ValueError, match=error):
            runner.gates(stage, indices)
    state.clear()
    state.update(deepcopy(complete))
    state["learning/gate.json"] = dict(status="FAIL")
    runner.gates("fit", [])  # Training is not circularly gated on its own result.
    with pytest.raises(ValueError, match="live baseline"):
        runner.gates("q_cold", [0])


def test_source_freeze_requires_the_actual_gate_and_scoring_dependencies(monkeypatch):
    required = {
        "scripts/e6_advice_selection.py",
        "scripts/e6_advice_selection_work.py",
        "scripts/e6_advice_selection_score.py",
        "scripts/e6_advice_gate.py",
    }
    monkeypatch.setattr(
        runner, "_source_manifest", lambda: dict(files=required - {"scripts/e6_advice_gate.py"})
    )
    with pytest.raises(ValueError, match="all be committed"):
        runner.source_manifest()
    monkeypatch.setattr(runner, "_source_manifest", lambda: dict(files=required))
    assert runner.source_manifest()["files"] == required


def test_fresh_supervisor_import_does_not_load_torch():
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import scripts.e6_advice_selection; "
            "assert 'torch' not in sys.modules; print('LIGHTWEIGHT')",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    assert result.stdout.strip() == "LIGHTWEIGHT"


def test_next_stage_uses_real_receipts_without_whole_experiment_estimation(monkeypatch):
    done = set()
    monkeypatch.setattr(runner.ops, "exists", lambda name: name in done)
    assert runner.next_stage() == "safety"
    done.add("qualification/native.json")
    assert runner.next_stage() == "q_live"
    done.add("qualification/0_live.json")
    assert runner.next_stage() == "q_cold"
    done.add(runner.QUAL)
    assert runner.next_stage() == "collect"
    done.update(f"collection/{i:03}.json" for i in range(runner.COLLECTION))
    assert runner.next_stage() == "labels"
    done.update(
        f"labels/{i:03}_{r}.json" for i in range(runner.COLLECTION) for r in range(runner.REPEATS)
    )
    assert runner.next_stage() == "fit"
    done.add("learning/gate.json")
    assert runner.next_stage() == "q_gate"
    done.add("qualification/gate.json")
    assert runner.next_stage() == "evaluate"
    done.update(
        runner.eval_path(b, p, s)
        for b in range(len(runner.TABLES) * runner.BLOCKS)
        for p in range(runner.PARENTS)
        for s in range(runner.SEATS)
    )
    assert runner.next_stage() == "score"


def test_startup_requires_two_ram_readings_and_the_actual_next_unit_bound(monkeypatch, tmp_path):
    from types import SimpleNamespace

    clock = [1000.0]
    saved = []
    monkeypatch.setattr(runner, "CONTROL", tmp_path)
    monkeypatch.setattr(runner, "SCIENCE", 10000.0)
    monkeypatch.setattr(runner, "next_stage", lambda: "q_cold")
    monkeypatch.setattr(runner.control, "status", lambda *args, **kwargs: None)
    monkeypatch.setattr(runner.ops, "get", lambda _: dict(startup_gib=9))
    monkeypatch.setattr(runner.ops, "guard", lambda: None)
    monkeypatch.setattr(runner.ops, "put", lambda name, value: saved.append(value))
    monkeypatch.setattr(runner.time, "time", lambda: clock[0])
    monkeypatch.setattr(
        runner.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    )
    monkeypatch.setattr(
        runner.psutil, "virtual_memory", lambda: SimpleNamespace(available=10 * 2**30)
    )
    runner.startup()
    assert len(saved) == 1 and saved[0]["required"] == 9 * 2**30
    assert [x["at"] for x in saved[0]["readings"]] == [1000.0, 1030.0]
    assert saved[0]["next_stage"] == "q_cold"
    saved.clear()
    monkeypatch.setattr(runner, "SCIENCE", clock[0] + runner.MAXIMA["q_cold"] + runner.RECOVERY)
    with pytest.raises(TimeoutError, match="Next registered unit"):
        runner.startup()
    assert saved == []


def test_actual_context_reads_current_user_setting_and_refuses_wrong_identity(
    monkeypatch, tmp_path
):
    import json

    monkeypatch.setattr(runner, "SESSION_ROOT", tmp_path)
    monkeypatch.setenv("CODEX_THREAD_ID", "selector-test-thread")
    path = tmp_path / "selector-test-thread.jsonl"

    def context(at, effort, model="gpt-6.1-sol"):
        return dict(
            type="turn_context", timestamp=at, payload=dict(model=model, effort=effort, turn_id=at)
        )

    rows = [context("01", "xhigh"), context("02", "ultra")]
    path.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf8")
    assert runner.actual_context() == dict(model="gpt-6.1-sol", effort="ultra", turn_id="02")
    for bad in (context("03", "xhigh"), context("03", "ultra", "unknown")):
        path.write_text("\n".join(json.dumps(x) for x in [*rows, bad]), encoding="utf8")
        with pytest.raises(ValueError, match="Actual current Sol/ultra"):
            runner.actual_context()
    path.unlink()
    with pytest.raises(ValueError, match="Actual current Sol/ultra"):
        runner.actual_context()
