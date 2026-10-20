"""F49 single engineering gate and optional read-only integrity; effects stay sealed."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f49_context import (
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
    WORKSPACE,
    read,
    window,
)
from scripts.f49_protocol import (
    agent_configuration,
    check,
    env,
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
    from scripts.f49_context import ORIGIN_SOURCE_SHA, T0
    from scripts.f49_seeds import allocate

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
            planning_origin="2026-10-20T14:30:08.238+08:00",
        ),
    )
    window()
    publish(ENGINEERING / "execution_model.json", agent_configuration())
    if sha(INPUT_ROOT / "source_manifest.json") != ORIGIN_SOURCE_SHA:
        raise ValueError("frozen F46 source identity differs")
    paths = [
        INPUT_ROOT / n
        for n in (
            "source_manifest.json",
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
            qualifications=["E1"],
            scientific_new_games=0,
            scientific_new_updates=0,
            supplemental_analysis_status="SEALED_NOT_RUN",
            promotion_status="NOT_AUTHORIZED",
        ),
    )
    # Authenticated copies are unit-test inputs only, never new execution windows.
    index: dict[str, Any] = {}
    for name in (
        "input_manifest.json",
        "seed_manifest.json",
        "source_manifest.json",
        "implementation_window.json",
    ):
        source = INPUT_ROOT / name
        destination = WORKSPACE / "runs/ppo_baseline/stage_f46_bidirectional_role_swap" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(source.read_bytes())
        index[str(destination.relative_to(WORKSPACE))] = dict(
            origin=str(source), sha256=sha(source)
        )
    for stage, folder in ((47, "f47-f46-repair-and-reaudit"), (48, "f48-session-path-repair")):
        stem = (
            "stage_f47_f46_repair_and_reaudit"
            if stage == 47
            else "stage_f48_session_path_repair_and_reaudit"
        )
        original = (
            Path("C:/Users/Lenovo/.codex/worktrees")
            / folder
            / WORKSPACE.name
            / "runs/ppo_baseline"
            / stem
        )
        source = original / "implementation_window.json"
        destination = WORKSPACE / "runs/ppo_baseline" / stem / source.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(source.read_bytes())
        index[str(destination.relative_to(WORKSPACE))] = dict(
            origin=str(source), sha256=sha(source), purpose="READ_ONLY_HISTORICAL_UNIT_FIXTURE"
        )
    publish(
        ENGINEERING / "legacy_f46_fixture_index.json",
        dict(status="VERIFIED_READONLY_FIXTURE_COPY", files=index),
    )
    original_guard = INPUT_ROOT / "original_checkout_guard.json"
    with (RUN_ROOT / "original_checkout_guard.json").open("xb") as stream:
        stream.write(original_guard.read_bytes())
    previous = (
        Path("C:/Users/Lenovo/.codex/worktrees/f48-session-path-repair")
        / WORKSPACE.name
        / "runs/ppo_baseline/stage_f48_session_path_repair_and_reaudit/protected_inventory.json"
    )
    previous_bytes = previous.read_bytes()
    with (RUN_ROOT / "protected_inventory.json").open("xb") as stream:
        stream.write(previous_bytes)
    publish(
        ENGINEERING / "inherited_history_receipt.json",
        dict(
            status="INHERITED_NOT_REAUDITED",
            origin=str(previous),
            sha256=sha(previous),
            files=len(read(previous)["files"]),
        ),
    )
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
            compute_stop_at=DATA_END + 900,
            hard_reap_at=DELIVERY_END,
            writer_exit_at=DEADLINE - 1800,
            observer_exit_at=DEADLINE - 1200,
            network_stop_at=NETWORK_END,
            deadline_at=DEADLINE,
            runtime_additional_protection_forbidden=True,
        ),
    )
    state("PREPARED")
    return dict(status="PREPARED")


def qualification_commands(stage: str) -> list[list[str]]:
    if stage not in {"E1"}:
        raise ValueError("unknown qualification")
    from scripts import train_stage_f40 as legacy

    py = sys.executable
    seeds = read(ENGINEERING / "engineering_seed_scope/seed_manifest.json")["namespaces"]
    scripts = sorted(
        set(n for n in legacy.SOURCE_FILES if n.startswith("scripts/") and n.endswith(".py"))
        | {
            p.relative_to(WORKSPACE).as_posix()
            for pattern in ("f46_*.py", "f47_*.py", "f48_*.py", "f49_*.py", "f42_context.py")
            for p in (WORKSPACE / "scripts").glob(pattern)
        }
    )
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
            "tests.training.f49_legacy_asset_compat",
            "-p",
            "tests.training.f49_collection",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(WORKSPACE / "runs/f49t" / stage.lower()),
            "-o",
            f"cache_dir={ENGINEERING / stage / 'pytest_cache'}",
        ],
        [py, "-m", "ruff", "check", "src", "tests", "scripts", "validation"],
        [
            py,
            "-m",
            "ruff",
            "format",
            "--check",
            *scripts,
            "tests/training/test_stage_f21_holdout_completion.py",
            "tests/training/test_f48.py",
            "tests/integration/test_session_paths.py",
            "tests/integration/test_session_fault_evidence.py",
            "tests/training/test_f49.py",
            "tests/training/test_f49_native.py",
            "src/puerto_rico/server/filesystem.py",
            "src/puerto_rico/server/session_journal.py",
            "src/puerto_rico/server/human_session.py",
            "src/puerto_rico/server/human_api.py",
            "tests/training/test_f49_native.py",
            "tests/training/f49_legacy_asset_compat.py",
            "tests/training/f49_collection.py",
            "tests/training/f27_legacy_web_compat.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", str(ENGINEERING / stage / "mypy_src")],
        [
            py,
            "-m",
            "mypy",
            *scripts,
            "--follow-imports=silent",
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
        [py, "-m", "scripts.f49_instrument", "--stage", stage],
        [py, "-m", "scripts.f49_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def qualification(stage: str) -> dict[str, Any]:
    from scripts.f49_native import run_command

    agent_configuration()
    verify_local_commit()
    check(DEVELOPMENT_END)
    finish = phase_deadline(stage.lower(), R1_END if stage == "E1" else R2_END)
    check(finish)
    from scripts.f49_paths import preflight

    path_proof = preflight(stage)
    publish(ENGINEERING / stage / "temp_path_preflight.json", path_proof)
    started = time.time()
    publish(
        ENGINEERING / stage / "attempt01_claim.json",
        dict(started_at=started, source_sha256=sha(RUN_ROOT / "source_manifest.json")),
    )
    results = []
    for i, command in enumerate(qualification_commands(stage), 1):
        verify_source()
        environment = env()
        environment.update(
            F49_PHASE_FINISH=str(finish),
            F42_PHASE_FINISH=str(finish),
            F49_VALIDATION_STAGE=stage,
            VALIDATION_SEED_MANIFEST=str(ENGINEERING / "engineering_seed_scope/seed_manifest.json"),
            VALIDATION_SEED_MANIFEST_SHA256=sha(
                ENGINEERING / "engineering_seed_scope/seed_manifest.json"
            ),
            F41_PYTEST_EVIDENCE=str(ENGINEERING / stage / "pytest_events.jsonl"),
        )
        result = run_command(command, f"{stage}_{i:02d}", finish, environment)
        publish(ENGINEERING / stage / f"command_{i:02d}.json", result)
        results.append(result)
        state(stage, completed_commands=i)
    # Verify actual executed tests against the preserved original G1 coverage mapping.
    from scripts.f49_testmap import verify_executed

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
    requested = time.time()
    request: dict[str, Any] = dict(
        stage=stage,
        requested_at=requested,
        expires_at=min(finish, requested + 2100),
        maximum_used_percent_exclusive=38,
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
        or not 0 <= used < 38
        or not value.get("api_evidence")
    ):
        raise ValueError("fresh known quota below 38% required")
    from scripts.f49_quota import validate_api_evidence

    validate_api_evidence(value)
    return dict(value)


def freeze() -> dict[str, Any]:
    check(DEVELOPMENT_END)
    agent_configuration()
    accepted = read(ENGINEERING / "handoff_acceptance.json")
    if (
        accepted.get("status") != "ACCEPTED"
        or accepted.get("model") != "gpt-6.1-sol"
        or accepted.get("effort") != "xhigh"
    ):
        raise ValueError("Sol independent acceptance required")
    quota = quota_gate("freeze", DEVELOPMENT_END)
    budget = formal_budget(time.time())
    budget["quota_observation"] = quota
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise TimeoutError("one E1 budget refused")
    frozen = freeze_source()
    local = verify_local_commit()
    publish(ENGINEERING / "local_source_receipt.json", local)
    return dict(
        status="FROZEN",
        files=len(frozen["files"]),
        source_sha256=sha(RUN_ROOT / "source_manifest.json"),
    )


def data_admit() -> dict[str, Any]:
    agent_configuration()
    verify_source()
    if read(RUN_ROOT / "validation_e1.json")["status"] != "PASS":
        raise ValueError("E1 must pass before optional integrity")
    try:
        from scripts.f49_backup import push

        push("source")
    except Exception as backup_error:
        publish(
            ENGINEERING / "source_backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(backup_error)),
        )
    result: dict[str, Any] = dict(status="NOT_STARTED_TIME_OR_QUOTA", at=time.time())
    if time.time() + 9000 <= DATA_END:
        try:
            quota = quota_gate("optional_data", min(DATA_END - 9000 + 1, time.time() + 2100))
            if time.time() + 9000 <= DATA_END:
                result = dict(
                    status="ADMITTED",
                    decided_at=time.time(),
                    finish_at=time.time() + 9000,
                    quota_observation=quota,
                )
        except (ValueError, TimeoutError) as error:
            result["reason"] = str(error)
    publish(RUN_ROOT / "data_admission.json", result)
    return result


def data() -> dict[str, Any]:
    if read(RUN_ROOT / "data_admission.json")["status"] != "ADMITTED":
        return dict(status="NOT_STARTED_TIME_OR_QUOTA")
    from scripts.f49_data import integrity

    return integrity(phase_deadline("data", DATA_END), RUN_ROOT)


def report(error: str | None = None) -> dict[str, Any]:
    from scripts.f49_delivery import minimal_failure, registered_diagnostics

    e1 = (
        read(RUN_ROOT / "validation_e1.json")
        if (RUN_ROOT / "validation_e1.json").exists()
        else None
    )
    passed = e1 is not None and e1.get("status") == "PASS" and len(e1.get("results", [])) == 12
    integrity = (
        read(RUN_ROOT / "data_integrity.json")
        if (RUN_ROOT / "data_integrity.json").exists()
        else None
    )
    admitted = (
        read(RUN_ROOT / "data_admission.json")
        if (RUN_ROOT / "data_admission.json").exists()
        else {}
    )
    attempted = (ENGINEERING / "E1/attempt01_claim.json").exists()
    command_failures = [read(p) for p in (ENGINEERING / "commands").glob("E1_*/exit.json")]
    failed = any(r.get("returncode") not in (None, 0) for r in command_failures)
    engineering_status = (
        "VERIFIED"
        if passed
        else ("FAILED" if failed else ("INCOMPLETE" if attempted else "NOT_STARTED"))
    )
    data_status = (
        "VERIFIED"
        if integrity
        else ("INCOMPLETE" if admitted.get("status") == "ADMITTED" else "NOT_STARTED_TIME_OR_QUOTA")
    )
    details = dict(
        protocol=PROTOCOL,
        engineering_status=engineering_status,
        data_integrity_status=data_status,
        supplemental_analysis_status="SEALED_NOT_RUN",
        promotion_status="NOT_AUTHORIZED",
        error=error,
        deadline_at=DEADLINE,
        source_sha256=sha(RUN_ROOT / "source_manifest.json"),
        scientific_new_games=0,
        scientific_new_updates=0,
        original_CAL_games=640,
        original_DEV_games=6400,
        original_F46_status="INCOMPLETE_G5_FAILED_EFFECTS_SEALED",
        original_F47_status="INCOMPLETE_Q1_FAILED",
        original_F48_status="INCOMPLETE_R1_PYTEST_INTERNAL_ERROR",
        h_recommended=True,
        f21_default=True,
        E1=e1,
        integrity=integrity,
        safe_to_sleep=False,
        at=time.time(),
    )
    receipts = {
        n: sha(RUN_ROOT / n)
        for n in ("validation_e1.json", "data_integrity.json", "budget.json", "data_admission.json")
        if (RUN_ROOT / n).exists()
    }
    if error and not (ENGINEERING / "delivery/minimal_failure.json").exists():
        minimal_failure(
            ENGINEERING / "delivery",
            failure=dict(error=error),
            deadline=DEADLINE,
            receipts=receipts,
            missing=[] if passed else ["E1"],
        )
    numbers = [
        int(p.name.split("_")[0])
        for p in (WORKSPACE / "reports").glob("*.md")
        if p.name.split("_")[0].isdigit()
    ]
    path = (
        WORKSPACE
        / "reports"
        / f"{max(numbers) + 1:02d}_STAGE_F49_ENGINEERING_QUALIFICATION_REPORT.md"
    )
    with path.open("x", encoding="utf-8") as stream:
        stream.write(
            "# F49 engineering qualification\n\n"
            "Effects remain sealed. Original data and failure history are preserved.\n\n```json\n"
            + json.dumps(details, indent=2, ensure_ascii=True)
            + "\n```\n"
        )
        stream.flush()
        os.fsync(stream.fileno())
    receipt = dict(
        status="CONTENT_DELIVERED_PENDING_EXIT",
        report=str(path),
        report_sha256=sha(path),
        engineering_status=engineering_status,
        data_integrity_status=data_status,
        receipts=receipts,
        safe_to_sleep=False,
        at=time.time(),
    )
    publish(RUN_ROOT / "report_receipt.json", receipt)
    try:
        registered_diagnostics(ENGINEERING / "delivery", min(DELIVERY_END, time.time() + 30))
        from scripts.f49_backup import terminal_report

        terminal_report(path)
    except Exception as backup_error:
        publish(
            ENGINEERING / "delivery/backup_unavailable.json",
            dict(status="PUSH_PENDING", error=str(backup_error)),
        )
    return receipt


def postcheck() -> dict[str, Any]:
    receipt = read(RUN_ROOT / "report_receipt.json")
    if sha(Path(receipt["report"])) != receipt["report_sha256"]:
        raise ValueError("report SHA differs")
    for name, digest in receipt["receipts"].items():
        if sha(RUN_ROOT / name) != digest:
            raise ValueError("receipt SHA differs: " + name)
    verify_source()
    result = dict(
        status="CONTENT_VERIFIED_PENDING_EXIT",
        safe_to_sleep=False,
        report_receipt_sha256=sha(RUN_ROOT / "report_receipt.json"),
        at=time.time(),
    )
    publish(RUN_ROOT / "delivery_postcheck.json", result)
    return result


def main() -> int:
    from scripts import training_process_safety as native
    from scripts.f38_native_deadline import arm_native_deadline
    from scripts.f49_native import register

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=("prepare", "freeze", "e1", "data_admit", "data", "deliver", "postcheck")
    )
    stage = parser.parse_args().stage
    limits = dict(
        prepare=DEVELOPMENT_END,
        freeze=DEVELOPMENT_END,
        e1=R1_END,
        data_admit=R1_END,
        data=DATA_END,
        deliver=DELIVERY_END,
        postcheck=DEADLINE - 1200,
    )
    finish = phase_deadline(stage, limits[stage])
    arm_native_deadline(finish)
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("stage writer identity unavailable")
    register(own, "stage/" + stage)
    if stage not in {"deliver", "postcheck"}:
        agent_configuration()
    if stage not in {"prepare", "freeze", "deliver", "postcheck"}:
        verify_source()
    check(finish)
    actions = dict(
        prepare=prepare,
        freeze=freeze,
        e1=lambda: qualification("E1"),
        data_admit=data_admit,
        data=data,
        deliver=report,
        postcheck=postcheck,
    )
    value = actions[stage]()
    print(json.dumps(dict(stage=stage, status=value.get("status", "DONE"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
