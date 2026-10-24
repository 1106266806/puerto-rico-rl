"""Every inventoried historical callback crosses a real spawn boundary before qualification."""

from __future__ import annotations

import math
import os
import time
from collections.abc import Mapping
from pathlib import Path

from scripts.f52_protocol import publish
from scripts.f52_provenance import discover_entries
from validation.source_provenance import current
from validation.spawn_probe import run_inventory


def qualified_phase_finish(environment: Mapping[str, str]) -> float:
    protocol = environment.get("VALIDATION_SEED_PROTOCOL")
    keys = {
        "stage_f52_spawn_provenance_repair_and_reaudit_v1": "F52_PHASE_FINISH",
        "stage_f53_ready_barrier_execution_preflight_v1": "F53_PHASE_FINISH",
        "stage_f54_existing_data_reaudit_v1": "F54_PHASE_FINISH",
        "stage_f55_role_state_replay_v1": "F55_PHASE_FINISH",
        "stage_f55_role_state_replay_v2": "F55_PHASE_FINISH",
        "stage_f55_role_state_replay_v3": "F55_PHASE_FINISH",
    }
    if protocol not in keys:
        raise ValueError("unknown explicit qualification protocol")
    value = float(environment[keys[protocol]])
    if not math.isfinite(value) or value <= 0:
        raise ValueError("invalid qualification phase lease")
    return value


def test_all_historical_callbacks_cross_real_spawn_with_identical_raw_identity() -> None:
    inventory = discover_entries()
    assert inventory["status"] == "PASS", inventory["unknown"]
    finish = min(time.time() + 900, qualified_phase_finish(os.environ))
    result = run_inventory(inventory, finish)
    result["source_binding_sha256"] = current().manifest_sha256
    assert result["targets"] == len(inventory["targets"])
    directory = Path(os.environ["F41_PYTEST_EVIDENCE"]).parent
    publish(directory / "source_spawn_inventory.json", inventory)
    publish(directory / "source_spawn_preflight.json", result)
