"""One held-self native deadline per F55 process; every update can only shorten it."""

from __future__ import annotations

import math
import os
import threading
import time

from scripts import training_process_safety as native

_lock = threading.Lock()
_finish_at = float("inf")
_monotonic_end = float("inf")
_armed = False


def arm_native_deadline(finish: float) -> None:
    global _finish_at, _monotonic_end, _armed
    now = time.time()
    if type(finish) not in (int, float) or not math.isfinite(finish) or finish <= now:
        raise ValueError("invalid F55 native deadline")
    with _lock:
        _finish_at = min(_finish_at, finish)
        _monotonic_end = min(_monotonic_end, time.monotonic() + finish - now)
        if _armed:
            return
        own = native.identity(os.getpid())
        if own is None:
            raise RuntimeError("native self identity unavailable")
        kernel = native._kernel()
        handle = kernel.OpenProcess(0x0001 | 0x1000, False, own.pid)
        if not handle or native._ticks(kernel, handle) != own.created_ticks:
            raise RuntimeError("held self native handle differs")
        _armed = True

    def reap() -> None:
        while True:
            with _lock:
                remaining = min(_finish_at - time.time(), _monotonic_end - time.monotonic())
            if remaining <= 0:
                # Closing this process's private Job handles is the OS kill-on-close backstop.
                kernel.TerminateProcess(handle, 124)
                return
            time.sleep(min(0.1, max(0.001, remaining)))

    threading.Thread(target=reap, daemon=True, name="f55-native-deadline").start()
