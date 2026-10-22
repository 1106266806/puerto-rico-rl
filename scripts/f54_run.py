"""F54 full existing-data supplemental audit behind new frozen qualifications."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f54_context import (
    AUDIT_END,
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
    STATS_END,
    WORKSPACE,
    fs_path,
    read,
    window,
)
from scripts.f54_history import history_snapshot, verify_history
from scripts.f54_protocol import (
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
    from scripts.f54_context import ORIGIN_SOURCE_SHA, T0
    from scripts.f54_seeds import allocate

    check(DEVELOPMENT_END)
    publish(
        RUN_ROOT / "implementation_window.json",
        dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            window_id="0001",
            started_at=T0,
            actual_started_at=time.time(),
            deadline_at=DEADLINE,
            planning_origin="2026-10-23T01:36:24.033+08:00",
            historical_planning_origin="2026-10-20T14:30:08.238+08:00",
        ),
    )
    window()
    publish(ENGINEERING / "repair_model.json", agent_configuration("repair"))
    if sha(INPUT_ROOT / "source_manifest.json") != ORIGIN_SOURCE_SHA:
        raise ValueError("frozen F46 source identity differs")
    paths = [
        INPUT_ROOT / n
        for n in (
            "source_manifest.json",
            "bootstrap_draws.npz",
            "input_manifest.json",
            "seed_manifest.json",
            "implementation_window.json",
            "cal_task_manifest.json",
            "dev_task_manifest.json",
            "cal_result.json",
            "dev_result.json",
            "validation_g1.json",
        )
    ]
    old_inputs = read(INPUT_ROOT / "input_manifest.json")
    publish(
        RUN_ROOT / "input_manifest.json",
        dict(
            protocol=PROTOCOL,
            scope=SCOPE,
            origin_root=str(INPUT_ROOT),
            origin_artifacts={str(p): sha(p) for p in paths},
            model_sources=old_inputs["model_sources"],
            original_execution_status="INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
        ),
    )
    publish(
        RUN_ROOT / "manifest.json",
        dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            started_at=T0,
            deadline_at=DEADLINE,
            dynamic_status_source="status.json",
            qualifications=["V1", "V2"],
            scientific_new_games=0,
            scientific_new_updates=0,
            supplemental_analysis_status="SEALED",
            promotion_status="NOT_AUTHORIZED",
        ),
    )
    original_guard = INPUT_ROOT / "original_checkout_guard.json"
    with (RUN_ROOT / "original_checkout_guard.json").open("xb") as stream:
        stream.write(original_guard.read_bytes())
    publish(
        ENGINEERING / "planning_origin.json",
        dict(
            earliest_request_at="2026-10-22T17:36:24.033Z",
            historical_planning_origin="2026-10-20T14:30:08.238+08:00",
            source="actual_thread_user_message",
            deadline_at=DEADLINE,
        ),
    )
    history_snapshot(DEVELOPMENT_END)
    allocate()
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
    from scripts.f54_historical_contexts import preflight_registry, prepare_registry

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
                "historical_context_fixtures.py",
                "f54_historical_contexts.py",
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
            "tests.training.f54_legacy_asset_compat",
            "-p",
            "tests.training.f54_collection",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(WORKSPACE / "runs/f54t" / stage.lower()),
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
            "tests/training/f54_legacy_asset_compat.py",
            "tests/training/f54_collection.py",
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
        [py, "-m", "scripts.f54_instrument", "--stage", stage],
        [py, "-m", "scripts.f54_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def qualification(stage: str) -> dict[str, Any]:
    from scripts.f54_native import run_command

    agent_configuration()
    verify_local_commit()
    if stage == "V1":
        check(DEVELOPMENT_END)
    finish = phase_deadline(stage.lower(), R1_END if stage == "V1" else R2_END)
    check(finish)
    from scripts.f54_historical_contexts import preflight_registry
    from scripts.f54_paths import preflight

    preflight_registry()
    path_proof = preflight(stage)
    publish(ENGINEERING / stage / "temp_path_preflight.json", path_proof)
    from scripts.f54_validation import preflight_seeds

    publish(ENGINEERING / stage / "seed_binding_preflight.json", preflight_seeds(stage))
    started = time.time()
    publish(
        ENGINEERING / stage / "attempt01_claim.json",
        dict(started_at=started, source_sha256=sha(RUN_ROOT / "source_manifest.json")),
    )
    results = []
    for i, command in enumerate(qualification_commands(stage), 1):
        verify_source()
        from scripts.f54_validation import qualification_environment

        environment = qualification_environment(
            stage, ENGINEERING / stage / "pytest_events.jsonl", finish
        )
        result = run_command(command, f"{stage}_{i:02d}", finish, environment)
        publish(ENGINEERING / stage / f"command_{i:02d}.json", result)
        results.append(result)
        state(stage, completed_commands=i)
    # Verify actual executed tests against the preserved original G1 coverage mapping.
    from scripts.f54_testmap import verify_executed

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
    from scripts.f54_quota import admission_policy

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
    from scripts.f54_quota import validate_api_evidence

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

    from scripts.f54_protocol import canonical, source_files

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


def admit() -> dict[str, Any]:
    agent_configuration()
    verify_source()
    check(R1_END)
    v1 = read(RUN_ROOT / "validation_v1.json")
    if v1["status"] != "PASS" or len(v1["results"]) != 12:
        raise ValueError("full V1 required")
    budget = formal_budget(time.time(), v1["wall_seconds"])
    if budget["fits"]:
        budget["quota_observation"] = quota_gate("long_task_admission", R1_END)
    else:
        budget["quota_observation"] = {"status": "NOT_REQUESTED_TIME_REJECTED"}
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise TimeoutError("one frozen budget does not fit; no recomputation")
    try:
        from scripts.f54_backup import push

        push("source")
    except Exception as backup_error:
        publish(
            ENGINEERING / "source_backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(backup_error), at=time.time()),
        )
    return budget


def sealed_statistics() -> dict[str, Any]:
    from scripts.f54_data import extract
    from scripts.f54_statistics import calculate

    for name in (
        "validation_v1.json",
        "validation_v2.json",
        "data_integrity.json",
        "fixed_replay.json",
    ):
        if read(RUN_ROOT / name)["status"] != "PASS":
            raise ValueError(f"sealed analysis gate failed: {name}")
    matrices, behavior = extract(phase_deadline("statistics", STATS_END))
    result = dict(
        status="COMPUTED_SEALED",
        statistics=calculate(matrices, INPUT_ROOT / "bootstrap_draws.npz"),
        behavior_totals=behavior,
        source_sha256=sha(RUN_ROOT / "source_manifest.json"),
    )
    publish(RUN_ROOT / "sealed/analysis_result.json", result)
    return dict(status="COMPUTED_SEALED")


def audit() -> dict[str, Any]:
    from scripts.f46_statistics import compare
    from scripts.f54_data import verify_inputs
    from scripts.f54_independent import extract_original, recompute

    finish = phase_deadline("audit", AUDIT_END)
    verify_inputs(finish)
    error = None
    try:
        matrices, behavior = extract_original(finish)
        expected = read(RUN_ROOT / "sealed/analysis_result.json")
        result = compare(
            expected["statistics"],
            recompute(matrices, INPUT_ROOT / "bootstrap_draws.npz"),
            "statistics",
        )
        compare(expected["behavior_totals"], behavior, "behavior_totals")
        publish(
            RUN_ROOT / "independent_numeric_audit.json",
            dict(**result, method="REEXTRACTED_INTEGER_FRACTION_MULTIPLICITY", at=time.time()),
        )
    except Exception as exc:
        error = exc
        publish(
            RUN_ROOT / "independent_numeric_audit.json",
            dict(status="FAIL", error=str(exc), at=time.time()),
        )
    # A numeric discrepancy never suppresses the separate history verification.
    history = verify_history(finish)
    publish(RUN_ROOT / "history_audit.json", history)
    if error is not None:
        raise error
    return dict(status="PASS")


def release() -> dict[str, Any]:
    required = (
        "validation_v1.json",
        "validation_v2.json",
        "data_integrity.json",
        "fixed_replay.json",
        "independent_numeric_audit.json",
        "history_audit.json",
    )
    verify_source()
    check(phase_deadline("release", AUDIT_END))
    for name in required:
        if read(RUN_ROOT / name)["status"] != "PASS":
            raise ValueError(f"effect release blocked by {name}")
    value = dict(
        read(RUN_ROOT / "sealed/analysis_result.json"),
        status="VERIFIED",
        supplemental_analysis_status="VERIFIED",
        original_execution_status="INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
        previous_execution_status="INCOMPLETE_Q1_FAILED",
        original_F48_status="INCOMPLETE_R1_PYTEST_INTERNAL_ERROR",
        original_F49_status="FAILED_E1_SEED_NAMESPACE",
        original_F50_status="INCOMPLETE_V1_FAILED",
        promotion_status="NOT_AUTHORIZED",
        recommendation="H",
        default_model="F21",
        qualifying_receipts={n: sha(RUN_ROOT / n) for n in required},
    )
    publish(RUN_ROOT / "supplemental_analysis.json", value)
    return dict(status="RELEASED")


def report(error: str | None = None) -> dict[str, Any]:
    from scripts.f54_delivery import minimal_failure, registered_diagnostics

    success = error is None and (RUN_ROOT / "supplemental_analysis.json").exists()
    names = (
        "validation_v1.json",
        "validation_v2.json",
        "data_integrity.json",
        "fixed_replay.json",
        "independent_numeric_audit.json",
        "history_audit.json",
        "supplemental_analysis.json",
    )
    receipts = {n: sha(RUN_ROOT / n) for n in names if (RUN_ROOT / n).exists()}
    missing = [n for n in names if n not in receipts]
    if success:
        analysis = read(RUN_ROOT / "supplemental_analysis.json")
        if (
            missing
            or analysis.get("status") != "VERIFIED"
            or any(read(RUN_ROOT / n).get("status") != "PASS" for n in names[:-1])
        ):
            success = False
            error = "published analysis qualifying receipts are incomplete or invalid"
        elif analysis.get("qualifying_receipts") != {n: receipts[n] for n in names[:-1]}:
            success = False
            error = "published analysis qualifying receipt hashes differ"
    if not success and not (ENGINEERING / "delivery/minimal_failure.json").exists():
        minimal_failure(
            ENGINEERING / "delivery",
            failure=dict(error=error or "incomplete"),
            deadline=DEADLINE,
            receipts=receipts,
            missing=missing,
        )
    # Content and its SHA receipt are always written before optional Git commands.
    number = (
        max(
            int(p.name.split("_")[0])
            for p in (WORKSPACE / "reports").glob("*.md")
            if p.name.split("_")[0].isdigit()
        )
        + 1
    )
    path = WORKSPACE / "reports" / f"{number}_STAGE_F54_SUPPLEMENTAL_REAUDIT_REPORT.md"
    details = dict(
        execution_status=(
            "QUALIFIED_PENDING_EXTERNAL_EXIT"
            if success
            else "INCOMPLETE_TIME_BUDGET"
            if (
                (RUN_ROOT / "validation_v1.json").exists()
                and (RUN_ROOT / "budget.json").exists()
                and not read(RUN_ROOT / "budget.json")["fits"]
            )
            else "INCOMPLETE"
        ),
        engineering_status=(
            "VERIFIED"
            if all(
                (RUN_ROOT / n).exists() and read(RUN_ROOT / n).get("status") == "PASS"
                for n in ("validation_v1.json", "validation_v2.json")
            )
            else "Q1_VERIFIED"
            if (RUN_ROOT / "validation_v1.json").exists()
            else "NOT_VERIFIED"
        ),
        data_integrity_status=(
            "VERIFIED"
            if (RUN_ROOT / "data_integrity.json").exists()
            and read(RUN_ROOT / "data_integrity.json").get("status") == "PASS"
            else "NOT_VERIFIED"
        ),
        old_failure_statuses="F46_THROUGH_F52_PRESERVED;F53_ENGINEERING_COMPLETE",
        supplemental_analysis_status="VERIFIED" if success else "SEALED",
        original_execution_status="INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
        previous_execution_status="INCOMPLETE_Q1_FAILED",
        original_F48_status="INCOMPLETE_R1_PYTEST_INTERNAL_ERROR",
        original_F49_status="FAILED_E1_SEED_NAMESPACE",
        original_F50_status="INCOMPLETE_V1_FAILED",
        error=error,
        missing=missing,
        receipts=receipts,
        new_scientific_games=0,
        new_scientific_updates=0,
        deadline_at=DEADLINE,
        promotion_status="NOT_AUTHORIZED",
        safe_to_sleep=False,
        original_failure=dict(
            session_path=(
                "Windows temporary manifest path >=260 failed before publication; "
                "extended IO paths verified"
            ),
            pause_test=(
                "pause injection was re-armed after resume; consumed and requested "
                "states now separate"
            ),
            delivery=(
                "optional Git failure preceded content publication; minimal evidence "
                "now precedes diagnostics"
            ),
            seed_binding=(
                "F49 E1_REPLAY was incorrectly read as legacy G1_REPLAY; "
                "explicit authenticated binding now required"
            ),
            original_git_exit=(
                "0xC0000142; original Windows initialization cause remains unconfirmed"
            ),
        ),
        model_sources=read(RUN_ROOT / "input_manifest.json")["model_sources"],
        quota_observations={
            p.stem: {
                **{
                    key: value.get(key)
                    for key in ("source", "observed_at", "weekly_used_percent", "resets_at")
                },
                "local_raw_evidence_sha256": sha(p),
            }
            for p in (ENGINEERING / "quota_observations").glob("*.json")
            for value in [read(p)]
        },
        qualification={
            name: dict(
                status=read(RUN_ROOT / name)["status"],
                wall_seconds=read(RUN_ROOT / name)["wall_seconds"],
                coverage=read(RUN_ROOT / name)["coverage"],
            )
            for name in ("validation_v1.json", "validation_v2.json")
            if (RUN_ROOT / name).exists()
        },
        engineering_instruments={
            directory.name: {
                "result": read(directory / "instrument_result.json")
                if (directory / "instrument_result.json").exists()
                else {"status": "NOT_COMPLETED", "counts": "UNVERIFIED_SEE_RECEIPTS"},
                "evidence": {
                    name: sha(directory / name)
                    for name in (
                        "instrument_result.json",
                        "instrument_postcheck.json",
                        "source_manifest.json",
                    )
                    if (directory / name).exists()
                },
                "scientific_samples": 0,
            }
            for directory in sorted(ENGINEERING.glob("instrument_*"))
            if directory.is_dir()
        },
        legacy_pytest_engineering=(
            "Additional historical test fixtures are preserved under each qualification's "
            "pytest_tmp; their work is not included in scientific samples or in the named "
            "instrument counters. Do not infer a whole-suite inference total from those counters."
        ),
        asset_policy=(
            "weights, original shards and traces are local ignored assets; Git "
            "backup covers code/reports only"
        ),
        external_exit_evidence=(
            "engineering/external_postcheck_result.json plus chat-side "
            "full-population double native snapshots"
        ),
    )
    for name in (
        "budget.json",
        "data_integrity.json",
        "fixed_replay.json",
        "independent_numeric_audit.json",
        "history_audit.json",
    ):
        if (RUN_ROOT / name).exists():
            value = read(RUN_ROOT / name)
            if name == "budget.json" and "quota_observation" in value:
                raw_quota = value["quota_observation"]
                value = {
                    **value,
                    "quota_observation": {
                        key: raw_quota.get(key)
                        for key in ("source", "observed_at", "weekly_used_percent", "resets_at")
                    },
                    "local_raw_budget_sha256": sha(RUN_ROOT / name),
                }
            details[name.removesuffix(".json")] = value
    text = "# F54 supplemental re-audit\n\n"
    text += (
        "F46 failure history is preserved. H remains recommended; F21 remains "
        "default. No promotion is authorized.\n\n"
    )
    if success:
        analysis = read(RUN_ROOT / "supplemental_analysis.json")
        stats = analysis["statistics"]
        text += (
            "Verified mechanism results apply only to the four preregistered "
            "tables and three fixed C endpoints. "
            "M13_EXPERT_TRIPLE does not represent the M13 group.\n\n"
        )
        text += "Interpretation: " + stats["interpretation"] + "\n\n"
        text += (
            "| X01 first-place effect | Point (percentage points) | Descriptive "
            "95% interval |\n|---|---:|---|\n"
        )
        for key in ("rescue", "damage"):
            row = stats["primary"][key]
            text += (
                f"| {key} | {100 * row['point']:.6f} | "
                f"{100 * row['descriptive_95_ci'][0]:.6f}, "
                f"{100 * row['descriptive_95_ci'][1]:.6f} |\n"
            )
        details["verified_analysis"] = analysis
    else:
        text += (
            "Effects remain sealed. Missing checks are NOT_COMPLETED; saved "
            "transactions are retained without filling gaps or adding samples.\n\n"
        )
    text += (
        "\nContent is written before optional Git diagnostics. Backup and "
        "external-exit receipts are separate and cannot turn a failed qualification into PASS.\n\n"
    )
    text += "```json\n" + json.dumps(details, indent=2, ensure_ascii=True) + "\n```\n"
    with fs_path(path).open("x", encoding="utf-8") as stream:
        stream.write(text + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    receipt = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(path),
        report_sha256=sha(path),
        result="QUALIFIED" if success else "INCOMPLETE",
        receipts=receipts,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(RUN_ROOT / "report_receipt.json", receipt)
    try:
        registered_diagnostics(ENGINEERING / "delivery", min(DELIVERY_END, time.time() + 30))
    except Exception as diagnostics_error:
        publish(
            ENGINEERING / "delivery/diagnostics_unavailable.json",
            dict(status="UNAVAILABLE", error=str(diagnostics_error)),
        )
    try:
        from scripts.f54_backup import terminal_report

        terminal_report(path)
    except Exception as backup_error:
        publish(
            ENGINEERING / "delivery/backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(backup_error), at=time.time()),
        )
    return receipt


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


def stage_gate(stage: str) -> None:
    """Direct CLI stages cannot bypass the unique frozen driver's prerequisites."""
    prerequisites = {
        "replay": (("data_integrity.json", "PASS"),),
        "v2": (("data_integrity.json", "PASS"), ("fixed_replay.json", "PASS")),
        "audit": (("sealed/analysis_result.json", "COMPUTED_SEALED"),),
    }
    if stage in {"data", "replay", "v2", "statistics", "audit", "release"}:
        budget = read(RUN_ROOT / "budget.json")
        if not budget.get("fits") or "quota_observation" not in budget:
            raise ValueError("qualified one-time budget and fresh quota required")
        from scripts.f54_quota import validate_api_evidence

        validate_api_evidence(budget["quota_observation"])
        first = read(RUN_ROOT / "validation_v1.json")
        if first.get("status") != "PASS" or first.get("source_manifest_sha256") != sha(
            RUN_ROOT / "source_manifest.json"
        ):
            raise ValueError("current frozen Q1 receipt required")
    for name, status in prerequisites.get(stage, ()):
        if read(RUN_ROOT / name).get("status") != status:
            raise ValueError(f"stage.{stage}: prerequisite {name} expected={status}")


