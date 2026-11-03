"""Lossless sparse visible-frame storage and fixed teacher-data sampling."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

SHAPE = (192, 32)
ACTIONS = 3393


def pack(frame: Any, action: int) -> Any:
    """Preserve every float32 bit, including signed zeros, without hidden state."""
    x, padding, mask = frame["entities"], frame["padding"], frame["mask"]
    if x.dtype != np.float32 or x.shape != SHAPE or not np.isfinite(x).all():
        raise ValueError("teacher observation dtype/shape/nonfinite mismatch")
    if (
        padding.dtype != bool
        or padding.shape != (192,)
        or mask.dtype != bool
        or mask.shape != (ACTIONS,)
    ):
        raise ValueError("teacher mask contract mismatch")
    if type(action) is not int or not 0 <= action < ACTIONS or not mask[action]:
        raise ValueError("illegal teacher label")
    flat = np.ascontiguousarray(x).reshape(-1)
    ids = np.flatnonzero(flat.view(np.uint32)).astype(np.uint16)
    return dict(
        indices=ids,
        values=flat[ids].copy(),
        padding=np.packbits(padding),
        mask=np.packbits(mask),
        action=action,
        kind=frame["decision"],
        uid=tuple(frame["decision_uid"]),
        micro=frame["micro_index"],
        forced=int(mask.sum()) == 1,
    )


def unpack(rows: Sequence[Any]) -> tuple[Any, ...]:
    x = np.zeros((len(rows), *SHAPE), dtype=np.float32)
    padding = np.empty((len(rows), 192), dtype=bool)
    mask = np.empty((len(rows), ACTIONS), dtype=bool)
    actions = np.empty(len(rows), dtype=np.int64)
    for i, row in enumerate(rows):
        ids, values = row["indices"], row["values"]
        if (
            row["padding"].dtype != np.uint8
            or row["padding"].shape != (24,)
            or row["mask"].dtype != np.uint8
            or row["mask"].shape != (425,)
        ):
            raise ValueError("corrupt packed mask size or dtype")
        if ids.dtype != np.uint16 or values.dtype != np.float32 or len(ids) != len(values):
            raise ValueError("invalid sparse observation")
        if len(ids) and (int(ids[-1]) >= 6144 or np.any(ids[1:] <= ids[:-1])):
            raise ValueError("noncanonical sparse observation")
        x[i].reshape(-1)[ids] = values
        padding[i] = np.unpackbits(row["padding"], count=192).astype(bool)
        mask[i] = np.unpackbits(row["mask"], count=ACTIONS).astype(bool)
        actions[i] = row["action"]
        if not 0 <= actions[i] < ACTIONS or not mask[i, actions[i]]:
            raise ValueError("corrupt teacher label")
    return x, padding, mask, actions


def memory_size(rows: Any) -> int:
    return sum(
        sum(v.nbytes for v in row.values() if isinstance(v, np.ndarray)) + 1024 for row in rows
    )


class Dataset:
    """Bounded immutable shard cache; sampling probabilities do not depend on cache."""

    def __init__(self, index: Any, loader: Callable[[int], Any], cache_bytes: int = 2**30):
        self.kinds = {k: np.asarray(v, dtype=np.int32) for k, v in index["kinds"].items()}
        if "choose_role" not in self.kinds or any(
            v.ndim != 2 or v.shape[1] != 2 or not len(v) for v in self.kinds.values()
        ):
            raise ValueError("missing role labels or invalid fixed data index")
        self.loader, self.cache_bytes = loader, cache_bytes
        self.cache: OrderedDict[int, tuple[Any, int]] = OrderedDict()
        self.used = 0

    def get(self, game: int, index: int) -> Any:
        if game not in self.cache:
            rows = self.loader(game)["focal_records"]
            size = memory_size(rows)
            self.cache[game] = rows, size
            self.used += size
            while self.used > self.cache_bytes and len(self.cache) > 1:
                _, (_, released) = self.cache.popitem(last=False)
                self.used -= released
        self.cache.move_to_end(game)
        return self.cache[game][0][index]

    def sample(self, arm: str, rng: Any, count: int = 256) -> tuple[Any, ...]:
        if arm not in ("R", "J"):
            raise ValueError("unknown BC arm")
        kinds = ["choose_role"] if arm == "R" else sorted(self.kinds)
        rows = []
        for _ in range(count):
            kind = kinds[int(rng.integers(len(kinds)))]
            pool = self.kinds[kind]
            game, index = pool[int(rng.integers(len(pool)))]
            row = self.get(int(game), int(index))
            if row["forced"] or row["kind"] != kind:
                raise ValueError("BC index does not identify a nonforced matching label")
            rows.append(row)
        return unpack(rows)
