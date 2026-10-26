"""Verify old byte identities without granting the old controller a new lease."""

from __future__ import annotations

import dataclasses
import importlib
import time
from typing import Any

from f55_posttrain import context as c

_verified = False


def inherited(*, fresh: bool = False) -> dict[str, Any]:
    global _verified
    source = c.read(c.OLD_R / "source_manifest.json")
    if _verified and not fresh:
        return source
    for path, digest in (
        (c.OLD_R / "source_manifest.json", c.CORE),
        (c.OLD_E / "source_binding_manifest.json", c.BINDING),
        (c.OLD_E / "measured_production01/source_manifest.json", c.PREVIOUS_CONTROL),
        (c.OLD_R / "formal_result.json", c.FORMAL),
    ):
        if c.sha(path) != digest:
            raise ValueError("historical authority changed: " + str(path))
    if (len(source["files"]), len(source["artifacts"])) != (764, 154):
        raise ValueError("historical complete inventory count differs")
    for group in ("files", "artifacts"):
        for name, digest in source[group].items():
            if c.sha(c.ROOT / name) != digest:
                raise ValueError("historical dependency changed: " + name)
    from scripts.f55_protocol import runtime_identity

    if source["runtime"] != runtime_identity():
        raise ValueError("historical runtime differs")
    from validation.source_provenance import read_manifest

    read_manifest(c.OLD_E / "source_binding_manifest.json", c.BINDING, verify_files=True)
    previous = c.read(c.OLD_E / "measured_production01/source_manifest.json")
    for group in ("files", "qualifications"):
        for name, digest in previous[group].items():
            if c.sha(c.ROOT / name) != digest:
                raise ValueError("previous control/qualification changed: " + name)
    current = c.read(c.authority_path().parent / "source_binding_manifest.json")
    original = c.read(c.OLD_E / "source_binding_manifest.json")
    for key in (
        "modules",
        "source_files",
        "allowed_source_roots",
        "source_authority_chain",
        "explicit_extensions",
    ):
        # New registered engineering modules are additive; all original choices stay exact.
        if isinstance(original.get(key), dict):
            if any(current[key].get(n) != v for n, v in original[key].items()):
                raise ValueError("inherited source route changed: " + key)
        elif current.get(key) != original.get(key):
            raise ValueError("inherited binding metadata changed: " + key)
    _verified = True
    return source


def scientific_modules() -> dict[str, Any]:
    """Rebind I/O and historical checks, keeping every computation code object exact."""
    evaluation = importlib.import_module("scripts.f55_evaluation")
    training = importlib.import_module("scripts.f55_training")
    data = importlib.import_module("scripts.f55_data")
    independent = importlib.import_module("scripts.f55_independent")
    bound_training = c.clone(training, check_source=inherited)
    bound_eval = c.clone(evaluation, read=c.scientific_read, sha=c.scientific_sha)
    old_import = __import__

    def domain_import(
        name: str, globals: Any = None, locals: Any = None, fromlist: Any = (), level: int = 0
    ) -> Any:
        if level == 0 and name == "scripts.f55_training" and fromlist:
            return bound_training
        if level == 0 and name == "scripts.f55_evaluation" and fromlist:
            return bound_eval
        return old_import(name, globals, locals, fromlist, level)

    builtins_table = dict(vars(importlib.import_module("builtins")))
    builtins_table["__import__"] = domain_import
    bound_data = c.clone(
        data,
        read=c.scientific_read,
        sha=c.scientific_sha,
        publish=c.scientific_publish,
        __builtins__=builtins_table,
    )
    # FunctionType uses the globals' __builtins__ table at construction time.
    # Rebind once again after installing the explicit two-module import map.
    from types import FunctionType

    for name, value in vars(data).items():
        if isinstance(value, FunctionType) and value.__module__ == data.__name__:
            f = FunctionType(
                value.__code__,
                bound_data.__dict__,
                value.__name__,
                value.__defaults__,
                value.__closure__,
            )
            f.__kwdefaults__ = value.__kwdefaults__
            bound_data.__dict__[name] = f
    bound_independent = c.clone(independent, read=c.scientific_read, sha=c.scientific_sha)
    return dict(
        evaluation=bound_eval,
        training=bound_training,
        data=bound_data,
        independent=bound_independent,
    )