def main() -> int:
    from scripts import training_process_safety as native
    from scripts.f38_native_deadline import arm_native_deadline
    from scripts.f54_native import register

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=(
            "prepare",
            "freeze",
            "v1",
            "admit",
            "data",
            "replay",
            "v2",
            "statistics",
            "audit",
            "release",
            "deliver",
            "postcheck",
        ),
    )
    stage = parser.parse_args().stage
    if stage == "prepare":
        agent_configuration("repair")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("stage writer identity unknown")
    register(own, "stage/" + stage)
    limits = dict(
        prepare=DEVELOPMENT_END,
        freeze=DEVELOPMENT_END,
        v1=R1_END,
        admit=R1_END,
        data=DATA_END,
        replay=DATA_END,
        v2=R2_END,
        statistics=STATS_END,
        audit=AUDIT_END,
        release=AUDIT_END,
        deliver=DELIVERY_END,
        postcheck=DEADLINE - 1200,
    )
    arm_native_deadline(phase_deadline(stage, limits[stage]))
    if stage not in {"prepare", "deliver", "postcheck"}:
        agent_configuration()
    if stage not in {"prepare", "freeze", "deliver", "postcheck"}:
        verify_source()
        from validation.source_provenance import current

        if current().manifest_sha256 != sha(ENGINEERING / "source_binding_manifest.json"):
            raise ValueError("stage execution source bootstrap binding differs")
    from scripts.f54_data import integrity, replay

    actions = dict(
        prepare=prepare,
        freeze=freeze,
        v1=lambda: qualification("V1"),
        admit=admit,
        data=lambda: integrity(phase_deadline("data", DATA_END), RUN_ROOT),
        replay=lambda: replay(phase_deadline("replay", DATA_END), RUN_ROOT),
        v2=lambda: qualification("V2"),
        statistics=sealed_statistics,
        audit=audit,
        release=release,
        deliver=report,
        postcheck=postcheck,
    )
    stage_gate(stage)
    value = actions[stage]()
    print(json.dumps({"stage": stage, "status": value.get("status", "DONE")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
