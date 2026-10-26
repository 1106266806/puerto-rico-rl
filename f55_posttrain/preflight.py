"""Fail-closed physical input inspection; never replaces the full historical audit."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from f55_posttrain import context as c
from f55_posttrain.authority import inherited


def inputs() -> dict[str, Any]:
    inherited(fresh=True)
    manifest = c.read(c.OLD_R / "input_manifest.json")
    missing = []
    changed = []
    for name, digest in manifest["runtime_asset_hashes"].items():
        path = Path(name)
        if not path.is_file():
            missing.append(dict(path=name, expected_sha256=digest))
        elif c.sha(path) != digest:
            changed.append(dict(path=name, expected_sha256=digest, actual_sha256=c.sha(path)))
    inventory = c.read(c.OLD_R / "protected_inventory.json")["files"]
    scopes = {}
    for name in ("f36-f38-h-continuation", "f45-audit-repair-ck-pairing"):
        path = c.ROOT.parents[1] / name / c.ROOT.name
        members = [p for p in inventory if Path(p).is_relative_to(path)]
        scopes[name] = dict(
            original_root=str(path),
            project_directory_exists=path.is_dir(),
            protected_file_count=len(members),
        )
    formal = c.read(c.OLD_R / "formal_result.json")
    if c.sha(c.OLD_R / "formal_result.json") != c.FORMAL:
        raise ValueError("original formal result changed")
    endpoint_checks = {}
    for name, row in formal["endpoints"].items():
        actual = c.sha(Path(row["path"]))
        if actual != row["sha256"]:
            raise ValueError("retained formal endpoint changed")
        endpoint_checks[name] = actual
    value = dict(
        status="BLOCKED_MISSING_HISTORICAL_INPUTS" if missing or changed else "INPUTS_PRESENT",
        protocol=c.PROTOCOL,
        observed_at=time.time(),
        missing_runtime_assets=missing,
        changed_runtime_assets=changed,
        runtime_asset_count=len(manifest["runtime_asset_hashes"]),
        historical_inventory_count=len(inventory),
        historical_inventory_sha256=c.sha(c.OLD_R / "protected_inventory.json"),
        historical_scopes=scopes,
        formal_result_sha256=c.FORMAL,
        formal_endpoint_sha256=endpoint_checks,
        scientific_status="NOT_ASSESSED",
        full_formal_inheritance_gate_passed=False,
        full_historical_sha_passed=False,
        new_scientific_dispatch=False,
        compute_finish_at=c.COMPUTE_END,
        hard_deadline=c.HARD_END,
        scope="METADATA_AND_EXACT_INPUT_SHA_PREFLIGHT_NOT_THE_FINAL_HISTORY_AUDIT",
    )
    target = c.CONTROL / "input_preflight" / f"{time.time_ns()}.json"
    c.publish(target, value)
    return dict(value, receipt=str(target), receipt_sha256=c.sha(target))
