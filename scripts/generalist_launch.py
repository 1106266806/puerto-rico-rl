"""Prepare one schema-2 plan and await a verifiable scheduled Sol/xhigh trigger."""

# ruff: noqa: E402
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, sha
from experiment_ops.native import controller_lock, register

from scripts import generalist_ops as ops
from scripts.night_recovery import load_plan
from scripts.role_learn_night_plan import inherited_history


def prepare() -> None:
    ops.freeze_check()
    directory = ops.CONTROL / "night01"
    directory.mkdir(exist_ok=False)
    history = inherited_history(
        dict(
            parent=ops.get("control/inherited_history.json"),
            current=ops.get("control/preproduction_history.json"),
        )
    )
    publish(directory / "history.json", history)
    publish(
        directory / "window.json",
        dict(
            window_id=ops.get("control/manifest.json")["window"],
            stop_at=ops.cutoff("08:30"),
            compute_finish_at=ops.cutoff("07:30"),
            repair_end=ops.cutoff("07:00"),
        ),
    )
    protected = dict(ops.get("control/freeze.json")["files"])
    for label in ("manifest", "freeze"):
        pointer = ops.CONTROL / ("authority_" + label + ".json")
        protected[pointer.relative_to(ROOT).as_posix()] = sha(pointer)
    for name in ("history.json", "window.json"):
        path = directory / name
        protected[path.relative_to(ROOT).as_posix()] = sha(path)
    issues = {
        name: dict(
            impact="MAJOR" if name == "conservation_audit" else "ENGINEERING",
            repair_kind="ENGINEERING",
            definition="Inherited issue identity: " + name,
        )
        for name in history["attempts_by_issue"]
    }
    issues["generalist_transport"] = dict(
        impact="ENGINEERING",
        repair_kind="TRANSIENT",
        definition="Proven transport/resource failure without scientific or identity change",
    )
    prefix = [str(ops.PYTHON), "scripts/generalist_night.py"]
    plan = dict(
        schema=2,
        workload="TRAINING",
        phase="PREPRODUCTION",
        night_id="generalist_factorial_20261106_0830_01",
        repository=str(ROOT),
        evidence=(ops.CONTROL / "night01_evidence").relative_to(ROOT).as_posix(),
        branch="codex/next-generation-ai",
        origin="https://github.com/1106266806/puerto-rico-rl.git",
        baseline_commit=ops.git("rev-parse", "HEAD"),
        work_deadline=ops.cutoff("07:30"),
        hard_deadline=ops.cutoff("08:30"),
        command_seconds=200000,
        max_attempts_per_issue=10,
        allow_engineering_revision=True,
        inherited_attempts_by_issue=history["attempts_by_issue"],
        inherited_repair_seconds=history["repair_seconds"],
        inherited_history_file=(directory / "history.json").relative_to(ROOT).as_posix(),
        training_window_file=(directory / "window.json").relative_to(ROOT).as_posix(),
        repair_files=[],
        production_repair_files=[],
        protected_files=protected,
        issues=issues,
        diagnosis_state_roots=[(ops.CONTROL / "resume_views").relative_to(ROOT).as_posix()],
        commands={
            role: prefix + [role] for role in ("task", "repair", "validate", "restore", "diagnose")
        },
        stages=[
            dict(id="qualification", phase="PREPRODUCTION", deadline=ops.cutoff("07:30")),
            dict(id="pipeline", phase="PRODUCTION", deadline=ops.cutoff("07:30")),
        ],
    )
    publish(directory / "plan.json", plan)
    load_plan(directory / "plan.json")
    ops.put(
        "control/night_plan.json",
        dict(path=str(directory / "plan.json"), sha256=sha(directory / "plan.json")),
    )
    ops.put(
        "control/heartbeat.json",
        dict(
            automation_id="11-6-08-30",
            created_at=ops.get("control/manifest.json")["created"],
            manifest_sha256=ops.authority_sha("manifest"),
        ),
    )


def trigger() -> dict[str, Any] | None:
    thread = ops.get("control/manifest.json")["thread"]
    context = None
    event = None
    for path in Path("C:/Users/Lenovo/.codex/sessions").rglob("*" + thread + "*.jsonl"):
        for line in path.open(encoding="utf8"):
            if '"turn_context"' not in line and "<heartbeat>" not in line:
                continue
            row = json.loads(line)
            payload = row.get("payload", {})
            if row.get("type") == "turn_context":
                context = (path, line, row)
            elif row.get("type") == "response_item" and payload.get("role") == "user":
                text = "\n".join(c.get("text", "") for c in payload.get("content", []))
                if "<heartbeat>" in text and "11-6-08-30" in text and context:
                    event = (path, line, row, context)
    if event is None:
        return None
    path, line, row, context = event
    payload = context[2]["payload"]
    if payload.get("model") != "gpt-6.1-sol" or payload.get("effort") != "xhigh":
        raise ValueError("scheduled turn not Sol/xhigh")
    return dict(
        origin="scheduled_heartbeat",
        automation_id="11-6-08-30",
        turn_id=payload["turn_id"],
        context_source=str(path),
        context_record_sha256=hashlib.sha256(context[1].encode()).hexdigest(),
        trigger_record_sha256=hashlib.sha256(line.encode()).hexdigest(),
        manifest_sha256=ops.authority_sha("manifest"),
        at=time.time(),
    )


def run() -> None:
    register(ops.CONTROL / "launcher")
    from scripts.generalist_monitor import run as monitored

    with controller_lock(ops.CONTROL / "launcher"):
        while time.time() < ops.cutoff("07:00"):
            proof = trigger()
            if proof is not None:
                break
            time.sleep(5)
        else:
            raise TimeoutError("first actual scheduled trigger absent before repair cutoff")
        ops.put("control/heartbeat_trigger.json", proof)
        plan = ops.get("control/night_plan.json")
        result = monitored(
            [str(ops.PYTHON), "scripts/role_learn_supervise.py", "run", plan["path"]],
            ops.CONTROL / "launcher_outer",
            ops.cutoff("07:30"),
            ops.cutoff("07:30") - time.time(),
        )
        ops.put("control/launcher_result.json", result)
        if result["exit_code"] != 0:
            raise RuntimeError("night supervision needs attention")


if __name__ == "__main__":
    {"prepare": prepare, "run": run}[sys.argv[1]]()
