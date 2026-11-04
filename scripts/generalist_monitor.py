"""Reuse native monitoring with an append-only resource chain and F reserve."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import encoded

from scripts import generalist_ops as ops
from scripts import p2_diag_monitor as original


class Journal(original.Journal):  # type: ignore[misc]  # Frozen native monitor.
    pending: list[dict[str, Any]]
    previous: str | None

    def append(self, rss: int, free: int) -> None:
        ops.guard()
        super().append(rss, free)

    def flush(self) -> None:
        import time

        if not self.pending:
            return
        raw = encoded(dict(previous_sha256=self.previous, samples=self.pending))
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / "samples.jsonl").open("ab") as stream:
            stream.write(raw.rstrip(b"\n") + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        self.previous = hashlib.sha256(raw).hexdigest()
        self.pending = []
        self.segment += 1
        self.last_flush = time.monotonic()


def audit(root: Path) -> dict[str, Any]:
    previous = None
    count = 0
    last = None
    with (root / "monitor/samples.jsonl").open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            if row["previous_sha256"] != previous:
                raise ValueError("monitor chain mismatch")
            for sample in row["samples"]:
                if sample["sequence"] != count:
                    raise ValueError("monitor sequence gap")
                if last is not None and sample["monotonic"] - last > 2:
                    raise ValueError("monitor time gap")
                if sample["tree_rss"] > 6 * 2**30 or sample["system_free"] < 6 * 2**30:
                    raise ValueError("resource violation")
                count += 1
                last = sample["monotonic"]
            previous = hashlib.sha256(encoded(row)).hexdigest()
    if not count:
        raise ValueError("no monitor observations")
    return dict(samples=count, sha256=previous)


def run(command: list[str], root: Path, cutoff: float, maximum: float) -> Any:
    function = types.FunctionType(
        original.run.__code__, {**vars(original), "Journal": Journal}, "generalist_monitor"
    )
    return function(command, root, cutoff, maximum)


if __name__ == "__main__":
    name = sys.argv[1]
    result = run(
        [str(ops.PYTHON), "scripts/generalist_work.py", *sys.argv[2:]],
        ops.CONTROL / name,
        ops.cutoff("07:30"),
        900,
    )
    print(result, flush=True)
