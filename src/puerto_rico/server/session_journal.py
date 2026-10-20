"""Durable, hash-checked action intents and commits for local human games."""

import hashlib
import json
import math
import os
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

from puerto_rico.server.filesystem import io_path


class SessionConflict(ValueError):
    """A stale or contradictory request must not mutate a human game."""


def json_value(value: Any) -> Any:
    """Copy arrays and enums into strict JSON; never stringify unknown objects."""
    if isinstance(value, Enum):
        return json_value(value.value)
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite session value")
        return value
    if isinstance(value, (tuple, list)):
        return [json_value(item) for item in value]
    if isinstance(value, dict):
        if not all(type(key) is str for key in value):
            raise TypeError("session keys must be strings")
        return {key: json_value(item) for key, item in value.items()}
    if hasattr(value, "tolist"):
        return json_value(value.tolist())
    raise TypeError(f"unsupported session value: {type(value).__name__}")


def canonical(value: Any) -> bytes:
    return json.dumps(
        json_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def read_verified(path: Path) -> dict[str, Any]:
    path = io_path(path)
    envelope = json.loads(path.read_text(encoding="utf-8"))
    if set(envelope) != {"payload", "sha256"} or digest(envelope["payload"]) != envelope["sha256"]:
        raise ValueError("session file integrity failure")
    if not isinstance(envelope["payload"], dict):
        raise ValueError("invalid session payload")
    return dict(envelope["payload"])


def write_once(path: Path, payload: dict[str, Any]) -> None:
    """Publish a complete file without replacing another writer's frozen file."""
    path = io_path(path)
    expected = canonical(payload)
    if path.exists():
        if canonical(read_verified(path)) != expected:
            raise ValueError("immutable session file differs")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    primary: BaseException | None = None
    operation = "temporary_create"
    try:
        with temporary.open("xb") as handle:
            operation = "temporary_write_fsync"
            handle.write(canonical({"payload": payload, "sha256": digest(payload)}))
            handle.flush()
            os.fsync(handle.fileno())
        operation = "temporary_readback"
        if canonical(read_verified(temporary)) != expected:
            raise ValueError("session write readback differs")
        operation = "immutable_publish"
        try:
            os.link(temporary, path)
        except FileExistsError:
            if canonical(read_verified(path)) != expected:
                raise ValueError("session publication conflict") from None
    except BaseException as exc:
        primary = exc
        exc.add_note(f"session journal operation={operation}")
        raise
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError as cleanup:
            if primary is None:
                raise
            primary.add_note(f"temporary cleanup also failed: {type(cleanup).__name__}: {cleanup}")


class SessionJournal:
    """An intent is replayable; only its matching commit advances the cursor."""

    def __init__(self, directory: Path) -> None:
        self.directory = io_path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, sequence: int, kind: str) -> Path:
        return self.directory / f"{sequence:08d}.{kind}.json"

    def prepare(self, record: dict[str, Any]) -> None:
        write_once(self.path(record["sequence"], "intent"), record)

    def commit(self, record: dict[str, Any], result: dict[str, Any]) -> None:
        write_once(
            self.path(record["sequence"], "commit"),
            {"intent_sha256": digest(record), "result": result},
        )

    def sequences(self) -> list[int]:
        allowed = {"intent", "commit"}
        sequences: set[int] = set()
        for path in self.directory.iterdir():
            if path.name.startswith(".") and path.suffix == ".tmp":
                continue  # Unpublished crash evidence never becomes a committed action.
            parts = path.name.split(".")
            if len(parts) != 3 or parts[1] not in allowed or parts[2] != "json":
                raise ValueError("unknown session journal artifact")
            if not parts[0].isdigit() or len(parts[0]) != 8:
                raise ValueError("invalid journal sequence")
            sequences.add(int(parts[0]))
        result = sorted(sequences)
        if result != list(range(len(result))):
            raise ValueError("noncontiguous session journal")
        return result
