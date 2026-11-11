"""Synthetic independent acceptance checks; no real experiment is opened."""

from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
from scripts import e6_advice_selection_audit as audit


def terminal_game(scene=None, seat=0):
    return dict(
        result=dict(
            spec=scene or {},
            actions=[dict(action_type="choose_role", role="builder")],
            state_hash="a" * 64,
            replay_verified=True,
            scores={0: 30, 1: 20, 2: 10, 3: 0},
            ranking_groups=[[0], [1], [2], [3]],
            rank=seat + 1,
            win=1.0 if seat == 0 else 0.0,
        ),
        probes=[],
        trigger=None,
        opportunity=None,
        queries=0,
        teacher_trace=[],
        final_rng="b" * 64,
        final_opponents={1: "c" * 64},
        root=None,
    )


def opportunity_games(accepted=True):
    base = terminal_game()
    proposal = dict(action_type="choose_role", role="trader")
    probe = dict(
        action_index=0,
        round=1,
        kind="choose_role",
        before_hash="d" * 64,
        rng_before="e" * 64,
        rng_after="f" * 64,
        p_action=deepcopy(base["result"]["actions"][0]),
    )
    base["probes"] = [probe]
    always = deepcopy(base)
    always["result"]["actions"][0] = proposal
    always["result"]["state_hash"] = "1" * 64
    event = probe | dict(
        e_action=proposal,
        teacher_uid="teacher",
        queries=1,
        accepted=True,
        score=None,
    )
    always.update(
        queries=1,
        teacher_trace=[dict(action_index=0, eligible=True, disagreed=True)],
        opportunity=event,
        trigger=deepcopy(event),
    )
    gated = deepcopy(always if accepted else base)
    event = deepcopy(event) | dict(accepted=accepted, score=0.50 if accepted else 0.49)
    gated.update(
        queries=1,
        teacher_trace=deepcopy(always["teacher_trace"]),
        opportunity=event,
        trigger=deepcopy(event) if accepted else None,
    )
    return dict(P=base, E=always, G=gated)


def test_independent_outcome_uses_competition_rank_and_tied_share():
    game = terminal_game()
    game["result"].update(
        scores={0: 40, 1: 38, 2: 40, 3: 30},
        ranking_groups=[[0, 2], [1], [3]],
        rank=1,
        win=0.5,
    )
    assert audit.independent_outcome(game, 0).tolist() == [12, -1, 6]
    game["result"].update(rank=3, win=0.0)
    assert audit.independent_outcome(game, 1).tolist() == [4, -3, 0]
    game["result"]["rank"] = 2
    with pytest.raises(ValueError, match="competition rank"):
        audit.independent_outcome(game, 1)


@pytest.mark.parametrize("accepted", [False, True])
def test_complete_selected_trajectory_is_required_even_when_scores_match(accepted):
    games = opportunity_games(accepted)
    audit.independent_trace_checks(games)
    games["G"]["result"]["actions"].append(dict(action_type="pass_optional_action"))
    with pytest.raises(ValueError, match="complete trajectories"):
        audit.independent_trace_checks(games)


def test_rejected_gate_cannot_change_opponent_state_or_keep_querying():
    games = opportunity_games(False)
    games["G"]["final_opponents"][1] = "changed"
    with pytest.raises(ValueError, match="final_opponents"):
        audit.independent_trace_checks(games)
    games = opportunity_games(False)
    games["G"]["teacher_trace"].append(dict(action_index=1, eligible=True, disagreed=True))
    games["G"]["queries"] += 1
    with pytest.raises(ValueError, match="first eligible"):
        audit.independent_trace_checks(games)


def test_gate_threshold_and_shared_first_advice_are_independent_invariants():
    games = opportunity_games(False)
    games["G"]["opportunity"]["score"] = 0.5
    with pytest.raises(ValueError, match="half-point"):
        audit.independent_trace_checks(games)
    games = opportunity_games(True)
    games["G"]["opportunity"]["teacher_uid"] = "different"
    games["G"]["trigger"]["teacher_uid"] = "different"
    with pytest.raises(ValueError, match="same first proposal"):
        audit.independent_trace_checks(games)


def test_missing_complete_actions_is_not_promoted_to_terminal_state_proof():
    games = {mode: terminal_game() for mode in audit.ARMS}
    games["G"]["result"]["actions"] = []
    with pytest.raises(ValueError, match="complete semantic log"):
        audit.independent_trace_checks(games)


def values():
    result = np.zeros((4, 12, 3, 4, 3, 3), dtype=np.int64)
    result[..., 1] = -3
    return result


