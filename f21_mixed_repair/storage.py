"""Reuse the frozen backup-first transaction implementation, with a new exact universe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused
from f21_lr_retention.storage import case as case
from f21_lr_retention.storage import commit as commit
from f21_lr_retention.storage import progress as progress
from f21_lr_retention.storage import verify as verify

from f21_mixed_repair.protocol import keys


def run_root(m: dict[str, Any]) -> Path:
    return Path(m["primary"]) / str(m["domain"])


def directory(m: dict[str, Any], split: str, model: str, table: str, index: int) -> Path:
    return run_root(m) / "evaluation" / split / f"{model}_{table}_{index:03}"


def exact(
    m: dict[str, Any], tables: tuple[str, ...] = ("M2", "E", "S", "U"), *, qualified: bool = False
) -> list[Path]:
    splits = ("qualification",) if qualified else ("DEV", "HOLDOUT")
    expected = {
        directory(m, split, model, table, i) / "receipt.json"
        for split in splits
        for model, table, i in keys(split, tables, qualified=qualified)
    }
    found = list((run_root(m) / "evaluation").rglob("receipt.json"))
    if len(found) != len(expected) or set(found) != expected:
        raise Refused(
            f"evaluation universe differs: missing={len(expected - set(found))}, "
            f"extra={len(set(found) - expected)}"
        )
    for path in sorted(found):
        verify(m, path.parent)
    if not qualified:
        updates = {
            case(m, f"s{r}{a}") / "updates" / f"u{u:04}" / "receipt.json"
            for r in range(3)
            for a in ("C", "M")
            for u in range(1, 65)
        }
        actual = list((run_root(m) / "training").rglob("receipt.json"))
        if len(actual) != len(updates) or set(actual) != updates:
            raise Refused("formal update universe missing/extra/duplicate")
        for r in range(3):
            for arm in ("C", "M"):
                if progress(m, f"s{r}{arm}", full=True)[0] != 64:
                    raise Refused("incomplete final endpoint")
        return sorted(found + actual)
    return sorted(found)
