"""Generate a new immutable schema-2 plan; retain cumulative issue identities."""

# ruff: noqa: E402
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import publish, sha

from scripts import role_learn_ops as ops
from scripts.night_recovery import load_plan


def inherited_history(value: Any) -> Any:
    counts: dict[str, int] = {}
    times = []
    duration_unknown = False

    def visit(node: Any) -> None:
        nonlocal duration_unknown
        if isinstance(node, dict):
            if isinstance(node.get("attempts_by_issue"), dict) and not any(
                type(node.get(k)) in (int, float)
                for k in ("repair_seconds", "inherited_repair_seconds")
            ):
                duration_unknown = True
            for k, v in node.items():
                if k in ("attempts_by_issue", "inherited_attempts_by_issue") and isinstance(
                    v, dict
                ):
                    for name, count in v.items():
                        if type(count) is not int or not 0 <= count <= 10:
                            raise ValueError("invalid inherited cause counter")
                        counts[name] = max(counts.get(name, 0), count)
                elif k in ("repair_seconds", "inherited_repair_seconds") and type(v) in (
                    int,
                    float,
                ):
                    if not math.isfinite(v) or v < 0:
                        raise ValueError("invalid repair duration")
                    times.append(v)
                visit(v)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(value)
    if not counts:
        raise ValueError("cannot reset or omit inherited cause ledger")
    return dict(
        status="PASS",
        attempts_by_issue=counts,
        repair_seconds=max(times, default=0),
        legacy_duration_unknown=duration_unknown or not times,
        duration_scope=(
            "known recorded cumulative seconds only; "
            "raw unknown legacy duration is preserved, not asserted zero"
        ),
        raw_parent=value,
        reset=False,
    )


def prepare() -> None:
    ops.freeze_check()
    ops.input_check()
    night_name = os.environ.get("ROLE_LEARN_NIGHT_NAME", "night01")
    if night_name not in ("night01", "night02"):
        raise ValueError("unregistered night execution")
    directory = ops.CONTROL / night_name
    if directory.exists():
        raise ValueError("night identity already used; preserve terminal evidence")
    directory.mkdir()
    inherited = inherited_history(
        dict(
            parent=ops.get("control/inherited_history.json"),
            current=ops.get("control/preproduction_history.json"),
            continuation=ops.get("control/continuation_engineering_history.json")
            if ops.REVISION
            else {},
        )
    )
    publish(directory / "history.json", inherited)
    window = dict(
        window_id=ops.WINDOW,
        stop_at=ops.parent.cutoff("08:30"),
        compute_finish_at=ops.parent.cutoff("07:30"),
        repair_end=ops.parent.cutoff("07:00"),
    )
    publish(directory / "window.json", window)
    freeze = ops.get(os.environ.get("ROLE_LEARN_FREEZE", "control/freeze01.json"))
    protected = dict(freeze["files"])
    required = [
        "scripts/role_learn_night.py",
        "scripts/role_learn_night_plan.py",
        "scripts/role_learn_supervise.py",
        "scripts/night_recovery.py",
        "scripts/night_recovery_v2.py",
        "scripts/night_process.py",
        "scripts/night_resume.py",
        "scripts/training_recovery_checks.py",
        "scripts/training_process_safety.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_window_safety.py",
        "scripts/f35_maintenance.py",
    ]
    protected.update({n: sha(ROOT / n) for n in required})
    for n in ("history.json", "window.json"):
        p = directory / n
        protected[p.relative_to(ROOT).as_posix()] = sha(p)
    issues = {
        name: dict(
            impact="MAJOR" if name == "conservation_audit" else "ENGINEERING",
            repair_kind="ENGINEERING",
            definition="Inherited cause identity retained with original evidence: " + name,
        )
        for name in inherited["attempts_by_issue"]
    }
    issues["learning_runtime_transport"] = dict(
        impact="ENGINEERING",
        repair_kind="TRANSIENT",
        definition=(
            "New learning launch/transport failure with proven input, cursor and integrity; "
            "never a numerical/scientific repair"
        ),
    )
    prefix = [sys.executable, "scripts/role_learn_night.py"]
    plan = dict(
        schema=2,
        workload="TRAINING",
        phase="PREPRODUCTION",
        night_id="role_economy_learning_20261103_20261105_0830_01"
        + ("_rev" + ops.REVISION if ops.REVISION else "")
        + "_"
        + night_name,
        repository=str(ROOT),
        evidence=(ops.CONTROL / (night_name + "_evidence")).relative_to(ROOT).as_posix(),
        branch="codex/next-generation-ai",
        origin="https://github.com/1106266806/puerto-rico-rl.git",
        baseline_commit=ops.parent.git("rev-parse", "HEAD"),
        work_deadline=ops.parent.cutoff("07:30"),
        hard_deadline=ops.parent.cutoff("08:30"),
        command_seconds=200000,
        max_attempts_per_issue=10,
        allow_engineering_revision=True,
        inherited_attempts_by_issue=inherited["attempts_by_issue"],
        inherited_repair_seconds=inherited["repair_seconds"],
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
            dict(id="qualification", phase="PREPRODUCTION", deadline=ops.parent.cutoff("07:30")),
            dict(id="pipeline", phase="PRODUCTION", deadline=ops.parent.cutoff("07:30")),
        ],
    )
    path = directory / "plan.json"
    publish(path, plan)
    load_plan(path)
    ops.put(
        "control/" + night_name + "_plan.json",
        dict(
            path=str(path),
            sha256=sha(path),
            plan=plan,
            real_rehearsal="PENDING",
            unknown_legacy_duration_preserved=inherited["legacy_duration_unknown"],
        ),
    )
    print("NIGHT PLAN CHECKED", path, sha(path), flush=True)


if __name__ == "__main__":
    prepare()
