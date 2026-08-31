"""Validate the persisted, read-only outputs of the Stage F.5 study."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.stage_f5 import (  # noqa: E402
    ERROR_CATEGORIES,
    FORBIDDEN_PUBLIC_KEYS,
    STAGE_F5_COUNTERFACTUAL_SEEDS,
    STAGE_F5_COUNTERFACTUAL_STATES,
    STAGE_F5_MIN_DIVERGENCE_STATES,
    STAGE_F5_PROTOCOL,
)


def _walk_keys(value: Any) -> set[str]:
    if isinstance(value, Mapping):
        keys = {str(key) for key in value}
        for child in value.values():
            keys.update(_walk_keys(child))
        return keys
    if isinstance(value, (list, tuple)):
        child_keys: set[str] = set()
        for child in value:
            child_keys.update(_walk_keys(child))
        return child_keys
    return set()


def validate_report_input(path: Path) -> dict[str, Any]:
    """Return a machine-readable contract check for the F5 report input."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("report input must be a JSON object")
    failures: list[str] = []
    if payload.get("protocol") != STAGE_F5_PROTOCOL:
        failures.append("protocol")
    manifest = payload.get("manifest", {})
    if not isinstance(manifest, Mapping):
        failures.append("manifest")
        manifest = {}
    if manifest.get("status") != "PASS":
        failures.append("manifest.status")
    for field in ("ppo_training", "ppo_update", "new_checkpoint", "promotion"):
        if manifest.get(field) is not False:
            failures.append(f"manifest.{field}")
    library = payload.get("divergence_library", {})
    if not isinstance(library, Mapping):
        failures.append("divergence_library")
        library = {}
    if int(library.get("total_states", 0)) < STAGE_F5_MIN_DIVERGENCE_STATES:
        failures.append("divergence_library.total_states")
    counterfactual = payload.get("counterfactual_summary", {})
    if not isinstance(counterfactual, Mapping):
        failures.append("counterfactual_summary")
        counterfactual = {}
    branches = counterfactual.get("branches", {})
    if not isinstance(branches, Mapping):
        failures.append("counterfactual_summary.branches")
        branches = {}
    branch_rollouts = {
        str(branch): int(summary.get("rollouts", 0))
        for branch, summary in branches.items()
        if isinstance(summary, Mapping)
    }
    if any(value < STAGE_F5_COUNTERFACTUAL_SEEDS for value in branch_rollouts.values()):
        failures.append("counterfactual_summary.branch_rollouts")
    observation = payload.get("observation_audit", [])
    observed_errors = {
        str(item.get("error", ""))
        for item in observation
        if isinstance(item, Mapping)
    }
    expected_errors = {f"D{index:02d}" for index in range(1, 12)}
    if {error.split(" ", 1)[0] for error in observed_errors} != expected_errors:
        failures.append("observation_audit.D01-D11")
    records_path = path.parent.parent / "divergence_library" / "records.json"
    forbidden_keys: set[str] = set()
    if records_path.is_file():
        records = json.loads(records_path.read_text(encoding="utf-8"))
        forbidden_keys = _walk_keys(records).intersection(FORBIDDEN_PUBLIC_KEYS)
        if forbidden_keys:
            failures.append("divergence_library.forbidden_keys")
    validation = payload.get("validation", {})
    if not isinstance(validation, Mapping):
        failures.append("validation")
        validation = {}
    for field in ("checkpoint_hashes", "public_record_replay", "counterfactual_replay"):
        if validation.get(field) != "PASS":
            failures.append(f"validation.{field}")
    selected_path = path.parent.parent / "counterfactual_rollouts" / "selected_states.json"
    selected_count = 0
    if selected_path.is_file():
        selected = json.loads(selected_path.read_text(encoding="utf-8"))
        selected_count = len(selected) if isinstance(selected, list) else 0
    if selected_count < STAGE_F5_COUNTERFACTUAL_STATES:
        failures.append("counterfactual_rollouts.selected_states")
    return {
        "path": str(path),
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "total_divergence_states": int(library.get("total_states", 0)),
        "selected_counterfactual_states": selected_count,
        "branch_rollouts": branch_rollouts,
        "forbidden_keys": sorted(forbidden_keys),
        "expected_error_categories": len(ERROR_CATEGORIES),
        "counterfactual_seed_requirement": STAGE_F5_COUNTERFACTUAL_SEEDS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-input",
        type=Path,
        default=Path("runs/strategy_diagnostics/stage_f5/report_inputs/report_input.json"),
    )
    args = parser.parse_args()
    result = validate_report_input(args.report_input)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
