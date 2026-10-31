"""Durable bounded resource witness. This module intentionally never imports Torch."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import psutil
from experiment_ops.core import publish, read, sha
from experiment_ops.native import register

from scripts import p2_native


class Journal:
    def __init__(self, root, identity, interval=1.0):
        self.root, self.identity, self.interval = Path(root), identity, interval
        self.sequence = 0
        self.segment = 0
        self.pending = []
        self.previous = None
        self.last_flush = time.monotonic()
        self.maximum_tree = 0
        self.minimum_free = None

    def append(self, rss, free):
        self.maximum_tree = max(self.maximum_tree, rss)
        self.minimum_free = free if self.minimum_free is None else min(self.minimum_free, free)
        self.pending.append(
            dict(
                sequence=self.sequence,
                utc=datetime.now(UTC).isoformat(),
                wall=time.time(),
                monotonic=time.monotonic(),
                identity=self.identity,
                tree_rss=rss,
                system_free=free,
            )
        )
        self.sequence += 1
        if time.monotonic() - self.last_flush >= self.interval:
            self.flush()

    def flush(self):
        if not self.pending:
            return
        path = self.root / f"{self.segment:08}.json"
        publish(path, dict(previous_sha256=self.previous, samples=self.pending))
        self.previous = sha(path)
        self.pending = []
        self.segment += 1
        self.last_flush = time.monotonic()


def run(command, root, cutoff, maximum):
    root = Path(root)
    for source in sorted((ROOT / "scripts").glob("p2_diag*.py")):
        from experiment_ops.core import copy_verified

        copy_verified(source, root / "entry_sources" / source.name)
    own = register(root)
    publish(root / "identity.json", own)
    journal = Journal(root / "monitor", own)
    stop, trip = threading.Event(), threading.Event()
    errors = []

    def monitor():
        process = psutil.Process(int(os.environ.get("P2_DIAG_ROOT_PID", os.getpid())))
        try:
            while not stop.is_set():
                rss = process.memory_info().rss
                for child in process.children(recursive=True):
                    try:
                        rss += child.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                free = psutil.virtual_memory().available
                journal.append(rss, free)
                if any(
                    psutil.disk_usage(drive).free < minimum * 2**30
                    for drive, minimum in [("C:/", 15), ("D:/", 30)]
                ):
                    raise OSError("disk reserve violated")
                if rss > 6 * 2**30 or free < 6 * 2**30:
                    raise MemoryError("full native Job tree resource trip")
                stop.wait(0.1)
            journal.flush()
        except BaseException as error:
            errors.append(repr(error))
            trip.set()

    thread = threading.Thread(target=monitor, daemon=True)
    original = p2_native.WindowBudget

    class Budget(original):
        def check(self):
            super().check()
            if trip.is_set():
                raise RuntimeError("durable outer witness failed; no further dispatch")

    p2_native.WindowBudget = Budget
    thread.start()
    result = None
    try:
        result = p2_native.run(command, ROOT, root / "native_scope", cutoff, maximum)
    finally:
        stop.set()
        thread.join(timeout=5)
        p2_native.WindowBudget = original
        publish(
            root / "monitor_result.json",
            dict(
                status="PASS"
                if not errors and not thread.is_alive() and journal.sequence
                else "FAIL",
                errors=errors,
                samples=journal.sequence,
                last_segment_sha256=journal.previous,
                maximum_tree_rss=journal.maximum_tree,
                minimum_system_free=journal.minimum_free,
                utc=datetime.now(UTC).isoformat(),
                result=result,
            ),
        )
    if errors or thread.is_alive():
        raise RuntimeError("outer witness failed: " + str(errors))
    return result


def audit(root):
    """Read only: hash chain, gaps, ordering, bounds; never silently repair."""
    previous, last, count = None, None, 0
    for file in sorted((Path(root) / "monitor").glob("*.json")):
        row = read(file)
        if row["previous_sha256"] != previous:
            raise ValueError("monitor hash chain gap")
        for sample in row["samples"]:
            if sample["sequence"] != count:
                raise ValueError("monitor sequence gap")
            if last is not None and sample["monotonic"] - last > 2:
                raise ValueError("monitor sampling gap exceeds qualified bound")
            if sample["tree_rss"] > 6 * 2**30 or sample["system_free"] < 6 * 2**30:
                raise ValueError("resource violation")
            last = sample["monotonic"]
            count += 1
        previous = sha(file)
    if not count:
        raise ValueError("no durable samples")
    return dict(samples=count, last_sha256=previous, last_monotonic=last)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--cutoff", type=float, required=True)
    parser.add_argument("--maximum", type=float, default=720)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    print(run(args.command, args.root, args.cutoff, args.maximum), flush=True)
