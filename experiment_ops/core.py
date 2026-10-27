"""Immutable receipts and explicit, deadline-bound engineering contexts."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any


class Refused(RuntimeError):
    """Evidence is insufficient to perform or certify an operation."""


def io(path: Path) -> Path:
    value = str(path.absolute())
    if os.name == "nt" and not value.startswith("\\\\?\\"):
        return Path("\\\\?\\UNC\\" + value[2:] if value.startswith("\\\\") else "\\\\?\\" + value)
    return path


def sha(path: Path) -> str:
    with io(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> dict[str, Any]:
    value = json.loads(io(path).read_bytes())
    if not isinstance(value, dict):
        raise Refused(f"JSON object required: {path}")
    return value


def encoded(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def publish(path: Path, value: Any) -> None:
    publish_bytes(path, encoded(value))


def publish_bytes(path: Path, data: bytes) -> None:
    """One immutable name; preserve incomplete temporary files on write failure."""
    path = io(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".pending")
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.link(temporary, path)
    except FileExistsError:
        if path.read_bytes() != data:
            raise Refused(f"immutable content conflict: {path}") from None
    finally:
        temporary.unlink()


def checked(path: Path, fingerprint: str) -> Path:
    if not re.fullmatch(r"[0-9a-fA-F]{64}", fingerprint):
        raise Refused("literal SHA256 required")
    if not io(path).is_file() or sha(path).lower() != fingerprint.lower():
        raise Refused(f"missing/nonregular or SHA mismatch: {path}")
    return path


def within(root: Path, relative: str) -> Path:
    """No traversal, absolute aliases, symlink escapes, or Windows alternate streams."""
    rel = Path(relative)
    if not relative or rel.is_absolute() or ".." in rel.parts or ":" in relative:
        raise Refused(f"unsafe relative path: {relative}")
    result = root / rel
    if not result.resolve().is_relative_to(root.resolve()):
        raise Refused(f"path escapes registered root: {result}")
    return result


def copy_verified(source: Path, target: Path) -> str:
    fingerprint = sha(source)
    source, target = io(source), io(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        checked(target, fingerprint)
    else:
        temporary = target.with_name(target.name + "." + uuid.uuid4().hex + ".copying")
        with source.open("rb") as inp, temporary.open("xb") as out:
            while chunk := inp.read(1024 * 1024):
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        checked(temporary, fingerprint)
        try:
            os.link(temporary, target)
        except FileExistsError:
            checked(target, fingerprint)
        finally:
            temporary.unlink()
    if os.path.samestat(source.stat(), target.stat()):
        raise Refused(f"backup aliases source file: {target}")
    return fingerprint


class Deadline:
    """Wall and monotonic cutoffs: clock rollback never returns a lease."""

    def __init__(self, absolute: float, maximum: float = 900) -> None:
        if not math.isfinite(absolute) or not 0 < maximum <= 900:
            raise Refused("invalid engineering deadline/unit maximum")
        self.absolute = absolute
        self.monotonic_end = time.monotonic() + min(maximum, absolute - time.time())
        self.check()

    def check(self) -> None:
        if time.time() >= self.absolute or time.monotonic() >= self.monotonic_end:
            raise TimeoutError("engineering cutoff reached")


def load(path: Path, fingerprint: str) -> dict[str, Any]:
    checked(path, fingerprint)
    value = read(path)
    if value.get("schema") != 1 or not value.get("operation_id"):
        raise Refused("explicit schema/operation identity required")
    for name in ("repository", "evidence_root", "primary_root", "backup_root"):
        if not Path(value[name]).is_absolute():
            raise Refused(f"absolute {name} required")
    roots = [Path(value[n]).resolve() for n in ("primary_root", "backup_root")]
    if roots[0] == roots[1] or any(a.is_relative_to(b) for a, b in (roots, roots[::-1])):
        raise Refused("independent, non-nested delivery roots required")
    names = ("network_end", "compute_end", "content_end", "writer_end", "observer_end", "hard_end")
    ends = [float(value["window"][n]) for n in names]
    if not all(math.isfinite(t) for t in ends) or ends != sorted(ends):
        raise Refused("ordered absolute cutoffs required")
    return value


def source_inventory(value: dict[str, Any]) -> dict[str, str]:
    result = {}
    for item in value["source_files"]:
        path = Path(item["path"])
        checked(path, item["sha256"])
        result[str(path.resolve())] = sha(path)
    if not result:
        raise Refused("empty frozen source inventory")
    return result
