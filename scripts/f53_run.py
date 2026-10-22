"""F53 READY repair and two engineering qualifications; scientific effects remain sealed."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f53_context import (
    COMPUTE_END,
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
    WORKSPACE,
    fs_path,
    read,
    window,
)
from scripts.f53_history import history_snapshot
from scripts.f53_protocol import (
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
    from scripts.f53_context import ORIGIN_SOURCE_SHA, T0
    from scripts.f53_seeds import allocate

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
            planning_origin="2026-10-22T15:30:02.277+08:00",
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
            earliest_request_at="2026-10-22T07:30:02.277Z",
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
    from scripts.f53_historical_contexts import preflight_registry, prepare_registry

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
                "historical_context_fixtures.py",
                "f53_historical_contexts.py",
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
            "tests.training.f53_legacy_asset_compat",
            "-p",
            "tests.training.f53_collection",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(WORKSPACE / "runs/f53t" / stage.lower()),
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
            "tests/training/f53_legacy_asset_compat.py",
            "tests/training/f53_collection.py",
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
        [py, "-m", "scripts.f53_instrument", "--stage", stage],
        [py, "-m", "scripts.f53_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def qualification(stage: str) -> dict[str, Any]:
    from scripts.f53_native import run_command

    agent_configuration()
    verify_local_commit()
    if stage == "V1":
        check(DEVELOPMENT_END)
    finish = phase_deadline(stage.lower(), R1_END if stage == "V1" else R2_END)
    check(finish)
    from scripts.f53_historical_contexts import preflight_registry
    from scripts.f53_paths import preflight

    preflight_registry()
    path_proof = preflight(stage)
    publish(ENGINEERING / stage / "temp_path_preflight.json", path_proof)
    from scripts.f53_validation import preflight_seeds

    publish(ENGINEERING / stage / "seed_binding_preflight.json", preflight_seeds(stage))
    started = time.time()
    publish(
        ENGINEERING / stage / "attempt01_claim.json",
        dict(started_at=started, source_sha256=sha(RUN_ROOT / "source_manifest.json")),
    )
    results = []
    for i, command in enumerate(qualification_commands(stage), 1):
        verify_source()
        from scripts.f53_validation import qualification_environment

        environment = qualification_environment(
            stage, ENGINEERING / stage / "pytest_events.jsonl", finish
        )
        result = run_command(command, f"{stage}_{i:02d}", finish, environment)
        publish(ENGINEERING / stage / f"command_{i:02d}.json", result)
        results.append(result)
        state(stage, completed_commands=i)
    # Verify actual executed tests against the preserved original G1 coverage mapping.
    from scripts.f53_testmap import verify_executed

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
    from scripts.f53_quota import admission_policy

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
    from scripts.f53_quota import validate_api_evidence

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

    from scripts.f53_protocol import canonical, source_files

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
        from scripts.f53_backup import push

        push("source")
    except Exception as backup_error:
        publish(
            ENGINEERING / "source_backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(backup_error), at=time.time()),
        )
    return budget


def report(error: str | None = None) -> dict[str, Any]:
    from scripts.f53_delivery import minimal_failure, registered_diagnostics

    names = ("validation_v1.json", "validation_v2.json")
    receipts = {n: sha(RUN_ROOT / n) for n in names if (RUN_ROOT / n).exists()}
    verified = all(n in receipts and read(RUN_ROOT / n)["status"] == "PASS" for n in names)
    success = error is None and verified
    missing = [n for n in names if n not in receipts]
    if not success and not (ENGINEERING / "delivery/minimal_failure.json").exists():
        minimal_failure(
            ENGINEERING / "delivery",
            failure={"error": error or "incomplete"},
            deadline=DEADLINE,
            receipts=receipts,
            missing=missing,
        )
    number = (
        max(
            int(p.name.split("_")[0])
            for p in (WORKSPACE / "reports").glob("*.md")
            if p.name.split("_")[0].isdigit()
        )
        + 1
    )
    path = WORKSPACE / "reports" / f"{number}_STAGE_F53_ENGINEERING_QUALIFICATION_REPORT.md"
    details = dict(
        execution_status="QUALIFIED_PENDING_EXTERNAL_EXIT" if success else "INCOMPLETE",
        engineering_status="VERIFIED"
        if success
        else "V1_VERIFIED_V2_NOT_COMPLETED"
        if "validation_v1.json" in receipts
        else "NOT_VERIFIED",
        supplemental_analysis_status="SEALED_NOT_RUN",
        data_integrity_status="NOT_RUN",
        scientific_games=0,
        scientific_updates=0,
        original_games_retained=6400,
        original_CAL_games_retained=640,
        promotion_status="NOT_AUTHORIZED",
        error=error,
        missing=missing,
        receipts=receipts,
        deadline_at=DEADLINE,
        safe_to_sleep=False,
        old_failure_statuses="PRESERVED_F46_THROUGH_F52",
        qualification={n: read(RUN_ROOT / n) for n in receipts},
        budget=read(RUN_ROOT / "budget.json") if (RUN_ROOT / "budget.json").exists() else None,
        development_preflight_sha256=sha(ENGINEERING / "execution_preflight_result.json"),
        source_manifest_sha256=sha(RUN_ROOT / "source_manifest.json"),
        native_exit="PENDING_OBSERVER_AND_CHAT_EXTERNAL_PROOF",
        recommendation="H",
        default_model="F21",
    )
    content = "# F53 engineering qualification\n\n"
    content += (
        "READY scheduling is controlled only in tests. "
        "Assertions and raw SHA checks remain strict. "
    )
    content += (
        "F46 CAL640 and DEV6400 remain sealed; no scientific analysis or promotion was run.\n\n"
    )
    fence = chr(96) * 3
    content += (
        fence + "json\n" + json.dumps(details, indent=2, ensure_ascii=True) + "\n" + fence + "\n"
    )
    with fs_path(path).open("x", encoding="utf-8") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    receipt = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(path),
        report_sha256=sha(path),
        result="ENGINEERING_QUALIFIED" if success else "INCOMPLETE",
        receipts=receipts,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(RUN_ROOT / "report_receipt.json", receipt)
    try:
        registered_diagnostics(ENGINEERING / "delivery", min(DELIVERY_END, time.time() + 30))
    except Exception as exc:
        publish(
            ENGINEERING / "delivery/diagnostics_unavailable.json",
            dict(status="UNAVAILABLE", error=str(exc)),
        )
    try:
        from scripts.f53_backup import terminal_report

        terminal_report(path)
    except Exception as exc:
        publish(
            ENGINEERING / "delivery/backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(exc)),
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


def main() -> int:
    from scripts import training_process_safety as native
    from scripts.f38_native_deadline import arm_native_deadline
    from scripts.f53_native import register

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=("prepare", "freeze", "v1", "admit", "v2", "deliver", "postcheck")
    )
    stage = parser.parse_args().stage
    agent_configuration("repair" if stage == "prepare" else "execution")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("stage native identity unknown")
    register(own, "stage/" + stage)
    limits = dict(
        prepare=DEVELOPMENT_END,
        freeze=DEVELOPMENT_END,
        v1=R1_END,
        admit=R1_END,
        v2=R2_END,
        deliver=DELIVERY_END,
        postcheck=DEADLINE - 1200,
    )
    arm_native_deadline(phase_deadline(stage, limits[stage]))
    if stage not in {"prepare", "freeze", "deliver", "postcheck"}:
        verify_source()
        from validation.source_provenance import current

        if current().manifest_sha256 != sha(ENGINEERING / "source_binding_manifest.json"):
            raise ValueError("stage source bootstrap binding differs")
    actions = dict(
        prepare=prepare,
        freeze=freeze,
        v1=lambda: qualification("V1"),
        admit=admit,
        v2=lambda: qualification("V2"),
        deliver=report,
        postcheck=postcheck,
    )
    result = actions[stage]()
    print(json.dumps({"stage": stage, "status": result.get("status", "DONE")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