def test_both_controls_are_needed_and_boolean_thresholds_are_strict():
    x = values()
    x[:, :6, :, :, 1, 0] = 3
    x[:, 6:, :, :, 1, 0] = -3
    x[:, :6, :, :, 2, 0] = 3
    result = audit.independent_statistics(x, 19, lambda: None)
    assert result["status"] == "ADVICE_SELECTION_ADMITTED"
    assert result["comparisons"]["G_minus_P"]["combined"][0] == 0.5
    assert result["comparisons"]["G_minus_E"]["combined"][0] == 0.5
    x[..., 2, :] = x[..., 1, :]
    result = audit.independent_statistics(x, 19, lambda: None)
    assert not result["gates"]["ge_ci_positive"]
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"
    modified = deepcopy(result)
    modified["gates"]["ge_ci_positive"] = 0
    with pytest.raises(ValueError, match="Strict scientific boolean"):
        audit.compare_registered(modified, result)


def test_bootstrap_keeps_whole_scenarios_and_both_comparisons_synchronized():
    x = values()
    sequence = np.arange(-5, 7, dtype=np.int64)
    x[..., 2, 0] = (sequence * 3)[None, :, None, None]
    x[..., 1, 0] = -3
    x[..., :, 0] += (np.arange(12) * 100)[None, :, None, None, None]
    result = audit.independent_statistics(x, 55, lambda: None)
    random = np.random.default_rng(55)
    sample = np.zeros(10000)
    for _table in range(4):
        indexes = random.integers(0, 12, size=(10000, 12))
        sample += sequence[indexes].mean(axis=1) / 4
    expected = np.quantile(sample, [0.0125, 0.9875])
    np.testing.assert_allclose(result["comparisons"]["G_minus_P"]["margin_ci97_5"], expected)
    np.testing.assert_allclose(result["comparisons"]["G_minus_E"]["margin_ci97_5"], expected + 1)
    assert result["bootstrap"] == 10000


def test_each_local_guard_survives_equal_grand_average_weighting():
    x = values()
    x[..., 2, 0] = 9
    x[0, :, 0, :, 2, 0] = -6
    result = audit.independent_statistics(x, 19, lambda: None)
    assert result["gates"]["effect"]
    assert not result["gates"]["table_parent_margin"]
    assert result["comparisons"]["G_minus_P"]["table_parents"]["T_E"][0][0] == -2
    x[..., 2, 0] = -3
    assert (
        audit.independent_statistics(x, 19, lambda: None)["status"]
        == "ADVICE_SELECTION_DEGRADATION"
    )


def test_numeric_tolerance_never_relaxes_a_status_or_boolean_difference():
    assert audit.compare_registered([1 + 5e-13], [1.0]) <= 1e-12
    with pytest.raises(ValueError, match="beyond 1e-12"):
        audit.compare_registered([1 + 2e-12], [1.0])
    with pytest.raises(ValueError, match="exact value differs"):
        audit.compare_registered("ADVICE_SELECTION_ADMITTED", "ADVICE_SELECTION_NOT_ADMITTED")


def test_metadata_digest_is_typed_and_independent_of_mapping_insertion_order():
    assert audit.metadata_digest({"x": [1, None], "y": "z"}) == audit.metadata_digest(
        {"y": "z", "x": [1, None]}
    )
    assert audit.metadata_digest([1]) != audit.metadata_digest([True])


def test_missing_result_or_complete_marker_stops_before_any_payload_read(monkeypatch):
    monkeypatch.setattr(audit, "check_time", lambda: None)
    ops = SimpleNamespace(
        exists=lambda _: False, load=lambda *_: pytest.fail("Partial payload read")
    )
    with pytest.raises(ValueError, match="Complete result.json"):
        audit.audit_archive(SimpleNamespace(ops=ops), lambda: None)


def test_cutoff_is_absolute_and_does_not_accept_late_statistics(monkeypatch):
    monkeypatch.setattr(audit.time, "time", lambda: audit.SCIENCE_CUTOFF)
    with pytest.raises(TimeoutError, match="scientific cutoff"):
        audit.check_time()
    monkeypatch.setattr(audit.time, "time", lambda: audit.SCIENCE_CUTOFF - 0.1)
    audit.check_time()


