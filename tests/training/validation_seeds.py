"""Explicit SHA-bound replay seeds for inherited regression assertions."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def replay_seed() -> int:
    locator = os.getenv("VALIDATION_SEED_MANIFEST")
    if locator is None:
        from scripts.f42_context import ENGINEERING

        path = ENGINEERING / "engineering_seed_scope/seed_manifest.json"
    else:
        path = Path(locator)
        expected = os.environ["VALIDATION_SEED_MANIFEST_SHA256"]
        if hashlib.sha256(path.read_bytes()).hexdigest().upper() != expected:
            raise ValueError("validation seed manifest changed")
    stage = os.getenv("F42_VALIDATION_STAGE", "G1")
    if stage not in {"G1", "G5", "TARGETED"}:
        raise ValueError("invalid validation stage")
    value: Any = json.loads(path.read_text(encoding="utf-8-sig"))
    seed = value["namespaces"][stage + "_REPLAY"]["base"]
    if type(seed) is not int or seed < 0:
        raise ValueError("invalid replay seed")
    return seed
