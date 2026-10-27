"""Backup-first immutable transactions and chained update cursors."""

from __future__ import annotations

import os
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
    sha,
    within,
)

from f21_lr_retention.protocol import digest, models, task_keys


def run_root(m: dict[str, Any]) -> Path:
    return Path(m["primary"]) / str(m["domain"])


def commit(
    m: dict[str, Any],
    directory: Path,
    files: dict[str, Path],
    identity: dict[str, Any],
    lease: Deadline,
) -> dict[str, Any]:
    relative = directory.resolve().relative_to(Path(m["primary"]).resolve())
    hashes = {}
    for name, source in files.items():
        if source.resolve() != within(directory, name).resolve():
            raise Refused("transaction path mismatch")
        with io(source).open("r+b") as stream:
            os.fsync(stream.fileno())
        hashes[name] = sha(source)
        copy_verified(source, Path(m["backup"]) / relative / name)
        lease.check()
    receipt = {"identity": {**identity, "binding": m["binding"]}, "files": hashes}
    publish(Path(m["backup"]) / relative / "receipts" / (digest(receipt) + ".json"), receipt)
    lease.check()
    publish(directory / "receipt.json", receipt)
    return receipt


def verify(m: dict[str, Any], directory: Path, *, payload: bool = True) -> dict[str, Any]:
    receipt = read(directory / "receipt.json")
    if set(receipt) != {"identity", "files"} or receipt["identity"]["binding"] != m["binding"]:
        raise Refused("transaction binding mismatch")
    relative = directory.resolve().relative_to(Path(m["primary"]).resolve())
    mirror = Path(m["backup"]) / relative
    backup_receipt = mirror / "receipts" / (sha(directory / "receipt.json") + ".json")
    if io(backup_receipt).read_bytes() != encoded(receipt):
        raise Refused("content-addressed backup receipt differs")
    if not receipt["files"]:
        raise Refused("empty transaction")
    if payload:
        for name, value in receipt["files"].items():
            a, b = within(directory, name), within(mirror, name)
            checked(a, value)
            checked(b, value)
            if os.path.samestat(io(a).stat(), io(b).stat()):
                raise Refused("backup aliases primary")
    return receipt


def case(m: dict[str, Any], label: str) -> Path:
    return within(run_root(m) / "training", label)


def progress(m: dict[str, Any], label: str, *, full: bool = False) -> tuple[int, Path | None]:
    root = case(m, label)
    paths = sorted((root / "updates").glob("u*/receipt.json"))
    previous = None
    checkpoint = None
    for i, path in enumerate(paths, 1):
        row = verify(m, path.parent, payload=full or i == len(paths))
        identity = row["identity"]
        if (
            identity["case"],
            identity["update"],
            identity["samples"],
            identity["previous_receipt"],
        ) != (label, i, i * 2048, previous) or path.parent.name != f"u{i:04}":
            raise Refused("update chain discontinuity or duplicate samples")
        checkpoint = within(path.parent, identity["state_file"])
        previous = sha(path)
    return len(paths), checkpoint


def expected_transaction_keys() -> set[str]:
    """The production universe includes every update and four-seat evaluation block."""
    result = {
        f"training/{model}/updates/u{update:04}/receipt.json"
        for model in models()[1:]
        for update in range(1, 513)
    }
    result.update(
        f"evaluation/{split}/{model}_{table}_{index:03}/receipt.json"
        for split in ("DEV", "HOLDOUT")
        for model, table, index in task_keys(split)
    )
    return result


def require_exact_transaction_keys(actual: list[str]) -> None:
    expected = expected_transaction_keys()
    if len(actual) != len(expected) or set(actual) != expected:
        missing, extra = expected - set(actual), set(actual) - expected
        raise Refused(
            f"formal transaction inventory differs: missing={len(missing)}, "
            f"extra={len(extra)}, duplicates={len(actual) - len(set(actual))}"
        )
