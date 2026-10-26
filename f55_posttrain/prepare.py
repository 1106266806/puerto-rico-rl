"""Freeze a qualified new window; missing evidence cannot become an admission."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from f55_posttrain import context as c
from f55_posttrain.authority import formal_chain, inherited
from f55_posttrain.recovery import REPAIR_FILES
from f55_posttrain.runtime import native

REQUIRED = (
    "contract",
    "lifecycle",
    "instrument",
    "recovery_bridge",
    "ruff",
    "format",
    "mypy",
    "inheritance",
)


def qualification(path: Path, files: dict[str, str]) -> dict[str, Any]:
    value = c.read(path)
    if value.get("status") != "PASS" or value.get("qualified_files") != files:
        raise ValueError("qualification does not bind the complete final source")
    if set(value.get("checks", {})) != set(REQUIRED):
        raise ValueError("complete experiment-specific qualification required")
    for name in REQUIRED:
        row = value["checks"][name]
        if row.get("status") != "PASS" or not row.get("receipts"):
            raise ValueError("missing actual qualification: " + name)
        for relative, digest in row["receipts"].items():
            path = (c.ROOT / relative).resolve()
            if not path.is_relative_to(c.CONTROL.resolve()) or c.sha(path) != digest:
                raise ValueError("qualification receipt unavailable or changed: " + relative)
    return value


def plan(commit: str, protected: dict[str, str]) -> dict[str, Any]:
    def relative(p: Path) -> str:
        return p.relative_to(c.ROOT).as_posix()

    bootstrap = str(c.ROOT / "f55_posttrain/bootstrap.py")
    manifest = c.CONTROL / "source_manifest.json"
    commands = {
        role: [
            sys.executable,
            "-B",
            bootstrap,
            str(manifest),
            c.sha(manifest),
            "hook",
            role,
        ]
        for role in ("task", "repair", "validate", "restore")
    }
    return dict(
        schema=1,
        workload="TRAINING",
        workload_detail="POSTTRAIN_EVALUATION_NO_OPTIMIZER_DISPATCH",
        phase="PRODUCTION",
        night_id="F55S_POSTTRAIN_20261026_01",
        repository=str(c.ROOT),
        branch="codex/f55s-independent-migration",
        origin="https://github.com/1106266806/puerto-rico-rl.git",
        baseline_commit=commit,
        evidence=relative(c.CONTROL / "night_execution"),
        hard_deadline=c.HARD_END,
        work_deadline=c.DELIVERY_END,
        repair_seconds=5400,
        max_attempts=2,
        command_seconds=43200,
        training_window_file=relative(c.CONTROL / "window.json"),
        stages=[dict(id=name, phase="PRODUCTION", deadline=c.COMPUTE_END) for name in c.STAGES]
        + [dict(id="report", phase="MAINTENANCE", deadline=c.DELIVERY_END)],
        repair_files=list(REPAIR_FILES),
        production_repair_files=[REPAIR_FILES[0]],
        protected_files=protected,
        commands=commands,
        previous_window_repairs=dict(attempts=2, seconds=125.08038048632443),
        forecast_is_advisory=True,
    )


def freeze(finish: float) -> dict[str, Any]:
    value = c.authority()
    if value.get("rehearsal"):
        raise ValueError("engineering rehearsal cannot freeze production")
    source = inherited(fresh=True)
    qualified_path = c.authority_path().parent / "qualification_result.json"
    qualified = qualification(qualified_path, value["files"])
    # A new physical input failure must still close admission after rehearsal.
    current = formal_chain(finish)
    saved = c.read(c.CONTROL / "inheritance_receipt.json")
    if current["artifacts"] != saved["artifacts"] or current["routes"] != saved["routes"]:
        raise ValueError("inherited endpoint/recovery point changed")

    def git(*args: str) -> bytes:
        code, stdout, stderr = native.capture_command(["git", *args], 30, c.environment())
        if code:
            raise RuntimeError(
                "Git identity/backup check failed: " + stderr.decode(errors="replace")
            )
        return bytes(stdout)

    if git("branch", "--show-current").decode().strip() != "codex/f55s-independent-migration":
        raise ValueError("development branch changed")
    if git("remote", "get-url", "origin").decode().strip() != (
        "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ValueError("remote identity changed")
    if git("diff", "--cached", "--name-only") or git("diff", "HEAD", "--name-only"):
        raise ValueError("uncommitted semantic source or staged user work")
    commit = git("rev-parse", "HEAD").decode().strip()
    for name in (*value["files"], *REPAIR_FILES):
        committed = git("show", commit + ":" + name)
        if committed.replace(b"\r\n", b"\n") != (c.ROOT / name).read_bytes().replace(
            b"\r\n", b"\n"
        ):
            raise ValueError("local committed source differs: " + name)

    c.publish(c.CONTROL / "qualification_result.json", qualified)
    binding = c.read(c.authority_path().parent / "source_binding_manifest.json")
    c.publish(c.CONTROL / "source_binding_manifest.json", binding)
    value = dict(value)
    value["qualifications"] = {
        (c.CONTROL / "qualification_result.json").relative_to(c.ROOT).as_posix(): c.sha(
            c.CONTROL / "qualification_result.json"
        ),
        (c.CONTROL / "inheritance_receipt.json").relative_to(c.ROOT).as_posix(): c.sha(
            c.CONTROL / "inheritance_receipt.json"
        ),
    }
    c.publish(c.CONTROL / "source_manifest.json", value)
    c.publish(
        c.CONTROL / "window.json",
        dict(
            protocol=c.PROTOCOL,
            stop_at=c.HARD_END,
            compute_finish_at=c.COMPUTE_END,
            network_finish_at=c.NETWORK_END,
            old_deadlines_unchanged=True,
            authorization_prompt="prompts/112_STAGE_F55S_POSTTRAIN_CONTINUATION_PROMPT.md",
            new_repair_attempts=2,
            new_repair_seconds=5400,
        ),
    )
    protected = {
        name: digest.lower()
        for group in (source["files"], source["artifacts"], value["files"], value["qualifications"])
        for name, digest in group.items()
    }
    for name in ("source_manifest.json", "source_binding_manifest.json", "window.json"):
        path = c.CONTROL / name
        protected[path.relative_to(c.ROOT).as_posix()] = c.sha(path).lower()
    if set(protected) & set(REPAIR_FILES):
        raise ValueError("repair file is a frozen computational dependency")
    previous_path = c.authority_path()
    previous_literal = os.environ["F55_POSTTRAIN_SHA256"]
    os.environ["F55_POSTTRAIN_MANIFEST"] = str(c.CONTROL / "source_manifest.json")
    os.environ["F55_POSTTRAIN_SHA256"] = c.sha(c.CONTROL / "source_manifest.json")
    try:
        night = plan(commit, protected)
        c.publish(c.CONTROL / "night_plan.json", night)
        from scripts.night_recovery import load_plan

        load_plan(c.CONTROL / "night_plan.json")
    finally:
        os.environ["F55_POSTTRAIN_MANIFEST"] = str(previous_path)
        os.environ["F55_POSTTRAIN_SHA256"] = previous_literal
    result = dict(
        status="FROZEN_PENDING_FRESH_QUOTA_AND_ADMISSION",
        local_commit=commit,
        source_manifest_sha256=c.sha(c.CONTROL / "source_manifest.json"),
        night_plan_sha256=c.sha(c.CONTROL / "night_plan.json"),
        scientific_dispatch=False,
    )
    c.publish(c.CONTROL / "local_source_receipt.json", result)
    return result
