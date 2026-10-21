"""Optional F51 Git backup; failures never invalidate already-delivered content."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from scripts.f51_context import DELIVERY_END, ENGINEERING, NETWORK_END, RUN_ROOT, WORKSPACE
from scripts.f51_native import run_command
from scripts.f51_protocol import env, git, publish

BRANCH = "codex/stage-f51-historical-context-preflight-and-reaudit"
REMOTE = "https://github.com/1106266806/puerto-rico-rl.git"


def push(purpose: str) -> dict[str, Any]:
    if purpose not in {"source", "terminal_report"}:
        raise ValueError("unknown backup purpose")
    attempts = sorted((RUN_ROOT / "push_attempts").glob("[0-9][0-9].json"))
    if len(attempts) >= 2 or time.time() + 30 >= NETWORK_END:
        return dict(status="PUSH_PENDING", reason="LIMIT_OR_NETWORK_CUTOFF")
    if any(__import__("json").loads(p.read_text())["purpose"] == purpose for p in attempts):
        return dict(status="PUSH_PENDING", reason="PURPOSE_ALREADY_ATTEMPTED")
    if git("branch", "--show-current") != BRANCH or git("remote", "get-url", "origin") != REMOTE:
        raise ValueError("unexpected branch or remote; push refused")
    working_status = git("status", "--porcelain=v1")
    commit = git("rev-parse", "HEAD")
    number = len(attempts) + 1
    path = RUN_ROOT / "push_attempts" / f"{number:02d}.json"
    publish(
        path, dict(purpose=purpose, commit=commit, working_status=working_status, at=time.time())
    )
    try:
        receipt = run_command(
            ["git", "push", "-u", "origin", BRANCH],
            f"push_{number:02d}",
            min(NETWORK_END, time.time() + 30),
            env(),
        )
        result = dict(
            status="PUSH_COMMAND_SUCCEEDED",
            commit=commit,
            receipt=receipt,
            remote_branch="origin/" + BRANCH,
        )
    except Exception as exc:
        result = dict(status="PUSH_PENDING", commit=commit, error=str(exc))
    publish(path.with_name(path.stem + "_result.json"), result)
    return result


def terminal_report(report_path: Path) -> dict[str, Any]:
    result: dict[str, Any] = dict(local_commit="UNAVAILABLE", backup_status="PUSH_PENDING")
    try:
        if time.time() + 90 >= DELIVERY_END:
            raise TimeoutError("report content retained; optional backup time exhausted")
        if git("branch", "--show-current") != BRANCH:
            raise ValueError("report commit on unexpected branch")
        if git("diff", "--cached", "--name-only"):
            raise ValueError("preexisting staged changes; refusing to include unrelated work")
        before_status = git("status", "--porcelain=v1")
        before_diff = git("diff", "--stat")
        relative = report_path.resolve().relative_to(WORKSPACE.resolve()).as_posix()
        if not relative.startswith("reports/") or not relative.endswith("_REPORT.md"):
            raise ValueError("unexpected report path")
        run_command(["git", "add", "--", relative], "terminal_report_add", time.time() + 10, env())
        staged = git("diff", "--cached", "--name-only")
        if staged != relative:
            raise ValueError("staged report set differs")
        staged_diff = git("diff", "--cached", "--", relative)
        if not staged_diff or any(
            marker in staged_diff
            for marker in (
                "-----BEGIN PRIVATE KEY-----",
                "-----BEGIN RSA PRIVATE KEY-----",
                "ghp_",
                "sk-proj-",
            )
        ):
            raise ValueError("empty or potentially sensitive staged report; commit refused")
        publish(
            ENGINEERING / "delivery/commit_review.json",
            dict(
                status_before=before_status,
                diff_stat_before=before_diff,
                staged_paths=staged,
                staged_diff=staged_diff,
                at=time.time(),
            ),
        )
        run_command(
            ["git", "commit", "-m", "docs: archive F51 engineering qualification outcome"],
            "terminal_report_commit",
            time.time() + 15,
            env(),
        )
        result["local_commit"] = git("rev-parse", "HEAD")
        result["push"] = push("terminal_report")
        result["backup_status"] = result["push"]["status"]
    except Exception as exc:
        result["error"] = str(exc)
    publish(ENGINEERING / "delivery/backup_result.json", result)
    return result
