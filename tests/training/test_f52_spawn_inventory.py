"""Every inventoried historical callback crosses a real spawn boundary before qualification."""

from __future__ import annotations

import os
import time
from pathlib import Path

from scripts.f52_protocol import publish
from scripts.f52_provenance import discover_entries
from validation.source_provenance import current
from validation.spawn_probe import run_inventory


def test_all_historical_callbacks_cross_real_spawn_with_identical_raw_identity() -> None:
    inventory = discover_entries()
    assert inventory["status"] == "PASS", inventory["unknown"]
    finish = min(time.time() + 900, float(os.environ["F52_PHASE_FINISH"]))
    result = run_inventory(inventory, finish)
    result["source_binding_sha256"] = current().manifest_sha256
    assert result["targets"] == len(inventory["targets"])
    directory = Path(os.environ["F41_PYTEST_EVIDENCE"]).parent
    publish(directory / "source_spawn_inventory.json", inventory)
    publish(directory / "source_spawn_preflight.json", result)