@pytest.fixture
def complete_archive(monkeypatch):
    """Synthetic complete archive with exactly 576 unique three-arm identities."""
    monkeypatch.setattr(audit, "check_time", lambda: None)
    manifest, gate_sha, data_sha = "manifest", "gate", "data"
    refs = {f"P{p}": dict(sha256=f"parent{p}") for p in range(3)}

    def scene(scope, table, block, seat):
        return dict(
            table=table,
            episode=4 * block + seat,
            seat=seat,
            stream=f"task/{scope}/{table}",
            seed=(100000 if scope == "train" else 200000)
            + 1000 * audit.TABLES.index(table)
            + block,
        )

    def path(block, parent, seat):
        return f"evaluation/{block:02}/P{parent}_{seat}.json"

    plan = dict(
        collection=[
            dict(scene=scene("train", table, block, seat), parent=parent)
            for table in audit.TABLES
            for block in range(8)
            for parent in range(3)
            for seat in range(4)
        ],
        evaluation=[
            [scene("confirmation", table, block, seat) for seat in range(4)]
            for table in audit.TABLES
            for block in range(12)
        ],
        triples=576,
        bootstrap=11,
    )
    rows, payloads = {"evaluation/complete.json": dict(triples=576)}, {}
    x = values()
    for block_id, scenes in enumerate(plan["evaluation"]):
        table, block = divmod(block_id, 12)
        for parent in range(3):
            for seat, specification in enumerate(scenes):
                name = path(block_id, parent, seat)
                row = dict(
                    status="PASS", scene=specification, parent=parent, gate=gate_sha, arms={}
                )
                for position, arm in enumerate(audit.ARMS):
                    payload = name + "_" + arm
                    receipt = dict(
                        payload=payload,
                        sha256=payload + "_sha",
                        identity=dict(
                            scene=specification,
                            parent=parent,
                            model=refs[f"P{parent}"]["sha256"],
                            mode=arm,
                            capture_root=False,
                            gate=gate_sha if arm == "G" else None,
                            manifest=manifest,
                        ),
                    )
                    row["arms"][arm] = receipt
                    rows[name.removesuffix(".json") + f"_{arm}.json"] = receipt
                    game = terminal_game(specification, seat)
                    payloads[payload] = (receipt["sha256"], game)
                    x[table, block, parent, seat, position] = audit.independent_outcome(game, seat)
                rows[name] = row
    source = audit.independent_statistics(x, 11, lambda: None)
    source.update(
        manifest=manifest,
        gate_sha256=gate_sha,
        dataset_sha=data_sha,
        physical_games=1728,
        teacher_queries={arm: 0 for arm in audit.ARMS},
        decisions=dict(opportunities=0, accepted=0),
        training_roots=384,
    )
    rows["result.json"] = source
    reads = []

    def load(name, digest):
        correct, result = payloads[name]
        if correct != digest:
            raise ValueError("Synthetic payload SHA mismatch")
        reads.append(name)
        return deepcopy(result)

    ops = SimpleNamespace(
        exists=lambda name: name in rows,
        get=lambda name: deepcopy(rows[name]),
        schedule=lambda: plan,
        authority_sha=lambda _: manifest,
        load=load,
        budget_used=lambda _: 1728,
    )
    runner = SimpleNamespace(
        TABLES=audit.TABLES,
        BLOCKS=12,
        PARENTS=3,
        SEATS=4,
        TRIPLES=576,
        CAPS=dict(evaluation=1776),
        ops=ops,
        scene=scene,
        eval_path=path,
        evidence=lambda: dict(parents=refs),
    )
    monkeypatch.setattr(
        audit,
        "training_boundary",
        lambda *_args: dict(status="PASS", roots=384, gate_sha=gate_sha, dataset_sha=data_sha),
    )
    return SimpleNamespace(runner=runner, rows=rows, payloads=payloads, reads=reads)


def test_complete_audit_keeps_mathematical_pass_separate_from_scientific_failure(complete_archive):
    result = audit.audit_archive(complete_archive.runner, lambda: None)
    assert result["mathematical_status"] == "PASS"
    assert result["scientific_status"] == "ADVICE_SELECTION_NOT_ADMITTED"
    assert result["triples"] == 576 and result["terminal_payloads"] == 1728
    assert len(complete_archive.reads) == 1728
    assert result["maximum_numeric_error"] == 0
    assert result["fresh_engine_replays"] == 0 and result["new_policy_games"] == 0


def test_complete_audit_rejects_wrong_identity_before_reading_that_payload(complete_archive):
    name = complete_archive.runner.eval_path(0, 0, 0)
    complete_archive.rows[name]["arms"]["G"]["identity"]["model"] = "different"
    with pytest.raises(ValueError, match="frozen model"):
        audit.audit_archive(complete_archive.runner, lambda: None)
    assert len(complete_archive.reads) == 2


