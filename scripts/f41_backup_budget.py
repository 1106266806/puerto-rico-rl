"""At most two ordinary push launch attempts in this entire execution window."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any


def claim_push_attempt(root: Path, purpose: str) -> dict[str, Any] | None:
    from scripts import train_stage_f40 as runner

    if time.time() + 30 >= runner.active_window(root)["network_finish_at"]:
        return None
    directory = root / "backup_attempts"
    directory.mkdir(exist_ok=True)
    for number in (1, 2):
        path = directory / f"push_{number:02d}.json"
        value = {
            "attempt": number,
            "purpose": purpose,
            "at": time.time(),
            "window_hash": runner.window_hash(root),
        }
        try:
            with path.open("x", encoding="utf-8") as stream:
                json.dump(value, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            return value
        except FileExistsError:
            continue
    return None
