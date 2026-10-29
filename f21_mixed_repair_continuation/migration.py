"""Byte-identical import of verified committed transactions; no training or rewriting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, copy_verified, publish, read, sha, within
from f21_mixed_repair import storage

from f21_mixed_repair_continuation.protocol import PARENT_SHA


def migrate(parent_path: Path, primary: Path, backup: Path, evidence: Path) -> dict[str, Any]:
    old = read(checked(parent_path, PARENT_SHA))
    for name, fingerprint in old["source_hashes"].items():
        checked(Path(old["repository"]) / name, fingerprint)
    if any((Path(old["primary"]) / "main").rglob("receipt.json")):
        raise Refused("predecessor formal work requires a different reviewed import")
    imported = []
    for receipt_path in sorted((Path(old["primary"]) / "qualification").rglob("receipt.json")):
        receipt = storage.verify(old, receipt_path.parent)
        relative = receipt_path.parent.relative_to(Path(old["primary"]))
        entries = [(receipt_path, primary / relative / "receipt.json")]
        old_mirror = Path(old["backup"]) / relative
        entries.append(
            (
                old_mirror / "receipts" / (sha(receipt_path) + ".json"),
                backup / relative / "receipts" / (sha(receipt_path) + ".json"),
            )
        )
        for name in receipt["files"]:
            entries.extend(
                (
                    (within(receipt_path.parent, name), within(primary / relative, name)),
                    (within(old_mirror, name), within(backup / relative, name)),
                )
            )
        for source, target in entries:
            fingerprint = copy_verified(source, target)
            imported.append({"source": str(source), "target": str(target), "sha256": fingerprint})
    if len(list((primary / "qualification").rglob("receipt.json"))) != 154:
        raise Refused("expected 154 committed qualification transactions")
    for key, target in (("primary", primary), ("backup", backup)):
        for name, fingerprint in old["inputs"].items():
            copy_verified(
                checked(Path(old[key]) / "inputs" / name, fingerprint), target / "inputs" / name
            )
        for name, fingerprint in old["source_hashes"].items():
            copy_verified(
                checked(Path(old["repository"]) / name, fingerprint),
                target / "preserved_source" / name,
            )
    migrated = dict(old, primary=str(primary), backup=str(backup))
    cursors = {}
    for root in sorted((primary / "qualification/training").iterdir()):
        cursors[root.name] = storage.progress(migrated, root.name, full=True)[0]
    result = {
        "status": "PASS",
        "parent_sha256": PARENT_SHA,
        "parent_path": str(parent_path),
        "transactions": 154,
        "cursors": cursors,
        "files": imported,
        "scope": "committed payloads and exact receipts; predecessor failures remain immutable",
        "frozen_source_files": len(old["source_hashes"]),
        "physical_device_independence": "NOT_PROVEN",
    }
    publish(evidence / "migration.json", result)
    return result
