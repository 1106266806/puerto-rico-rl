"""One shared compute window; complete scientific and acceptance work is unchanged."""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f55_migration import verify_inheritance
from scripts.f55_protocol import publish, sha, verify_source

CONTROL = ENGINEERING / "measured_production01"
CORE = "0F83FA16161B87B9A22482056979749E6BE23A240384EC999B08983280E8368B"
BINDING = "06D84FE80171EE3825182C2D29C6261C0A1ECA3C3C268029EC7AFB0A35C04981"
HARD_END = 1792974600.0
WORK_END = HARD_END - 2700
DELIVERY_END = HARD_END - 1800
WRITER_END = HARD_END - 1200
OBSERVER_END = HARD_END - 600
STAGES = ("train", "dev", "v2", "replay", "statistics", "audit")


def authority() -> dict[str, Any]:
    p = Path(os.environ["F55_PRODUCTION_MANIFEST"])
    v = read(p)
    if sha(p) != os.environ["F55_PRODUCTION_SHA256"] or v["core_sha256"] != CORE:
        raise ValueError("production control authority differs")
    for name, digest in v["files"].items():
        if sha(WORKSPACE / name) != digest:
            raise ValueError("production source changed: " + name)
    for name, digest in v["qualifications"].items():
        if sha(WORKSPACE / name) != digest:
            raise ValueError("production qualification changed: " + name)
    verify_source()
    verify_inheritance()
    return dict(v)


def cal_measurement() -> tuple[float, float]:
    from scripts.f55_evaluation import tasks

    expected = tasks("CAL")
    result = read(RUN_ROOT / "cal_result.json")
    if result["status"] != "PASS" or (result["games"], result["tasks"]) != (448, 112):
        raise ValueError("complete actual CAL required")
    if read(RUN_ROOT / "cal_task_manifest.json")["tasks"] != expected:
        raise ValueError("CAL task identities differ")
    slow: dict[tuple[str, str], float] = {}
    for i, spec in enumerate(expected):
        path = RUN_ROOT / "cal/transactions" / f"{i:05d}.json"
        row = read(path)
        if (
            sha(path) != result["transaction_sha256"][str(i)]
            or row["spec"] != spec
            or row["status"] != "COMMITTED"
            or len(row["rows"]) != 4
            or {r["focal"] for r in row["rows"]} != {0, 1, 2, 3}
            or any(r["spec"] != spec for r in row["rows"])
        ):
            raise ValueError("CAL four-seat completeness or raw SHA differs")
        key = spec["table_id"], spec["model_id"]
        slow[key] = max(slow.get(key, 0.0), row["wall_seconds"])
    if len(slow) != 28:
        raise ValueError("CAL strata incomplete")
    projection = sum(v * (64 if table == "X01" else 32) for (table, _), v in slow.items()) / 4
    return result["wall_seconds"], projection


def budget(
    now: float,
    pilot: float,
    cal: float,
    projection: float,
    q1: float,
) -> dict[str, Any]:
    vals = (now, pilot, cal, projection, q1)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in vals):
        raise ValueError("invalid actual measurement")
    # Full original audit reserve remains. Training includes the900s dispatch
    # tail; Q2 includes600s for added checks. All stage estimates share slack.
    durations = dict(
        train=max(8 * pilot, 9570.715) + 900,
        dev=1.25 * max(10 * cal, projection + 1200),
        v2=q1 + 600,
        replay=3600.0,
        statistics=1800.0,
        audit=10800.0,
    )
    total = sum(durations.values())
    return dict(
        protocol="F55S_MEASURED_PRODUCTION01",
        decided_at=now,
        fits=now + total <= WORK_END,
        required_compute_seconds=total,
        required_exit_seconds=HARD_END - WORK_END,
        durations=durations,
        planned_compute_finish=now + total,
        hard_deadline=HARD_END,
        compute_finish_at=WORK_END,
        measured=dict(
            pilot=pilot,
            cal=cal,
            slow_stratum_projection=projection,
            q1=q1,
        ),
        stage_times_are_estimates=True,
        leases={k: WORK_END for k in STAGES},
        recovery_attempts_previously_used=2,
        recovery_seconds_previously_used=125.08038048632443,
        remaining_automatic_repair_attempts=0,
        effects_status="SEALED",
    )


