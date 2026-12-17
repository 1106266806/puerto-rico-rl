"""Strict public event prefix. No access to player records or settlement."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Delta:
    sequence: int
    seat: int | None = None
    amount: int = 0


def project(events: list, offset: int) -> list[Delta]:
    out = []
    for e in events[offset:]:
        if e.event_type.value == "victory_points_earned":
            out.append(Delta(e.sequence, e.player, e.amount))
        else:
            out.append(Delta(e.sequence))
    return out


@dataclass
class Score:
    ledger: list[Delta] = field(default_factory=list)
    earned: list[int] = field(default_factory=lambda: [0] * 4)

    def update(self, delta: list[Delta], supply: int, overflow: int) -> None:
        new: list[Delta] = []
        totals = self.earned.copy()
        for e in delta:
            pos = e.sequence - 1
            if pos < 0 or pos > len(self.ledger) + len(new):
                raise ValueError("event gap")
            if pos < len(self.ledger) + len(new):
                old = self.ledger[pos] if pos < len(self.ledger) else new[pos - len(self.ledger)]
                if old != e:
                    raise ValueError("conflicting duplicate")
                continue
            if e.seat is not None:
                if (
                    type(e.seat) is not int
                    or e.seat not in range(4)
                    or type(e.amount) is not int
                    or e.amount <= 0
                ):
                    raise ValueError("VP event")
                totals[e.seat] += e.amount
            elif e.amount:
                raise ValueError("missing seat")
            new.append(e)
        n = sum(totals)
        if supply != max(0, 100 - n) or overflow != max(0, n - 100):
            raise ValueError("VP supply")
        self.earned = totals
        self.ledger.extend(new)

    def inputs(self, seat: int, mode: str) -> np.ndarray:
        if seat not in range(4) or mode not in ("F", "Z", "V"):
            raise ValueError("view")
        x: np.ndarray = np.zeros((14, 1), np.float32)
        if mode == "V":
            for i in range(4):
                x[1 + i, 0] = self.earned[(seat + i) % 4] / 100
        return x

    def checkpoint(self) -> dict:
        return {"version": 1, "events": [[e.sequence, e.seat, e.amount] for e in self.ledger]}

    @classmethod
    def restore(cls, raw: dict, supply: int, overflow: int) -> Score:
        if raw["version"] != 1:
            raise ValueError("version")
        s = cls()
        s.update([Delta(*r) for r in raw["events"]], supply, overflow)
        return s
