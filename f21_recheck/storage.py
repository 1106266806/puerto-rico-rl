"""Backup-first evaluation transactions; no training tree."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused
from f21_lr_retention.storage import commit as commit
from f21_lr_retention.storage import verify as verify

from f21_recheck.protocol import keys


def run_root(m: dict[str, Any]) -> Path:
    return Path(m["primary"]) / str(m["domain"])


def directory(m: dict[str, Any], split: str, model: str, table: str, index: int) -> Path:
    return run_root(m) / "evaluation" / split / f"{model}_{table}_{index:03}"


def exact(m: dict[str, Any], tables: tuple[str, ...], *, qualified: bool = False) -> list[Path]:
    splits = ("qualification",) if qualified else ("DEV", "HOLDOUT")
    expected = {
        directory(m, s, n, t, i) / "receipt.json"
        for s in splits
        for n, t, i in keys(s, tables, qualified=qualified)
    }
    all_found = list((run_root(m) / "evaluation").rglob("receipt.json"))
    all_expected = {
        directory(m, s, n, t, i) / "receipt.json"
        for s in splits
        for n, t, i in keys(s, qualified=qualified)
    }
    if len(all_found) != len(set(all_found)) or set(all_found) - all_expected:
        raise Refused("extra/unregistered receipt")
    found = {p for p in all_found if p in expected}
    if found != expected:
        raise Refused(f"incomplete table universe: {len(expected - found)} missing")
    for p in sorted(found):
        verify(m, p.parent)
    return sorted(found)
