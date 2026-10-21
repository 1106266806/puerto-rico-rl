"""Run immutable archived fixtures against their actual asset checkout.

All old scripts/core bytes must equal this worktree after Git newline normalization.
The changed server and all new protocol modules remain from this worktree. This
avoids rewriting archived source identities, default paths, or test assertions.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest


@pytest.hookimpl(trylast=True)
def pytest_configure(config: Any) -> None:
    root = Path(__file__).resolve().parents[2]
    directory = Path((root / ".git").read_text(encoding="utf-8").strip().split(": ", 1)[1])
    asset = (
        (directory / (directory / "commondir").read_text(encoding="utf-8").strip()).resolve().parent
    )
    # Establish immutable asset resolution before native helpers import legacy runners.
    # Otherwise their module-level paths would bind to the empty new run directory.
    sys.path[:0] = [str(asset / "src"), str(asset), str(root / "src"), str(root)]
    import scripts

    scripts.__path__ = [str(asset / "scripts"), str(root / "scripts")]
    bindings = {}
    import ast

    from scripts.f51_native import capture_command
    from scripts.f51_protocol import env

    extensions = {}
    for name, expected_count in (("scripts/f42_context.py", 12), ("scripts/train_stage_f40.py", 6)):
        code, baseline, error = capture_command(
            [
                "git",
                "-c",
                "safe.directory=" + str(root),
                "show",
                "277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a:" + name,
            ],
            30,
            env(),
        )
        if code:
            raise AssertionError(f"cannot verify baseline Git blob: {error!r}")
        current = (root / name).read_bytes()

        class RemoveNewContext(ast.NodeTransformer):
            count = 0

            def visit_If(self, node: ast.If) -> Any:
                if any(
                    k in ast.unparse(node.test)
                    for k in (
                        "F46_CONTEXT",
                        "F47_CONTEXT",
                        "F48_CONTEXT",
                        "F49_CONTEXT",
                        "F50_CONTEXT",
                        "F51_CONTEXT",
                    )
                ):
                    self.count += 1
                    return None
                return self.generic_visit(node)

        transform = RemoveNewContext()
        stripped = transform.visit(ast.parse(current.decode("utf-8-sig")))
        if transform.count != expected_count or ast.dump(stripped) != ast.dump(
            ast.parse(baseline.decode("utf-8-sig"))
        ):
            raise AssertionError("F46 extension changed inherited default algorithm")
        original = asset / name
        if original.is_file() and baseline.replace(b"\r\n", b"\n") != original.read_bytes().replace(
            b"\r\n", b"\n"
        ):
            raise AssertionError("archived context source differs from base Git blob")
        extensions[name] = dict(
            base_sha256=hashlib.sha256(baseline).hexdigest().upper(),
            current_sha256=hashlib.sha256(current).hexdigest().upper(),
            explicit_context_branches=transform.count,
            original_asset_present=original.is_file(),
        )
    for folder in ("scripts", "src/puerto_rico"):
        for path in (asset / folder).rglob("*.py"):
            relative = path.relative_to(asset)
            if relative.as_posix().startswith("src/puerto_rico/server/"):
                continue
            candidate = root / relative
            if not candidate.is_file():
                raise AssertionError("archived source absent from worktree")
            old = path.read_bytes()
            new = candidate.read_bytes()
            if relative.as_posix() not in {
                "scripts/f42_context.py",
                "scripts/train_stage_f40.py",
            } and old.replace(b"\r\n", b"\n") != new.replace(b"\r\n", b"\n"):
                raise AssertionError(f"archived algorithm changed: {relative}")
            bindings[str(path)] = hashlib.sha256(old).hexdigest().upper()
    # Spawned historical workers inherit sys.path, including the real asset roots.
    sys.path[:0] = [str(asset / "src"), str(asset), str(root / "src"), str(root)]
    import scripts

    scripts.__path__ = [str(asset / "scripts"), str(root / "scripts")]
    import tests
    import tests.training

    tests.__path__ = [str(root / "tests"), str(asset / "tests")]
    tests.training.__path__ = [str(root / "tests/training"), str(asset / "tests/training")]
    import puerto_rico.server

    puerto_rico.server.__path__ = [str(root / "src/puerto_rico/server")]
    from scripts.f51_context import ENGINEERING

    output = ENGINEERING / "legacy_test_sources.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    value = {
        "status": "VERIFIED_EQUIVALENT_ARCHIVED_SOURCES",
        "sources": bindings,
        "explicit_F46_F48_extensions": extensions,
        "new_server_root": str(root / "src/puerto_rico/server"),
        "new_protocol_root": str(root / "scripts"),
    }
    if output.exists() and json.loads(output.read_text(encoding="utf-8")) != value:
        raise AssertionError("archived test bindings changed")
    if not output.exists():
        with output.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True)


@pytest.fixture(autouse=True)
def archived_working_directory(request: Any, monkeypatch: Any) -> None:
    """Resolve immutable legacy config paths from the actual asset checkout.

    Only archived test items use this directory. Their temporary writes still use
    the dedicated absolute basetemp. New server/protocol tests keep this worktree.
    """
    from scripts.f39_assets import ASSET_ROOT

    if (
        ASSET_ROOT
        / "tests"
        / Path(request.node.path).relative_to(Path(__file__).resolve().parents[2] / "tests")
    ).is_file():
        monkeypatch.chdir(ASSET_ROOT)


@pytest.fixture(autouse=True)
def keep_legacy_unit_context(request: Any, monkeypatch: Any) -> None:
    """Legacy unit fixtures keep their original protocol; F42 tests exercise F42 context."""
    if Path(request.node.path).name.startswith(
        ("test_f47", "test_f48", "test_f49", "test_f50", "test_f51")
    ):
        # multiprocessing serializes sys.path, not the parent's package __path__.
        # New workers must resolve their new protocol modules from this worktree.
        monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    if not Path(request.node.path).name.startswith("test_f51"):
        monkeypatch.delenv("F51_CONTEXT", raising=False)
    if not Path(request.node.path).name.startswith("test_f50"):
        monkeypatch.delenv("F50_CONTEXT", raising=False)
    if not Path(request.node.path).name.startswith("test_f49"):
        monkeypatch.delenv("F49_CONTEXT", raising=False)
    if not Path(request.node.path).name.startswith("test_f48"):
        monkeypatch.delenv("F48_CONTEXT", raising=False)
    if Path(request.node.path).name != "test_f46.py":
        monkeypatch.delenv("F46_CONTEXT", raising=False)
    if not Path(request.node.path).name.startswith("test_f45"):
        monkeypatch.delenv("F45_CONTEXT", raising=False)
    if Path(request.node.path).name != "test_f44.py":
        monkeypatch.delenv("F44_CONTEXT", raising=False)
    if Path(request.node.path).name != "test_f42.py":
        monkeypatch.delenv("F42_CONTEXT", raising=False)


@pytest.fixture(autouse=True)
def register_test_subprocesses(monkeypatch: Any) -> None:
    """Record short-lived pytest Popen children using their held native handle."""
    import os
    import subprocess

    from scripts import training_process_safety as native
    from scripts.f41_maintenance import _process_handle
    from scripts.f51_native import register
    from scripts.training_runtime_safety import ProcessIdentity

    original = subprocess.Popen
    owner = native.identity(os.getpid())
    if owner is None:
        raise RuntimeError("test process identity unavailable")
    register(owner, "qualification_pytest")

    class RegisteredPopen(original):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            ticks = native._ticks(native._kernel(), _process_handle(self))
            if ticks is None:
                self.kill()
                self.wait(timeout=5)
                raise RuntimeError("test child creation time unavailable")
            register(ProcessIdentity(self.pid, ticks), "pytest_external_child", owner)

    monkeypatch.setattr(subprocess, "Popen", RegisteredPopen)
