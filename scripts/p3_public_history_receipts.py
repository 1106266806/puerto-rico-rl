"""P3 checkpoint and evaluation receipts using the existing immutable delivery primitives."""

from __future__ import annotations

import gzip
import hashlib
import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any

from experiment_ops.core import (
    Refused,
    checked,
    copy_verified,
    io,
    publish,
    publish_bytes,
    read,
    within,
)

from puerto_rico.rl.public_history import CONTRACT
from puerto_rico.rl.public_history_spec import TASK


class Receipts:
    """Bind explicit independent roots and an already frozen P3 run identity."""

    def __init__(
        self, primary: Path, backup: Path, manifest_sha256: str, *, task: str = TASK
    ) -> None:
        if not primary.is_absolute() or not backup.is_absolute():
            raise Refused("P3 receipt roots must be absolute")
        self.primary, self.backup = primary.resolve(), backup.resolve()
        if self.primary.is_relative_to(self.backup) or self.backup.is_relative_to(self.primary):
            raise Refused("P3 receipt roots must be independent")
        if len(manifest_sha256) != 64 or any(c not in "0123456789abcdef" for c in manifest_sha256):
            raise Refused("P3 receipts require a frozen manifest SHA")
        self.manifest_sha256 = manifest_sha256
        self.task = task

    def _identity(self, identity: dict[str, str | int]) -> dict[str, Any]:
        return {
            "task": self.task,
            "history_contract": CONTRACT,
            "manifest_sha256": self.manifest_sha256,
            "identity": identity,
        }

    def publish(
        self,
        unit: str,
        identity: dict[str, str | int],
        value: Any,
        check: Callable[[], None],
    ) -> dict[str, Any]:
        """Publish identical independent payloads before either logical receipt."""
        check()
        primary_receipt = within(self.primary, f"receipts/{unit}.json")
        backup_receipt = within(self.backup, f"receipts/{unit}.json")
        data = gzip.compress(pickle.dumps(value, protocol=5), compresslevel=1, mtime=0)
        digest = hashlib.sha256(data).hexdigest()
        record = {**self._identity(identity), "sha256": digest}
        primary_blob = within(self.primary, f"payloads/{digest}.pkl.gz")
        backup_blob = within(self.backup, f"payloads/{digest}.pkl.gz")
        for path in (primary_receipt, backup_receipt):
            if io(path).exists() and read(path) != record:
                raise Refused("immutable P3 receipt conflict")
        check()
        publish_bytes(primary_blob, data)
        check()
        if copy_verified(primary_blob, backup_blob) != digest:
            raise Refused("P3 checkpoint copy checksum differs")
        check()
        publish(backup_receipt, record)
        check()
        publish(primary_receipt, record)
        return record

    def reference(
        self, unit: str, identity: dict[str, str | int], *, cold: bool = False
    ) -> dict[str, str]:
        """Check the receipt scope and checksum before returning a trusted payload reference."""
        root = self.backup if cold else self.primary
        record = read(within(root, f"receipts/{unit}.json"))
        if any(record.get(key) != value for key, value in self._identity(identity).items()):
            raise Refused("P3 receipt does not match the requested run and unit identity")
        digest = record["sha256"]
        path = checked(within(root, f"payloads/{digest}.pkl.gz"), digest)
        if not cold:
            other = self.reference(unit, identity, cold=True)
            if other["sha256"] != digest or io(path).samefile(io(Path(other["path"]))):
                raise Refused("P3 checkpoint lacks an independent, matching backup")
        return {"path": str(path), "sha256": digest}

    def recover_primary_commit(
        self, unit: str, identity: dict[str, str | int], check: Callable[[], None]
    ) -> dict[str, Any]:
        """Finish a commit stopped after the verified backup receipt, without recalculation."""
        check()
        reference = self.reference(unit, identity, cold=True)
        digest = reference["sha256"]
        record = {**self._identity(identity), "sha256": digest}
        copy_verified(Path(reference["path"]), within(self.primary, f"payloads/{digest}.pkl.gz"))
        check()
        publish(within(self.primary, f"receipts/{unit}.json"), record)
        return record

    def load(self, unit: str, identity: dict[str, str | int], *, cold: bool = False) -> Any:
        reference = self.reference(unit, identity, cold=cold)
        with gzip.open(io(Path(reference["path"])), "rb") as stream:
            return pickle.load(stream)
