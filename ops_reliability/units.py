"""Bound complete units before dispatch and interrupt hung computations locally."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from ops_reliability.common import COMPUTE_END, Lease, may_dispatch


def unit_lease(seconds: float, cutoff: float | None = None) -> Lease:
    bound = min(
        COMPUTE_END if cutoff is None else cutoff,
        float(os.environ.get("NIGHT_DEADLINE", COMPUTE_END)),
    )
    if not may_dispatch(seconds, 10, bound):
        raise TimeoutError("complete current unit plus save reserve does not fit")
    return Lease(seconds, bound)


@contextmanager
def hard_unit(seconds: float) -> Iterator[None]:
    def expire() -> None:
        sys.stderr.write("OPS complete unit exceeded its fixed bound\n")
        sys.stderr.flush()
        os._exit(124)

    timer = threading.Timer(seconds, expire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
