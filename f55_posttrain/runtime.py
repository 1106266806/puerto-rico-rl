"""Qualified held-handle lifecycle with new-window-only writers and full union proof."""

from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path
from typing import Any

from f55_continuation import entry as accepted_life
from scripts import f55_native as accepted_native
from scripts import training_process_safety as nt
from scripts.f55_context import fs_path
from scripts.training_runtime_safety import ProcessIdentity

from f55_posttrain import context as c


def evidence_files() -> list[Path]:
    roots = (
        c.ROOT / "runs",
        c.ROOT.parents[1] / "f55s-lease-recovery" / c.ROOT.name / "runs",
        c.ROOT.parents[1] / "f55s-night-preparation" / c.ROOT.name / "runs",
    )
    paths = []

    def fail(error: OSError) -> None:
        raise RuntimeError("native union enumeration unavailable") from error

    for root in roots:
        if not root.is_dir():
            raise RuntimeError("required native scope missing: " + str(root))
        for folder, _dirs, names in os.walk(fs_path(root), onerror=fail):
            for name in names:
                if name.endswith(".json") or name.endswith(".lock"):
                    paths.append(Path(folder) / name)
    return paths


def register(identity: ProcessIdentity, purpose: str, owner: ProcessIdentity | None = None) -> None:
    if (
        type(identity.pid) is not int
        or type(identity.created_ticks) is not int
        or identity.pid <= 0
        or identity.created_ticks <= 0
    ):
        raise ValueError("exact native identity required")
    if owner and identity.created_ticks < owner.created_ticks:
        raise ValueError("native child predates owner")
    path = c.CONTROL / "native" / f"{identity.pid}_{identity.created_ticks}.json"
    if path.exists():
        row = c.read(path)
        if (row["pid"], row["created_ticks"]) != (identity.pid, identity.created_ticks):
            raise ValueError("registration identity collision")
        return
    c.publish(
        path,
        dict(
            pid=identity.pid,
            created_ticks=identity.created_ticks,
            purpose=purpose,
            owner_pid=owner.pid if owner else None,
            owner_ticks=owner.created_ticks if owner else None,
            at=time.time(),
        ),
    )


def register_own(purpose: str) -> ProcessIdentity:
    identity = nt.identity(os.getpid())
    if identity is None:
        raise RuntimeError("native own identity missing")
    register(identity, purpose)
    return identity


def registered() -> set[ProcessIdentity]:
    result = set()
    for path in evidence_files():
        if path.suffix != ".json" or (
            path.parent.name not in {"native", "processes", "launches", "watchdogs"}
            and path.name
            not in {
                "launch.json",
                "driver_native.json",
                "observer_native.json",
                "guardian_native.json",
                "launch_claim.json",
                "root_job_binding.json",
            }
        ):
            continue
        row = c.read(path)
        for pid_key, ticks_key in (
            ("pid", "created_ticks"),
            ("owner_pid", "owner_ticks"),
            ("driver_pid", "driver_ticks"),
            ("observer_pid", "observer_ticks"),
        ):
            if row.get(pid_key) and row.get(ticks_key):
                if type(row[pid_key]) is not int or type(row[ticks_key]) is not int:
                    raise ValueError("native identity lost integer precision")
                result.add(ProcessIdentity(row[pid_key], row[ticks_key]))
    return result


native = c.clone(
    accepted_native,
    ENGINEERING=c.CONTROL,
    RUN_ROOT=c.RUN,
    publish=c.publish,
    register=register,
    evidence_files=evidence_files,
    registered=registered,
)


def clear(allowed: set[ProcessIdentity] | None = None) -> dict[str, Any]:
    population = registered()
    proof = native.exit_population(population, allowed)
    proof["legacy_proofs"] = native.legacy_exit_proof(population, allowed or set())
    if registered() != population:
        raise RuntimeError("native union changed during proof")
    locks = [str(p) for p in evidence_files() if p.name == "controller.lock"]
    if locks:
        raise RuntimeError("controller locks remain: " + str(locks))
    proof["lock_proofs"] = lock_proof()
    proof.update(
        scope="OLD_F55S_NIGHTPREP_MIGRATION_POSTTRAIN_FULL_UNION",
        exclusions=[],
        unknown=[],
        requires_external_observer_and_last_writer_exit=True,
    )
    return dict(proof)


