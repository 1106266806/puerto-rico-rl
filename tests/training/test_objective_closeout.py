"""Recorded diagnostics keep rollout and optimization denominators distinct."""

import pytest
from scripts.objective_closeout import aggregate_categories, midpoint_summary


def category(rows, optimization_rows, value):
    return dict(
        rows=rows,
        semantic_commits=2,
        optimization_rows=optimization_rows,
        actor_loss=value,
        value_loss=value,
        entropy=value,
        approx_kl=value,
        clip_fraction=value,
    )


def test_optimizer_row_weighting_does_not_average_update_means():
    values = aggregate_categories(
        [
            {"role/nonforced": category(2048, 8192, 0.2)},
            {
                "role/nonforced": category(1024, 4096, 0.8),
                "allocation/forced": category(1024, 4096, 0.0),
            },
        ]
    )
    row = values["role/nonforced"]
    assert row["rows"] == 3072
    assert row["optimization_rows"] == 12288
    assert row["actor_loss"] == pytest.approx(0.4)
    assert row["semantic_commits"] == 4


def test_incomplete_rollout_category_coverage_is_not_reported_as_complete():
    with pytest.raises(ValueError, match="cover the learner rollout"):
        aggregate_categories([{"role/nonforced": category(2047, 8188, 0.2)}])


def test_missing_optimization_denominator_is_not_filled_with_zero():
    with pytest.raises(ValueError, match="missing optimizer denominator"):
        aggregate_categories([{"role/nonforced": category(2048, 0, 0.2)}])


def test_midpoint_keeps_four_table_scope_and_parent_pairing():
    values = {}
    for arm in "PABC":
        for seed in range(3):
            name = f"P{seed}" if arm == "P" else f"{arm}_s{seed}"
            values[name] = {
                table: dict(rank=rank + seed * 0.1)
                for table, rank in zip(("D1", "D2", "D3", "D7"), (1, 2, 3, 3.5), strict=True)
            }
    result = midpoint_summary(values)
    assert result["P"]["equal_table_rank"] == pytest.approx(2.475)
    assert set(result["A"]["by_table"]) == {"D1", "D2", "D3", "D7"}
    assert result["C"]["by_table"]["D7"]["rank"] == pytest.approx(3.6)
