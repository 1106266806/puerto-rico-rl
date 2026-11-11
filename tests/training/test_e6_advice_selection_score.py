"""Synthetic checks for the preregistered paired selector confirmation."""

import sys
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
from scripts import e6_advice_selection_score as scoring
from scripts.e6_advice_selection_score import describe_decisions, outcome, summarize


def outcomes():
    values = np.zeros((4, 12, 3, 4, 3, 3), dtype=np.int64)
    values[..., 1] = -3
    return values


def test_gate_must_beat_both_controls_and_uses_positive_absolute_ranks():
    values = outcomes()
    values[..., 2, 0] = 6
    result = summarize(values, 73)
    assert result["status"] == "ADVICE_SELECTION_ADMITTED"
    assert result["comparisons"]["G_minus_P"]["margin_ci97_5"] == [2.0, 2.0]
    assert result["absolute"]["T_E"]["G"] == [2.0, 3.0, 0.0]
    # A policy that merely always copies E does not establish learned selection.
    values[..., 1, :] = values[..., 2, :]
    result = summarize(values, 73)
    assert result["gates"]["effect"]
    assert not result["gates"]["ge_ci_positive"]
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"
    # Nor can reverting to P pass because E happened to be poor.
    values[..., 2, :] = values[..., 0, :]
    values[..., 1, 0] = -6
    result = summarize(values, 73)
    assert result["gates"]["ge_ci_positive"]
    assert not result["gates"]["effect"]


def test_bootstrap_draws_whole_blocks_and_uses_frozen_primary_tails():
    values = outcomes()
    sequence = np.arange(-5, 7)
    for table in range(4):
        values[table, ..., 2, 0] = (sequence * 3)[:, None, None]
        values[table, ..., 1, 0] = -3
        # Common outcome variation must cancel, with no independent arm resampling.
        values[table, ..., :, 0] += np.arange(12)[:, None, None, None] * 100
    result = summarize(values, 55)
    rng = np.random.default_rng(55)
    independent = np.zeros(10000)
    for _ in range(4):
        draw = rng.integers(0, 12, size=(10000, 12))
        independent += sequence[draw].mean(axis=1) / 4
    expected = np.quantile(independent, [0.0125, 0.9875])
    gp = result["comparisons"]["G_minus_P"]["margin_ci97_5"]
    ge = result["comparisons"]["G_minus_E"]["margin_ci97_5"]
    np.testing.assert_allclose(gp, expected, atol=1e-12)
    np.testing.assert_allclose(ge, expected + 1, atol=1e-12)
    assert result["primary_quantiles"] == [0.0125, 0.9875]


def test_local_guard_is_not_hidden_by_good_grand_average():
    values = outcomes()
    values[..., 2, 0] = 9
    values[0, :, 0, :, 2, 0] = -6
    result = summarize(values, 19)
    assert result["gates"]["effect"]
    assert result["gates"]["gp_ci_positive"]
    assert not result["gates"]["table_parent_margin"]
    assert result["comparisons"]["G_minus_P"]["table_parents"]["T_E"][0][0] == -2
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"


def test_rank_guard_and_true_overall_degradation_are_distinct():
    values = outcomes()
    values[..., 2, 0] = 6
    values[0, :, :, :, 2, 1] = -4
    result = summarize(values, 2)
    assert result["gates"]["gp_ci_positive"]
    assert not result["gates"]["tables_rank"]
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"
    values[..., 2, 0] = -3
    assert summarize(values, 2)["status"] == "ADVICE_SELECTION_DEGRADATION"


def test_small_positive_effect_is_not_called_degradation():
    values = outcomes()
    values[..., 2, 0] = 1
    result = summarize(values, 2)
    assert result["gates"]["gp_ci_positive"]
    assert not result["gates"]["effect"]
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"


@pytest.mark.parametrize("change", [lambda x: x[:, :-1], lambda x: x.astype(float)])
def test_incomplete_or_noninteger_arrays_rejected(change):
    with pytest.raises(ValueError, match="registered integer"):
        summarize(change(outcomes()), 1)


def test_no_opportunity_and_rejected_games_are_not_removed():
    values = outcomes()
    predictions = np.full(values.shape[:4], np.nan)
    accepted = np.zeros(predictions.shape, dtype=np.bool_)
    predictions[:, :3] = 0.5
    accepted[:, :3] = True
    values[:, :3, ..., 1, 0] = 3
    values[:, :3, ..., 2, 0] = 3
    predictions[:, 3:6] = 0.49
    values[:, 3:6, ..., 1, 0] = -3
    result = describe_decisions(predictions, accepted, values)
    assert result["opportunities"] == 288
    assert result["accepted"] == 144
    assert result["acceptance_rate_all"] == 0.25
    assert result["acceptance_rate_opportunity"] == 0.5
    assert summarize(values, 2)["comparisons"]["G_minus_P"]["combined"][0] == 0.25
    accepted[0, 0, 0, 0] = False
    with pytest.raises(ValueError, match="threshold"):
        describe_decisions(predictions, accepted, values)


