"""Independent role-identifiability IO, immutable input checks and deadlines."""

# ruff: noqa: E402
from __future__ import annotations

import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import Refused, checked, encoded, io, publish_bytes, read, sha

ID = "EXPERT_POOL_ROLE_IDENTIFIABILITY_01"
CONTROL = ROOT / "runs/engineering_validation/expert_pool_role_identifiability_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / ID
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup") / ID
SOURCE = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_VALUE_01")
SOURCE_BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_VALUE_01")


def cutoff(clock: str) -> float:
    return datetime.fromisoformat(f"2026-11-03T{clock}:00+08:00").timestamp()


def put(relative: str, value: Any, raw: bool = False) -> str:
    if time.time() >= cutoff("08:10"):
        raise TimeoutError("writer cutoff")
    data = value if raw else encoded(value)
    for p in (PRIMARY, BACKUP):
        publish_bytes(p / relative, data)
    checked(BACKUP / relative, sha(PRIMARY / relative))
    if os.path.samestat(io(PRIMARY / relative).stat(), io(BACKUP / relative).stat()):
        raise ValueError("aliased output replicas")
    return str(sha(PRIMARY / relative))


def get(relative: str) -> Any:
    checked(BACKUP / relative, sha(PRIMARY / relative))
    return read(PRIMARY / relative)


def payload(relative: str) -> Any:
    receipt = read(SOURCE / "receipts" / relative)
    if receipt["payload"] != relative:
        raise ValueError("source receipt identity mismatch")
    for base in (SOURCE, SOURCE_BACKUP):
        checked(base / relative, receipt["sha256"])
        checked(base / "receipts" / relative, sha(SOURCE / "receipts" / relative))
    return read(SOURCE / relative)


def commit_unit(relative: str, value: Any) -> None:
    # Timing is metadata: deterministic replay content can finish a partial dual publish.
    value = dict(value)
    seconds = value.pop("seconds", None)
    receipt_name = "receipts/" + relative + ".json"
    if (PRIMARY / receipt_name).exists() and (BACKUP / receipt_name).exists():
        if encoded(unit(relative)) != encoded(value):
            raise Refused("committed unit content differs")
        return
    digest = put(relative, gzip.compress(encoded(value), mtime=0), raw=True)
    put(receipt_name, dict(payload=relative, sha256=digest, seconds=seconds))


def unit(relative: str) -> Any:
    receipt = get("receipts/" + relative + ".json")
    if receipt["payload"] != relative:
        raise ValueError("unit receipt mismatch")
    for base in (PRIMARY, BACKUP):
        checked(base / relative, receipt["sha256"])
    return json.loads(gzip.decompress(io(PRIMARY / relative).read_bytes()))


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def source_inventory() -> Any:
    """Verify the entire sealed source inventory and late files, without writing it."""
    seal = read(SOURCE / "control/delivery_seal.json")
    checked(
        SOURCE_BACKUP / "control/delivery_seal.json", sha(SOURCE / "control/delivery_seal.json")
    )
    if (
        seal["status"] != "SEALED"
        or seal["scientific_status"] != "A_COMPLETE_TRAINING_SCREEN_FAILED"
    ):
        raise ValueError("unexpected source seal")
    inventory = json.loads(
        gzip.decompress(io(SOURCE / "control/final_inventory.json.gz").read_bytes())
    )
    for item in inventory["files"]:
        for base in (SOURCE, SOURCE_BACKUP):
            p = io(base / item["path"])
            if p.stat().st_size != item["bytes"]:
                raise ValueError("source byte count mismatch")
            checked(p, item["sha256"])
    for name, digest in seal["late_metadata_sha256"].items():
        for base in (SOURCE, SOURCE_BACKUP):
            checked(base / name, digest)
    manifest = read(SOURCE / "control/manifest.json")
    for path in manifest["source"]["paths"].values():
        checked(Path(path), manifest["source"]["sha256"])
    execution = read(SOURCE / "control/execution.json")
    core = {
        n: h
        for n, h in execution["files"].items()
        if n.startswith("src/puerto_rico/core/")
        or n
        in (
            "src/puerto_rico/__init__.py",
            "src/puerto_rico/rl/__init__.py",
            "src/puerto_rico/rl/rewards.py",
        )
    }
    for name, digest in core.items():
        checked(ROOT / name, digest)
    return dict(
        seal_sha256=sha(SOURCE / "control/delivery_seal.json"),
        inventory_sha256=sha(SOURCE / "control/final_inventory.json.gz"),
        files=len(inventory["files"]),
        core=core,
        model_sha256=manifest["source"]["sha256"],
    )


def freeze_check() -> None:
    f = get("control/freeze.json")
    if git("rev-parse", f["commit"]) != f["commit"]:
        raise ValueError("commit object unavailable")
    for name, digest in f["files"].items():
        checked(ROOT / name, digest)
    if time.time() >= cutoff("07:30"):
        raise TimeoutError("compute cutoff")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
