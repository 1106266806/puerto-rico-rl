"""Explicit append-only continuation authority; the accepted scientific core is unchanged."""

from __future__ import annotations

import json
import math
import os
import time
from typing import Any

from scripts.f55_context import (
    COMPUTE_END as COMPUTE_END,
)
from scripts.f55_context import (
    DEADLINE as DEADLINE,
)
from scripts.f55_context import (
    DELIVERY_END,
    ENGINEERING,
    NETWORK_END,
    read,
)
from scripts.f55_context import (
    OBSERVER_END as OBSERVER_END,
)
from scripts.f55_context import (
    RUN_ROOT as RUN_ROOT,
)
from scripts.f55_context import (
    WORKSPACE as WORKSPACE,
)
from scripts.f55_protocol import (
    agent_configuration,
    publish,
    sha,
    verify_local_commit,
    verify_source,
)

CONTROL = ENGINEERING / "registration_repair01"
CORE_SHA = "B71537237E7343BD6B68897B5C7415C1853494F82E6C19B13BE0E1F5533F3836"
BINDING_SHA = "654176848C98286016FECEA356C5361865E8AF1FBC77F680CEC2F0C51F4B31F1"
Q1_SHA = "AA72B1558C746FC0641ACD6378F164CE5AC28564FECCAF387ABB9F3A39B4A659"
OLD_RECEIPT_SHA = "FE5082B45F8CF2495499C0AE6753815B43F71B1FDAE059030EC6C210DDB2AD55"
DATA_END = 1792895400.0
LAUNCH_END = DATA_END - 21600
PROMPT = "prompts/107_STAGE_F55S_REGISTRATION_RACE_REPAIR_AND_BUDGET_ASSESSMENT_PROMPT.md"
ENTRY_FILES = (
    "f55_registration_repair/__init__.py",
    "f55_registration_repair/bootstrap.py",
    "f55_registration_repair/policy.py",
    "f55_registration_repair/entry.py",
    "f55_registration_repair/test_entry.py",
    "f55_registration_repair/race_child.py",
    "f55_registration_repair/test_registration_race.py",
    "f55_registration_repair/assessment.py",
    PROMPT,
    "docs/stage-f55s-registration-race-repair.md",
)
RETAINED_FILES = (
    "runs/engineering_validation/stage_f55s_lease_recovery/driver_failure.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/commands/bank/exit.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/commands/bank/output.log",
    "runs/engineering_validation/stage_f55s_lease_recovery/driver_external_exit.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/external_postcheck_result.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/delivery/handoff_receipt.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/delivery/handoff_content_postcheck.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/driver_native.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/observer_native.json",
    "runs/engineering_validation/stage_f55s_lease_recovery/guardian_native.json",
    "runs/ppo_baseline/stage_f55s_lease_recovery/status.json",
    "runs/ppo_baseline/stage_f55s_lease_recovery/report_receipt.json",
    "runs/ppo_baseline/stage_f55s_lease_recovery/delivery_postcheck.json",
    "reports/140_STAGE_F55S_LEASE_CLOCK_REPAIR_AND_QA_CHECKPOINT_REPORT.md",
    "reports/141_STAGE_F55S_LEASE_CLOCK_RECOVERY_REPORT.md",
    "reports/142_STAGE_F55S_SAFETY_HANDOFF_AND_NEXT_ROUND_PLAN_REPORT.md",
)

STAGES = ("bank", "pilot", "cal", "admit", "train", "dev", "v2", "replay", "statistics", "audit")


def verify_base() -> None:
    """Reauthenticate retained qualification and preserve the closed-attempt receipt."""
    agent_configuration()
    if sha(RUN_ROOT / "source_manifest.json") != CORE_SHA:
        raise ValueError("accepted core source literal differs")
    if sha(ENGINEERING / "source_binding_manifest.json") != BINDING_SHA:
        raise ValueError("accepted source binding differs")
    if sha(RUN_ROOT / "validation_v1.json") != Q1_SHA:
        raise ValueError("retained full Q1 differs")
    q1 = read(RUN_ROOT / "validation_v1.json")
    if q1["status"] != "PASS" or len(q1["results"]) != 12:
        raise ValueError("retained Q1 is incomplete")
    if sha(RUN_ROOT / "report_receipt.json") != OLD_RECEIPT_SHA:
        raise ValueError("closed-attempt receipt changed")
    verify_source()


