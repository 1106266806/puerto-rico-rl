"""Content-addressed independent asset copies and backup-gated transactions."""

from __future__ import annotations

import hashlib
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from ops_reliability.common import (
    BACKUP,
    PARENT_SHA,
    PRIMARY,
    Lease,
    canonical,
    io_path,
    publish,
    read,
    sha,
)


def copy_verified(source: Path, target: Path) -> str:
    source, target = io_path(source), io_path(target)
    fingerprint = sha(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if sha(target) != fingerprint:
            raise ValueError(f"backup content conflict: {target}")
    else:
        temporary = target.with_name(target.name + "." + uuid.uuid4().hex + ".copying")
        with source.open("rb") as inp, temporary.open("xb") as out:
            shutil.copyfileobj(inp, out)
            out.flush()
            os.fsync(out.fileno())
        if sha(temporary) != fingerprint:
            raise ValueError("copy readback differs")
        try:
            os.link(temporary, target)
        except FileExistsError:
            if sha(target) != fingerprint:
                raise ValueError("concurrent backup conflict") from None
        finally:
            temporary.unlink()
    if os.path.samestat(source.stat(), target.stat()):
        raise ValueError("backup aliases source inode")
    return fingerprint


def verify_inputs(primary: Path = PRIMARY, backup: Path = BACKUP) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for name in ("f21.pt", "ppo_config.json"):
        a, b = primary / "inputs" / name, backup / "inputs" / name
        fingerprint = sha(a)
        if sha(b) != fingerprint or os.path.samestat(a.stat(), b.stat()):
            raise ValueError(f"independent input backup differs: {name}")
        if name == "f21.pt" and fingerprint != PARENT_SHA:
            raise ValueError("F21 identity differs")
        results[name] = {"sha256": fingerprint, "bytes": a.stat().st_size}
    return results


def commit(
    directory: Path,
    files: dict[str, Path],
    identity: dict[str, Any],
    lease: Lease,
    *,
    backup_root: Path = BACKUP,
    primary_root: Path = PRIMARY,
) -> dict[str, Any]:
    """The last primary receipt is the commit point, after durable backup copies."""
    lease.check()
    relative = directory.resolve().relative_to(primary_root.resolve())
    for name, path in files.items():
        if path.resolve() != (directory / name).resolve() or not path.resolve().is_relative_to(
            directory.resolve()
        ):
            raise ValueError("transaction artifact escapes its owned directory")
        with io_path(path).open("r+b") as stream:
            os.fsync(stream.fileno())
    hashes = {name: sha(path) for name, path in files.items()}
    receipt = {
        "identity": {**identity, "binding": scientific_binding(primary_root)},
        "files": hashes,
    }
    for name, path in files.items():
        copy_verified(path, backup_root / relative / name)
    lease.check()
    receipt_name = hashlib.sha256(canonical(receipt)).hexdigest() + ".json"
    publish(backup_root / relative / "receipts" / receipt_name, receipt)
    lease.check()
    publish(directory / "receipt.json", receipt)
    return receipt


def verify_transaction(
    directory: Path, *, primary_root: Path = PRIMARY, backup_root: Path = BACKUP
) -> dict[str, Any]:
    receipt = read(directory / "receipt.json")
    if receipt["identity"]["binding"] != scientific_binding(primary_root):
        raise ValueError("transaction source/input binding differs")
    relative = directory.resolve().relative_to(primary_root.resolve())
    mirror = backup_root / relative
    if read(mirror / "receipts" / (sha(directory / "receipt.json") + ".json")) != receipt:
        raise ValueError("backup receipt differs")
    for name, fingerprint in receipt["files"].items():
        a, b = directory / name, mirror / name
        if sha(a) != fingerprint or sha(b) != fingerprint:
            raise ValueError(f"transaction/backup SHA differs: {a}")
        if os.path.samestat(a.stat(), b.stat()):
            raise ValueError("transaction backup aliases original")
    return receipt


def scientific_binding(primary: Path) -> dict[str, Any]:
    control = primary / "ops_control.json"
    if control.exists():
        data = read(control)
        return {
            "protocol": "OPS_RELIABILITY_01",
            "input_sha256": data["input_sha256"],
            "source_manifest_sha256": data["manifest_sha256"],
            "seed_domain": data["seed_domain"],
        }
    files = {
        name: sha(primary / "inputs" / name)
        for name in ("f21.pt", "ppo_config.json")
        if (primary / "inputs" / name).exists()
    }
    return {
        "protocol": "OPS_RELIABILITY_01",
        "input_sha256": files,
        "seed_domain": os.environ.get("OPS_SEED_DOMAIN", "main"),
        "source_manifest_sha256": read(control)["manifest_sha256"]
        if control.exists()
        else "DEVELOPMENT_UNBOUND",
    }


def inherit_committed(source: Path, source_backup: Path, target: Path, target_backup: Path) -> None:
    """Copy only verified committed transactions, including content-addressed backup receipts."""
    for receipt_path in sorted((source / "runs").rglob("receipt.json")):
        raw = read(receipt_path)
        if set(raw) != {"identity", "files"}:
            continue
        value = verify_transaction(
            receipt_path.parent, primary_root=source, backup_root=source_backup
        )
        relative = receipt_path.parent.relative_to(source)
        for name in value["files"]:
            copy_verified(receipt_path.parent / name, target / relative / name)
            copy_verified(source_backup / relative / name, target_backup / relative / name)
        copy_verified(receipt_path, target / relative / "receipt.json")
        backup_receipt = Path("receipts") / (sha(receipt_path) + ".json")
        copy_verified(
            source_backup / relative / backup_receipt, target_backup / relative / backup_receipt
        )


def restore_input(
    directory: Path, *, primary: Path = PRIMARY, backup: Path = BACKUP
) -> dict[str, Any]:
    verify_inputs(primary, backup)
    directory.mkdir(parents=True, exist_ok=False)
    for name in ("f21.pt", "ppo_config.json"):
        copy_verified(backup / "inputs" / name, directory / name)
    import torch

    payload = torch.load(directory / "f21.pt", map_location="cpu", weights_only=False)
    if len(payload["model_state"]) != 8 or len(payload["optimizer_state"]["state"]) != 8:
        raise ValueError("model/Adam state incomplete")
    from ops_reliability.training import build_runtime

    build_runtime(directory, 0)
    return {"status": "PASS", "at": time.time(), "model_sha256": sha(directory / "f21.pt")}


def cleanup_references(target: Path, source_names: list[str]) -> dict[str, Any]:
    """Read-only refusal evidence; no deletion command is implemented."""
    from ops_reliability.common import ROOT

    target = target.resolve()
    protected = [
        PRIMARY / "inputs/f21.pt",
        BACKUP / "inputs/f21.pt",
        *(ROOT / name for name in source_names),
    ]
    hits = [str(p) for p in protected if p.resolve().is_relative_to(target)]
    return {
        "target": str(target),
        "status": "REFUSED_REFERENCED" if hits else "NO_REFERENCE_FOUND",
        "references": hits,
        "deletion_performed": False,
        "note": "No-reference result is not authorization to delete.",
    }
