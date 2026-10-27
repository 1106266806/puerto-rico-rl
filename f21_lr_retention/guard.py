"""Independent initialization and worker watchdogs; no scientific imports."""

from __future__ import annotations

import os
import threading
import time

_init: threading.Timer | None = None
_unit: threading.Timer | None = None


def arm(cutoff: float) -> None:
    global _init, _unit
    remaining = min(870, cutoff - time.time() - 30)
    if remaining <= 0:
        raise TimeoutError("insufficient worker lease")
    _init = threading.Timer(min(300, remaining), lambda: os._exit(124))
    _unit = threading.Timer(remaining, lambda: os._exit(124))
    _init.daemon = _unit.daemon = True
    _init.start()
    _unit.start()


def ready() -> None:
    if _init is not None:
        _init.cancel()


def finished() -> None:
    ready()
    if _unit is not None:
        _unit.cancel()
