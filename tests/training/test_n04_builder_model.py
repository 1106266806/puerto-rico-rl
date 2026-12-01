"""Synthetic N04 tests; this suite never reads course games or fits a live policy."""

from __future__ import annotations

import math
from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from experiment_ops.core import Refused, publish, sha
from scripts import n04_builder_model as model


def _public(money: int = 13) -> dict[str, Any]:
    return {
        "round": 4,
        "own_doubloons": money,
        "used_city_spaces": 2,
        "occupied_quarries": 1,
        "builder_privilege": True,
        "vp_supply": 95,
        "colonist_supply": 67,
        "legal_option_count": 7,
        "original": {
            "category": "production",
            "production_good": "tobacco",
            "effective_price": 3,
            "printed_vp": 3,
            "face_up_matching_plantations": 2,
        },
        "chosen": {
            "category": "pass",
            "effective_price": 0,
            "printed_vp": 0,
            "own_matching_plantations": 0,
            "face_up_matching_plantations": 0,
        },
    }


def _label(table: str, index: int, seat: int, rank_a: int, rank_b: int) -> dict[str, Any]:
    block = f"dev/{table}/seed{index:02d}.json"
    return {
        "table": table,
        "seed_index": index,
        "seed": 1000 + index,
        "seat": seat,
        "source": {"block": block, "sha256": "a" * 64},
        "pre_action_public": {"sha256": "b" * 64, "features": _public(index * 3 + seat)},
        "prefix": {"sha256": "c" * 64, "semantic_action_count": 50},
        "actions": {"original_action_id": 17, "alternative_action_id": 70},
        "triggered": True,
        "terminal_labels": {"A": {"rank": rank_a}, "B": {"rank": rank_b}},
    }