def lock_proof() -> list[dict[str, Any]]:
    from ctypes import wintypes as w

    kernel = nt._kernel()
    kernel.CreateFileW.argtypes = (
        w.LPCWSTR,
        w.DWORD,
        w.DWORD,
        w.LPVOID,
        w.DWORD,
        w.DWORD,
        w.HANDLE,
    )
    kernel.CreateFileW.restype = w.HANDLE
    rows = []
    for path in evidence_files():
        if path.suffix != ".lock":
            continue
        before = c.sha(path)
        handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise RuntimeError("lock cannot be independently opened exclusively: " + str(path))
        kernel.CloseHandle(handle)
        if c.sha(path) != before:
            raise RuntimeError("lock bytes changed during native proof")
        rows.append(dict(path=str(path), sha256=before, exclusive_open=True, unchanged=True))
    return rows


def reap_development_locks(scope: Path | None = None) -> list[dict[str, Any]]:
    """Preserve and reap only authenticated dead fixtures, never old experiment locks."""
    from ctypes import wintypes as w

    base = (c.CONTROL / "development").resolve()
    scope = (scope or base).resolve()
    if not scope.is_relative_to(base):
        raise ValueError("fixture reaper cannot enter an old or foreign scope")
    result = []
    kernel = nt._kernel()
    kernel.CreateFileW.argtypes = (
        w.LPCWSTR,
        w.DWORD,
        w.DWORD,
        w.LPVOID,
        w.DWORD,
        w.DWORD,
        w.HANDLE,
    )
    kernel.CreateFileW.restype = w.HANDLE
    for path in scope.rglob("controller.lock"):
        if not path.resolve().is_relative_to(base) or path.is_symlink():
            raise ValueError("unsafe fixture lock path")
        case = path.parent
        fixture = c.read(case / "source_manifest.json")
        if (
            fixture.get("rehearsal") is not True
            or Path(fixture["rehearsal_config"]["path"]).resolve() != case.resolve()
        ):
            raise ValueError("unowned controller lock; preserve it")
        original = path.read_bytes()
        lock = c.read(path)
        driver = c.read(case / "driver_native.json")
        binding = c.read(case / "root_job_binding.json")
        identity = (lock.get("pid"), lock.get("created_ticks"))
        if (
            identity != (driver["pid"], driver["created_ticks"])
            or identity != (binding["driver_pid"], binding["driver_ticks"])
            or binding.get("kill_on_close") is not True
        ):
            raise ValueError("fixture lock ownership is unknown")
        population = {
            ProcessIdentity(row["pid"], row["created_ticks"])
            for p in (case / "native").glob("*.json")
            for row in [c.read(p)]
        }
        if ProcessIdentity(*identity) not in population:
            raise ValueError("fixture lock owner was not registered")
        proof = native.exit_population(population)
        handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise RuntimeError("fixture controller lock is still held")
        kernel.CloseHandle(handle)
        if path.read_bytes() != original:
            raise RuntimeError("fixture lock changed during exit verification")
        receipt = c.CONTROL / "reaped_fixture_locks" / f"{time.time_ns()}.json"
        c.publish(
            receipt,
            dict(
                original_path=str(path),
                original_bytes_hex=original.hex(),
                owner=lock,
                fixture_manifest_sha256=c.sha(case / "source_manifest.json"),
                native_exit_proof=proof,
                exclusive_open=True,
                at=time.time(),
            ),
        )
        path.unlink()
        result.append(dict(receipt=str(receipt), sha256=c.sha(receipt)))
    return result


