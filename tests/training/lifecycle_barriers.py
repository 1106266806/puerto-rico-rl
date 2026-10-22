"""Test-only READY/completion barriers; never hide available work from the supervisor."""

from __future__ import annotations

import multiprocessing as mp
from typing import Any

from scripts.stage_f21 import WorkerState


class ReadySchedule:
    """Hold later READYs until the first commit, then observe every worker before ending."""

    def __init__(self, workers: int, order: tuple[int, ...]) -> None:
        if sorted(order) != list(range(workers)):
            raise ValueError("READY order must be a worker permutation")
        context = mp.get_context("spawn")
        self.gates = [context.Event() for _ in range(workers)]
        self.first_commit = context.Event()
        self.all_ready = context.Event()
        self.order = order
        self.observed: list[int] = []

    def tick(self, slots: Any) -> None:
        if len(slots) != len(self.gates):
            raise AssertionError("READY population differs")
        for position, index in enumerate(self.order):
            if position and not self.first_commit.is_set():
                break
            self.gates[index].set()
            if slots[index].state is WorkerState.STARTING:
                break
            if index not in self.observed:
                self.observed.append(index)
        if len(self.observed) == len(slots):
            assert self.observed == list(self.order)
            assert all(slot.state in {WorkerState.IDLE, WorkerState.BUSY} for slot in slots)
            self.all_ready.set()


def hold_completion_until_all_ready(arguments: dict[str, Any]) -> None:
    """Only extend this test's completion predicate; job availability stays untouched."""
    gate = mp.get_context("spawn").Event()
    original_tick = arguments.get("instrument_tick")
    original_done = arguments["done"]

    def tick(slots: Any) -> None:
        if original_tick is not None:
            original_tick(slots)
        if all(slot.state in {WorkerState.IDLE, WorkerState.BUSY} for slot in slots):
            gate.set()

    arguments["instrument_tick"] = tick
    arguments["done"] = lambda: original_done() and gate.is_set()
