"""Validate persisted Stage F.6 probe artifacts against the prompt contract."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.observation_v3_prototype import (  # noqa: E402
    FORBIDDEN_FEATURE_INPUTS,
    FORBIDDEN_TERMINAL_FIELDS,
    GROUP_ORDER,
    PROTOTYPE_ID,
)
from puerto_rico.rl.stage_f6 import STAGE_F6_PROTOCOL  # noqa: E402


def _walk_keys(value: Any) -> set[str]:
    if isinstance(value, Mapping):
        keys = {str(key) for key in value}
        for child in value.values():
            keys.update(_walk_keys(child))
        return keys
    if isinstance(value, (list, tuple)):
        output: set[str] = set()
        for child in value:
            output.update(_walk_keys(child))
        return output
    return set()


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_report_input(path: Path) -> dict[str, Any]:
    """Return a machine-readable F6 artifact contract check."""

    root = path.parent.parent
    payload = _load(path)
    failures: list[str] = []
    if payload.get("protocol") != STAGE_F6_PROTOCOL:
        failures.append("protocol")
    if payload.get("prototype_id") != PROTOTYPE_ID:
        failures.append("prototype_id")
    for field in ("ppo_training", "ppo_update", "new_checkpoint", "checkpoint_promotion"):
        if payload.get(field) is not False:
            failures.append(field)
    if payload.get("observation_schema_version") != 2:
        failures.append("observation_schema_version")
    frozen = payload.get("frozen_dataset", {})
    if not isinstance(frozen, Mapping) or int(frozen.get("states", 0)) != 6763:
        failures.append("frozen_dataset.states")

    manifest_path = root / "public_info_manifest.json"
    manifest = _load(manifest_path) if manifest_path.is_file() else {}
    if not isinstance(manifest, Mapping):
        failures.append("public_info_manifest")
        manifest = {}
    if manifest.get("status") != "PASS":
        failures.append("public_info_manifest.status")
    for field in (
        "hidden_state_materialized",
        "future_policy_oracle",
        "observation_schema_version_changed",
        "ppo_encoder_changed",
        "reward_changed",
    ):
        if manifest.get(field) is not False:
            failures.append(f"public_info_manifest.{field}")

    registry_path = root / "feature_registry.json"
    registry = _load(registry_path) if registry_path.is_file() else []
    if not isinstance(registry, list) or len(registry) != 46:
        failures.append("feature_registry.dimension")
        registry = []
    registry_groups = {str(item.get("group")) for item in registry if isinstance(item, Mapping)}
    if registry_groups != set(GROUP_ORDER):
        failures.append("feature_registry.groups")
    feature_ids = [str(item.get("feature_id")) for item in registry if isinstance(item, Mapping)]
    if len(feature_ids) != len(set(feature_ids)):
        failures.append("feature_registry.unique_ids")
    statuses = {"PROPOSED", "ADMITTED", "STRONG", "WEAK", "REJECTED"}
    if any(item.get("status") not in statuses for item in registry if isinstance(item, Mapping)):
        failures.append("feature_registry.status")
    if any(int(item.get("dimension", 0)) != 1 for item in registry if isinstance(item, Mapping)):
        failures.append("feature_registry.scalar_dimension")

    split_path = root / "report_inputs" / "stage_f6_summary.json"
    summary = _load(split_path) if split_path.is_file() else {}
    splits = summary.get("splits", {}) if isinstance(summary, Mapping) else {}
    if not isinstance(splits, Mapping) or splits.get("status") != "PASS":
        failures.append("splits.status")
    if isinstance(splits, Mapping) and splits.get("cluster_split_violations"):
        failures.append("splits.cluster_leakage")
    dataset = summary.get("dataset_validation", {}) if isinstance(summary, Mapping) else {}
    if not isinstance(dataset, Mapping) or dataset.get("status") != "PASS":
        failures.append("dataset_validation.status")
    if isinstance(dataset, Mapping) and (
        dataset.get("public_audit_failures") or dataset.get("feature_replay_failures")
    ):
        failures.append("dataset_validation.public_or_replay")

    expected_ablations = {"V2", *(f"V2+{group}" for group in GROUP_ORDER), "V2+ALL"}
    ablations = set(summary.get("ablations", [])) if isinstance(summary, Mapping) else set()
    if ablations != expected_ablations:
        failures.append("ablations.names")
    probe_files = {
        "P1": root / "probes" / "P1_relation_recovery.json",
        "P2": root / "probes" / "P2_d0_action_agreement.json",
        "P3": root / "probes" / "P3_better_branch.json",
        "P4": root / "probes" / "P4_error_prediction.json",
    }
    probe_shapes: dict[str, int] = {}
    for name, probe_path in probe_files.items():
        value = _load(probe_path) if probe_path.is_file() else {}
        keys = set(value) if isinstance(value, Mapping) else set()
        probe_shapes[name] = len(keys)
        if keys != expected_ablations:
            failures.append(f"{name}.ablations")
    d10_path = root / "probes" / "D10_deep_dive.json"
    d10 = _load(d10_path) if d10_path.is_file() else {}
    if set(d10) != {
        "trade_conversion",
        "shipping_conversion",
        "build_conversion",
        "staffed_capacity_conversion",
        "all_conversion",
    }:
        failures.append("D10_deep_dive")

    for relative, expected in (
        ("redundancy/redundancy_audit.json", "redundancy"),
        ("seat_rotation/seat_rotation_audit.json", "seat_rotation"),
        ("report_inputs/replay_validation.json", "replay"),
        ("report_inputs/determinism.json", "determinism"),
    ):
        value = _load(root / relative) if (root / relative).is_file() else {}
        if not isinstance(value, Mapping) or value.get("status") != "PASS":
            failures.append(f"{expected}.status")
    random_rollout = summary.get("random_rollout", {}) if isinstance(summary, Mapping) else {}
    if not isinstance(random_rollout, Mapping) or random_rollout.get("status") != "PASS":
        failures.append("random_rollout.status")

    forbidden_keys = _walk_keys(payload).intersection(
        FORBIDDEN_FEATURE_INPUTS | FORBIDDEN_TERMINAL_FIELDS
    )
    if forbidden_keys:
        failures.append("summary.forbidden_keys")
    return {
        "path": str(path),
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "states": int(frozen.get("states", 0)) if isinstance(frozen, Mapping) else 0,
        "prototype_id": PROTOTYPE_ID,
        "registry_dimensions": len(registry),
        "probe_ablation_counts": probe_shapes,
        "forbidden_summary_keys": sorted(forbidden_keys),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-input",
        type=Path,
        default=Path("runs/strategy_diagnostics/stage_f6/report_inputs/stage_f6_summary.json"),
    )
    args = parser.parse_args()
    result = validate_report_input(args.report_input)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
