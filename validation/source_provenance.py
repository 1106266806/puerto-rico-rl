"""Immutable raw-byte source routing shared by pytest parents and spawned Python workers."""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

LOCATOR = "VALIDATION_SOURCE_BINDING_MANIFEST"
DIGEST = "VALIDATION_SOURCE_BINDING_SHA256"
MARKER = "f52_authenticated_source_router_v1"
PREFIXES = ("scripts", "puerto_rico", "tests", "validation")


def raw_file(path: Path) -> bytes:
    with open(path, "rb") as stream:
        return stream.read()


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def read_manifest(path: Path, expected: str, *, verify_files: bool = False) -> dict[str, Any]:
    raw = raw_file(path)
    if len(expected) != 64 or digest_bytes(raw) != expected:
        raise ValueError("source binding manifest raw SHA differs")
    value = json.loads(raw)
    if value.get("version") != MARKER or set(value.get("managed_prefixes", [])) != set(PREFIXES):
        raise ValueError("unknown source binding protocol")
    roots = [Path(p).resolve() for p in value["allowed_source_roots"]]
    if not roots or len(roots) != len(set(roots)):
        raise ValueError("invalid source root inventory")
    modules = value["modules"]
    if not isinstance(modules, dict) or not modules:
        raise ValueError("empty source module inventory")
    for name, row in modules.items():
        if not any(name == p or name.startswith(p + ".") for p in PREFIXES):
            raise ValueError(f"unmanaged module binding: {name}")
        if "path" not in row:
            if row.get("namespace") is not True or not row.get("locations"):
                raise ValueError(f"invalid namespace binding: {name}")
            paths = [Path(p).resolve() for p in row["locations"]]
        else:
            paths = [Path(row["path"]).resolve()]
            if len(row.get("sha256", "")) != 64:
                raise ValueError(f"invalid module SHA: {name}")
            if verify_files and digest_bytes(paths[0].read_bytes()) != row["sha256"]:
                raise ValueError(f"source.{name}: raw SHA differs")
        if any(not any(p.is_relative_to(root) for root in roots) for p in paths):
            raise ValueError(f"source origin escapes allowed roots: {name}")
    if verify_files:
        for filename, expected_sha in value.get("source_authority_chain", {}).items():
            if digest_bytes(raw_file(Path(filename))) != expected_sha:
                raise ValueError(f"source authority raw SHA differs: {filename}")
    return dict(value)


class RawSourceLoader(importlib.abc.Loader):
    def __init__(self, fullname: str, row: dict[str, Any]) -> None:
        self.fullname = fullname
        self.row = row

    def create_module(self, spec: Any) -> ModuleType | None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        path = Path(self.row["path"])
        raw = raw_file(path)
        if digest_bytes(raw) != self.row["sha256"]:
            raise ImportError(f"source.{self.fullname}: raw SHA differs")
        # Compile the very bytes that were authenticated, never a cached pyc.
        module.__file__ = str(path)
        if self.row.get("package"):
            module.__path__ = [str(path.parent)]
        code = compile(raw, str(path), "exec", dont_inherit=True)
        exec(code, module.__dict__)

    def get_code(self, fullname: str) -> Any:
        filename = self.get_filename(fullname)
        raw = raw_file(Path(filename))
        if digest_bytes(raw) != self.row["sha256"]:
            raise ImportError(f"source.{fullname}: raw SHA differs")
        return compile(raw, filename, "exec", dont_inherit=True)

    def get_source(self, fullname: str) -> str:
        raw = raw_file(Path(self.get_filename(fullname)))
        if digest_bytes(raw) != self.row["sha256"]:
            raise ImportError(f"source.{fullname}: raw SHA differs")
        return raw.decode("utf-8-sig")

    def get_filename(self, fullname: str) -> str:
        if fullname != self.fullname:
            raise ImportError("source loader module identity differs")
        return str(self.row["path"])


class AuthenticatedFinder(importlib.abc.MetaPathFinder):
    marker = MARKER

    def __init__(self, manifest: dict[str, Any], manifest_sha256: str) -> None:
        self.manifest = manifest
        self.manifest_sha256 = manifest_sha256
        self.modules = manifest["modules"]

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if not any(fullname == p or fullname.startswith(p + ".") for p in PREFIXES):
            return None
        row = self.modules.get(fullname)
        if row is None:
            raise ModuleNotFoundError(f"unregistered project source: {fullname}")
        if row.get("namespace"):
            spec = importlib.machinery.ModuleSpec(fullname, loader=None, is_package=True)
            spec.submodule_search_locations = list(row["locations"])
            return spec
        loader = RawSourceLoader(fullname, row)
        loaded_spec = importlib.util.spec_from_loader(
            fullname, loader, origin=row["path"], is_package=bool(row.get("package"))
        )
        if loaded_spec is None:
            raise ImportError(f"cannot create authenticated module spec: {fullname}")
        loaded_spec.has_location = True
        if row.get("package"):
            loaded_spec.submodule_search_locations = [str(Path(row["path"]).parent)]
        return loaded_spec


