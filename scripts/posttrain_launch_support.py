"""Isolated pre-dispatch support; never imported by scientific workers."""

from pathlib import Path


def validate_output_parent(path: str) -> None:
    target = Path(path)
    if not target.is_absolute():
        raise ValueError("absolute output parent required")
    target.mkdir(parents=True, exist_ok=True)