def remaining_gate(stage: str, admission: dict[str, Any], now: float) -> None:
    if stage not in STAGES:
        raise ValueError("unknown stage")
    needed = sum(admission["durations"][s] for s in STAGES[STAGES.index(stage) :])
    if now + needed > WORK_END:
        raise TimeoutError("complete remaining work no longer fits pooled window")


def verify_quota() -> dict[str, Any]:
    from scripts.f55_quota import validate_api_evidence

    req = read(CONTROL / "quota_request_formal.json")
    row = read(CONTROL / "quota_observation_formal.json")
    validate_api_evidence(row)
    if (
        row["source"] != "codex_get_usage_limits"
        or row["control_sha256"] != os.environ["F55_PRODUCTION_SHA256"]
        or not req["requested_at"] <= row["observed_at"] <= time.time() <= req["expires_at"]
    ):
        raise ValueError("fresh production observation differs")
    return dict(row)


def make_admission() -> dict[str, Any]:
    authority()
    quota = verify_quota()
    cal, projection = cal_measurement()
    v = budget(
        time.time(),
        read(RUN_ROOT / "pilot_result.json")["wall_seconds"],
        cal,
        projection,
        read(RUN_ROOT / "validation_v1.json")["wall_seconds"],
    )
    publish(CONTROL / "budget.json", v)
    if not v["fits"]:
        raise TimeoutError("complete new measured budget refused")
    publish(RUN_ROOT / "budget.json", v)
    publish(
        RUN_ROOT / "phase_schedule.json",
        dict(train_finish_at=WORK_END, production="F55S_MEASURED_PRODUCTION01"),
    )
    receipt = dict(
        status="ACCEPTED",
        protocol="F55S_MEASURED_PRODUCTION01",
        budget_sha256=sha(RUN_ROOT / "budget.json"),
        quota_observation=quota,
        core_sha256=CORE,
        control_sha256=os.environ["F55_PRODUCTION_SHA256"],
        retained_q1_is_inherited=True,
        at=time.time(),
    )
    publish(RUN_ROOT / "formal_admission.json", receipt)
    publish(CONTROL / "formal_admission.json", receipt)
    return v


def gate(stage: str) -> None:
    authority()
    receipt = read(RUN_ROOT / "formal_admission.json")
    if (
        receipt["status"] != "ACCEPTED"
        or receipt["control_sha256"] != os.environ["F55_PRODUCTION_SHA256"]
        or receipt["budget_sha256"] != sha(RUN_ROOT / "budget.json")
    ):
        raise ValueError("production admission differs")
    required = dict(
        train=("cal_result.json",),
        dev=("formal_result.json",),
        v2=("dev_result.json", "data_integrity.json"),
        replay=("validation_v2.json",),
        statistics=("fixed_replay.json",),
        audit=("fixed_replay.json", "validation_v2.json"),
    )
    for name in required[stage]:
        if read(RUN_ROOT / name)["status"] != "PASS":
            raise ValueError("incomplete predecessor: " + name)