def current() -> Any:
    found = [f for f in sys.meta_path if getattr(f, "marker", None) == MARKER]
    if len(found) != 1:
        raise RuntimeError("exactly one authenticated source router required")
    return found[0]


def verify_loaded() -> dict[str, Any]:
    finder = current()
    checked = {}
    for name, module in list(sys.modules.items()):
        if module is None or not any(name == p or name.startswith(p + ".") for p in PREFIXES):
            continue
        row = finder.modules.get(name)
        if row is None:
            raise RuntimeError(f"loaded project module is unregistered: {name}")
        if row.get("namespace"):
            continue
        filename = getattr(module, "__file__", None)
        if filename is None or Path(filename).resolve() != Path(row["path"]).resolve():
            raise RuntimeError(f"loaded source origin differs: {name}: {filename!r}")
        if digest_bytes(Path(filename).read_bytes()) != row["sha256"]:
            raise RuntimeError(f"loaded source raw SHA differs: {name}")
        checked[name] = dict(path=filename, sha256=row["sha256"])
    return dict(status="PASS", manifest_sha256=finder.manifest_sha256, modules=checked)


def install(path: Path, expected: str) -> Any:
    value = read_manifest(path, expected)
    existing = [f for f in sys.meta_path if getattr(f, "marker", None) == MARKER]
    if existing:
        if len(existing) != 1 or getattr(existing[0], "manifest_sha256", None) != expected:
            raise RuntimeError("conflicting source router")
        return existing[0]
    finder = AuthenticatedFinder(value, expected)
    sys.meta_path.insert(0, finder)
    try:
        verify_loaded()
    except BaseException:
        sys.meta_path.remove(finder)
        raise
    return finder


def bootstrap_register(value: dict[str, Any]) -> None:
    """Record a fresh Python worker before any project module can execute."""
    import ctypes
    import time
    from ctypes import wintypes

    if os.name != "nt":
        raise RuntimeError("F52 native bootstrap requires Windows")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    times = [wintypes.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(kernel.GetCurrentProcess(), *(ctypes.byref(v) for v in times)):
        raise ctypes.WinError(ctypes.get_last_error())
    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    directory = Path(value["native_registration_root"])
    current_root = Path(value["current_root"]).resolve()
    if not directory.resolve().is_relative_to(current_root):
        raise ValueError("bootstrap registration outside new worktree")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{os.getpid()}_{ticks}.json"
    row = dict(
        pid=os.getpid(),
        created_ticks=ticks,
        purpose="source_authenticated_python_bootstrap",
        source_manifest_sha256=os.environ[DIGEST],
        registered_at=time.time(),
    )
    publish_registration(target, row)


def publish_registration(target: Path, row: dict[str, Any]) -> None:
    """Publish complete native authority exclusively; interrupted temps remain evidence."""
    import time

    data = json.dumps(row, ensure_ascii=True, sort_keys=True, allow_nan=False).encode("utf-8")
    if type(row.get("pid")) is not int or type(row.get("created_ticks")) is not int:
        raise ValueError("native identity requires integer PID and creation ticks")
    if row["pid"] <= 0 or row["created_ticks"] <= 0:
        raise ValueError("invalid native identity")
    digest = row.get("source_manifest_sha256")
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdefABCDEF" for c in digest)
    ):
        raise ValueError("invalid registration source SHA")
    if not isinstance(row.get("purpose"), str) or not row["purpose"]:
        raise ValueError("invalid registration purpose")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + f".{os.getpid()}.{time.time_ns()}.pending")
    with temporary.open("xb") as stream:
        if stream.write(data) != len(data):
            raise OSError("incomplete registration write")
        stream.flush()
        os.fsync(stream.fileno())
    if temporary.read_bytes() != data:
        raise OSError("registration readback differs")
    try:
        os.link(temporary, target)
    except FileExistsError:
        saved = json.loads(target.read_bytes())
        keys = ("pid", "created_ticks", "source_manifest_sha256", "purpose")
        if any(
            type(saved.get(k)) is not type(row.get(k)) or saved.get(k) != row.get(k) for k in keys
        ):
            raise RuntimeError("bootstrap native identity/source collision") from None
    if json.loads(target.read_bytes()) != row and any(
        json.loads(target.read_bytes()).get(k) != row.get(k)
        for k in ("pid", "created_ticks", "source_manifest_sha256", "purpose")
    ):
        raise RuntimeError("registration final authority differs")
    temporary.unlink()
