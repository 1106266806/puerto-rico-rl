"""Known exact paired statistics and isolated report maintenance failure."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from ops_reliability.assets import copy_verified
from ops_reliability.common import publish, sha
from ops_reliability.statistics import summarize

from ops_reliability import entry


def test_seed_block_statistics_against_exact_known_effect() -> None:
    rows: list[dict[str, Any]] = []
    for policy in ("f21", "strategic"):
        for table in ("strategic", "experts"):
            for index in range(32):
                for seat in range(4):
                    rows.append(
                        {
                            "policy": policy,
                            "table": table,
                            "seed_index": index,
                            "seat": seat,
                            "rank": 2 if policy == "f21" else 3,
                            "joint_first": False,
                            "score_margin": -4,
                        }
                    )
    result = summarize(rows)
    assert result["paired_effects"]["rank/equal_tables"] == {
        "f21_minus_strategic": -1.0,
        "ci95": [-1.0, -1.0],
    }
    assert result["independent_fraction_means"] and result["independent_linear_ci"]
    assert result["means"]["f21/experts"]["rank"]["exact"] == "2"


def test_report_backup_failure_then_maintenance_preserves_science(
    tmp_path: Path, monkeypatch: Any
) -> None:
    science = tmp_path / "raw/receipt.json"
    publish(science, {"immutable_scientific_results": [1, 2, 3]})
    before = sha(science)
    original_copy = copy_verified

    def denied(*args: Any) -> str:
        raise PermissionError("injected report backup path denial")

    monkeypatch.setattr("ops_reliability.entry.copy_verified", denied)
    target, mirror = tmp_path / "report.md", tmp_path / "backup/report.md"
    with pytest.raises(PermissionError, match="injected"):
        entry.write_report(target, mirror, "真实结果\n")
    assert sha(science) == before and not mirror.exists()
    monkeypatch.setattr("ops_reliability.entry.copy_verified", original_copy)
    entry.write_report(target, mirror, "真实结果\n")
    assert sha(target) == sha(mirror) and sha(science) == before