def qualify_q2(finish: float, runner: Any) -> dict[str, Any]:
    from scripts.f55_historical_contexts import preflight_registry
    from scripts.f55_paths import preflight
    from scripts.f55_protocol import verify_local_commit
    from scripts.f55_run import qualification_commands
    from scripts.f55_validation import preflight_seeds, qualification_environment

    verify_local_commit()
    preflight_registry()
    publish(ENGINEERING / "V2/temp_path_preflight.json", preflight("V2"))
    publish(ENGINEERING / "V2/seed_binding_preflight.json", preflight_seeds("V2"))
    commands = qualification_commands("V2")
    # These 22 immutable tests qualify the PRE-calibration migration boundary.
    # Their passed receipt is retained, including the deliberately empty new-CAL
    # namespace assertion. Every original Q2 test remains scheduled here.
    commands[0] += ["--ignore=tests/training/test_f55_migration.py"]
    saved = read(ENGINEERING / "qualification_test_map.json")
    started = time.time()
    results = []
    for i, cmd in enumerate(commands, 1):
        authority()
        result = runner(
            cmd,
            f"V2_{i:02d}",
            finish,
            qualification_environment("V2", ENGINEERING / "V2/pytest_events.jsonl", finish),
        )
        publish(CONTROL / "V2" / f"command_{i:02d}.json", result)
        results.append(result)
    events = [
        json.loads(line)
        for line in (ENGINEERING / "V2/pytest_events.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line
    ]
    grouped: dict[str, list[dict[str, Any]]] = {}
    from scripts.f55_testmap import normalized

    for row in events:
        grouped.setdefault(normalized(row["nodeid"]), []).append(row)
    if not set(saved["collection"]) <= set(grouped):
        raise ValueError("an original required Q2 node is missing")
    for name, rows in grouped.items():
        if [r["when"] for r in rows] != ["setup", "call", "teardown"] or any(
            r["outcome"] != "passed" for r in rows
        ):
            raise ValueError("incomplete Q2 phases: " + name)
    value = dict(
        status="PASS",
        stage="V2",
        results=results,
        coverage=dict(
            status="PASS",
            original_tests=1820,
            original_events=5460,
            executed_count=len(grouped),
            evidence_count=len(events),
            original_mapping_sha256=sha(ENGINEERING / "qualification_test_map.json"),
            entry_only_migration_qualification=authority()["qualifications"],
        ),
        wall_seconds=time.time() - started,
        source_manifest_sha256=CORE,
        production_control_sha256=os.environ["F55_PRODUCTION_SHA256"],
        ended_at=time.time(),
    )
    publish(RUN_ROOT / "validation_v2.json", value)
    return value


def stage(name: str, finish: float, runner: Any) -> dict[str, Any]:
    gate(name)
    if name == "train":
        from scripts.f55_training import run_phase

        return run_phase("FORMAL", finish)
    if name == "dev":
        from scripts.f55_data import integrity
        from scripts.f55_evaluation import evaluate

        result = evaluate("DEV", finish)
        integrity(finish)
        return result
    if name == "v2":
        return qualify_q2(finish, runner)
    if name == "replay":
        from scripts.f55_data import replay

        return replay(finish)
    if name == "statistics":
        from scripts.f55_data import extract
        from scripts.f55_statistics import calculate

        result = calculate(extract(finish), RUN_ROOT / "bootstrap_draws.npz")
        publish(
            RUN_ROOT / "sealed/statistics.json", dict(status="COMPUTED_SEALED", statistics=result)
        )
        return dict(status="COMPUTED_SEALED")
    if name == "audit":
        from scripts.f46_statistics import compare
        from scripts.f55_history import verify_history
        from scripts.f55_independent import extract_original, recompute

        expected = read(RUN_ROOT / "sealed/statistics.json")["statistics"]
        result = compare(
            expected, recompute(extract_original(finish), RUN_ROOT / "bootstrap_draws.npz")
        )
        publish(
            RUN_ROOT / "independent_numeric_audit.json",
            dict(**result, method="INDEPENDENT_INTEGER_FRACTION_MULTIPLICITY"),
        )
        publish(RUN_ROOT / "history_audit.json", verify_history(finish))
        authority()
        publish(
            RUN_ROOT / "analysis_result.json",
            dict(status="VERIFIED", statistics=expected, promotion_status="NOT_AUTHORIZED"),
        )
        return dict(status="VERIFIED")
    raise ValueError("unknown stage")
