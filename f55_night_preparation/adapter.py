"""Bound night hooks that fail closed until F55 migration and real rehearsal qualify."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from scripts.training_runtime_safety import publish_once

from f55_night_preparation.audit import compatibility, verify_retained


def evidence(role: str) -> dict[str, Any]:
    retained = verify_retained()
    migration = compatibility()
    # Production hooks are deliberately unavailable after the authorized stop gate.
    # Preserved qualification alone never proves the new runtime's full restoration.
    return {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
        "stage": os.environ["NIGHT_STAGE"],
        "role": role,
        "status": "BLOCKED",
        "failure_kind": "INPUT_IDENTITY",
        "reason": migration["status"],
        "retained_qualification_status": retained["status"],
        "migration": migration,
        "processes_stopped": True,
        "new_children_dispatched": 0,
        "checks": {
            "regression": False,
            "full_required_checks": False,
            "scientific_semantics_unchanged": migration["core_dependencies_unchanged"],
            "inputs_verified": False,
            "complete_state_verified": False,
            "source_compatible": migration["status"] == "PASS_COMPATIBILITY_ONLY",
            "counters_verified": False,
            "no_duplicate_work": False,
            "processes_stopped": True,
        },
        "f55_specific_rehearsal": "NOT_RUN_COMPATIBILITY_GATE_FAILED",
        "formal_training_started": False,
        "at": time.time(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("task", "repair", "validate", "restore"))
    args = parser.parse_args()
    row = evidence(args.role)
    publish_once(Path(os.environ["NIGHT_RECEIPT"]), row)
    print(json.dumps({"status": row["status"], "reason": row["reason"]}))
    return 78


if __name__ == "__main__":
    raise SystemExit(main())
