"""Independent statistical and tie-handling oracles."""

import pytest
from scripts.credit_final_audit import close, competition_result, percentile


def test_linear_percentile_oracle() -> None:
    assert percentile([30.0, 0.0, 20.0, 10.0], 0.25) == 7.5
    assert percentile([1.0] * 4, 0.975) == 1.0


def test_competition_rank_and_fractional_tie_oracle() -> None:
    groups = [[0, 2], [1], [3]]
    assert competition_result(groups, 2) == (1, 0.5)
    assert competition_result(groups, 1) == (3, 0.0)
    assert competition_result(groups, 3) == (4, 0.0)
    with pytest.raises(ValueError):
        competition_result([[0, 0], [1], [2, 3]], 0)


def test_nonfinite_or_changed_statistic_refused() -> None:
    close(0.3020833333333333, 29 / 96)
    with pytest.raises(ValueError):
        close(0.302, 0.303)
    with pytest.raises(ValueError):
        close(float("nan"), float("nan"))
