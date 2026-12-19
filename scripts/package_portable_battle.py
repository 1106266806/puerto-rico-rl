"""Build a clean offline Windows archive of the Evolver battle desktop."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import sysconfig
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

ARCHIVE_NAME = "波多黎各可视对战平台离线版.zip"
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
    "battle_match_report",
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
        ".whl",
        ".xls",
        ".xlsm",
        ".xlsx",
    }
)
_PYTHON_ROOT_FILES = frozenset(
    {"python.exe", "python3.dll", "python314.dll", "vcruntime140.dll", "vcruntime140_1.dll"}
)
_OMIT_PYTHON_LIB = frozenset(
    {"ensurepip", "idlelib", "site-packages", "test", "tkinter", "turtledemo", "venv"}
)


def _relative_name(name: str) -> PurePosixPath:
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
    return path


def _safe_name(name: str) -> PurePosixPath:
    path = _relative_name(name)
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


def _runtime_component(path: PurePosixPath) -> bool:
    """Select only interpreter binaries, native modules and standard library source."""
    if len(path.parts) == 1:
        return path.name in _PYTHON_ROOT_FILES
    if path.parts[0] == "Lib":
        return path.parts[1] not in _OMIT_PYTHON_LIB and path.suffix == ".py"
    return (
        path.parts[0] == "DLLs"
        and len(path.parts) == 2
        and path.suffix in {".dll", ".pyd"}
        and not path.name.startswith(("_test", "_ctypes_test", "_tkinter", "tcl", "tk"))
    )


def _pinned_dependencies() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in _read(ROOT, "portable/requirements.txt").decode("ascii").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([a-z0-9-]+)==([0-9.]+)", line)
        if match is None or match[1] in pins:
            raise ValueError(f"Expected one exact dependency version: {line}")
        pins[match[1]] = match[2]
    if not pins:
        raise ValueError("No offline dependencies were pinned")
    return pins


def _wheel_identity(wheel: Path) -> tuple[str, str]:
    fields = wheel.stem.split("-")
    if len(fields) not in {5, 6}:
        raise ValueError(f"Invalid wheel filename: {wheel.name}")
    distribution, version = fields[:2]
    python, abi, platform = fields[-3:]
    pure = python in {"py3", "py2.py3"} and abi == "none" and platform == "any"
    native = (python, abi, platform) == ("cp314", "cp314", "win_amd64")
    if not (pure or native):
        raise ValueError(f"Wheel is incompatible with the bundled x64 Python 3.14: {wheel.name}")
    return distribution.replace("_", "-").lower(), version


def _dependency_files(wheel_dir: Path) -> dict[str, bytes]:
    if wheel_dir.is_symlink() or wheel_dir.is_junction():
        raise ValueError(f"Refusing redirected wheel directory: {wheel_dir}")
    pins = _pinned_dependencies()
    wheels: dict[str, Path] = {}
    for wheel in sorted(wheel_dir.glob("*.whl")):
        if not wheel.is_file() or wheel.is_symlink() or wheel.is_junction():
            raise ValueError(f"Refusing redirected wheel: {wheel}")
        distribution, version = _wheel_identity(wheel)
        if pins.get(distribution) != version or distribution in wheels:
            raise ValueError(f"Wheel is unpinned or duplicated: {wheel.name}")
        wheels[distribution] = wheel
    if pins.keys() != wheels.keys():
        raise ValueError(
            f"Pinned wheels are missing: {', '.join(sorted(pins.keys() - wheels.keys()))}"
        )

    dependencies: dict[str, bytes] = {}
    for distribution, wheel in wheels.items():
        package = distribution.replace("-", "_")
        version = pins[distribution]
        dist_info = f"{package}-{version}.dist-info"
        allowed_roots = {package, f"{package}.py", f"{package}.libs", dist_info}
        with ZipFile(wheel) as archive:
            entries = archive.namelist()
            if len(entries) != len(set(map(str.casefold, entries))):
                raise ValueError(f"Wheel has duplicate members: {wheel.name}")
            metadata = BytesParser().parsebytes(archive.read(f"{dist_info}/METADATA"))
            name = re.sub(r"[-_.]+", "-", metadata["Name"]).lower()
            if name != distribution or metadata["Version"] != version:
                raise ValueError(f"Wheel metadata disagrees with pinned version: {wheel.name}")
            for entry in archive.infolist():
                path = _relative_name(entry.filename.rstrip("/"))
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if mode not in {0, stat.S_IFREG, stat.S_IFDIR}:
                    raise ValueError(f"Wheel contains a redirected member: {entry.filename}")
                if entry.is_dir() or "tests" in path.parts or "__pycache__" in path.parts:
                    continue
                if path.parts[0] not in allowed_roots:
                    raise ValueError(f"Unexpected payload in {wheel.name}: {entry.filename}")
                target = f"portable/host/deps/{path.as_posix()}"
                _safe_name(target)
                if target in dependencies:
                    raise ValueError(f"Multiple wheels provide {target}")
                dependencies[target] = archive.read(entry)
    return dependencies


class _BuiltAssets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        reference = attributes.get("src" if tag == "script" else "href")
        if tag not in {"script", "link"} or not reference:
            return
        tabletop_image = (
            tag == "link"
            and attributes.get("rel") == "preload"
            and attributes.get("as") == "image"
            and re.fullmatch(
                r"/assets/table-(?:4395|7b81|9658|quarry)-[A-Za-z0-9_-]+\.jpg", reference
            )
        )
        if not tabletop_image and not re.fullmatch(
            r"/assets/[A-Za-z0-9_-]+\.(?:js|css)", reference
        ):
            raise ValueError(f"Unexpected built frontend dependency: {reference}")
        self.references.add(reference[1:])


def release_files(
    web_dist: Path, worker_package: Path, python_license: Path, wheel_dir: Path
) -> dict[str, bytes]:
    """Collect exclusively the named source files and offline runtime inputs."""
    from puerto_rico.server.battle_evolver_assets import (
        EVOLVER_ASSET_FILES,
        read_verified_evolver_asset,
    )
    from puerto_rico.server.battle_evolver_package import verify_package

    if sys.implementation.cache_tag != "cpython-314" or sysconfig.get_platform() != "win-amd64":
        raise ValueError("Build the offline bundle with Windows x64 CPython 3.14")
    host_python = Path(sys.base_prefix)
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
        relative = name.removeprefix("runtime/")
        if not _runtime_component(_relative_name(relative)):
            continue
        content = _read(worker_package, name)
        if _sha(content) != expected.lower():
            raise ValueError(f"CPython file hash mismatch: {name}")
        runtime[name] = _sha(content)
        files[f"portable/python/{name}"] = content
        files[f"portable/host/{relative}"] = _read(host_python, relative)
    if not all(f"runtime/{name}" in runtime for name in _PYTHON_ROOT_FILES):
        raise ValueError("Verified CPython input is incomplete")
    host_events = files["portable/host/Lib/asyncio/windows_events.py"]
    if host_events == files["portable/python/runtime/Lib/asyncio/windows_events.py"]:
        raise ValueError("The web host needs an unmodified CPython Windows event loop")
    files["portable/python/manifest.json"] = _json({"files": runtime})
    files["portable/host/python314._pth"] = b"Lib\nDLLs\ndeps\n"
    files.update(_dependency_files(wheel_dir))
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


def build(
    output: Path, web_dist: Path, worker_package: Path, python_license: Path, wheel_dir: Path
) -> int:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite an existing release: {output}")
    files = release_files(web_dist, worker_package, python_license, wheel_dir)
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
    parser.add_argument("--wheel-dir", type=Path, required=True, help="Directory of pinned wheels")
    parser.add_argument(
        "--python-license", type=Path, default=Path(sys.base_prefix) / "LICENSE.txt"
    )
    args = parser.parse_args()
    output = args.output.absolute()
    count = build(output, args.web_dist, args.worker_package, args.python_license, args.wheel_dir)
    print(f"Verified {count} release files: {output}")


if __name__ == "__main__":
    main()
