"""Public land history. Only whitelisted deltas enter Memory."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from puerto_rico.core.enums import Good
from r40_plan import require

T = dict(corn=10, indigo=12, sugar=11, tobacco=9, coffee=8)
NAMES = tuple(g.value for g in Good)
require(set(NAMES) == set(T), "goods")


def projection(st: Any, offset: int) -> tuple:
    events = tuple(
        (
            e.sequence,
            e.event_type.value,
            e.plantation.value if e.event_type.value == "plantation_taken" else "",
            e.from_market if e.event_type.value == "plantation_taken" else False,
            e.role.value if e.event_type.value == "role_chosen" else "",
        )
        for e in st.events[offset:]
    )
    return (
        st.config.ruleset_version,
        st.event_sequence,
        st.current_role == "settler",
        tuple(x.value for x in st.face_up_plantations),
        events,
    )


def total_input(islands: Counter, market: list, u: int, d: int) -> np.ndarray:
    x: np.ndarray = np.zeros((14, 4), np.float32)
    r = u + d
    for j, k in enumerate(NAMES, 5):
        n = T[k] - islands[k] - market.count(k)
        if r:
            x[j, :3] = [n * d / r / T[k], n * u / r / T[k], n / r]
    x[0, 3] = u / 46
    return x


class Memory:
    def __init__(self, frame: tuple) -> None:
        version, self.seq, self.active, market, events = frame
        require(
            version == "basic-4p-v2"
            and not self.active
            and len(market) == 5
            and self.seq == len(events)
            and all(e[0] == j + 1 for j, e in enumerate(events)),
            "initial frame",
        )
        self.market = list(market)
        self.i = Counter(corn=2, indigo=2)
        self.d: Counter = Counter()
        self.u = Counter(T)
        self.u.subtract(self.i)
        self.u.subtract(market)
        self.shuffles = 0
        self.last = frame
        self.verify()

    def verify(self) -> None:
        for k in NAMES:
            require(
                min(self.u[k], self.d[k], self.i[k]) >= 0
                and self.u[k] + self.d[k] + self.i[k] + self.market.count(k) == T[k],
                "land conservation",
            )
        require(set(self.market) <= T.keys(), "market")

    def draw(self, k: str) -> None:
        if self.u.total() == 0:
            self.u, self.d = self.d, Counter()
            self.shuffles += 1
        require(self.u[k] > 0, "impossible public draw")
        self.u[k] -= 1

    def update(self, frame: tuple) -> None:
        if frame == self.last:
            return
        version, seq, active, market, events = frame
        require(version == "basic-4p-v2" and self.seq + len(events) == seq, "missing event")
        began = False
        for n, kind, k, visible, role in events:
            require(n == self.seq + 1, "event gap")
            self.seq = n
            if role == "settler":
                began = True
            if kind == "plantation_taken" and k != "quarry":
                if visible:
                    self.market.remove(k)
                else:
                    self.draw(k)
                self.i[k] += 1
        if (self.active or began) and not active:
            self.d.update(self.market)
            self.market = list(market)
            for k in market:
                self.draw(k)
        require(Counter(market) == Counter(self.market), "market drift")
        self.market = list(market)
        self.active = active
        self.last = frame
        self.verify()

    def features(self, arm: str) -> np.ndarray:
        u, d = self.u.total(), self.d.total()
        if arm == "C":
            return total_input(self.i, self.market, u, d)
        require(arm == "B", "unavailable input")
        x: np.ndarray = np.zeros((14, 4), np.float32)
        x[0, 3] = u / 46
        for j, k in enumerate(NAMES, 5):
            x[j, :3] = [
                self.d[k] / T[k],
                self.u[k] / T[k],
                self.u[k] / u if u else self.d[k] / d if d else 0.0,
            ]
        return x