def test_gated_policy_identity_is_verified_even_if_overall_mean_matches():
    values = outcomes()
    predictions = np.zeros(values.shape[:4])
    accepted = np.zeros(predictions.shape, dtype=np.bool_)
    values[0, 0, 0, 0, 2, 0] = 3
    values[0, 0, 0, 1, 2, 0] = -3
    with pytest.raises(ValueError, match="selected complete policy"):
        describe_decisions(predictions, accepted, values)


def test_outcome_keeps_tie_share_and_competition_rank_exact():
    game = dict(
        result=dict(
            ranking_groups=[[0, 2], [1], [3]], scores={0: 40, 1: 38, 2: 40, 3: 30}, rank=1, win=0.5
        )
    )
    assert outcome(game, 0).tolist() == [12, -1, 6]
    game["result"].update(rank=3, win=0.0)
    assert outcome(game, 1).tolist() == [4, -3, 0]


@pytest.fixture
def synthetic_archive(monkeypatch):
    """An in-memory receipt archive: no real model, engine, file or run is read."""
    run = scoring.runner
    for key, value in dict(TABLES=("T_E",), BLOCKS=1, PARENTS=1, SEATS=1, TRIPLES=1).items():
        monkeypatch.setattr(run, key, value)
    scene = dict(table="T_E", seat=0, episode=0)
    monkeypatch.setattr(run, "scene", lambda *args: scene)
    monkeypatch.setattr(run, "evidence", lambda: dict(parents={"P0": dict(sha256="parent")}))
    manifest = "frozen"
    gate = dict(
        status="PASS",
        manifest=manifest,
        payload="gate",
        sha256="gate_sha",
        roots=2,
        dataset_sha="data",
        diagnostics=dict(train_mse=1.0),
    )
    root = run.eval_path(0, 0, 0)
    rows = {"evaluation/complete.json": dict(triples=1), "learning/gate.json": gate}
    payloads = {
        "gate": (
            "gate_sha",
            dict(roots=2, dataset_sha="data", model=dict(fitted_endpoints=1, threshold=0.50)),
        )
    }
    row = dict(status="PASS", scene=scene, parent=0, gate="gate_sha", arms={})
    for arm in scoring.ARMS:
        receipt = dict(
            payload=arm,
            sha256=arm + "_sha",
            identity=dict(
                scene=scene,
                parent=0,
                model="parent",
                mode=arm,
                capture_root=False,
                gate="gate_sha" if arm == "G" else None,
                manifest=manifest,
            ),
        )
        rows[root.removesuffix(".json") + f"_{arm}.json"] = receipt
        row["arms"][arm] = receipt
        game = dict(
            root=None,
            queries=0,
            opportunity=None,
            result=dict(
                spec=scene,
                scores={0: 30, 1: 20, 2: 10, 3: 0},
                rank=1,
                win=1.0,
                ranking_groups=[[0], [1], [2], [3]],
            ),
        )
        payloads[arm] = (arm + "_sha", game)
    rows[root] = row
    calls, writes = [], {}

    def load(name, digest):
        expected, payload = payloads[name]
        if digest != expected:
            raise ValueError("synthetic SHA mismatch")
        calls.append(name)
        return deepcopy(payload)

    def validate(*games):
        assert len(games) == 3
        calls.append("validate_triple")

    monkeypatch.setitem(
        sys.modules, "scripts.e6_advice_selection_work", SimpleNamespace(validate_triple=validate)
    )
    fake = SimpleNamespace(
        schedule=lambda: dict(triples=1, evaluation=[[scene]], bootstrap=11),
        authority_sha=lambda _: manifest,
        get=rows.__getitem__,
        load=load,
        budget_used=lambda _: 3,
        CAPS=dict(evaluation=5),
        put=writes.__setitem__,
    )
    monkeypatch.setattr(scoring, "ops", fake)
    return SimpleNamespace(
        rows=rows, payloads=payloads, root=root, calls=calls, writes=writes, ops=fake
    )


def test_score_loads_and_validates_every_arm_before_summarizing(synthetic_archive):
    archive = synthetic_archive
    scoring.score(lambda: None)
    assert archive.calls == ["gate", "P", "E", "G", "validate_triple"]
    result = archive.writes["result.json"]
    assert result["triples"] == 1 and result["physical_games"] == 3
    assert result["decisions"]["opportunities"] == 0
    assert result["learning_diagnostics"]["train_mse"] == 1.0
    assert result["status"] == "ADVICE_SELECTION_NOT_ADMITTED"


def test_wrong_arm_identity_rejected_before_payload_read(synthetic_archive):
    archive = synthetic_archive
    archive.rows[archive.root]["arms"]["P"]["identity"]["manifest"] = "different"
    with pytest.raises(ValueError, match="frozen identity"):
        scoring.score(lambda: None)
    assert archive.calls == ["gate"]
    assert not archive.writes


def test_changed_payload_sha_and_incomplete_stage_are_rejected(synthetic_archive):
    archive = synthetic_archive
    archive.rows[archive.root]["arms"]["G"]["sha256"] = "tampered"
    with pytest.raises(ValueError, match="SHA mismatch"):
        scoring.score(lambda: None)
    assert not archive.writes
    archive.rows["evaluation/complete.json"]["triples"] = 0
    with pytest.raises(ValueError, match="Incomplete"):
        scoring.score(lambda: None)
    assert not archive.writes
