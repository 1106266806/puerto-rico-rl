"""Independent arithmetic for multiplicity, whole-block resampling and guardrails."""

import numpy as np
import pytest
from scripts import e6_advice_precision_score as score


def values():
    result = np.zeros((4, 12, 3, 4, 4, 3), dtype=np.int64)
    result[..., 1] = -3
    return result


def test_all_three_controls_are_necessary_and_not_three_independent_seeds():
    result = values()
    result[..., 3, 0] = 6
    report = score.summarize(result, 7)
    assert report["status"] == "ADVICE_PRECISION_ADMITTED"
    assert report["comparisons"]["G8_minus_G2"]["margin_ci98_333333"] == [2, 2]
    assert report["absolute_combined"]["G8"] == [2, 3, 0]
    result[..., 2, :] = result[..., 3, :]
    report = score.summarize(result, 7)
    assert report["gates"]["gp_ci_positive"] and report["gates"]["ge_ci_positive"]
    assert not report["gates"]["gg2_ci_positive"]
    assert report["status"] == "ADVICE_PRECISION_NOT_ADMITTED"


def test_registered_multiplicity_and_whole_scene_bootstrap_match_independent_formula():
    result = values()
    sequence = np.arange(-5, 7)
    for table in range(4):
        result[table, ..., 3, 0] = (sequence * 3)[:, None, None]
        result[table, ..., :, 0] += np.arange(12)[:, None, None, None] * 100
    report = score.summarize(result, 31)
    rng = np.random.default_rng(31)
    draws = [rng.integers(0, 12, (10000, 12)) for _ in range(4)]
    observed = sum(sequence[draw].mean(axis=1) for draw in draws) / 4
    expected = np.quantile(observed, [1 / 120, 119 / 120], method="linear")
    for comparison in score.CONTRASTS:
        np.testing.assert_allclose(
            report["comparisons"][comparison]["margin_ci98_333333"], expected, atol=1e-12
        )
    assert report["primary_quantiles"] == [1 / 120, 119 / 120]


def test_local_failure_cannot_be_averaged_away():
    result = values()
    result[..., 3, 0] = 9
    result[0, :, 0, :, 3, 0] = -6
    report = score.summarize(result, 1)
    assert report["gates"]["gp_ci_positive"]
    assert not report["gates"]["table_parent_margin"]
    assert report["status"] == "ADVICE_PRECISION_NOT_ADMITTED"


@pytest.mark.parametrize("change", [lambda x: x[:3], lambda x: x.astype(float)])
def test_incomplete_or_float_confirmation_refused(change):
    with pytest.raises(ValueError):
        score.summarize(change(values()), 1)


def test_rejection_and_absent_opportunities_are_included_and_checked():
    result = values()
    predictions = np.full((*result.shape[:4], 2), np.nan)
    accepted = np.zeros(predictions.shape, dtype=np.bool_)
    predictions[:, :3, ..., 0] = 0.5
    accepted[:, :3, ..., 0] = True
    predictions[:, :3, ..., 1] = 0.49
    predictions[:, 3:6, :] = 0.49
    result[:, :6, ..., 1, 0] = 6
    result[:, :3, ..., 2, 0] = 6
    report = score.describe_decisions(predictions, accepted, result)
    assert report["G2"]["accepted"] == 144 and report["G8"]["accepted"] == 0
    assert report["G2"]["opportunities"] == report["G8"]["opportunities"] == 288
    result[-1, -1, -1, -1, 3, 0] = 1
    with pytest.raises(ValueError, match="selected complete policy"):
        score.describe_decisions(predictions, accepted, result)


def test_label_split_diagnostic_uses_fixed_four_plus_four_not_overlapping_truth(monkeypatch):
    monkeypatch.setattr(score, "BOOTSTRAP", 40)
    labels = np.zeros((4, 8, 3, 4, 8), dtype=np.int64)
    labels[..., :4] = np.arange(384).reshape(4, 8, 3, 4, 1) * 3
    labels[..., 4:] = labels[..., :4] + 6
    report = score.repeat_diagnostics(labels, 1)
    assert report["split_half_correlation"] == pytest.approx(1)
    assert report["split_half_difference_rmse"] == pytest.approx(2)
    assert report["split_repeats"] == [[0, 1, 2, 3], [4, 5, 6, 7]]
