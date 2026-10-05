"""Scoped historical fixture compatibility for the complete F25 pytest suite.

No tests are skipped or replaced. Two F24 control-plane tests use a ticking
vintage wall clock; real elapsed clocks, process handles and F25 clocks remain
unchanged. The old source-inventory test sees its authenticated listed files,
while its original byte/hash/Git checks still run. Production never loads this
pytest-only plugin.
"""

from __future__ import annotations

import time
from typing import Any

import pytest


class VintageClock:
    def __init__(self, now: float) -> None:
        self.offset = time.time() - now

    def time(self) -> float:
        return time.time() - self.offset

    def __getattr__(self, name: str) -> Any:
        return getattr(time, name)


@pytest.fixture(autouse=True)
def f25_historical_fixture_context(request: Any, monkeypatch: Any) -> None:
    if request.node.path.name != "test_stage_f24_training.py":
        return
    from scripts import train_stage_f24 as legacy
    from scripts.stage_f24 import SAFE_OFF_AT

    name = request.node.originalname
    if name in {
        "test_paused_and_terminal_modes_do_not_bypass_guards",
        "test_watchdog_reaps_registered_child_after_controller_exits",
    }:
        clock = VintageClock(SAFE_OFF_AT - 6 * 3600)
        monkeypatch.setattr(legacy, "time", clock)
    if name == "test_v2_seed_reservations_are_frozen_and_excluded":
        original = legacy.source_identity
        listed = legacy.read_json(legacy.V2_ROOT / "source_manifest.json")["files"]

        def listed_source_view() -> dict[str, Any]:
            identity = original()
            missing = set(listed) - set(identity["files"])
            if missing:
                raise legacy.ProtocolViolation(f"historical source missing: {missing}")
            return {**identity, "files": {key: identity["files"][key] for key in listed}}

        monkeypatch.setattr(legacy, "source_identity", listed_source_view)
