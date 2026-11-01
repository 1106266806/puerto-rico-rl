"""Add all four frozen source labels to output metadata without altering computation."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked

from scripts import credit_work as parent
from scripts import followup_work as work
from scripts.followup_ops import manifest


def view() -> dict[str, Any]:
    m = manifest()
    sources = dict(m["sources"])
    old = parent.manifest()
    for group in ("C0S", "C1S"):
        row = parent.receipt(group, 64)
        if row["group"] != group or row["updates"] != 64 or row["samples"] != 131072:
            raise ValueError("source label identity")
        for key in ("primary", "backup"):
            checked(Path(old[key]) / row["checkpoint"], row["checkpoint_sha256"])
        sources[group] = row
    return dict(m, sources=sources)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("group", choices=["C0S", "C1S", "C0M", "C1M"])
    p.add_argument("mode", choices=["argmax", "sample"])
    a = p.parse_args()
    registry = view()
    evaluate = types.FunctionType(
        work.evaluate.__code__,
        {**vars(work), "manifest": lambda: registry},
        "equivalence_with_source_metadata",
        work.evaluate.__defaults__,
    )
    evaluate(a.group, 64, a.mode, "equivalence", True)