def command(mode: str, *args: str) -> list[str]:
    value = c.authority()
    path = c.authority_path()
    bootstrap = c.ROOT / "f55_posttrain/bootstrap.py"
    if c.sha(bootstrap) != value["files"]["f55_posttrain/bootstrap.py"]:
        raise ValueError("bootstrap changed before dispatch")
    return [
        sys.executable,
        "-B",
        str(bootstrap),
        str(path),
        os.environ["F55_POSTTRAIN_SHA256"],
        mode,
        *args,
    ]


life = c.clone(
    accepted_life,
    ENGINEERING=c.CONTROL,
    RUN_ROOT=c.RUN,
    COMPUTE_END=c.COMPUTE_END,
    DELIVERY_END=c.DELIVERY_END,
    WRITER_END=c.WRITER_END,
    OBSERVER_END=c.OBSERVER_END,
    DEADLINE=c.HARD_END,
    DEVELOPMENT_END=c.COMPUTE_END,
    _FIXTURE=None,
    register=register,
    publish=c.publish,
    read=c.read,
    sha=c.sha,
    env=c.environment,
    command=command,
    phase_deadline=lambda stage, fixed: fixed,
    clear=clear,
    registered=registered,
    global_clear=clear,
    global_register=register,
)
# Imported native functions with writer globals must also use the new namespace.
life.run_command.__globals__.update(register=register, registered=registered)


def configure_fixture(path: Path, seconds: float) -> None:
    if (
        not path.resolve().is_relative_to((c.CONTROL / "development").resolve())
        or not 1 <= seconds <= 15
    ):
        raise ValueError("fixture scope/duration differs")
    began = time.time()
    life.__dict__.update(
        ENGINEERING=path,
        RUN_ROOT=path,
        COMPUTE_END=began + 10 + seconds,
        DELIVERY_END=began + 10 + seconds + 12,
        WRITER_END=began + 10 + seconds + 20,
        OBSERVER_END=began + 10 + seconds + 28,
        DEVELOPMENT_END=began + 60,
        _FIXTURE=str(path),
        seconds=seconds,
    )


def fixture_setup(value: dict[str, Any]) -> None:
    config = value["rehearsal_config"]
    path = Path(config["path"])
    configure_fixture(path, float(config["seconds"]))
    path.mkdir(parents=True, exist_ok=True)

    def fixture_register(
        identity: ProcessIdentity, purpose: str, owner: ProcessIdentity | None = None
    ) -> None:
        register(identity, "fixture/" + purpose, owner)
        target = path / "native" / f"{identity.pid}_{identity.created_ticks}.json"
        if not target.exists():
            c.publish(
                target,
                dict(pid=identity.pid, created_ticks=identity.created_ticks, purpose=purpose),
            )

    def fixture_population() -> set[ProcessIdentity]:
        return {
            ProcessIdentity(row["pid"], row["created_ticks"])
            for p in (path / "native").glob("*.json")
            for row in [c.read(p)]
        }

    def fixture_clear(allowed: set[ProcessIdentity] | None = None) -> dict[str, Any]:
        return dict(native.exit_population(fixture_population(), allowed))

    def fixture_report(error: str | None = None) -> dict[str, Any]:
        row = dict(
            status="ENGINEERING_CONTENT_DELIVERED",
            scientific_samples=0,
            error=error,
            safe_to_sleep=False,
        )
        c.publish(path / "report_receipt.json", row)
        return row

    def fixture_postcheck() -> dict[str, Any]:
        c.read(path / "report_receipt.json")
        row = dict(status="ENGINEERING_CONTENT_VERIFIED", safe_to_sleep=False)
        c.publish(path / "delivery_postcheck.json", row)
        return row

    life.__dict__.update(
        register=fixture_register,
        clear=fixture_clear,
        registered=fixture_population,
        report=fixture_report,
        postcheck=fixture_postcheck,
    )
    os.environ["F55_CONT_CASE"] = config["case"]
