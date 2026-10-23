"""Authenticated source routing; no parent package path mutation or protocol-global patch."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest


@pytest.hookimpl(trylast=True)
def pytest_configure(config: Any) -> None:
    from scripts.f55_protocol import publish
    from validation.source_provenance import current, verify_loaded

    proof = verify_loaded()
    value = dict(
        status="VERIFIED_RAW_SOURCE_ROUTING",
        manifest_sha256=current().manifest_sha256,
        loaded=proof["modules"],
    )
    evidence = os.environ.get("F41_PYTEST_EVIDENCE")
    if not evidence:
        raise ValueError("qualification evidence path required")
    path = Path(evidence).parent / "source_router_configured.json"
    if not path.exists():
        publish(path, value)


@pytest.fixture(autouse=True)
def archived_working_directory(request: Any, monkeypatch: Any) -> None:
    from scripts.f39_assets import ASSET_ROOT

    root = Path(__file__).resolve().parents[2]
    relative = Path(request.node.path).relative_to(root / "tests")
    if (ASSET_ROOT / "tests" / relative).is_file():
        monkeypatch.chdir(ASSET_ROOT)


@pytest.fixture(autouse=True)
def keep_legacy_unit_context(request: Any, monkeypatch: Any) -> None:
    name = Path(request.node.path).name
    if not name.startswith("test_f55"):
        monkeypatch.delenv("F55_SOURCE_ROUTING_REQUIRED", raising=False)
    for version in range(42, 56):
        if not name.startswith(f"test_f{version}"):
            monkeypatch.delenv(f"F{version}_CONTEXT", raising=False)
            monkeypatch.delenv(f"F{version}_VALIDATION_STAGE", raising=False)


@pytest.fixture(autouse=True)
def isolate_historical_output_contract(request: Any, monkeypatch: Any) -> None:
    """A legacy output-contract unit test must construct its own exact root environment."""
    if (
        getattr(request.node, "originalname", None)
        == "test_archived_worker_output_context_is_explicit"
    ):
        monkeypatch.delenv("F55_TEST_OUTPUT_ROOT", raising=False)
        monkeypatch.delenv("F53_TEST_OUTPUT_ROOT", raising=False)


@pytest.fixture(autouse=True)
def register_test_subprocesses(monkeypatch: Any) -> None:
    from scripts import training_process_safety as native
    from scripts.f41_maintenance import _process_handle
    from scripts.f55_native import register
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
