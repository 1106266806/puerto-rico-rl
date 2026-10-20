"""Internal filesystem paths; never serialize these into public identities."""

import ntpath
import os
from pathlib import Path


def windows_path(value: str) -> str:
    """Normalize before adding the extended prefix (which disables normalization)."""
    if value.startswith("\\\\?\\"):
        return value
    absolute = ntpath.abspath(value)
    if absolute.startswith("\\\\.\\"):
        raise ValueError("device paths are not session directories")
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute


def io_path(path: Path) -> Path:
    """Use Windows extended paths at IO boundaries, leaving other platforms alone."""
    return Path(windows_path(str(path))) if os.name == "nt" else path
