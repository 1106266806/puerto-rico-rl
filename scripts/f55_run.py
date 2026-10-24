"""F55 explicit once-only qualification and paired role-state replay execution."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f55_context import (
    COMPUTE_END,
    DATA_END,
    DEADLINE,
    DELIVERY_END,
    DEVELOPMENT_END,
    ENGINEERING,
    INPUT_ROOT,
    NETWORK_END,
    PROTOCOL,
    R1_END,
    R2_END,
    RUN_ROOT,
    SCOPE,
    T0,
    WORKSPACE,
    read,
)
from scripts.f55_protocol import (
    agent_configuration,
    check,
    formal_budget,
    freeze_source,
    phase_deadline,
    publish,
    sha,
    state,
    verify_local_commit,
    verify_source,
)


def prepare() -> dict[str, Any]:
    from scripts.f55_historical_contexts import preflight_registry, prepare_registry
    from scripts.f55_history import history_snapshot
    from scripts.f55_seeds import allocate
    from scripts.f55_spec import RUN_IDS, RUN_SPEC, WAVES, curriculum_identity, objective

    check(DEVELOPMENT_END)
    configuration = agent_configuration("repair")
    publish(
        RUN_ROOT / "implementation_window.json",
        dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            window_id="0003",
            started_at=T0,
            actual_started_at=time.time(),
            deadline_at=DEADLINE,
            planning_origin="2026-10-24T20:53:00.587+08:00",
            execution_confirmation="2026-10-24T20:53:00.587+08:00",
        ),
    )
    publish(ENGINEERING / "repair_model.json", configuration)
    publish(
        ENGINEERING / "planning_origin.json",
        dict(
            started_at=T0,
            deadline_at=DEADLINE,
            source="ACTUAL_CHAT_REQUEST_CONSERVATIVE_EARLIEST_PLAN_TURN",
        ),
    )
    history_snapshot(DEVELOPMENT_END)
    original = (
        Path("C:/Users/Lenovo/.codex/worktrees/f45-audit-repair-ck-pairing")
        / WORKSPACE.name
        / "runs/ppo_baseline/stage_f45_audit_repair_and_ck_pairing"
    )
    inventory = read(RUN_ROOT / "protected_inventory.json")["files"]
    for name in ("input_manifest.json", "runtime_context.json"):
        path = original / name
        if inventory.get(str(path), {}).get("sha256") != sha(path):
            raise ValueError("F45 input identity not authenticated")
    old = read(original / "input_manifest.json")
    runtime = read(original / "runtime_context.json")
    source = read(INPUT_ROOT / "input_manifest.json")
    inputs = dict(
        protocol=PROTOCOL,
        scope=SCOPE,
        reference_config_hash=old["reference_config_hash"],
        runtime_asset_hashes=old["runtime_asset_hashes"],
        model_sources={"H": source["model_sources"]["H"]},
        curricula={a: curriculum_identity(a) for a in ("U", "R")},
        objectives={a: objective(a) for a in ("U", "R")},
        historical_inputs={
            str(original / n): sha(original / n)
            for n in ("input_manifest.json", "runtime_context.json")
        },
    )
    publish(RUN_ROOT / "input_manifest.json", inputs)
    publish(
        RUN_ROOT / "runtime_context.json",
        dict(
            protocol=PROTOCOL,
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
            parent_config=runtime["parent_config"],
            parent_updates=1537,
        ),
    )
    publish(
        RUN_ROOT / "manifest.json",
        dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            run_kind="EXPERIMENT",
            started_at=T0,
            deadline_at=DEADLINE,
            run_ids=RUN_IDS,
            run_spec=RUN_SPEC,
            waves=WAVES,
            workers=4,
            torch_threads=1,
            target_samples=262144,
            pilot_samples=32768,
            segment_samples=65536,
            samples_per_update=2048,
            promotion_status="NOT_AUTHORIZED",
            dynamic_status_source="status.json",
        ),
    )
    for name, target in (("pilot_spec.json", 32768), ("frozen_plan.json", 262144)):
        publish(
            RUN_ROOT / name,
            dict(
                protocol=PROTOCOL,
                target_samples=target,
                arms=["U", "R"],
                training_repeats=3,
                new_start_from_H_and_full_Adam=True,
            ),
        )
    guard = (
        Path("C:/Users/Lenovo/.codex/worktrees/f54-existing-data-reaudit")
        / WORKSPACE.name
        / "runs/ppo_baseline/stage_f54_existing_data_reaudit/original_checkout_guard.json"
    )
    if inventory.get(str(guard), {}).get("sha256") != sha(guard):
        raise ValueError("original guard identity differs")
    with (RUN_ROOT / "original_checkout_guard.json").open("xb") as stream:
        stream.write(guard.read_bytes())
    publish(
        ENGINEERING / "quota_policy_override.json",
        dict(
            protocol=PROTOCOL,
            status="USER_AUTHORIZED",
            authorization_prompt="prompts/105_STAGE_F55S_LEASE_CLOCK_RECOVERY_PROMPT.md",
            authorization_prompt_sha256=sha(
                WORKSPACE / "prompts/105_STAGE_F55S_LEASE_CLOCK_RECOVERY_PROMPT.md"
            ),
            weekly_used_percent_cap=None,
            ordinary_usage_allowed_required=True,
            fresh_observation_required=True,
            deadline_at=DEADLINE,
        ),
    )
    publish(
        ENGINEERING / "safety_policy.json",
        dict(
            protocol=PROTOCOL,
            architecture="OBSERVER_OWNS_DRIVER_PRIVATE_KILL_ON_CLOSE_JOB",
            startup_seconds=300,
            unit_seconds=900,
            max_workers=4,
            torch_threads=1,
            compute_stop_at=COMPUTE_END,
            hard_reap_at=DELIVERY_END,
            writer_exit_at=DEADLINE - 1800,
            observer_exit_at=DEADLINE - 1200,
            network_stop_at=NETWORK_END,
            deadline_at=DEADLINE,
            runtime_additional_protection_forbidden=True,
        ),
    )
    prepare_draws()
    allocate()
    prepare_registry()
    preflight_registry(record=True)
    state("PREPARED")
    return dict(status="PREPARED")


def qualification_commands(stage: str) -> list[list[str]]:
    if stage not in {"V1", "V2"}:
        raise ValueError("unknown qualification")
    from scripts import train_stage_f40 as legacy

    py = sys.executable
    seeds = read(ENGINEERING / "engineering_seed_scope/seed_manifest.json")["namespaces"]
    scripts = sorted(
        set(n for n in legacy.SOURCE_FILES if n.startswith("scripts/") and n.endswith(".py"))
        | {
            p.relative_to(WORKSPACE).as_posix()
            for pattern in (
                "f46_*.py",
                "f47_*.py",
                "f48_*.py",
                "f49_*.py",
                "f50_*.py",
                "f51_*.py",
                "f52_*.py",
                "f53_*.py",
                "f54_*.py",
                "f55_*.py",
                "historical_context_fixtures.py",
                "f55_historical_contexts.py",
                "f42_context.py",
            )
            for p in (WORKSPACE / "scripts").glob(pattern)
        }
    )
    scripts += [
        "validation/source_provenance.py",
        "validation/spawn_probe.py",
        "validation/process_bootstrap/sitecustomize.py",
        "sitecustomize.py",
    ]
    return [
        [
            py,
            "-m",
            "pytest",
            "tests",
            "--import-mode=importlib",
            "--maxfail=1",
            "-p",
            "tests.training.f25_legacy_compat",
            "-p",
            "tests.training.f27_legacy_web_compat",
            "-p",
            "tests.training.f55_legacy_asset_compat",
            "-p",
            "tests.training.f55_collection",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(WORKSPACE / "runs/f55t" / stage.lower()),
            "-o",
            f"cache_dir={ENGINEERING / stage / 'pytest_cache'}",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation", "sitecustomize.py"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            *scripts,
            "tests/training/test_f54.py",
            "tests/training/test_f55_replay.py",
            "tests/training/test_f55_registration.py",
            "tests/training/test_f55_audit.py",
            "tests/training/test_f55_cli.py",
            "tests/training/f55_cli_fixture.py",
            "tests/training/test_f55_runtime.py",
            "tests/training/test_f55_lease_clock_cli.py",
            "tests/training/f55_lease_fixture.py",
            "tests/training/test_stage_f21_holdout_completion.py",
            "tests/training/lifecycle_barriers.py",
            "tests/training/test_f53_ready.py",
            "tests/training/test_f53_contracts.py",
            "tests/training/test_f50.py",
            "tests/training/test_f52.py",
            "tests/training/test_f52_provenance.py",
            "tests/training/test_f52_spawn_inventory.py",
            "tests/training/test_f53_native.py",
            "tests/training/test_stage_f25_training.py",
            "tests/training/test_stage_f29.py",
            "tests/training/test_stage_f21_training.py",
            "tests/training/test_stage_f21_evaluation.py",
            "tests/training/test_f48.py",
            "tests/integration/test_session_paths.py",
            "tests/integration/test_session_fault_evidence.py",
            "tests/training/test_f51.py",
            "tests/training/test_f53_native.py",
            "src/puerto_rico/server/filesystem.py",
            "src/puerto_rico/server/session_journal.py",
            "src/puerto_rico/server/human_session.py",
            "src/puerto_rico/server/human_api.py",
            "tests/training/validation_seeds.py",
            "tests/training/test_stage_f39_f41.py",
            "tests/training/test_f44.py",
            "tests/training/test_f46.py",
            "tests/training/f55_legacy_asset_compat.py",
            "tests/training/f55_collection.py",
            "tests/training/f27_legacy_web_compat.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", str(ENGINEERING / stage / "mypy_src")],
        [
            py,
            "-m",
            "mypy",
            *scripts,
            "--follow-imports=silent",
            "--explicit-package-bases",
            "--cache-dir",
            str(ENGINEERING / stage / "mypy_scripts"),
        ],
        [py, "-m", "compileall", "-q", "src", "scripts", "tests", "validation"],
        [
            py,
            "scripts/play_random_games.py",
            "--games",
            "10",
            "--seed",
            str(seeds[f"{stage}_RANDOM"]["base"]),
        ],
        [
            py,
            "scripts/validate_cross_process_replay.py",
            "--games",
            "2",
            "--seed",
            str(seeds[f"{stage}_REPLAY"]["base"]),
        ],
        [py, "-m", "scripts.f55_instrument", "--stage", stage],
        [py, "-m", "scripts.f55_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def qualification(stage: str) -> dict[str, Any]:
    from scripts.f55_native import run_command

    agent_configuration()
    verify_local_commit()
    if stage == "V1":
        check(DEVELOPMENT_END)
    finish = phase_deadline(stage.lower(), R1_END if stage == "V1" else R2_END)
    check(finish)
    from scripts.f55_historical_contexts import preflight_registry
    from scripts.f55_paths import preflight

    preflight_registry()
    path_proof = preflight(stage)
    publish(ENGINEERING / stage / "temp_path_preflight.json", path_proof)
    from scripts.f55_validation import preflight_seeds

    publish(ENGINEERING / stage / "seed_binding_preflight.json", preflight_seeds(stage))
    started = time.time()
    publish(
        ENGINEERING / stage / "attempt01_claim.json",
        dict(started_at=started, source_sha256=sha(RUN_ROOT / "source_manifest.json")),
    )
    results = []
    for i, command in enumerate(qualification_commands(stage), 1):
        verify_source()
        from scripts.f55_validation import qualification_environment

        environment = qualification_environment(
            stage, ENGINEERING / stage / "pytest_events.jsonl", finish
        )
        result = run_command(command, f"{stage}_{i:02d}", finish, environment)
        publish(ENGINEERING / stage / f"command_{i:02d}.json", result)
        results.append(result)
        state(stage, completed_commands=i)
    # Verify actual executed tests against the preserved original G1 coverage mapping.
    from scripts.f55_testmap import verify_executed

    coverage = verify_executed(ENGINEERING / stage / "pytest_events.jsonl")
    result = dict(
        status="PASS",
        stage=stage,
        results=results,
        coverage=coverage,
        wall_seconds=time.time() - started,
        ended_at=time.time(),
        source_manifest_sha256=sha(RUN_ROOT / "source_manifest.json"),
    )
    publish(RUN_ROOT / f"validation_{stage.lower()}.json", result)
    return result


def quota_gate(stage: str, finish: float) -> dict[str, Any]:
    agent_configuration()
    from scripts.f55_quota import admission_policy

    policy = admission_policy()
    requested = time.time()
    request: dict[str, Any] = dict(
        stage=stage,
        requested_at=requested,
        expires_at=min(finish, requested + 2100),
        maximum_used_percent_exclusive=None,
        quota_policy_sha256=policy["policy_sha256"],
        protocol=PROTOCOL,
    )
    publish(ENGINEERING / "quota_requests" / f"{stage}.json", request)
    path = ENGINEERING / "quota_observations" / f"{stage}.json"
    while not path.exists():
        check(request["expires_at"])
        time.sleep(1)
    value = read(path)
    used = value.get("weekly_used_percent")
    if (
        value.get("source") != "codex_get_usage_limits"
        or type(value.get("observed_at")) not in (int, float)
        or not requested <= value["observed_at"] <= min(time.time() + 5, request["expires_at"])
        or type(used) not in (int, float)
        or not 0 <= used <= 100
        or not value.get("api_evidence")
    ):
        raise ValueError("fresh known quota and authenticated user policy required")
    from scripts.f55_quota import validate_api_evidence

    validate_api_evidence(value)
    return dict(value)


def freeze() -> dict[str, Any]:
    check(DEVELOPMENT_END)
    configuration = agent_configuration()
    accepted = read(ENGINEERING / "handoff_acceptance.json")
    if (
        accepted.get("status") != "ACCEPTED"
        or accepted.get("model") != "gpt-6.1-sol"
        or accepted.get("effort") != "xhigh"
    ):
        raise ValueError("Sol independent acceptance required")
    import hashlib

    from scripts.f55_protocol import canonical, source_files

    preflight = read(ENGINEERING / "final_preflight_contracts.json")
    fingerprint = (
        hashlib.sha256(canonical({n: sha(WORKSPACE / n) for n in source_files()}))
        .hexdigest()
        .upper()
    )
    if (
        preflight.get("status") != "PASS"
        or not preflight.get("all_three_phases_pass")
        or preflight.get("source_fingerprint") != fingerprint
        or preflight.get("registry_sha256") != sha(ENGINEERING / "historical_context_registry.json")
    ):
        raise ValueError("complete preflight must match current frozen candidate")
    spawn = read(ENGINEERING / "spawn_preflight.json")
    inventory = read(ENGINEERING / "spawn_entry_inventory.json")
    if (
        spawn.get("status") != "PASS"
        or inventory.get("unknown")
        or spawn.get("targets") != len(inventory["targets"])
        or spawn.get("source_binding_sha256") != sha(ENGINEERING / "source_binding_manifest.json")
    ):
        raise ValueError("complete real-spawn preflight and source binding required")
    body = read(ENGINEERING / "execution_preflight_result.json")
    if (
        body.get("status") != "PASS"
        or not body.get("all_three_phases_pass")
        or body.get("source_fingerprint") != fingerprint
        or body.get("inventory_sha256") != sha(ENGINEERING / "execution_preflight_inventory.json")
    ):
        raise ValueError("complete real-execution preflight must match source and inventory")
    quota = quota_gate("freeze", DEVELOPMENT_END)
    now = time.time()
    admission = dict(
        decided_at=now,
        required_seconds=9000,
        finish_at=min(R1_END, now + 9000),
        fits=now < DEVELOPMENT_END and now + 9000 <= R1_END,
        quota_observation=quota,
    )
    publish(RUN_ROOT / "v1_admission.json", admission)
    if not admission["fits"]:
        raise TimeoutError("V1 admission refused")
    publish(ENGINEERING / "execution_model.json", configuration)
    frozen = freeze_source()
    local = verify_local_commit()
    publish(ENGINEERING / "local_source_receipt.json", local)
    return dict(
        status="FROZEN",
        files=len(frozen["files"]),
        source_sha256=sha(RUN_ROOT / "source_manifest.json"),
    )


def postcheck() -> dict[str, Any]:
    from scripts import training_process_safety as native

    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("postcheck writer identity unavailable")
    verify_source()
    receipt = read(RUN_ROOT / "report_receipt.json")
    if sha(Path(receipt["report"])) != receipt["report_sha256"]:
        raise ValueError("report content SHA differs")
    for name, digest in receipt["receipts"].items():
        if sha(RUN_ROOT / name) != digest:
            raise ValueError(f"delivery.{name}: SHA differs")
    value = dict(
        status="CONTENT_VERIFIED_PENDING_EXIT",
        report_receipt_sha256=sha(RUN_ROOT / "report_receipt.json"),
        safe_to_sleep=False,
        writer_pid=own.pid,
        writer_created_ticks=own.created_ticks,
        at=time.time(),
    )
    publish(RUN_ROOT / "delivery_postcheck.json", value)
    return value


def prepare_draws() -> None:
    import numpy as np

    path = RUN_ROOT / "bootstrap_draws.npz"
    rng = np.random.default_rng(55055)
    arrays = dict(
        seeds_64=rng.integers(0, 64, (10000, 64)),
        seeds_32=rng.integers(0, 32, (10000, 32)),
        repeats=rng.integers(0, 3, (10000, 3)),
    )
    from scripts.f55_evaluation import save_arrays

    save_arrays(path, arrays)


def preliminary_schedule() -> dict[str, Any]:
    path = RUN_ROOT / "pilot_cal_schedule.json"
    if path.exists():
        return dict(read(path))
    now = time.time()
    if now + 21600 > DATA_END:
        raise TimeoutError("bank/pilot/CAL complete envelope does not fit")
    value = dict(
        decided_at=now,
        bank_finish_at=now + 7200,
        pilot_finish_at=now + 14400,
        cal_finish_at=now + 21600,
    )
    publish(path, value)
    return value


def scientific_gate(stage: str) -> None:
    verify_source()
    first = read(RUN_ROOT / "validation_v1.json")
    if first.get("status") != "PASS" or first.get("source_manifest_sha256") != sha(
        RUN_ROOT / "source_manifest.json"
    ):
        raise ValueError("complete current Q1 required")
    prerequisites = {
        "pilot": ("bank_result.json",),
        "cal": ("pilot_result.json",),
        "admit": ("pilot_result.json", "cal_result.json"),
        "train": (),
        "dev": ("formal_result.json",),
        "v2": ("dev_result.json", "data_integrity.json"),
        "replay": ("validation_v2.json",),
        "statistics": ("fixed_replay.json",),
        "audit": (
            "validation_v2.json",
            "fixed_replay.json",
        ),
    }
    for name in prerequisites.get(stage, ()):
        if read(RUN_ROOT / name).get("status") != "PASS":
            raise ValueError("stage prerequisite failed: " + name)
    if stage in {"train", "dev", "v2", "replay", "statistics", "audit"}:
        admission = read(RUN_ROOT / "formal_admission.json")
        if admission.get("status") != "ACCEPTED" or admission["budget_sha256"] != sha(
            RUN_ROOT / "budget.json"
        ):
            raise ValueError("once-only formal admission missing or changed")
        from scripts.f55_quota import validate_api_evidence

        validate_api_evidence(admission["quota_observation"])


def bank() -> dict[str, Any]:
    scientific_gate("bank")
    from scripts.f55_evaluation import evaluate

    schedule = preliminary_schedule()
    # The first bank stage creates this schedule after the driver's dispatch;
    # shorten its own existing native timer as well as the worker lease.
    from scripts.f55_deadline import arm_native_deadline

    finish = min(schedule["bank_finish_at"], DATA_END)
    arm_native_deadline(finish)
    return evaluate("BANK", finish)


def pilot() -> dict[str, Any]:
    scientific_gate("pilot")
    from scripts.f55_training import run_phase

    return run_phase("PILOT", preliminary_schedule()["pilot_finish_at"])


def calibrate() -> dict[str, Any]:
    scientific_gate("cal")
    from scripts.f55_evaluation import evaluate

    return evaluate("CAL", preliminary_schedule()["cal_finish_at"])


def admit() -> dict[str, Any]:
    scientific_gate("admit")
    check(DATA_END)
    pilot = read(RUN_ROOT / "pilot_result.json")
    cal = read(RUN_ROOT / "cal_result.json")
    if (pilot["samples"], pilot["updates"], cal["games"], cal["tasks"]) != (196608, 96, 448, 112):
        raise ValueError("full pilot/CAL required")
    tasks = read(RUN_ROOT / "cal_task_manifest.json")["tasks"]
    slow: dict[tuple[str, str], float] = {}
    for index, spec in enumerate(tasks):
        row = read(RUN_ROOT / "cal/transactions" / f"{index:05d}.json")
        key = (spec["table_id"], spec["model_id"])
        slow[key] = max(slow.get(key, 0.0), row["wall_seconds"])
    projection = sum(v * (64 if table == "X01" else 32) for (table, _), v in slow.items()) / 4
    value = formal_budget(
        time.time(),
        pilot["wall_seconds"],
        cal["wall_seconds"],
        projection,
        read(RUN_ROOT / "validation_v1.json")["wall_seconds"],
    )
    publish(RUN_ROOT / "budget.json", value)
    if not value["fits"]:
        raise TimeoutError("complete frozen budget does not fit")
    quota = quota_gate("long_task_admission", min(DATA_END, value["leases"]["train"]))
    if time.time() + 900 >= value["leases"]["train"]:
        raise TimeoutError("quota wait consumed training lease")
    publish(
        RUN_ROOT / "formal_admission.json",
        dict(
            status="ACCEPTED", budget_sha256=sha(RUN_ROOT / "budget.json"), quota_observation=quota
        ),
    )
    publish(RUN_ROOT / "phase_schedule.json", dict(train_finish_at=value["leases"]["train"]))
    try:
        from scripts.f55_backup import push

        push("source")
    except Exception as error:
        publish(
            ENGINEERING / "source_backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(error)),
        )
    return {**value, "status": "ACCEPTED"}


def train() -> dict[str, Any]:
    scientific_gate("train")
    from scripts.f55_training import run_phase

    return run_phase("FORMAL", phase_deadline("train", COMPUTE_END))


def evaluate() -> dict[str, Any]:
    scientific_gate("dev")
    from scripts.f55_data import integrity
    from scripts.f55_evaluation import evaluate as run

    result = run("DEV", phase_deadline("dev", COMPUTE_END))
    integrity(phase_deadline("dev", COMPUTE_END))
    return result


def replay() -> dict[str, Any]:
    scientific_gate("replay")
    from scripts.f55_data import replay as run

    return run(phase_deadline("replay", COMPUTE_END))


def statistics() -> dict[str, Any]:
    scientific_gate("statistics")
    from scripts.f55_data import extract
    from scripts.f55_statistics import calculate

    finish = phase_deadline("statistics", COMPUTE_END)
    result = calculate(extract(finish), RUN_ROOT / "bootstrap_draws.npz")
    publish(RUN_ROOT / "sealed/statistics.json", dict(status="COMPUTED_SEALED", statistics=result))
    return dict(status="COMPUTED_SEALED")


def audit() -> dict[str, Any]:
    scientific_gate("audit")
    from scripts.f46_statistics import compare
    from scripts.f55_history import verify_history
    from scripts.f55_independent import extract_original, recompute

    finish = phase_deadline("audit", COMPUTE_END)
    expected = read(RUN_ROOT / "sealed/statistics.json")
    problem = None
    try:
        proof = compare(
            expected["statistics"],
            recompute(extract_original(finish), RUN_ROOT / "bootstrap_draws.npz"),
        )
        publish(
            RUN_ROOT / "independent_numeric_audit.json",
            dict(**proof, method="INDEPENDENT_INTEGER_FRACTION_MULTIPLICITY"),
        )
    except Exception as error:
        problem = error
        publish(ENGINEERING / "numeric_audit_failure.json", dict(error=str(error), at=time.time()))
    verify_source()
    history = verify_history(finish)
    publish(RUN_ROOT / "history_audit.json", history)
    if problem is not None:
        raise problem
    publish(
        RUN_ROOT / "analysis_result.json",
        dict(
            status="VERIFIED", statistics=expected["statistics"], promotion_status="NOT_AUTHORIZED"
        ),
    )
    return dict(status="VERIFIED")


def report(error: str | None = None) -> dict[str, Any]:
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
    receipts = {name: sha(RUN_ROOT / name) for name in names if (RUN_ROOT / name).is_file()}
    missing = [name for name in names if name not in receipts]
    qualified = (
        not error
        and not missing
        and read(RUN_ROOT / "analysis_result.json").get("status") == "VERIFIED"
    )
    analysis = read(RUN_ROOT / "analysis_result.json")["statistics"] if qualified else None
    # A closing quota observation is diagnostics; no new science is admitted here.
    closing = {"status": "NOT_OBSERVED"}
    if time.time() < NETWORK_END and not (ENGINEERING / "quota_requests/closing.json").exists():
        try:
            closing = quota_gate(
                "closing", min(NETWORK_END, phase_deadline("deliver", DELIVERY_END))
            )
        except Exception as closing_error:
            closing = dict(status="UNAVAILABLE", error=str(closing_error))
    publish(ENGINEERING / "closing_quota_result.json", closing)
    reports = WORKSPACE / "reports"
    numbers = [
        int(p.name.split("_", 1)[0])
        for p in reports.glob("*_REPORT.md")
        if p.name.split("_", 1)[0].isdigit()
    ]
    number = max(numbers, default=0) + 1
    path = reports / f"{number:02d}_STAGE_F55S_LEASE_CLOCK_RECOVERY_REPORT.md"
    summary = dict(
        scientific_status="VERIFIED" if qualified else "NOT_ASSESSED",
        error=error,
        missing=missing,
        receipt_sha256=receipts,
        source_sha256=sha(RUN_ROOT / "source_manifest.json")
        if (RUN_ROOT / "source_manifest.json").exists()
        else None,
        promotion_status="NOT_AUTHORIZED",
        deadline_at=DEADLINE,
        safe_to_sleep=False,
        external_exit_status="PENDING",
        interpretation=analysis["interpretation"] if analysis else None,
    )
    lines = [
        "# F55 role-state replay training",
        "",
        "H remains recommended; F21 default; promotion NOT_AUTHORIZED.",
        "",
        "Effects apply to three training repeats and four fixed tables only.",
        "",
        "```json",
        json.dumps(summary, ensure_ascii=True, indent=2),
        "```",
    ]
    if analysis:
        lines += ["", "| Table | R-U first-place pp | Method 95% interval pp |", "|---|---:|---|"]
        for table in ("X01", "X02", "M13_EXPERT_TRIPLE", "D01"):
            effect = analysis["tables"][table]["effects"]["first"]["R_minus_U"]
            lo, hi = effect["cross_repeat_sensitivity_95_ci"]
            lines.append(
                f"| {table} | {100 * effect['point']:.6f} | {100 * lo:.6f}, {100 * hi:.6f} |"
            )
    with path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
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
    publish(RUN_ROOT / "report_receipt.json", receipt)
    from scripts.f55_backup import terminal_report

    terminal_report(path)
    return receipt


def main() -> int:
    from scripts import training_process_safety as native
    from scripts.f55_deadline import arm_native_deadline
    from scripts.f55_native import register

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=(
            "prepare",
            "freeze",
            "v1",
            "bank",
            "pilot",
            "cal",
            "admit",
            "train",
            "dev",
            "v2",
            "replay",
            "statistics",
            "audit",
            "deliver",
            "postcheck",
        ),
    )
    stage = parser.parse_args().stage
    agent_configuration()
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("stage identity unknown")
    register(own, "stage/" + stage)
    fixed = {
        "prepare": DEVELOPMENT_END,
        "freeze": DEVELOPMENT_END,
        "v1": R1_END,
        "bank": DATA_END,
        "pilot": DATA_END,
        "cal": DATA_END,
        "admit": DATA_END,
        "train": COMPUTE_END,
        "dev": COMPUTE_END,
        "v2": R2_END,
        "replay": COMPUTE_END,
        "statistics": COMPUTE_END,
        "audit": COMPUTE_END,
        "deliver": DELIVERY_END,
        "postcheck": DEADLINE - 1200,
    }[stage]
    arm_native_deadline(
        min(time.time() + 1800, fixed) if stage == "prepare" else phase_deadline(stage, fixed)
    )
    if stage == "v2":
        scientific_gate(stage)
    if stage not in {"prepare", "freeze", "deliver", "postcheck"}:
        verify_source()
    actions = dict(
        prepare=prepare,
        freeze=freeze,
        v1=lambda: qualification("V1"),
        bank=bank,
        pilot=pilot,
        cal=calibrate,
        admit=admit,
        train=train,
        dev=evaluate,
        v2=lambda: qualification("V2"),
        replay=replay,
        statistics=statistics,
        audit=audit,
        deliver=report,
        postcheck=postcheck,
    )
    value = actions[stage]()
    print(json.dumps(dict(stage=stage, status=value["status"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
