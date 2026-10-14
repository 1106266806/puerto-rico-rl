"""A real self-process native deadline, independent of a heartbeat or Python loop."""

from __future__ import annotations

import math
import os
import threading
import time

from scripts import training_process_safety as native


def arm_native_deadline(finish: float) -> None:
    if not math.isfinite(finish) or finish <= time.time():
        raise ValueError("invalid native deadline")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("own native identity unavailable")
    kernel = native._kernel()
    handle = kernel.OpenProcess(0x0001 | 0x1000, False, own.pid)
    if not handle or native._ticks(kernel, handle) != own.created_ticks:
        raise RuntimeError("held self-process handle differs")
    monotonic_finish = time.monotonic() + finish - time.time()

    def reap() -> None:
        while time.time() < finish and time.monotonic() < monotonic_finish:
            time.sleep(
                min(
                    0.1,
                    max(0.001, finish - time.time()),
                    max(0.001, monotonic_finish - time.monotonic()),
                )
            )
        try:
            for child in native.descendants(own).values():
                native.terminate(child, min(time.time() + 2, finish + 2))
        finally:
            # The generic adapter rejects terminate(self); use this authenticated held handle.
            kernel.TerminateProcess(handle, 124)

    threading.Thread(target=reap, daemon=True, name="native-deadline").start()
