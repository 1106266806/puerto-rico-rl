"""Bounded policy features from a committed, player-visible event prefix."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt

from puerto_rico.core.enums import Role
from puerto_rico.core.events import (
    Event,
    GoodSold,
    GoodsProduced,
    GoodsShipped,
    RoleChosen,
    event_to_dict,
)

CONTRACT = "public-history-summary-v1"
ROLES = tuple(Role)
SHAPE = (2, 4, 15)
WIDTH = 120
_ORDER = slice(7, 11)
_TOTAL = slice(11, 14)
_PRESENT = 14


class PublicHistory:
    """Track the current and two previous rounds, excluding the current round from frames."""

    def __init__(self) -> None:
        self.round_index = 1
        self.cursor = 0
        self._fingerprint = hashlib.sha256()
        self._rounds: dict[int, npt.NDArray[np.int32]] = {}

    def advance(self, round_index: int, events: Sequence[Event]) -> None:
        """Consume only events committed since the previous cursor."""
        if round_index < self.round_index:
            raise ValueError("public history round moved backwards")
        previous_round = self.round_index
        for sequence, event in enumerate(events, self.cursor + 1):
            if event.sequence != sequence or not previous_round <= event.round_index <= round_index:
                raise ValueError("non-contiguous public history prefix")
            previous_round = event.round_index

        oldest = round_index - SHAPE[0]
        for event in events:
            # The fingerprint binds the prefix on recovery. Only the allowlist below
            # contributes to the network input.
            payload = json.dumps(event_to_dict(event), sort_keys=True, separators=(",", ":"))
            self._fingerprint.update(payload.encode("utf-8") + b"\n")
            if event.round_index >= oldest:
                self._apply(event)
        for expired in tuple(self._rounds):
            if expired < oldest:
                del self._rounds[expired]
        self.cursor += len(events)
        self.round_index = round_index

    def _apply(self, event: Event) -> None:
        if isinstance(event, RoleChosen):
            if event.actor is None:
                raise ValueError("role selection requires an actor")
            seat, order, total, amount = event.actor, 7, None, 0
        elif isinstance(event, GoodsProduced):
            seat, order, total, amount = event.player, 8, 11, sum(q for _, q in event.goods)
        elif isinstance(event, GoodSold):
            seat, order, total, amount = event.player, 9, 12, event.doubloons
        elif isinstance(event, GoodsShipped):
            seat, order, total, amount = event.player, 10, 13, event.quantity
        else:
            return
        if not 0 <= seat < SHAPE[1] or amount < 0:
            raise ValueError("invalid public economy event")

        block = self._rounds.get(event.round_index)
        if block is None:
            block = self._rounds[event.round_index] = np.zeros(SHAPE[1:], dtype=np.int32)
        if block[seat, order] == 0:
            block[seat, order] = np.count_nonzero(block[:, order]) + 1
        if isinstance(event, RoleChosen):
            if block[seat, :7].any():
                raise ValueError("duplicate public role choice in a round")
            block[seat, ROLES.index(event.role)] = 1
        if total is not None:
            block[seat, total] += amount

    def features(self, viewer: int) -> npt.NDArray[np.float32]:
        """Return a new flattened frame in observer-relative order."""
        if not 0 <= viewer < SHAPE[1]:
            raise ValueError("invalid public history viewer")
        result = np.zeros(SHAPE, dtype=np.float32)
        seats = [(viewer + offset) % SHAPE[1] for offset in range(SHAPE[1])]
        for index in range(SHAPE[0]):
            completed = self.round_index - index - 1
            if completed < 1:
                break
            if completed in self._rounds:
                result[index] = self._rounds[completed][seats]
            result[index, :, _PRESENT] = 1
        result[:, :, _ORDER] /= 4
        result[:, :, _TOTAL] = np.minimum(result[:, :, _TOTAL], 16) / 16
        return result.reshape(WIDTH)

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT,
            "round": self.round_index,
            "cursor": self.cursor,
            "prefix_sha256": self._fingerprint.hexdigest(),
            "window": {rnd: block.tolist() for rnd, block in self._rounds.items()},
        }

    @classmethod
    def rebuild(cls, round_index: int, events: Sequence[Event]) -> PublicHistory:
        history = cls()
        history.advance(round_index, events)
        return history

    @classmethod
    def restore(
        cls, saved: dict[str, Any], round_index: int, events: Sequence[Event]
    ) -> PublicHistory:
        if saved.get("contract") != CONTRACT:
            raise ValueError("public history contract mismatch")
        restored = cls.rebuild(round_index, events)
        if restored.snapshot() != saved:
            raise ValueError("public history checkpoint does not match the committed prefix")
        return restored
