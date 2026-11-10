"""Verify the dedicated Evolver AppContainer package before admission."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from puerto_rico.server.battle_evolver_assets import verify_evolver_assets

PACKAGE_SOURCE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE_SOURCE.parents[1]
DEFAULT_PACKAGE = ROOT / "runs/battle_evolver/package"


def profile_name(package: Path) -> str:
    return "PuertoRico.Evolver." + hashlib.sha256(str(package.resolve()).encode()).hexdigest()[:32]


def package_sources() -> dict[str, Path]:
    server = PACKAGE_SOURCE / "server"
    result = {
        "worker.py": server / "battle_evolver_worker.py",
        "isolated_policy_worker.py": server / "isolated_policy_worker.py",
        "puerto_rico/__init__.py": PACKAGE_SOURCE / "__init__.py",
        "puerto_rico/rl/action_codec.py": PACKAGE_SOURCE / "rl/action_codec.py",
    }
    result.update(
        {f"puerto_rico/core/{path.name}": path for path in (PACKAGE_SOURCE / "core").glob("*.py")}
    )
    result.update(
        {
            f"puerto_rico/server/{name}": server / name
            for name in ("__init__.py", "battle_evolver_assets.py", "battle_evolver_policy.py")
        }
    )
    return result


def file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def inventory(package: Path) -> dict[str, str]:
    result = {}
    for path in package.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Evolver package contains a filesystem link")
        relative = path.relative_to(package)
        if not path.is_file() or relative.parts[0] == "tmp" or relative.parts == ("manifest.json",):
            continue
        if path.stat().st_nlink != 1:
            raise ValueError("Evolver package contains a hardlink")
        result[relative.as_posix()] = file_hash(path)
    return result


def verify_package(package: Path) -> str:
    for path in (package, *package.parents):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Evolver package path redirects to another directory")
    expected = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    profile = profile_name(package)
    if expected.get("profile") != profile or inventory(package) != expected.get("files"):
        raise ValueError("Evolver isolated package inventory or profile differs")
    verify_evolver_assets(package / "assets")
    for relative, source in package_sources().items():
        if file_hash(source) != expected["files"].get(relative):
            raise ValueError(f"Evolver worker source differs: {relative}")
    if (package / "puerto_rico/rl/__init__.py").read_bytes():
        raise ValueError("Evolver worker's RL initializer must be empty")
    return profile