def test_complete_audit_rejects_changed_scientific_boolean(complete_archive):
    complete_archive.rows["result.json"]["gates"]["effect"] = True
    with pytest.raises(ValueError, match="Strict scientific boolean"):
        audit.audit_archive(complete_archive.runner, lambda: None)


@pytest.fixture
def training_archive():
    parents = {f"P{p}": dict(sha256=f"parent{p}") for p in range(3)}
    parent_shas = {name: row["sha256"] for name, row in parents.items()}
    collection, rows, payloads, training, sources = [], {}, {}, [], []

    def seed(_domain, index, repeat):
        return 100000 + 2 * index + repeat

    for index in range(384):
        parent = index // 128
        scene = dict(seed=index, stream="task/train/table", seat=index % 4)
        collection.append(dict(scene=scene, parent=parent))
        receipt = dict(
            payload=f"collection-{index}",
            sha256=f"collection-{index}-sha",
            identity=dict(
                scene=scene,
                parent=parent,
                model=parent_shas[f"P{parent}"],
                mode="O",
                capture_root=True,
                gate=None,
                manifest="manifest",
            ),
        )
        rows[f"collection/{index:03}.json"] = receipt
        payloads[receipt["payload"]] = (
            receipt["sha256"],
            dict(
                result=dict(spec=scene),
                trigger=None,
                root=dict(parent=parent, lane=dict(spec=scene)),
            ),
        )
        records = []
        for repeat in range(2):
            record = dict(
                status="PASS",
                index=index,
                repeat=repeat,
                collection=receipt["sha256"],
                seed=seed("continuation", index, repeat),
                delta_thirds=0,
            )
            rows[f"labels/{index:03}_{repeat}.json"] = record
            records.append(record)
        sources.append(
            dict(index=index, collection=receipt["sha256"], labels=audit.metadata_digest(records))
        )
        training.append(dict(index=index, parent=parent, repeats=[0.0, 0.0], target=0.0))
    dataset = audit.metadata_digest(sources)
    gate = dict(
        status="PASS",
        manifest="manifest",
        payload="gate",
        sha256="gate-sha",
        roots=384,
        roots_by_parent=[128, 128, 128],
        dataset_sha=dataset,
        parents=parent_shas,
        feature_contract="e6-public-consequence-rbf-gate-v1",
    )
    model = dict(
        fitted_endpoints=1,
        threshold=0.50,
        ridge=1.0,
        dimensions=[6147, 77, 77],
        contract=gate["feature_contract"],
        observation_contract="expert-pool-p2-observation-v1",
        samples=384,
    )
    saved = dict(
        roots=384,
        dataset_sha=dataset,
        parents=parent_shas,
        feature_contract=gate["feature_contract"],
        training=training,
        model=model,
    )
    rows["learning/gate.json"] = gate
    payloads["gate"] = ("gate-sha", saved)

    def load(name, sha):
        expected, result = payloads[name]
        if expected != sha:
            raise ValueError("Synthetic source SHA differs")
        return deepcopy(result)

    ops = SimpleNamespace(
        schedule=lambda: dict(collection=collection),
        get=lambda name: deepcopy(rows[name]),
        load=load,
        seed=seed,
    )
    return SimpleNamespace(
        runner=SimpleNamespace(ops=ops), refs=parents, rows=rows, payloads=payloads, saved=saved
    )


def test_training_boundary_rebuilds_full_source_digest_without_refitting(training_archive):
    archive = training_archive
    result = audit.training_boundary(archive.runner, "manifest", archive.refs, lambda: None)
    assert result["status"] == "PASS"
    assert result["roots"] == 384 and result["by_parent"] == [128, 128, 128]
    assert result["endpoint_fitted_again"] is False
    assert result["label_terminal_payloads_reopened"] is False
    archive.rows["labels/000_1.json"]["collection"] = "another-root"
    with pytest.raises(ValueError, match="registered original root"):
        audit.training_boundary(archive.runner, "manifest", archive.refs, lambda: None)


def test_training_boundary_rejects_omitted_or_reordered_sources(training_archive):
    archive = training_archive
    archive.saved["training"][0], archive.saved["training"][1] = (
        archive.saved["training"][1],
        archive.saved["training"][0],
    )
    with pytest.raises(ValueError, match="training row order"):
        audit.training_boundary(archive.runner, "manifest", archive.refs, lambda: None)
    archive.saved["training"].pop()
    with pytest.raises(ValueError, match="genuine root"):
        audit.training_boundary(archive.runner, "manifest", archive.refs, lambda: None)
