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
    bindings = {}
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
            if old.replace(b"\r\n", b"\n") != new.replace(b"\r\n", b"\n"):
                raise AssertionError(f"archived algorithm changed: {relative}")
            bindings[str(path)] = hashlib.sha256(old).hexdigest().upper()
    # Spawned historical workers inherit sys.path, including the real asset roots.
    sys.path[:0] = [str(asset / "src"), str(asset), str(root / "src"), str(root)]
    import scripts

    scripts.__path__[:] = [str(asset / "scripts"), str(root / "scripts")]
    import tests
    import tests.training

    tests.__path__[:] = [str(asset / "tests"), str(root / "tests")]
    tests.training.__path__[:] = [str(asset / "tests/training"), str(root / "tests/training")]
    import puerto_rico.server

    puerto_rico.server.__path__[:] = [str(root / "src/puerto_rico/server")]
    from scripts.f45_context import ENGINEERING

    output = ENGINEERING / "legacy_test_sources.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    value = {
        "status": "VERIFIED_EQUIVALENT_ARCHIVED_SOURCES",
        "sources": bindings,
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

    if Path(request.node.path).resolve().is_relative_to(ASSET_ROOT / "tests"):
        monkeypatch.chdir(ASSET_ROOT)


@pytest.fixture(autouse=True)
def keep_legacy_unit_context(request: Any, monkeypatch: Any) -> None:
    """Legacy unit fixtures keep their original protocol; F42 tests exercise F42 context."""
    if not Path(request.node.path).name.startswith("test_f45"):
        monkeypatch.delenv("F45_CONTEXT", raising=False)
    if Path(request.node.path).name != "test_f44.py":
        monkeypatch.delenv("F44_CONTEXT", raising=False)
    if Path(request.node.path).name != "test_f42.py":
        monkeypatch.delenv("F42_CONTEXT", raising=False)