def test_features_are_the_only_22_pre_action_fields() -> None:
    public = _public()
    actual = model.feature_vector(public)
    expected = [4, 13, 2, 1, 1, 95, 67, 7, 3, 0, -3, 2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    assert actual.dtype == np.float64
    assert len(model.FEATURE_NAMES) == len(set(model.FEATURE_NAMES)) == 22
    np.testing.assert_array_equal(actual, expected)
    public["seed_index"] = 9999
    public["terminal_labels"] = {"A": 1, "B": 4}
    public["own_secret_vp"] = 80
    public["chosen"]["action_id"] = 500
    np.testing.assert_array_equal(model.feature_vector(public), expected)


def test_closed_form_centers_y_preserves_constant_scale_and_is_strict_at_threshold() -> None:
    values = [[x] + [4] * 21 for x in (0, 1, 2)]
    labels = [0, 1, 2]
    fitted = model.fit_ridge(values, labels)
    assert fitted.intercept == 1.0
    assert fitted.feature_mean == (1.0,) + (4.0,) * 21
    assert fitted.feature_scale[0] == pytest.approx(math.sqrt(2 / 3))
    assert fitted.feature_scale[1:] == (1.0,) * 21
    assert fitted.coefficients[0] == pytest.approx(2 / math.sqrt(2 / 3) / (3 + 32))
    assert fitted.coefficients[1:] == (0.0,) * 21
    assert fitted.score_vector(values[1]) == 1.0
    assert not model.should_choose_alternative(0.10)
    assert model.should_choose_alternative(math.nextafter(0.10, math.inf))
    assert not model.should_choose_alternative(math.nextafter(0.10, -math.inf))
    with pytest.raises(ValueError, match="nonfinite"):
        model.should_choose_alternative(math.nan)


def test_grouped_oof_excludes_each_seed_across_tables_and_seats_from_its_preprocessing() -> None:
    labels = [
        _label(table, index, seat, 4 if index == 0 else 2, 1)
        for index in range(12)
        for table, seat in (("T_S", 1), ("T_X", 2))
    ]
    for label in labels:
        if label["seed_index"] in (0, 6):
            label["pre_action_public"]["features"]["own_doubloons"] = 1000
    rows = [model.build_training_row(label) for label in labels]
    assert rows[0]["rank_A_minus_B"] == 3
    oof = model.grouped_oof(rows, 12)
    assert len(oof["folds"]) == 6 and len(oof["predictions"]) == len(rows)
    zero = oof["folds"][0]
    assert zero["validation_seed_indices"] == [0, 6]
    assert not {0, 6}.intersection(zero["training_seed_indices"])
    assert zero["validation_rows"] == 4
    assert zero["training_rows"] == 20
    assert zero["parameters"]["feature_mean"][1] == pytest.approx(19.5)
    assert zero["parameters"]["intercept"] == 1.0
    with pytest.raises(ValueError, match="duplicated"):
        model.grouped_oof([rows[0], *rows], 12)
    forged = dict(rows[0], fold=1)
    with pytest.raises(ValueError, match="fold"):
        model.grouped_oof([forged, *rows[1:]], 12)


def test_fit_documents_are_reproducible_and_bind_weights_and_fold_rows(tmp_path: Path) -> None:
    ranks = [(4, 1), (1, 4), (3, 1), (1, 4), (3, 2), (4, 1)]
    rows = [
        model.build_training_row(_label("T_S", index, 0, rank_a, rank_b))
        for index, (rank_a, rank_b) in enumerate(ranks)
    ]
    provenance = {
        "source_commit": "1" * 40,
        "n03_summary_sha256": "2" * 64,
        "n03_labels_sha256": "3" * 64,
        "numpy_version": np.__version__,
    }
    fitted, oof, receipt = model.fit_artifacts(rows, provenance)
    assert model.fit_artifacts(rows, provenance) == (fitted, oof, receipt)
    assert oof["training_rows"] == rows
    assert len(oof["full_fit_policy_scores"]) == 6
    assert receipt["full_fit_scores"]["total"] == 6
    assert (
        receipt["full_fit_scores"]["switch_count"] + receipt["full_fit_scores"]["hold_count"] == 6
    )
    assert fitted["provenance"]["training_rows_sha256"] == model.digest(rows)
    weight = tmp_path / model.MODEL_BASENAME
    publish(weight, fitted)
    actual = model.load_model(weight, receipt["artifacts"][model.MODEL_BASENAME])
    assert actual.predict(_public()) == actual.score_vector(model.feature_vector(_public()))
    with pytest.raises(Refused, match="SHA mismatch"):
        model.load_model(weight, "0" * 64)

    modified = deepcopy(fitted)
    modified["feature_names"][0] = "own_private_vp"
    modified["binding_sha256"] = model.digest(
        {k: v for k, v in modified.items() if k != "binding_sha256"}
    )
    invalid = tmp_path / "invalid.json"
    publish(invalid, modified)
    with pytest.raises(ValueError, match="feature allowlist"):
        model.load_model(invalid, sha(invalid))


def test_fit_input_gate_rejects_crossed_outcomes_even_with_matching_dual_artifact_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import n03_builder_once as runner
    from scripts import n03_builder_summary as summaries

    roots = (tmp_path / "primary", tmp_path / "backup")
    table, n03_protocol = "T_S", "synthetic-n03"
    monkeypatch.setattr(model, "TABLES", (table,))
    monkeypatch.setattr(model, "N03_SEED_COUNT", 1)
    monkeypatch.setattr(runner, "ROOTS", roots)
    monkeypatch.setattr(runner, "TABLES", {table: ("test",) * 3})
    monkeypatch.setattr(runner, "PROTOCOL", n03_protocol)
    monkeypatch.setattr(runner, "SEEDS", (1000,))
    monkeypatch.setattr(runner, "plan", lambda: {"synthetic": True})
    monkeypatch.setattr(runner, "verify_block", lambda *a, **kw: None)

    raw = [_label(table, 0, seat, 4 - seat, 1) for seat in range(4)]
    relative = "dev/T_S/seed00.json"
    monkeypatch.setattr(runner, "block_paths", lambda *a: tuple(root / relative for root in roots))
    for root in roots:
        publish(root / relative, {"pairs": raw})
    block_sha = sha(roots[0] / relative)

    def raw_scene(pair, _table, _index, _seat, path, fingerprint):
        return {**pair, "source": {"block": path, "sha256": fingerprint}}, None, None

    monkeypatch.setattr(summaries, "scene_label", raw_scene)
    labels = [
        raw_scene(row, table, 0, seat, relative, block_sha)[0] for seat, row in enumerate(raw)
    ]
    # Preserve every case key and source hash while substituting one different seat's outcome.
    labels[0] = {**labels[0], "terminal_labels": labels[1]["terminal_labels"]}
    bundle = {"schema": 1, "protocol": n03_protocol, "label_count": 4, "labels": labels}
    summary = {
        "schema": 1,
        "protocol": n03_protocol,
        "plan": {"synthetic": True},
        "pairs": 4,
        "games": 8,
        "seed_blocks": 1,
        "table_seed_blocks": 1,
        "paired_labels": {"file": summaries.LABELS_PATH.as_posix(), "sha256": model.digest(bundle)},
        "inventory": [{"table": table, "seed_index": 0, "file": relative, "sha256": block_sha}],
        "triggered": {"triggered_pairs": 4},
    }
    for root in roots:
        publish(root / summaries.LABELS_PATH, bundle)
        publish(root / summaries.SUMMARY_PATH, summary)
    with pytest.raises(ValueError, match="A/B outcomes mismatch"):
        model.verified_n03_rows(model.digest(summary), model.digest(bundle))
