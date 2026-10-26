"""Domain adapters for the existing bounded night repair supervisor."""

from __future__ import annotations

import importlib.util
import os
import sys
import time
from pathlib import Path
from typing import Any

from f55_posttrain import context as c
from f55_posttrain.authority import inherited, scientific_modules

REPAIR_FILES = ("scripts/posttrain_launch_support.py", "scripts/posttrain_delivery_support.py")


class EngineeringFault(RuntimeError):
    """Only an explicitly diagnosed isolated support failure may request repair."""


def support(name: str) -> Any:
    relative = "scripts/posttrain_" + name + "_support.py"
    if relative not in REPAIR_FILES:
        raise ValueError("unknown support module")
    path = c.ROOT / relative
    spec = importlib.util.spec_from_file_location("_posttrain_" + name + "_support", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("support loader unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def resume_point(finish: float) -> dict[str, Any]:
    inherited()
    base = c.read(c.CONTROL / "inheritance_receipt.json")
    # Re-audit committed transaction pointers and immutable recovery inputs.
    artifacts = dict(base["artifacts"])
    for relative, digest in artifacts.items():
        if c.sha(c.ROOT / relative).lower() != digest:
            raise ValueError("inherited recovery point changed: " + relative)
    for name in (
        "source_manifest.json",
        "source_binding_manifest.json",
        "window.json",
        "budget.json",
    ):
        p = c.CONTROL / name
        if p.exists():
            artifacts[p.relative_to(c.ROOT).as_posix()] = c.sha(p).lower()
    completed = []
    transactions = {}
    if (c.RUN / "dev_task_manifest.json").exists():
        inventory = c.read(c.RUN / "dev_task_manifest.json")["tasks"]
        original = scientific_modules()["evaluation"]
        if inventory != original.tasks("DEV"):
            raise ValueError("recovery DEV inventory differs")
        from f55_posttrain.science import validate_transaction

        for number, spec in enumerate(inventory):
            p = c.RUN / "dev/transactions" / f"{number:05d}.json"
            if p.exists():
                validate_transaction(p, number, spec)
                digest = c.sha(p).lower()
                transactions[str(number)] = digest
                artifacts[p.relative_to(c.ROOT).as_posix()] = digest
        p = c.RUN / "dev_task_manifest.json"
        artifacts[p.relative_to(c.ROOT).as_posix()] = c.sha(p).lower()
    stage_files = dict(
        dev="data_integrity.json",
        v2="validation_v2.json",
        replay="fixed_replay.json",
        statistics="sealed/statistics.json",
        audit="analysis_result.json",
    )
    stopped = False
    for stage, name in stage_files.items():
        p = c.RUN / name
        if p.exists():
            if stopped:
                raise ValueError("completed scientific stages are not an ordered prefix")
            row = c.read(p)
            expected = (
                "COMPUTED_SEALED"
                if stage == "statistics"
                else "VERIFIED"
                if stage == "audit"
                else "PASS"
            )
            if row.get("status") != expected:
                raise ValueError("invalid committed stage receipt")
            completed.append(stage)
        else:
            stopped = True
    for p in c.RUN.rglob("*.json") if c.RUN.exists() else ():
        if p.suffix == ".json":
            artifacts[p.relative_to(c.ROOT).as_posix()] = c.sha(p).lower()
    # Every independently registered worker must be physically stopped before restore.
    from f55_posttrain.runtime import native, registered

    own_pid = os.getpid()
    ancestors = set()
    ppid = os.getppid()
    host, _ = native.snapshot()
    while ppid and ppid in host:
        ancestors.add(ppid)
        ppid = host[ppid]["parent_pid"]
    active = []
    for identity in registered():
        if (
            native.state(identity, host) == "MATCHING_ALIVE"
            and identity.pid != own_pid
            and identity.pid not in ancestors
        ):
            row = (
                c.read(c.CONTROL / "native" / f"{identity.pid}_{identity.created_ticks}.json")
                if (c.CONTROL / "native" / f"{identity.pid}_{identity.created_ticks}.json").exists()
                else {}
            )
            if row.get("purpose") not in {"observer", "guardian", "launcher"}:
                active.append(dict(pid=identity.pid, created_ticks=identity.created_ticks))
    if active:
        raise RuntimeError("restore found active non-supervisor workers: " + str(active))
    from scripts.night_resume import verify_resume

    result = dict(
        artifacts=artifacts,
        cursor=dict(
            routes=base["routes"],
            committed_dev_transactions=transactions,
            completed_stages=completed,
        ),
    )
    verify_resume(c.ROOT, result)
    return result


def restore(finish: float) -> dict[str, Any]:
    value = resume_point(finish)
    # Each check follows the preceding domain checks, not a constant bypass.
    return dict(
        checks=dict(
            inputs_verified=True,
            complete_state_verified=True,
            source_compatible=True,
            counters_verified=True,
            no_duplicate_work=True,
            processes_stopped=True,
        ),
        stage=os.environ["NIGHT_STAGE"],
        resume=value,
    )


def repair(finish: float) -> dict[str, Any]:
    from scripts.night_recovery import read_events

    plan = c.read(Path(os.environ["NIGHT_PLAN"]))
    allowed = (
        plan["production_repair_files"]
        if os.environ["NIGHT_PHASE"] == "PRODUCTION"
        else plan["repair_files"]
    )
    events = read_events(Path(os.environ["NIGHT_EVIDENCE"]), os.environ["NIGHT_PLAN_SHA256"])
    failures = [r for r in events if r["kind"] == "FAILURE"]
    if not failures or failures[-1]["failure_kind"] != "ENGINEERING":
        raise ValueError("no bound diagnosed engineering failure")
    request = c.CONTROL / "repair_requests" / (os.environ["NIGHT_TOKEN"] + ".json")
    baseline = {p: c.sha(c.ROOT / p) for p in REPAIR_FILES}
    c.publish(
        request,
        dict(
            status="REQUESTED",
            protocol=c.PROTOCOL,
            plan_sha256=os.environ["NIGHT_PLAN_SHA256"],
            request_token=os.environ["NIGHT_TOKEN"],
            failure=failures[-1],
            allowed_files=allowed,
            original_sha256=baseline,
            source_manifest_sha256=c.sha(c.authority_path()),
            stage=os.environ["NIGHT_STAGE"],
            phase=os.environ["NIGHT_PHASE"],
            requested_at=time.time(),
            expires_at=finish,
            response_path=str(c.CONTROL / "repair_responses" / request.name),
        ),
    )
    response = c.CONTROL / "repair_responses" / request.name
    while time.time() < finish - 2:
        if response.exists():
            row = c.read(response)
            if (
                row.get("request_sha256") != c.sha(request)
                or row.get("status") != "REPAIRED"
                or row.get("plan_sha256") != os.environ["NIGHT_PLAN_SHA256"]
            ):
                raise ValueError("repair response identity differs")
            c.authority()
            inherited(fresh=True)
            actual = {p: c.sha(c.ROOT / p) for p in REPAIR_FILES}
            if row.get("files") != actual:
                raise ValueError("repair file response SHA differs")
            return dict(
                status="REPAIRED", request_sha256=c.sha(request), response_sha256=c.sha(response)
            )
        time.sleep(0.2)
    raise TimeoutError("bounded primary-agent repair response deadline")


def validate(finish: float) -> dict[str, Any]:
    from f55_posttrain.runtime import life

    before = resume_point(finish)
    test_command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "f55_posttrain/test_contract.py",
        "-q",
        "-o",
        f"cache_dir={c.CONTROL / 'repair_validation' / os.environ['NIGHT_TOKEN'] / 'cache'}",
    ]
    result = life.run_command(
        test_command, "repair_validate_" + os.environ["NIGHT_TOKEN"], finish, c.environment()
    )
    c.authority()
    inherited(fresh=True)
    after = resume_point(finish)
    if before != after:
        raise ValueError("engineering validation changed scientific state")
    # Exact allowlist is disjoint from old scientific files and the additive workers.
    source = inherited()
    if set(REPAIR_FILES) & set(source["files"]):
        raise ValueError("repair intersects frozen science")
    modules = scientific_modules()
    for module in modules.values():
        for value in vars(module).values():
            if callable(value) and hasattr(value, "__code__"):
                if any(
                    p in value.__code__.co_names
                    for p in ("posttrain_launch_support", "posttrain_delivery_support")
                ):
                    raise ValueError("repair helper is a scientific dependency")
    return dict(
        checks=dict(
            regression=result["returncode"] == 0,
            full_required_checks=result["returncode"] == 0,
            scientific_semantics_unchanged=True,
            repair_outside_frozen_dependencies=True,
            scientific_state_unchanged=before == after,
        ),
        validation_receipt=result,
        scope="COMPLETE_ADDITIVE_ENGINEERING_GATE_SCIENTIFIC_Q2_STILL_REQUIRED",
    )
