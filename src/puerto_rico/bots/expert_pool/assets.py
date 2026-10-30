"""Prepare identity-checked local assets without redistributing upstream data."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return dict(value)


def prepare(primary: Path, backup: Path, external: Path, bundle: Path, f21: Path) -> dict[str, Any]:
    """Copy verified sources, select profiles before outcomes, and verify both copies."""
    for name, expected in read(bundle / "bundle_manifest.json").items():
        if sha(bundle / name) != expected:
            raise ValueError(f"Evolver bundle identity mismatch: {name}")
    model = primary / "inputs/evolver_model"
    model.mkdir(parents=True, exist_ok=True)
    for source in (bundle / "model").iterdir():
        if source.is_file():
            shutil.copyfile(source, model / source.name)
    vendor = primary / "inputs/evolver_adapter"
    vendor.mkdir(exist_ok=True)
    for name in ("__init__.py", "adapter.py", "build.py", "runtime.py", "compiler.py"):
        shutil.copyfile(external / "scripts/evolver_port" / name, vendor / name)
    source_manifest = read(f21 / "control/manifest.json")
    for name, expected in source_manifest["inputs"].items():
        source = f21 / "inputs" / name
        if sha(source) != expected:
            raise ValueError(f"F21 identity mismatch: {name}")
        shutil.copyfile(source, primary / "inputs" / name)
    sheets = read(model / "sheets.json")
    cols = [0, *range(2, 25, 2)]
    profiles: dict[str, dict[str, Any]] = {}
    for row in range(6, 2006):
        values = tuple(str(sheets[f"P{s}"][row - 1][c]) for s in range(1, 5) for c in cols)
        key = hashlib.sha256(
            json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        profiles.setdefault(key, {"row": row, "values": values})
    first = next(k for k, v in profiles.items() if v["row"] == 6)
    keys = sorted(k for k in profiles if k != first)
    train, dev, test = [first, *keys[:1199]], keys[1199:1599], keys[1599:]
    selected = [first]
    while len(selected) < 4:
        selected.append(
            min(
                (k for k in train if k not in selected),
                key=lambda k: (
                    -min(
                        sum(
                            a != b
                            for a, b in zip(
                                profiles[k]["values"], profiles[s]["values"], strict=True
                            )
                        )
                        for s in selected
                    ),
                    k,
                ),
            )
        )
    entries = [
        {"policy_id": f"s{i}M", "family_id": "F21_M", "split": "train", "row": None}
        for i in range(3)
    ]
    for split, selected_keys in (("train", selected), ("dev", dev[:2]), ("test", test[:2])):
        entries.extend(
            {
                "policy_id": f"E{profiles[k]['row']}",
                "family_id": k,
                "row": profiles[k]["row"],
                "split": split,
            }
            for k in selected_keys
        )
    files = {
        str(p.relative_to(primary)): sha(p) for p in (primary / "inputs").rglob("*") if p.is_file()
    }
    result = {
        "schema": 1,
        "protocol": "EXPERT_POOL_P0P1_01",
        "ruleset": "basic-4p-v2",
        "action_schema": 3,
        "trained_m_ruleset": "basic-4p-v1",
        "adapter_source_commit": "8aecd58",
        "files": files,
        "profiles": entries,
        "split_counts": [len(train), len(dev), len(test)],
        "training_pool_admitted": False,
        "information": "rules_visible; Evolver public-event recall",
        "backend": "cpu-fp32",
    }
    (primary / "control/expert_manifest.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    for relative in [*files, "control/expert_manifest.json"]:
        target = backup / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(primary / relative, target)
        if (
            sha(target) != sha(primary / relative)
            or target.stat().st_ino == (primary / relative).stat().st_ino
        ):
            raise ValueError("backup is not an independent matching copy")
    return result


def verify(root: Path) -> dict[str, Any]:
    manifest = read(root / "control/expert_manifest.json")
    if (manifest.get("schema"), manifest.get("ruleset"), manifest.get("action_schema")) != (
        1,
        "basic-4p-v2",
        3,
    ):
        raise ValueError("expert manifest schema/ruleset mismatch")
    for relative, expected in manifest["files"].items():
        if sha(root / relative) != expected:
            raise ValueError(f"asset mismatch: {relative}")
    return manifest