def verify_extension() -> dict[str, Any]:
    """Authenticate the separate control extension, never substitute its SHA for the core."""
    literal = os.environ.get("F55_CONT_ENTRY_SHA256")
    path = CONTROL / "source_manifest.json"
    if not literal or sha(path) != literal:
        raise ValueError("continuation source literal missing or changed")
    value = read(path)
    if value["core_source_sha256"] != CORE_SHA or set(value["files"]) != set(ENTRY_FILES):
        raise ValueError("continuation source dependency set differs")
    if any(sha(WORKSPACE / n) != h for n, h in value["files"].items()):
        raise ValueError("continuation execution source changed")
    if value["deadline_at"] != DEADLINE or value["data_end"] != DATA_END:
        raise ValueError("continuation time authority differs")
    if sha(CONTROL / "qualification.json") != value["qualification_sha256"]:
        raise ValueError("continuation real qualification differs")
    if read(CONTROL / "qualification.json")["status"] != "PASS":
        raise ValueError("continuation qualification did not pass")
    authorities = value.get("retained_authorities", {})
    if set(authorities) != set(RETAINED_FILES):
        raise ValueError("retained failure authority set differs")
    if any(sha(WORKSPACE / n) != h for n, h in authorities.items()):
        raise ValueError("retained failure authority SHA differs")
    verify_base()
    return dict(value)


def schedule(now: float) -> dict[str, Any]:
    if type(now) not in (int, float) or not math.isfinite(now) or now + 21600 > DATA_END:
        raise TimeoutError("complete six-hour continuation data envelope does not fit")
    return dict(
        decided_at=now,
        bank_finish_at=now + 7200,
        pilot_finish_at=now + 14400,
        cal_finish_at=now + 21600,
        continuation="CONT01",
        authorization_prompt=PROMPT,
        original_data_end=DATA_END - 7200,
        authorized_lateness_seconds=7200,
        deadline_at=DEADLINE,
    )


def budget(
    now: float, pilot_wall: float, cal_wall: float, projection: float, q1_wall: float
) -> dict[str, Any]:
    """Original full formula; only the explicitly authorized data-admission bound differs."""
    if any(
        type(v) not in (int, float) or not math.isfinite(v) or v <= 0
        for v in (now, pilot_wall, cal_wall, projection, q1_wall)
    ):
        raise ValueError("invalid measured timing evidence")
    train = max(8 * pilot_wall, 9570.715)
    evaluation = max(10 * cal_wall, projection + 1200, 25445.181)
    durations = (
        ("train", 1.25 * train),
        ("dev", 1.25 * evaluation),
        ("v2", max(9000, 1.25 * q1_wall)),
        ("replay", 3600),
        ("statistics", 1800),
        ("audit", 10800),
        ("deliver", 1800),
        ("safety", 1800),
    )
    leases: dict[str, float] = {}
    cursor = now
    for name, seconds in durations:
        cursor += seconds
        leases[name] = cursor
    fits = (
        now <= DATA_END
        and leases["audit"] <= COMPUTE_END
        and leases["deliver"] <= DELIVERY_END
        and leases["safety"] <= OBSERVER_END
    )
    return dict(
        decided_at=now,
        required_seconds=cursor - now,
        fits=fits,
        leases=leases,
        measured=dict(pilot=pilot_wall, cal=cal_wall, projection=projection, v1=q1_wall),
        train_seconds=train,
        dev_seconds=evaluation,
        effects_status="SEALED",
        continuation="CONT01",
        authorization_prompt=PROMPT,
        original_data_end=DATA_END - 7200,
        authorized_data_end=DATA_END,
    )


def validate_observation(request: dict[str, Any], value: dict[str, Any], now: float) -> None:
    from scripts.f55_quota import validate_api_evidence

    if (
        value.get("source") != "codex_get_usage_limits"
        or type(value.get("observed_at")) not in (int, float)
        or not request["requested_at"]
        <= value["observed_at"]
        <= min(now + 5, request["expires_at"])
    ):
        raise ValueError("fresh actual continuation API observation required")
    validate_api_evidence(value)


def request_launch() -> dict[str, Any]:
    verify_extension()
    now = time.time()
    schedule(now)
    request = dict(
        stage="CONT01_launch",
        requested_at=now,
        expires_at=min(now + 2100, LAUNCH_END),
        protocol="stage_f55_role_state_replay_v3",
        continuation="CONT01",
        maximum_used_percent_exclusive=None,
        authorization_prompt=PROMPT,
        entry_source_sha256=sha(CONTROL / "source_manifest.json"),
    )
    publish(ENGINEERING / "quota_requests/CONT01_launch.json", request)
    return request