def formal_chain(finish: float) -> dict[str, Any]:
    from scripts.f55_context import CONDITIONS
    from scripts.f55_protocol import check
    from scripts.stage_f21 import sha256_json

    inherited()
    training = scientific_modules()["training"]
    formal = c.read(c.OLD_R / "formal_result.json")
    if (formal["status"], formal["samples"], formal["updates"], formal["routes"]) != (
        "PASS",
        1572864,
        768,
        6,
    ):
        raise ValueError("inherited formal totals differ")
    artifacts = {}
    cursors = {}
    for run in CONDITIONS[1:]:
        check(finish)
        identity = training.recovery_identity(c.OLD_R, run, "FORMAL")
        store = training.GenerationStore(c.OLD_R / "formal" / run, identity)
        if store.committed_samples() != 262144:
            raise ValueError("route sample count differs")
        checkpoint = store.committed_checkpoint()
        if checkpoint is None or c.sha(checkpoint) != formal["endpoints"][run]["sha256"]:
            raise ValueError("formal checkpoint differs")
        pointer = c.OLD_R / "formal" / run / "latest.json"
        latest = c.read(pointer)
        if latest["identity_hash"] != sha256_json(dataclasses.asdict(identity)):
            raise ValueError("latest pointer identity differs")
        for key in ("current", "previous"):
            row = latest[key]
            p = c.OLD_R / "formal" / run / row["relative_path"]
            if c.sha(p) != row["sha256"]:
                raise ValueError("full current/previous checkpoint SHA differs")
            artifacts[p.relative_to(c.ROOT).as_posix()] = row["sha256"].lower()
        previous = None
        for count in range(1, 129):
            p = store.receipt_path(count)
            receipt = c.read(p)
            training.validate_update_metrics(receipt["update_metrics"])
            training.validate_clock_shape(receipt, 1792974600.0)
            lease = c.read(c.OLD_E / receipt["issued_lease_record"])
            for key in (
                "model_id",
                "task_id",
                "window_hash",
                "window_id",
                "dispatched_at",
                "deadline_at",
                "lease_clock",
            ):
                if key in lease and lease[key] != receipt[key]:
                    raise ValueError("historical lease/receipt differs: " + key)
            if not (
                receipt["added_samples"] == count * 2048
                and receipt["update_count"] == count
                and receipt["model_id"] == run
                and receipt["previous_receipt_sha256"] == previous
                and receipt["source_hash"] == identity.source_hash
                and receipt["execution_identity_hash"] == sha256_json(dataclasses.asdict(identity))
            ):
                raise ValueError("historical formal transaction chain differs")
            if receipt["update_metrics"]["replay_exposures"] != (8192 if run.endswith("R") else 0):
                raise ValueError("inherited replay exposure differs")
            existing = c.OLD_R / "formal" / run / "checkpoints" / f"update_{count:06d}.pt"
            if existing.exists() and c.sha(existing) != receipt["sha256"]:
                raise ValueError("retained historical checkpoint differs")
            previous = c.sha(p)
            artifacts[p.relative_to(c.ROOT).as_posix()] = previous.lower()
        artifacts[pointer.relative_to(c.ROOT).as_posix()] = c.sha(pointer).lower()
        cursors[run] = dict(
            added_samples=262144,
            updates=128,
            checkpoint_sha256=c.sha(checkpoint).lower(),
            receipt_sha256=str(previous).lower(),
        )
    barriers = {}
    for count in (65536, 131072, 196608, 262144):
        p = c.OLD_R / "formal" / f"barrier_{count:09d}.json"
        row = c.read(p)
        if row.get("status") != "PASS":
            raise ValueError("formal fairness barrier incomplete")
        barriers[str(count)] = dict(sha256=c.sha(p), record=row)
        artifacts[p.relative_to(c.ROOT).as_posix()] = c.sha(p).lower()
    for name in (
        "source_manifest.json",
        "input_manifest.json",
        "seed_manifest.json",
        "bootstrap_draws.npz",
        "frozen_plan.json",
        "manifest.json",
        "implementation_window.json",
        "budget.json",
        "formal_admission.json",
        "formal_result.json",
        "cal_result.json",
        "bank/bank_manifest.json",
    ):
        p = c.OLD_R / name
        artifacts[p.relative_to(c.ROOT).as_posix()] = c.sha(p).lower()
    return dict(
        status="PASS",
        samples=1572864,
        updates=768,
        routes=cursors,
        barriers=barriers,
        artifacts=artifacts,
        at=time.time(),
        historical_deadlines_not_extended=True,
    )
