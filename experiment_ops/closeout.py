"""Manifest-directed locating, two-copy sealing, and append-only report archives."""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Any

from experiment_ops.core import (
    Deadline,
    Refused,
    checked,
    copy_verified,
    encoded,
    io,
    publish,
    read,
    source_inventory,
    within,
)


def artifact_files(item: dict[str, Any]) -> list[tuple[Path, str, str]]:
    source = Path(item["source"])
    checked(source, item["sha256"])
    relative = item["relative"]
    files = [(source, relative, item["sha256"])]
    if item["kind"] == "aggregate":
        return files
    if item["kind"] != "transaction":
        raise Refused("artifact kind must be aggregate or transaction")
    row = read(source)
    if set(row) != {"identity", "files"} or row["identity"] != item["identity"]:
        raise Refused(f"transaction identity mismatch: {source}")
    if not row["files"] or Path(relative).name != "receipt.json":
        raise Refused("complete transaction receipt required")
    for name, fingerprint in row["files"].items():
        payload = within(source.parent, name)
        checked(payload, fingerprint)
        files.append((payload, str(Path(relative).parent / name), fingerprint))
    return files


def targets(value: dict[str, Any], item: dict[str, Any], relative: str) -> list[Path]:
    result = [within(Path(value[n]), relative) for n in ("primary_root", "backup_root")]
    if item["kind"] == "transaction" and relative == item["relative"]:
        # The backup transaction receipt is addressed by the actual primary receipt SHA.
        result[1] = result[1].parent / "receipts" / (item["sha256"] + ".json")
    return result


def inspect(value: dict[str, Any], *, copies: bool = True) -> dict[str, Any]:
    sources = source_inventory(value)
    ids, names, rows, missing = set(), set(), [], []
    for item in value["artifacts"]:
        if item["id"] in ids:
            raise Refused("duplicate artifact identity")
        ids.add(item["id"])
        for source, relative, fingerprint in artifact_files(item):
            pair = targets(value, item, relative)
            for target in pair:
                key = str(target.resolve())
                if key in names:
                    raise Refused(f"duplicate destination: {target}")
                names.add(key)
                if copies:
                    if not io(target).exists():
                        missing.append(str(target))
                    else:
                        checked(target, fingerprint)
                        if target.resolve() != source.resolve() and os.path.samestat(
                            io(source).stat(), io(target).stat()
                        ):
                            raise Refused("destination aliases source inode")
            if copies and all(io(p).exists() for p in pair):
                if os.path.samestat(io(pair[0]).stat(), io(pair[1]).stat()):
                    raise Refused("delivery copies alias the same file")
            rows.append(
                {
                    "artifact_id": item["id"],
                    "source": str(source),
                    "sha256": fingerprint,
                    "copies": [str(p) for p in pair],
                }
            )
    if not rows:
        raise Refused("empty artifact inventory")
    return {
        "status": "NEEDS_SEAL" if missing else "PASS",
        "missing_copies": missing,
        "source_files": len(sources),
        "files": rows,
        "scientific_status": value["statuses"]["scientific"],
        "execution_status": value["statuses"]["execution"],
        "backup_status": "PENDING" if missing else "TWO_LOCAL_COPIES_VERIFIED",
        "safety_status": "PENDING_EXTERNAL_EXIT",
        "physical_independence": "NOT_PROVEN",
    }


def seal(
    value: dict[str, Any], manifest_sha256: str, manifest_path: Path | None = None
) -> dict[str, Any]:
    lease = Deadline(float(value["window"]["content_end"]))
    inspect(value, copies=False)
    for item in value["artifacts"]:
        for source, relative, _ in artifact_files(item):
            for target in targets(value, item, relative):
                lease.check()
                if target.resolve() == source.resolve():
                    continue
                copy_verified(source, target)
    result = inspect(value)
    result.update(operation_id=value["operation_id"], manifest_sha256=manifest_sha256)
    if manifest_path is not None:
        checked(manifest_path, manifest_sha256)
        result["manifest_copies"] = []
        for name in ("primary_root", "backup_root"):
            lease.check()
            target = Path(value[name]) / "closeout/manifest.json"
            copy_verified(manifest_path, target)
            result["manifest_copies"].append(str(target))
    lease.check()
    receipt = Path(value["evidence_root"]) / "seal_receipt.json"
    publish(receipt, result)
    for name in ("primary_root", "backup_root"):
        lease.check()
        copy_verified(receipt, Path(value[name]) / "closeout/seal_receipt.json")
    return result


def archive(repository: Path, kind: str, title: str, data: bytes, operation_id: str) -> Path:
    import hashlib

    from experiment_ops.native import controller_lock

    key = hashlib.sha256(operation_id.encode()).hexdigest()
    registry = repository / "runs/engineering_validation/experiment_ops_archives" / kind
    with controller_lock(registry / "operations" / key):
        return _archive(repository, kind, title, data, operation_id)


def _archive(repository: Path, kind: str, title: str, data: bytes, operation_id: str) -> Path:
    """Reserve a global sequence number atomically; interrupted reservations stay due."""
    if kind not in {"prompts", "reports"} or not re.fullmatch(r"[A-Z0-9_]+", title):
        raise Refused("invalid archive kind/title")
    root = io(repository / kind)
    root.mkdir(parents=True, exist_ok=True)
    import hashlib

    registry = io(repository / "runs/engineering_validation/experiment_ops_archives" / kind)
    registry.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(data).hexdigest()
    for receipt in registry.glob("*.json"):
        old = read(receipt)
        if old["operation_id"] == operation_id:
            if old["sha256"] != fingerprint or old["title"] != title:
                raise Refused("archive operation reused for different content")
            target = Path(old["path"])
            publish_bytes_for_archive(target, data)
            return target
    while True:
        numbers = [
            int(m.group(1)) for p in root.iterdir() if (m := re.match(r"^(\d+)_.*\.md$", p.name))
        ]
        numbers += [int(p.stem) for p in registry.glob("*.json")]
        number = max(numbers, default=0) + 1
        target = root / f"{number:02}_{title}_{'PROMPT' if kind == 'prompts' else 'REPORT'}.md"
        reservation = registry / f"{number}.json"
        record = {
            "operation_id": operation_id,
            "sha256": fingerprint,
            "title": title,
            "path": str(target),
        }
        try:
            # Exclusive create is the sequence reservation; payload publication remains atomic.
            from experiment_ops.core import publish_bytes

            temporary = registry / f"{number}.{uuid.uuid4().hex}.reservation"
            publish_bytes(temporary, encoded(record))
            try:
                os.link(temporary, reservation)
            finally:
                temporary.unlink()
        except FileExistsError:
            continue
        publish_bytes_for_archive(target, data)
        return target


def publish_bytes_for_archive(target: Path, data: bytes) -> None:
    from experiment_ops.core import publish_bytes

    publish_bytes(target, data)
