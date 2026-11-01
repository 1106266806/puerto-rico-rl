"""Main six-table estimand and strictly deadline-bound complete-budget screen."""

import numpy as np
from scripts.followup_analysis import estimate


def test_auxiliary_tables_do_not_change_main_effect():
    data = np.zeros((8, 4, 4))
    data[6:] = 999
    result = estimate(data, "test")
    assert result["mean"] == 0 and result["ci95"] == [0, 0] and result["positive_blocks"] == 0
    data[:6] = 0.125
    result = estimate(data, "test")
    assert (
        result["mean"] == 0.125
        and result["ci95"] == [0.125, 0.125]
        and result["positive_blocks"] == 4
    )


def test_budget_reserves_full_scale_and_strict_deadline(tmp_path, monkeypatch):
    from scripts import followup_ready as ready

    (tmp_path / "eval").mkdir()
    (tmp_path / "eval/block.json").write_text('{"seconds_with_save":2}')
    monkeypatch.setattr(
        ready, "manifest", lambda: dict(primary=str(tmp_path), window={"compute_end": 9960})
    )
    monkeypatch.setattr(ready, "get", lambda _: dict(seconds_with_save=1))
    monkeypatch.setattr(ready.time, "time", lambda: 0)
    monkeypatch.setattr(ready, "CONTROL", tmp_path)
    monkeypatch.setattr(ready, "publish", lambda *args: None)
    monkeypatch.setattr(ready, "put", lambda *args: None)
    row = ready.budget()
    assert row["raw_seconds"] == 128 + 512 + 1200
    assert row["required_seconds"] == 9960 and row["enter_production"] is False