def admit() -> dict[str, Any]:
    from scripts.f55_run import quota_gate, scientific_gate

    scientific_gate("admit")
    pilot = read(RUN_ROOT / "pilot_result.json")
    cal = read(RUN_ROOT / "cal_result.json")
    if (pilot["samples"], pilot["updates"], cal["games"], cal["tasks"]) != (196608, 96, 448, 112):
        raise ValueError("complete fresh pilot/CAL required")
    tasks = read(RUN_ROOT / "cal_task_manifest.json")["tasks"]
    slow: dict[tuple[str, str], float] = {}
    for i, spec in enumerate(tasks):
        row = read(RUN_ROOT / "cal/transactions" / f"{i:05d}.json")
        key = (spec["table_id"], spec["model_id"])
        slow[key] = max(slow.get(key, 0.0), row["wall_seconds"])
    projection = sum(v * (64 if table == "X01" else 32) for (table, _), v in slow.items()) / 4
    value = budget(
        time.time(),
        pilot["wall_seconds"],
        cal["wall_seconds"],
        projection,
        read(RUN_ROOT / "validation_v1.json")["wall_seconds"],
    )
    publish(RUN_ROOT / "budget.json", value)
    if not value["fits"]:
        raise TimeoutError("complete continuation budget refused")
    quota = quota_gate("long_task_admission", min(DATA_END, value["leases"]["train"]))
    if time.time() + 900 >= value["leases"]["train"]:
        raise TimeoutError("quota wait consumed immutable training lease")
    publish(
        RUN_ROOT / "formal_admission.json",
        dict(
            status="ACCEPTED",
            budget_sha256=sha(RUN_ROOT / "budget.json"),
            quota_observation=quota,
            continuation="CONT01",
            entry_source_sha256=sha(CONTROL / "source_manifest.json"),
        ),
    )
    publish(RUN_ROOT / "phase_schedule.json", dict(train_finish_at=value["leases"]["train"]))
    try:
        from scripts.f55_backup import push

        result = push("source")
    except Exception as error:
        result = dict(status="PUSH_PENDING", error=str(error))
    publish(CONTROL / "source_backup_result.json", result)
    return {**value, "status": "ACCEPTED"}


def qualify_q2(finish: float, command_runner: Any) -> dict[str, Any]:
    """Run every original Q2 command and verify every setup/call/teardown."""
    from scripts.f55_historical_contexts import preflight_registry
    from scripts.f55_paths import preflight
    from scripts.f55_run import qualification_commands, scientific_gate
    from scripts.f55_testmap import verify_executed
    from scripts.f55_validation import preflight_seeds, qualification_environment

    scientific_gate("v2")
    verify_local_commit()
    preflight_registry()
    publish(ENGINEERING / "V2/temp_path_preflight.json", preflight("V2"))
    publish(ENGINEERING / "V2/seed_binding_preflight.json", preflight_seeds("V2"))
    started = time.time()
    publish(
        ENGINEERING / "V2/attempt01_claim.json",
        dict(
            started_at=started,
            source_sha256=CORE_SHA,
            continuation_entry_sha256=sha(CONTROL / "source_manifest.json"),
        ),
    )
    results = []
    for i, command in enumerate(qualification_commands("V2"), 1):
        verify_extension()
        result = command_runner(
            command,
            f"V2_{i:02d}",
            finish,
            qualification_environment("V2", ENGINEERING / "V2/pytest_events.jsonl", finish),
        )
        publish(ENGINEERING / "V2" / f"command_{i:02d}.json", result)
        results.append(result)
    result = dict(
        status="PASS",
        stage="V2",
        results=results,
        coverage=verify_executed(ENGINEERING / "V2/pytest_events.jsonl"),
        wall_seconds=time.time() - started,
        ended_at=time.time(),
        source_manifest_sha256=CORE_SHA,
        continuation_entry_sha256=sha(CONTROL / "source_manifest.json"),
    )
    publish(RUN_ROOT / "validation_v2.json", result)
    return result


def stage(name: str, finish: float, command_runner: Any) -> dict[str, Any]:
    from scripts import f55_run as accepted

    verify_extension()
    if name == "admit":
        return admit()
    if name == "v2":
        return qualify_q2(finish, command_runner)
    actions = dict(
        bank=accepted.bank,
        pilot=accepted.pilot,
        cal=accepted.calibrate,
        train=accepted.train,
        dev=accepted.evaluate,
        replay=accepted.replay,
        statistics=accepted.statistics,
        audit=accepted.audit,
    )
    if name not in actions:
        raise ValueError("continuation cannot rerun prepare/freeze/Q1 or an unknown stage")
    value = actions[name]()
    if name == "audit":
        verify_extension()
        publish(
            CONTROL / "authority_audit.json",
            dict(
                status="PASS",
                source_manifest_sha256=sha(CONTROL / "source_manifest.json"),
                retained_core_source_sha256=CORE_SHA,
                at=time.time(),
            ),
        )
    return dict(value)


