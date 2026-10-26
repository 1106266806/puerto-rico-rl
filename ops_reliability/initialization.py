"""Fail closed if an OPS-specific Python hook never finishes initialization."""

from __future__ import annotations

import os
import sys
import threading

_timer: threading.Timer | None = None


def arm(seconds: float = 300) -> None:
    global _timer

    if _timer is not None:
        raise ValueError("initialization deadline already armed")

    def expired() -> None:
        sys.stderr.write("OPS initialization exceeded fixed bound\n")
        sys.stderr.flush()
        os._exit(124)

    _timer = threading.Timer(seconds, expired)
    _timer.daemon = True
    _timer.start()


def complete() -> None:
    if _timer is not None:
        _timer.cancel()
