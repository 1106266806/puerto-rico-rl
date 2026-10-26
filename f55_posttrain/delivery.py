"""Deliver complete or partial results without asserting the writer's own exit."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any

from f55_posttrain import context as c

NAMES = (
    "dev_result.json",
    "data_integrity.json",
    "validation_v2.json",
    "fixed_replay.json",
    "sealed/statistics.json",
    "independent_numeric_audit.json",
    "history_audit.json",
    "analysis_result.json",
)


def quota_gate(label: str, finish: float) -> dict[str, Any]:
    if time.time() >= c.NETWORK_END:
        raise TimeoutError("network cutoff passed")
    path = c.CONTROL / "quota_requests" / (label + ".json")
    if not path.exists():
        c.publish(
            path,
            dict(
                label=label,
                requested_at=time.time(),
                expires_at=min(finish, c.NETWORK_END),
                model="gpt-6.1-sol",
                effort="xhigh",
                service_tier="DEFAULT_STANDARD",
                control_sha256=c.sha(c.authority_path()),
            ),
        )
    result = c.CONTROL / "quota_observations" / path.name
    while time.time() < min(finish, c.NETWORK_END):
        if result.exists():
            row = c.read(result)
            request = c.read(path)
            from scripts.f55_quota import validate_api_evidence

            validate_api_evidence(row)
            if (
                row.get("source") != "codex_get_usage_limits"
                or row.get("request_sha256") != c.sha(path)
                or row.get("control_sha256") != c.sha(c.authority_path())
                or not request["requested_at"]
                <= row["observed_at"]
                <= time.time()
                <= request["expires_at"]
            ):
                raise ValueError("fresh quota binding differs")
            return row
        time.sleep(0.2)
    raise TimeoutError("fresh quota observation deadline")


def draft(error: str | None = None) -> dict[str, Any]:
    from f55_posttrain.recovery import EngineeringFault, support

    c.authority()
    draft_path = c.CONTROL / "report_draft.json"
    if draft_path.exists() and error is None:
        saved = c.read(draft_path)
        if hashlib.sha256(saved["text"].encode()).hexdigest().upper() != saved["text_sha256"]:
            raise ValueError("saved report draft changed")
        for name, digest in saved["summary"]["receipts"].items():
            if c.sha(c.RUN / name) != digest:
                raise ValueError("saved draft scientific input changed")
        return saved
    receipts = {name: c.sha(c.RUN / name) for name in NAMES if (c.RUN / name).is_file()}
    missing = [name for name in NAMES if name not in receipts]
    qualified = (
        not error and not missing and c.read(c.RUN / "analysis_result.json")["status"] == "VERIFIED"
    )
    closing = dict(status="UNAVAILABLE_AFTER_NETWORK_CUTOFF")
    closing_path = c.CONTROL / "closing_quota_result.json"
    if closing_path.exists():
        closing = c.read(closing_path)
    elif time.time() < c.NETWORK_END:
        try:
            closing = quota_gate("POSTTRAIN01_closing", min(c.NETWORK_END, time.time() + 600))
        except Exception as exc:
            closing = dict(status="UNAVAILABLE", error=str(exc))
    if not closing_path.exists():
        c.publish(closing_path, closing)
    summary = dict(
        protocol=c.PROTOCOL,
        scientific_status="VERIFIED" if qualified else "NOT_ASSESSED",
        error=error,
        missing=missing,
        receipts=receipts,
        inherited_formal_result_sha256=c.FORMAL,
        source_sha256=c.CORE,
        execution_manifest_sha256=c.sha(c.authority_path()),
        hard_deadline=c.HARD_END,
        compute_finish_at=c.COMPUTE_END,
        interpretation=c.read(c.RUN / "analysis_result.json")["statistics"]["interpretation"]
        if qualified
        else None,
        safe_to_sleep=False,
        promotion_status="NOT_AUTHORIZED",
        old_repairs=dict(attempts=2, seconds=125.08038048632443),
        new_repair_limit=dict(attempts=2, seconds=5400),
        models_backup="LOCAL_SHA_ONLY",
        network_backup="SEPARATE_FROM_COMPUTE_ADMISSION",
    )
    try:
        text = support("delivery").render(summary)
        if not isinstance(text, str) or not text.startswith("# F55S"):
            raise ValueError("invalid report renderer result")
    except (SyntaxError, ValueError, TypeError, UnicodeError, OSError) as exc:
        raise EngineeringFault("isolated report formatting: " + str(exc)) from exc
    value = dict(
        status="REPORT_DRAFT_READY",
        summary=summary,
        text=text,
        text_sha256=hashlib.sha256(text.encode()).hexdigest().upper(),
        at=time.time(),
    )
    target = (
        draft_path if error is None else c.CONTROL / "failure_drafts" / f"{time.time_ns()}.json"
    )
    c.publish(target, value)
    return value


def deliver(error: str | None = None) -> dict[str, Any]:
    saved = draft(error)
    summary = saved["summary"]
    text = saved["text"]
    numbers = [
        int(p.name.split("_")[0])
        for p in (c.ROOT / "reports").glob("*.md")
        if p.name.split("_")[0].isdigit()
    ]
    report = (
        c.ROOT
        / "reports"
        / f"{max(numbers) + 1:03d}_STAGE_F55S_POSTTRAIN_CONTINUATION_OUTCOME_REPORT.md"
    )
    with report.open("x", encoding="utf8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    value = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(report),
        report_sha256=c.sha(report),
        scientific_status=summary["scientific_status"],
        receipts=summary["receipts"],
        missing=summary["missing"],
        safe_to_sleep=False,
        at=time.time(),
    )
    c.publish(c.CONTROL / "report_receipt.json", value)
    local_commit(report)
    return value


def local_commit(report: Path) -> None:
    from f55_posttrain.runtime import native

    def git(*args: str) -> str:
        code, out, err = native.capture_command(["git", *args], 30, c.environment())
        if code:
            raise RuntimeError(err.decode("utf8", errors="replace"))
        return bytes(out).decode("utf8").strip()

    try:
        if git("branch", "--show-current") != "codex/f55s-independent-migration":
            raise ValueError("report commit branch differs")
        if git("remote", "get-url", "origin") != "https://github.com/1106266806/puerto-rico-rl.git":
            raise ValueError("report commit remote identity differs")
        if git("diff", "--cached", "--name-only"):
            raise ValueError("existing staged user work must be preserved")
        name = report.relative_to(c.ROOT).as_posix()
        git("add", "--", name)
        if git("diff", "--cached", "--name-only") != name:
            raise ValueError("report staged scope differs")
        git("diff", "--cached", "--check")
        git("commit", "-m", "docs: record F55 post-training continuation outcome")
        c.publish(
            c.CONTROL / "report_local_commit.json",
            dict(
                status="COMMITTED",
                commit=git("rev-parse", "HEAD"),
                report_sha256=c.sha(report),
                backup_status="PUSH_PENDING",
            ),
        )
    except Exception as exc:
        c.publish(c.CONTROL / "report_commit_failure.json", dict(error=str(exc), at=time.time()))


def postcheck() -> dict[str, Any]:
    row = c.read(c.CONTROL / "report_receipt.json")
    if c.sha(Path(row["report"])) != row["report_sha256"]:
        raise ValueError("report SHA differs")
    for name, digest in row["receipts"].items():
        if c.sha(c.RUN / name) != digest:
            raise ValueError("delivered output SHA differs: " + name)
    value = dict(
        status="CONTENT_VERIFIED_PENDING_EXIT",
        report_receipt_sha256=c.sha(c.CONTROL / "report_receipt.json"),
        safe_to_sleep=False,
        at=time.time(),
    )
    c.publish(c.CONTROL / "delivery_postcheck.json", value)
    return value
