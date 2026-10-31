"""Read-only complete-unit timing gates before P2 budget decisions."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, read, sha


def paired(roots: tuple[Path, Path], relative: str) -> dict[str, Any]:
    left, right = (root / relative for root in roots)
    fingerprint = sha(left)
    checked(right, fingerprint)
    return read(left)


def training_times(roots: tuple[Path, Path], run: str, units: int) -> dict[str, Any]:
    """Every committed update needs its own dual, bound, complete timing marker."""
    largest = 0.0
    for index in range(1, units + 1):
        receipt_name = f"runs/{run}/receipts/{index:04}.json"
        receipt = paired(roots, receipt_name)
        timing = paired(roots, f"runs/{run}/timing/{index:04}.json")
        if receipt["updates"] != index or receipt["samples"] != index * 2048:
            raise ValueError("training timing counter mismatch")
        if timing["receipt_sha256"] != sha(roots[0] / receipt_name):
            raise ValueError("training timing belongs to another transaction")
        for key in ("seconds", "seconds_with_startup_amortization"):
            seconds = timing[key]
            if (
                type(seconds) not in (int, float)
                or not math.isfinite(seconds)
                or not 0 <= seconds <= 600
            ):
                raise ValueError("complete training unit exceeds timing qualification")
        largest = max(largest, timing["seconds_with_startup_amortization"])
    return {"status": "PASS", "run": run, "units": units, "maximum_seconds": largest}


def formal_enabled(roots: tuple[Path, Path]) -> bool:
    gate = paired(roots, "control/budget_gate.json")
    if type(gate["enter_formal"]) is not bool:
        raise ValueError("invalid formal budget gate")
    return gate["enter_formal"]
