"""Exercise the real bootstrap/selection pipeline using synthetic complete seat blocks."""

from types import SimpleNamespace

import numpy as np
import pytest


@pytest.mark.parametrize(
    "d2_rank,eligible,mechanism", [(3.0, True, True), (3.5, False, True), (3.75, False, False)]
)
def test_real_selection_distinguishes_mechanism_and_expert_admission(
    monkeypatch, d2_rank, eligible, mechanism
):
    from scripts import critic_analysis as analysis

    from puerto_rico.rl import critic_spec as spec

    outputs = {}

    def blocks(condition, mode, table):
        rank = 3.5
        win = 0.0
        if condition.startswith("D_"):
            rank = d2_rank if table == "D2" else 3.0
            win = 0.25 if table != "D2" or d2_rank == 3.0 else 0.0
        if condition == "E6":
            rank = 1.5
        if condition == "Strategic":
            rank = 2.5
        n = spec.scenarios(table, mode)
        return {
            k: np.full(n, v, dtype=np.float64)
            for k, v in dict(
                rank=rank,
                win=win,
                score=30.0,
                margin_mean=-1.0,
                margin_best=-3.0,
                margin_lowest=1.0,
            ).items()
        }

    monkeypatch.setattr(analysis._analysis, "blocks", blocks)
    monkeypatch.setattr(
        analysis._analysis,
        "ops",
        SimpleNamespace(freeze_check=lambda: None, put=lambda k, v: outputs.setdefault(k, v)),
    )
    analysis.analyze()
    summary = outputs["analysis/summary.json"]
    assert summary["mechanisms"]["D_vs_S"]["supported"] is mechanism
    assert summary["practical"]["D"]["eligible"] is eligible
    assert summary["practical"]["D"]["alpha"] == 0.025
    assert summary["mechanisms"]["D_vs_S"]["alpha"] == 0.05
    assert outputs["analysis/selection.json"]["eligible"] is eligible
    if eligible:
        assert outputs["analysis/selection.json"]["arm"] == "D"
