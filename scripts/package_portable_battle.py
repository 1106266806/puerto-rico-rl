"""Build a clean, relocatable Windows archive of the Evolver battle desktop."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

ARCHIVE_NAME = "波多黎各可视对战平台.zip"
ARCHIVE_MANIFEST = "portable/bundle-manifest.json"
CORE = (
    "__init__",
    "actions",
    "catalog",
    "decisions",
    "engine",
    "enums",
    "errors",
    "events",
    "model",
    "replay",
    "scoring",
    "visibility",
)
RL = ("__init__", "action_codec", "env", "observation", "vector_env")
SERVER = (
    "__init__",
    "api",
    "app",
    "battle_allocation",
    "battle_api",
    "battle_display",
    "battle_evolver_assets",
    "battle_evolver_package",
    "battle_evolver_policy",
    "battle_evolver_runtime",
    "battle_evolver_session",
    "battle_evolver_worker",
    "battle_execution",
    "battle_session",
    "battle_storage_form",
    "corrections",
    "frozen_policy",
    "human_api",
    "human_session",
    "isolated_policy_worker",
    "isolated_windows_events",
    "model_registry",
    "session_journal",
    "windows_lpac",
)
SUPPORT = (
    "启动对战平台.cmd",
    "scripts/start_portable_battle.py",
    "scripts/serve_local_battle.py",
    "scripts/provision_battle_evolver_lpac.py",
    "portable/requirements.txt",
)
_DENIED_PARTS = frozenset(
    {
        ".git",
        ".venv",
        "__pycache__",
        "checkpoints",
        "node_modules",
        "runs",
        "site-packages",
        "tensorboard",
        "wandb",
        "storage_requests",
        "create_requests",
        "journal",
        "rejections",
    }
)
_DENIED_SUFFIXES = frozenset(
    {
        ".ckpt",
        ".jsonl",
        ".log",
        ".npy",
        ".npz",
        ".parquet",
        ".pt",
        ".pth",
        ".pyc",
        ".safetensors",
        ".xls",
        ".xlsm",
        ".xlsx",
    }
)


def _safe_name(name: str) -> PurePosixPath:
    if not name or any(c in name for c in "\\:\x00"):
        raise ValueError(f"Invalid archive path: {name!r}")
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or path.as_posix() != name
        or not path.parts
        or any(part in {".", ".."} for part in path.parts)
    ):
        raise ValueError(f"Invalid archive path: {name!r}")
    if (
        set(map(str.lower, path.parts)) & _DENIED_PARTS
        or path.suffix.lower() in _DENIED_SUFFIXES
        or any(part.lower().startswith(".env") for part in path.parts)
    ):
        raise ValueError(f"Disallowed file in release: {name}")
    return path


def _read(root: Path, relative: str) -> bytes:
    path = root
    for part in _safe_name(relative).parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Refusing redirected release source: {path}")
    return path.read_bytes()


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


class _BuiltAssets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        reference = attributes.get("src" if tag == "script" else "href")
        if tag not in {"script", "link"} or not reference:
            return
        if not re.fullmatch(r"/assets/[A-Za-z0-9_-]+\.(?:js|css)", reference):
            raise ValueError(f"Unexpected built frontend dependency: {reference}")
        self.references.add(reference[1:])


def release_files(web_dist: Path, worker_package: Path, python_license: Path) -> dict[str, bytes]:
    """Collect exclusively the named source files and two verified runtime inputs."""
    from puerto_rico.server.battle_evolver_assets import (
        EVOLVER_ASSET_FILES,
        read_verified_evolver_asset,
    )
    from puerto_rico.server.battle_evolver_package import verify_package

    verify_package(worker_package)
    source_files = ["src/puerto_rico/__init__.py", *SUPPORT]
    source_files.extend(
        f"src/puerto_rico/{folder}/{module}.py"
        for folder, modules in (("core", CORE), ("rl", RL), ("server", SERVER))
        for module in modules
    )
    files = {name: _read(ROOT, name) for name in source_files}
    files["README.md"] = _read(ROOT, "docs/portable-battle-release.md")
    files["portable/python/LICENSE.txt"] = python_license.read_bytes()

    html = _read(web_dist, "index.html")
    parser = _BuiltAssets()
    parser.feed(html.decode("utf-8"))
    parser.close()
    if not any(name.endswith(".js") for name in parser.references):
        raise ValueError("Frontend index does not reference the built application")
    files["web/dist/index.html"] = html
    for name in sorted(parser.references):
        files[f"web/dist/{name}"] = _read(web_dist, name)

    for name in EVOLVER_ASSET_FILES:
        files[f"portable/evolver/{name}"] = read_verified_evolver_asset(
            worker_package / "assets", name
        )
    worker_manifest = json.loads(_read(worker_package, "manifest.json"))
    runtime: dict[str, str] = {}
    for name, expected in worker_manifest["files"].items():
        if not name.startswith("runtime/"):
            continue
        path = _safe_name(name)
        if len(path.parts) > 2 and path.parts[1] not in {"DLLs", "Lib"}:
            raise ValueError(f"Unexpected CPython component: {name}")
        if len(path.parts) == 2 and path.suffix.lower() not in {".dll", ".exe"}:
            raise ValueError(f"Unexpected CPython component: {name}")
        content = _read(worker_package, name)
        if _sha(content) != expected.lower():
            raise ValueError(f"CPython file hash mismatch: {name}")
        runtime[name] = _sha(content)
        files[f"portable/python/{name}"] = content
    if "runtime/python.exe" not in runtime:
        raise ValueError("Verified CPython input is incomplete")
    files["portable/python/manifest.json"] = _json({"files": runtime})
    return files


def _validate_zip(path: Path, expected: dict[str, str]) -> None:
    with ZipFile(path) as archive:
        entries = archive.namelist()
        if len(entries) != len(set(map(str.casefold, entries))):
            raise ValueError("Release contains duplicate or Windows-case-colliding entries")
        if set(entries) != set(expected) | {ARCHIVE_MANIFEST}:
            raise ValueError("Release contains missing or unapproved entries")
        for name in entries:
            _safe_name(name)
        inventory = json.loads(archive.read(ARCHIVE_MANIFEST))
        if inventory != {"format": 1, "files": expected}:
            raise ValueError("Archive inventory differs from the build inputs")
        if any(_sha(archive.read(name)) != sha for name, sha in expected.items()):
            raise ValueError("Archive member differs from its allowlisted source")


def build(output: Path, web_dist: Path, worker_package: Path, python_license: Path) -> int:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite an existing release: {output}")
    files = release_files(web_dist, worker_package, python_license)
    expected = {name: _sha(content) for name, content in files.items()}
    files[ARCHIVE_MANIFEST] = _json({"format": 1, "files": expected})
    with NamedTemporaryFile(
        prefix="battle-release-", suffix=".zip", dir=output.parent, delete=False
    ) as handle:
        pending = Path(handle.name)
    try:
        with ZipFile(pending, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for name, content in sorted(files.items()):
                archive.writestr(name, content)
        _validate_zip(pending, expected)
        os.link(pending, output)
    finally:
        pending.unlink(missing_ok=True)
    return len(files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ARCHIVE_NAME)
    parser.add_argument("--web-dist", type=Path, default=ROOT / "web/dist")
    parser.add_argument("--worker-package", type=Path, default=ROOT / "runs/battle_evolver/package")
    parser.add_argument(
        "--python-license", type=Path, default=Path(sys.base_prefix) / "LICENSE.txt"
    )
    args = parser.parse_args()
    output = args.output.absolute()
    count = build(output, args.web_dist, args.worker_package, args.python_license)
    print(f"Verified {count} release files: {output}")


if __name__ == "__main__":
    main()