def deliver(error: str | None = None) -> dict[str, Any]:
    from scripts.f55_run import quota_gate

    names = (
        "validation_v1.json",
        "bank_result.json",
        "pilot_result.json",
        "cal_result.json",
        "formal_result.json",
        "dev_result.json",
        "data_integrity.json",
        "validation_v2.json",
        "fixed_replay.json",
        "independent_numeric_audit.json",
        "history_audit.json",
        "analysis_result.json",
    )
    receipts = {n: sha(RUN_ROOT / n) for n in names if (RUN_ROOT / n).is_file()}
    missing = [n for n in names if n not in receipts]
    qualified = (
        not error
        and not missing
        and read(RUN_ROOT / "analysis_result.json")["status"] == "VERIFIED"
    )
    if qualified and read(CONTROL / "authority_audit.json")["status"] != "PASS":
        raise ValueError("continuation authority audit missing")
    closing: dict[str, Any] = dict(status="NOT_OBSERVED")
    if time.time() < NETWORK_END:
        try:
            closing = quota_gate("CONT01_closing", min(NETWORK_END, DELIVERY_END))
        except Exception as exc:
            closing = dict(status="UNAVAILABLE", error=str(exc))
    publish(CONTROL / "closing_quota_result.json", closing)
    number = (
        max(
            int(p.name.split("_", 1)[0])
            for p in (WORKSPACE / "reports").glob("*_REPORT.md")
            if p.name.split("_", 1)[0].isdigit()
        )
        + 1
    )
    path = WORKSPACE / "reports" / f"{number:03d}_STAGE_F55S_CONTINUATION_OUTCOME_REPORT.md"
    summary = dict(
        execution_status="QUALIFIED_PENDING_EXTERNAL_EXIT" if qualified else "INCOMPLETE",
        scientific_status="VERIFIED" if qualified else "NOT_ASSESSED",
        error=error,
        missing=missing,
        receipts=receipts,
        continuation="CONT01",
        retained_qualification_sha256=Q1_SHA,
        source_sha256=CORE_SHA,
        entry_source_sha256=sha(CONTROL / "source_manifest.json"),
        deadline_at=DEADLINE,
        safe_to_sleep=False,
        previous_failure_preserved=True,
        promotion_status="NOT_AUTHORIZED",
        interpretation=read(RUN_ROOT / "analysis_result.json")["statistics"]["interpretation"]
        if qualified
        else None,
    )
    with path.open("x", encoding="utf-8") as stream:
        stream.write(
            "# F55S authorized continuation outcome\n\n"
            "H remains recommended; F21 default; no promotion.\n\n"
        )
        stream.write(
            "Complete samples and acceptance gates are unchanged. "
            "Original failed-attempt reports remain immutable.\n\n```json\n"
        )
        stream.write(json.dumps(summary, ensure_ascii=True, indent=2) + "\n```\n")
        stream.flush()
        os.fsync(stream.fileno())
    receipt = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(path.relative_to(WORKSPACE)),
        report_sha256=sha(path),
        scientific_status=summary["scientific_status"],
        receipts=receipts,
        missing=missing,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(CONTROL / "report_receipt.json", receipt)
    from scripts.f55_protocol import git

    backup: dict[str, Any] = dict(status="LOCAL_COMMIT_UNAVAILABLE")
    try:
        if git("diff", "--cached", "--name-only"):
            raise ValueError("unrelated staged changes")
        relative = path.relative_to(WORKSPACE).as_posix()
        git("status", "--porcelain=v1")
        git("diff", "--stat")
        git("add", "--", relative)
        if git("diff", "--cached", "--name-only") != relative:
            raise ValueError("terminal staged set differs")
        text = git("diff", "--cached", "--", relative)
        if not text or any(m in text for m in ("-----BEGIN PRIVATE KEY-----", "ghp_", "sk-proj-")):
            raise ValueError("terminal report content refused")
        git("commit", "-m", "docs: archive F55S authorized continuation outcome")
        backup = dict(
            status="LOCAL_COMMIT_VERIFIED_NO_ADDITIONAL_TERMINAL_PUSH",
            commit=git("rev-parse", "HEAD"),
        )
    except Exception as exc:
        backup["error"] = str(exc)
    publish(CONTROL / "terminal_backup_result.json", backup)
    return receipt


def postcheck() -> dict[str, Any]:
    verify_extension()
    value = read(CONTROL / "report_receipt.json")
    if sha(WORKSPACE / value["report"]) != value["report_sha256"]:
        raise ValueError("continuation report SHA differs")
    for name, digest in value["receipts"].items():
        if sha(RUN_ROOT / name) != digest:
            raise ValueError("continuation receipt SHA differs")
    result = dict(
        status="CONTENT_VERIFIED_PENDING_EXIT",
        report_receipt_sha256=sha(CONTROL / "report_receipt.json"),
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(CONTROL / "delivery_postcheck.json", result)
    return result
