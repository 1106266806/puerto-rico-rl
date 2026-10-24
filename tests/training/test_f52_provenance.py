"""Strict source identity, startup refusal and historical spawn coverage regressions."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from scripts.f52_context import WORKSPACE
from scripts.f52_provenance import discover_entries
from validation.source_provenance import (
    MARKER,
    PREFIXES,
    AuthenticatedFinder,
    RawSourceLoader,
    current,
    digest_bytes,
    read_manifest,
)


def minimal_manifest(tmp_path: Path, raw: bytes = b"VALUE = 42\n") -> tuple[dict[str, Any], Path]:
    source = tmp_path / "fixture.py"
    source.write_bytes(raw)
    runtime = WORKSPACE / "validation/source_provenance.py"
    value = dict(
        version=MARKER,
        managed_prefixes=list(PREFIXES),
        current_root=str(WORKSPACE),
        allowed_source_roots=[str(WORKSPACE)],
        native_registration_root=str(tmp_path / "native"),
        bootstrap_runtime=dict(path=str(runtime), sha256=digest_bytes(runtime.read_bytes())),
        modules={
            "scripts": dict(namespace=True, locations=[str(tmp_path)]),
            "scripts.fixture": dict(path=str(source), sha256=digest_bytes(raw), package=False),
        },
    )
    path = tmp_path / "binding.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return value, path


def test_loader_executes_the_authenticated_bytes_without_pyc(tmp_path: Path) -> None:
    value, _ = minimal_manifest(tmp_path)
    module = ModuleType("scripts.fixture")
    loader = RawSourceLoader("scripts.fixture", value["modules"]["scripts.fixture"])
    loader.exec_module(module)
    assert module.VALUE == 42
    assert loader.get_code("scripts.fixture") is not None
    assert not list(tmp_path.glob("*.pyc"))


def test_newline_change_is_still_a_raw_sha_failure(tmp_path: Path) -> None:
    value, _ = minimal_manifest(tmp_path, b"VALUE = 42\r\n")
    Path(value["modules"]["scripts.fixture"]["path"]).write_bytes(b"VALUE = 42\n")
    module = ModuleType("scripts.fixture")
    with pytest.raises(ImportError, match="raw SHA"):
        RawSourceLoader("scripts.fixture", value["modules"]["scripts.fixture"]).exec_module(module)


@pytest.mark.parametrize(
    "mode", ["wrong_sha", "outside_root", "missing_module", "unknown_protocol"]
)
def test_binding_refuses_invalid_identity(tmp_path: Path, mode: str) -> None:
    value, path = minimal_manifest(tmp_path)
    if mode == "wrong_sha":
        with pytest.raises(ValueError, match="manifest raw SHA"):
            read_manifest(path, "0" * 64)
        return
    if mode == "outside_root":
        value["modules"]["scripts.fixture"]["path"] = "C:/not-the-worktree/source.py"
    if mode == "missing_module":
        finder = AuthenticatedFinder(value, "A" * 64)
        with pytest.raises(ModuleNotFoundError, match="unregistered"):
            finder.find_spec("scripts.not_registered")
        return
    if mode == "unknown_protocol":
        value["version"] = "unknown"
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        read_manifest(path, digest_bytes(raw))


@pytest.mark.parametrize(
    "mode", ["wrong_manifest_sha", "missing_sha", "missing_both", "wrong_runtime_sha"]
)
def test_real_python_startup_fails_closed_before_user_code(tmp_path: Path, mode: str) -> None:
    value, path = minimal_manifest(tmp_path)
    if mode == "wrong_runtime_sha":
        value["bootstrap_runtime"]["sha256"] = "0" * 64
        path.write_text(json.dumps(value), encoding="utf-8")
    environment = dict(os.environ)
    environment["VALIDATION_SOURCE_BINDING_MANIFEST"] = str(path)
    environment["VALIDATION_SOURCE_BINDING_SHA256"] = digest_bytes(path.read_bytes())
    if mode == "wrong_manifest_sha":
        environment["VALIDATION_SOURCE_BINDING_SHA256"] = "0" * 64
    if mode == "missing_sha":
        environment.pop("VALIDATION_SOURCE_BINDING_SHA256")
    if mode == "missing_both":
        environment.pop("VALIDATION_SOURCE_BINDING_MANIFEST")
        environment.pop("VALIDATION_SOURCE_BINDING_SHA256")
        environment["F52_SOURCE_ROUTING_REQUIRED"] = "1"
    result = subprocess.run(
        [sys.executable, "-B", "-c", "print('USER_CODE_MUST_NOT_RUN')"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 78
    assert "USER_CODE_MUST_NOT_RUN" not in result.stdout
    assert "SOURCE_BOOTSTRAP_REJECTED" in result.stderr


def test_runtime_source_origin_survives_serialized_sys_path_order() -> None:
    from scripts import train_stage_f20 as old

    expected = current().modules["scripts.train_stage_f20"]
    assert Path(old.__file__).resolve() == Path(expected["path"]).resolve()
    assert digest_bytes(Path(old.__file__).read_bytes()) == expected["sha256"]
    assert str(old.ROOT) == str(Path(expected["path"]).parents[1])
    assert old.formal_source_hashes()["scripts/train_stage_f20.py"] == expected["sha256"]


def test_complete_inventory_includes_old_wave_pools_and_shared_callbacks() -> None:
    value = discover_entries()
    assert value["status"] == "PASS", value["unknown"]
    targets = set(value["targets"])
    assert "scripts.train_stage_f20._segment_child" in targets
    assert "scripts.train_stage_f40._training_worker" in targets
    assert "scripts.analyze_stage_f3._counterfactual_task" in targets
    assert any(row["kind"] == "ProcessPoolExecutor" for row in value["entries"])
    assert not any("benchmark_env.py" in row["path"] for row in value["entries"])


def test_inventory_distinguishes_thread_pools_and_rejects_unknown_targets(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "probe.py").write_text(
        "import multiprocessing as mp\n"
        "from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor\n"
        "def worker(): pass\n"
        "def launch():\n"
        " with ProcessPoolExecutor() as pool:\n"
        "  pool.submit(worker)\n"
        " with ThreadPoolExecutor() as pool:\n"
        "  pool.submit(worker)\n"
        " ctx=mp.get_context('spawn')\n"
        " ctx.Process(target=unknown_target)\n",
        encoding="utf-8",
    )
    value = discover_entries(tmp_path)
    assert len([r for r in value["entries"] if r["kind"] == "ProcessPoolExecutor"]) == 1
    assert value["status"] == "UNKNOWN_ENTRYPOINTS_REFUSED"
    assert len(value["unknown"]) == 1


def test_parent_raw_source_manifest_rejects_unbound_new_checkout(tmp_path: Path) -> None:
    from scripts import train_stage_f20 as old

    old.freeze_source(tmp_path)
    environment = dict(os.environ)
    environment.pop("VALIDATION_SOURCE_BINDING_MANIFEST", None)
    environment.pop("VALIDATION_SOURCE_BINDING_SHA256", None)
    environment.pop("F52_SOURCE_ROUTING_REQUIRED", None)
    environment.pop("F53_SOURCE_ROUTING_REQUIRED", None)
    environment.pop("F54_SOURCE_ROUTING_REQUIRED", None)
    environment["PYTHONPATH"] = os.pathsep.join((str(WORKSPACE / "src"), str(WORKSPACE)))
    script = (
        "import sys; from pathlib import Path; "
        "from scripts.train_stage_f20 import formal_runtime; "
        "formal_runtime(Path(sys.argv[1]),'r0A',524288,210000003,pilot=True)"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(tmp_path)],
        cwd=WORKSPACE,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "F20 executable source identity changed" in result.stderr
    assert not list(tmp_path.rglob("*.pt"))


def test_source_loader_isolated_from_journal_path_fault_patch(
    tmp_path: Path, monkeypatch: Any
) -> None:
    value, _ = minimal_manifest(tmp_path)

    def fail_read_bytes(path: Path) -> bytes:
        raise OSError("journal readback fault")

    monkeypatch.setattr(Path, "read_bytes", fail_read_bytes)
    module = ModuleType("scripts.fixture")
    RawSourceLoader("scripts.fixture", value["modules"]["scripts.fixture"]).exec_module(module)
    assert module.VALUE == 42


def test_actual_f20_wave_preserves_raw_identity_with_new_checkout_first(
    tmp_path: Path, monkeypatch: Any
) -> None:
    from scripts import train_stage_f20 as runner
    from tests.training.test_stage_f20_training import _formal_fixture

    monkeypatch.syspath_prepend(str(WORKSPACE))
    _formal_fixture(tmp_path)
    frozen = json.loads((tmp_path / "source_manifest.json").read_text(encoding="utf-8"))
    result = runner.run_wave(tmp_path, ("r0A",), 524_288, 2048, pilot=True)
    assert result["status"] == "PASS"
    assert result["runs"]["r0A"]["added_samples"] == 2048
    assert runner.read_json(tmp_path / "pilot/r0A/progress.json")["updates"] == 1
    assert frozen["files"] == runner.formal_source_hashes()


def test_legacy_registry_uses_explicit_current_qualification() -> None:
    from scripts import historical_context_fixtures as legacy
    from scripts.f52_context import read
    from scripts.f52_historical_contexts import qualification_engineering

    ENGINEERING = qualification_engineering()

    value = read(ENGINEERING / "historical_context_registry.json")
    legacy.verify_registry(value)
    proof = legacy.preflight_registry()
    assert proof["status"] == "PASS"
    expected = (
        os.environ["VALIDATION_SEED_PROTOCOL"]
        if os.getenv("VALIDATION_SEED_PROTOCOL")
        in {
            "stage_f55_role_state_replay_v1",
            "stage_f55_role_state_replay_v2",
            "stage_f55_role_state_replay_v3",
        }
        else "stage_f54_existing_data_reaudit_v1"
        if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f54_existing_data_reaudit_v1"
        else "stage_f53_ready_barrier_execution_preflight_v1"
        if os.getenv("VALIDATION_SEED_PROTOCOL") == "stage_f53_ready_barrier_execution_preflight_v1"
        else "stage_f52_spawn_provenance_repair_and_reaudit_v1"
    )
    assert proof["qualification_protocol"] == expected
    assert set(proof["contexts"]) == set(legacy.ORIGINS)
    assert legacy.qualification_engineering() == ENGINEERING


def test_authenticated_loader_ignores_valid_stale_pyc_with_matching_timestamp(
    tmp_path: Path,
) -> None:
    import importlib.machinery
    import py_compile

    value, _ = minimal_manifest(tmp_path)
    source = Path(value["modules"]["scripts.fixture"]["path"])
    original = source.read_bytes()
    info = source.stat()
    source.write_bytes(original.replace(b"42", b"99"))
    os.utime(source, ns=(info.st_atime_ns, info.st_mtime_ns))
    py_compile.compile(
        str(source), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
    )
    source.write_bytes(original)
    os.utime(source, ns=(info.st_atime_ns, info.st_mtime_ns))
    ordinary = ModuleType("unbound_fixture")
    importlib.machinery.SourceFileLoader("unbound_fixture", str(source)).exec_module(ordinary)
    assert ordinary.VALUE == 99
    authenticated = ModuleType("scripts.fixture")
    RawSourceLoader("scripts.fixture", value["modules"]["scripts.fixture"]).exec_module(
        authenticated
    )
    assert authenticated.VALUE == 42
