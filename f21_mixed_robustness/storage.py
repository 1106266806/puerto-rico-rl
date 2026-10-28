"""Reuse the frozen backup-first transaction implementation, with a new exact universe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused
from f21_lr_retention.storage import commit as commit
from f21_lr_retention.storage import verify as verify

from f21_mixed_robustness.protocol import keys


def run_root(m: dict[str, Any]) -> Path:
    return Path(m["primary"]) / str(m["domain"])


def directory(m: dict[str, Any], split: str, model: str, table: str, index: int) -> Path:
    return run_root(m) / "evaluation" / split / f"{model}_{table}_{index:03}"


def exact(
    m: dict[str, Any],
    tables: tuple[str, ...] = ("E", "S", "M1", "M2", "M3"),
    *,
    qualified: bool = False,
) -> list[Path]:
    splits = ("qualification",) if qualified else ("DEV", "HOLDOUT")
    expected = {
        directory(m, split, model, table, i) / "receipt.json"
        for split in splits
        for model, table, i in keys(split, tables, qualified=qualified)
    }
    found = list(run_root(m).rglob("receipt.json"))
    if tables == ("E",):
        found = [p for p in found if p.parent.name.split("_")[1] == "E"]
    if len(found) != len(expected) or set(found) != expected:
        raise Refused(
            f"receipt universe differs: missing={len(expected - set(found))}, "
            f"extra={len(set(found) - expected)}"
        )
    for path in sorted(found):
        verify(m, path.parent)
    return sorted(found)
