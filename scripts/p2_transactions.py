"""Exact payload fingerprints for idempotent P2 commits (not FP32 acceptance tolerances)."""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np
import torch


def fingerprint(value: Any) -> str:
    digest = hashlib.sha256()

    def atom(tag: str, data: bytes) -> None:
        digest.update(tag.encode() + b":" + str(len(data)).encode() + b":" + data)

    def feed(item: Any) -> None:
        if isinstance(item, torch.Tensor):
            feed(item.detach().cpu().numpy())
        elif isinstance(item, np.ndarray):
            atom("array", repr((item.dtype.str, item.shape)).encode())
            atom("data", item.tobytes(order="C"))
        elif isinstance(item, dict):
            atom("dict", str(len(item)).encode())
            for k in sorted(item, key=lambda k: (type(k).__name__, repr(k))):
                feed(k)
                feed(item[k])
        elif type(item) in (list, tuple):
            atom(type(item).__name__, str(len(item)).encode())
            for v in item:
                feed(v)
        elif type(item) is bytes:
            atom("bytes", item)
        elif type(item) is str:
            atom("str", item.encode())
        elif item is None or type(item) in (int, bool):
            atom(type(item).__name__, repr(item).encode())
        elif type(item) is float and math.isfinite(item):
            atom("float", item.hex().encode())
        else:
            raise ValueError("unrecognized/nonfinite transaction payload: " + type(item).__name__)

    feed(value)
    return digest.hexdigest()
