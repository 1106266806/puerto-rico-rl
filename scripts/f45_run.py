"""F45 stage gates, immutable evidence, full validation and failure delivery."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f38_native_deadline import arm_native_deadline
from scripts.f45_context import (
    AUDIT_END,
    CAL_END,
    COMPUTE_END,
    DEADLINE,
    DELIVERY_END,
    ENGINEERING,
    F44_INPUT,
    F44_WORKSPACE,
    INPUT_ROOT,
    PROTOCOL,
    RUN_ROOT,
    SCOPE,
    WORKSPACE,
    ExecutionContext,
    read,
    require_stage,
    window,
)
from scripts.f45_native import register, run_command
from scripts.f45_protocol import (
    agent_configuration,
    check,
    env,
    formal_budget,
    git,
    publish,
    sha,
    state,
    verify_local_commit,
    verify_source,
)


def validation_commands(stage: str) -> list[list[str]]:
    from scripts import train_stage_f40 as r
    from scripts.f39_assets import ASSET_ROOT

    seeds = read(ENGINEERING / "engineering_seed_scope/seed_manifest.json")["namespaces"]
    py = sys.executable
    scripts = [n for n in r.SOURCE_FILES if n.startswith("scripts/") and n.endswith(".py")]
    scripts = sorted(
        set(scripts)
        | {p.relative_to(WORKSPACE).as_posix() for p in (WORKSPACE / "scripts").glob("f45_*.py")}
    )
    test_files = [
        "tests/training/test_stage_f36_f38.py",
        "tests/training/test_stage_f39_f41.py",
        "tests/training/test_f41_restart.py",
        "tests/training/test_f42.py",
        "tests/training/test_f45.py",
        "tests/training/test_f45_native.py",
        "tests/integration/test_h_frozen_selection.py",
    ]
    return [
        [
            py,
            "-m",
            "pytest",
            str(ASSET_ROOT / "tests"),
            *test_files,
            "--import-mode=importlib",
            "--maxfail=1",
            "-p",
            "tests.training.f25_legacy_compat",
            "-p",
            "tests.training.f27_legacy_web_compat",
            "-p",
            "tests.training.f45_legacy_asset_compat",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(ASSET_ROOT / f"runs/f27_f45_{stage.lower()}_attempt01_pytest_tmp"),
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
            *test_files,
            "tests/training/f45_legacy_asset_compat.py",
            "tests/training/validation_seeds.py",
            "tests/training/f41_restart_evidence.py",
            "tests/training/f39_legacy_asset_compat.py",
            "src/puerto_rico/server/frozen_policy.py",
            "src/puerto_rico/server/human_api.py",
            "src/puerto_rico/server/human_session.py",
        ],
        [py, "-m", "mypy", "src", "--cache-dir", str(ENGINEERING / stage / "mypy_cache")],
        [
            py,
            "-m",
            "mypy",
            *scripts,
            "--follow-imports=silent",
            "--cache-dir",
            str(ENGINEERING / stage / "mypy_cache"),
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
        [py, "-m", "scripts.f45_validation_instrument", "--stage", stage],
        [py, "-m", "scripts.f45_validation_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def validation(stage: str) -> dict[str, Any]:
    started = time.time()
    agent_configuration()
    limits = window()
    finish = (
        limits["engineering_finish_at"]
        if stage == "G1"
        else read(RUN_ROOT / "phase_schedule.json")["g5_finish_at"]
    )
    check(finish)
    publish(
        ENGINEERING / stage / "attempt01_claim.json",
        {
            "started_at": time.time(),
            "owner_pid": os.getpid(),
            "source_sha256": sha(RUN_ROOT / "source_manifest.json"),
        },
    )
    results = []
    state(stage)
    for i, command in enumerate(validation_commands(stage), 1):
        if "--basetemp" in command:
            temporary = Path(command[command.index("--basetemp") + 1])
            if temporary.exists():
                raise ValueError("refuse preexisting historical test temporary directory")
        verify_source()
        environment = env()
        environment["F45_PHASE_FINISH"] = str(finish)
        environment["F42_PHASE_FINISH"] = str(finish)
        environment["F45_VALIDATION_STAGE"] = stage
        environment["F42_VALIDATION_STAGE"] = stage
        environment["VALIDATION_SEED_MANIFEST"] = str(
            ENGINEERING / "engineering_seed_scope/seed_manifest.json"
        )
        environment["VALIDATION_SEED_MANIFEST_SHA256"] = sha(
            ENGINEERING / "engineering_seed_scope/seed_manifest.json"
        )
        environment["F41_PYTEST_EVIDENCE"] = str(ENGINEERING / stage / "pytest_events.jsonl")
        result = run_command(command, f"{stage}_{i:02d}", finish, environment)
        results.append(result)
        publish(ENGINEERING / stage / f"command_{i:02d}.json", result)
        state(stage, completed_commands=i, last_command_ended_at=result["ended_at"])
    value = {
        "status": "PASS",
        "stage": stage,
        "results": results,
        "wall_seconds": time.time() - started,
        "started_at": started,
        "ended_at": time.time(),
        "source_manifest_sha256": sha(RUN_ROOT / "source_manifest.json"),
        "engineering_only": True,
    }
    publish(RUN_ROOT / f"validation_{stage.lower()}.json", value)
    return value


def history_snapshot() -> dict[str, Any]:
    inventory = read(F44_INPUT / "protected_inventory.json")
    files = dict(inventory["files"])
    if len(files) != 240615:
        raise ValueError("F44 original inventory changed")
    # Preserve original SHA entries verbatim, then protect F44's own frozen assets.
    paths: set[Path] = set()
    for directory in (F44_WORKSPACE / "runs", F44_WORKSPACE / "prompts", F44_WORKSPACE / "reports"):
        for folder, _dirs, names in os.walk(
            directory, onerror=lambda error: (_ for _ in ()).throw(error)
        ):
            paths.update(Path(folder) / name for name in names)
    for name in read(F44_INPUT / "source_manifest.json")["files"]:
        paths.add(F44_WORKSPACE / name)
    for p in sorted(paths):
        check(window()["engineering_finish_at"])
        if str(p) not in files:
            before = p.stat()
            digest = sha(p)
            after = p.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError(f"unstable historical asset: {p}")
            files[str(p)] = dict(sha256=digest, size=after.st_size, mtime_ns=after.st_mtime_ns)
    value = dict(
        files=files,
        original_f44_inventory_sha256=sha(F44_INPUT / "protected_inventory.json"),
        f44_own_files=sorted(str(p) for p in paths),
        original_sha_baseline_preserved=True,
    )
    publish(RUN_ROOT / "protected_inventory.json", value)
    return dict(protected_files=len(files), original_f44_files=240615)


def verify_history(*, heavy: bool, finish: float) -> dict[str, Any]:
    started = time.time()
    inventory = read(RUN_ROOT / "protected_inventory.json")
    for text, entry in inventory["files"].items():
        check(finish)
        p = Path(text)
        stat = p.stat()
        if (stat.st_size, stat.st_mtime_ns) != (entry["size"], entry["mtime_ns"]):
            raise ValueError(f"protected metadata changed: {text}")
        if heavy and sha(p) != entry["sha256"]:
            raise ValueError(f"protected SHA changed: {text}")
    return dict(
        status="PASS",
        files=len(inventory["files"]),
        mode="FULL_SHA_AND_METADATA" if heavy else "METADATA_ONLY",
        wall_seconds=time.time() - started,
    )


def prepare() -> dict[str, Any]:
    from scripts import train_stage_f40 as legacy
    from scripts.f45_protocol import freeze_source
    from scripts.f45_seeds import allocate, allocate_engineering_evaluation
    from scripts.stage_f39_f41 import OLD_TABLES, experiment_spec

    ExecutionContext().validate()
    check(window()["engineering_finish_at"])
    publish(RUN_ROOT / "agent_admission.json", agent_configuration())
    with (RUN_ROOT / "original_checkout_guard.json").open("xb") as f:
        f.write((INPUT_ROOT / "original_checkout_guard.json").read_bytes())
    inputs, parent, updates = legacy.verify_inputs()
    publish(
        RUN_ROOT / "input_manifest.json",
        {
            **inputs,
            "protocol": PROTOCOL,
            "scope": SCOPE,
            "historical_protocol": inputs["protocol"],
            "workers": 4,
            "torch_threads": 1,
            "device": "cpu",
            "table_order": list(OLD_TABLES),
        },
    )
    publish(
        RUN_ROOT / "runtime_context.json",
        dict(
            protocol=PROTOCOL,
            parent_config=parent.to_dict(),
            parent_updates=updates,
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
        ),
    )
    publish(
        RUN_ROOT / "manifest.json",
        {
            **experiment_spec(),
            "protocol": PROTOCOL,
            "run_scope": SCOPE,
            "run_kind": "EXPERIMENT",
            "started_at": window()["started_at"],
        },
    )
    for name, target in (("pilot_spec.json", 32768), ("frozen_plan.json", 262144)):
        publish(
            RUN_ROOT / name,
            dict(
                protocol=PROTOCOL,
                target_samples=target,
                training_repeats=3,
                arms=["C", "K"],
                new_start_from_H_and_full_Adam=True,
            ),
        )
    allow = [
        str(legacy.ASSET_ROOT / f"runs/f27_f45_{stage.lower()}_attempt01_pytest_tmp")
        for stage in ("G1", "G5")
    ]
    if any(Path(p).exists() for p in allow):
        raise ValueError("historical fixture path preexists")
    publish(
        RUN_ROOT / "historical_write_allowlist.json",
        dict(paths=allow, purpose="NEW_UNIQUE_ENGINEERING_TEST_DIRECTORIES_ONLY"),
    )
    allocate()
    allocate_engineering_evaluation()
    import numpy as np

    rng = np.random.default_rng(41041)
    with (RUN_ROOT / "paired_bootstrap_draws.npz").open("xb") as f:
        np.savez(f, repeats=rng.integers(0, 3, (10000, 3)), seeds=rng.integers(0, 32, (10000, 32)))
    history = history_snapshot()
    frozen = freeze_source()
    state("PREPARED", **history)
    return dict(status="PREPARED", execution_files=len(frozen["files"]), **history)


def resources() -> dict[str, Any]:
    import platform

    from scripts.f45_protocol import runtime_identity

    value: dict[str, Any] = dict(
        status="PASS",
        workers=4,
        torch_threads=1,
        device="cpu",
        cpu_count=os.cpu_count(),
        platform=platform.platform(),
        runtime=runtime_identity(),
        free_bytes=shutil.disk_usage(WORKSPACE).free,
        at=time.time(),
    )
    if (os.cpu_count() or 0) < 4 or value["free_bytes"] < 20 * 1024**3:
        raise ValueError("CPU or disk resource admission failed")
    publish(RUN_ROOT / "resource_admission.json", value)
    return value


def quota_gate(stage: str) -> dict[str, Any]:
    # Chat-side observer obtains the account API value; the local runner never guesses it.
    requested = time.time()
    path = ENGINEERING / "quota_requests" / (stage + ".json")
    publish(path, dict(stage=stage, requested_at=requested))
    finish = min(
        requested + 2100, window()["engineering_finish_at"] if stage == "source_gate" else CAL_END
    )
    while time.time() < finish:
        evidence = ENGINEERING / "quota_observations" / (stage + ".json")
        if evidence.exists():
            value = read(evidence)
            if (
                value["observed_at"] < requested
                or value["source"] != "codex_get_usage_limits"
                or type(value["weekly_used_percent"]) not in (int, float)
            ):
                raise ValueError("stale or invalid quota evidence")
            if value["weekly_used_percent"] >= 45:
                raise ValueError("quota guard: no new model-intensive stage")
            agent_configuration()
            return dict(value)
        time.sleep(1)
    raise TimeoutError("fresh quota observation missing before stage deadline")


def admit() -> dict[str, Any]:
    agent_configuration()
    check(window()["engineering_finish_at"])
    g1 = read(RUN_ROOT / "validation_g1.json")
    if g1["status"] != "PASS" or len(g1["results"]) != 12:
        raise ValueError("complete G1 required")
    quota = quota_gate("source_gate")
    proof = verify_local_commit()
    proof["quota"] = quota
    publish(RUN_ROOT / "local_source_admission.json", proof)
    resources()
    return proof


def pilot() -> dict[str, Any]:
    from scripts.f45_training import run_phase

    if read(RUN_ROOT / "f44_supplement_result.json")["status"] != "PASS":
        raise ValueError("F44 supplement not passed")
    g1 = read(RUN_ROOT / "validation_g1.json")["wall_seconds"]
    lower = formal_budget(time.time(), 1, 1, 1, g1)["required_seconds"]
    now = time.time()
    if now + 9000 > CAL_END or now + 9000 + lower > COMPUTE_END:
        raise ValueError("PILOT_CAL_CONSERVATIVE_BUDGET_REFUSED")
    publish(
        RUN_ROOT / "pilot_cal_schedule.json",
        dict(
            pilot_finish_at=now + 3600,
            cal_finish_at=now + 9000,
            formal_lower_seconds=lower,
            decided_at=now,
        ),
    )
    return run_phase("PILOT", now + 3600)


def freeze_budget() -> dict[str, Any]:
    quota = quota_gate("formal_admission")
    pilot_result = read(RUN_ROOT / "pilot_result.json")
    cal = read(RUN_ROOT / "cal_result.json")
    g1 = read(RUN_ROOT / "validation_g1.json")
    if (pilot_result["samples"], pilot_result["updates"], cal["games"], cal["tasks"]) != (
        196608,
        96,
        2688,
        672,
    ):
        raise ValueError("full measured Pilot/CAL required")
    budget = formal_budget(
        time.time(),
        pilot_result["wall_seconds"],
        cal["wall_seconds"],
        cal["dev_task_projection_seconds"],
        g1["wall_seconds"],
    )
    budget["bindings"] = {
        name: sha(RUN_ROOT / name)
        for name in (
            "implementation_window.json",
            "source_manifest.json",
            "input_manifest.json",
            "seed_manifest.json",
            "pilot_result.json",
            "cal_result.json",
            "validation_g1.json",
            "resource_admission.json",
            "frozen_plan.json",
            "paired_bootstrap_draws.npz",
        )
    }
    budget["quota"] = quota
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise ValueError("FORMAL_BUDGET_REFUSED_NO_RESCALE")
    train_end = budget["decided_at"] + 1.25 * budget["train_seconds"] + 900
    dev_end = train_end + 1.25 * budget["dev_seconds"] + 900
    g5_end = dev_end + budget["g5_seconds"]
    numeric_end = g5_end + 3600
    audit_end = numeric_end + 5400
    schedule = dict(
        train_finish_at=train_end,
        dev_finish_at=dev_end,
        g5_finish_at=g5_end,
        numeric_finish_at=numeric_end,
        audit_finish_at=audit_end,
        delivery_finish_at=audit_end + 900,
        budget_sha256=sha(RUN_ROOT / "budget.json"),
    )
    publish(RUN_ROOT / "phase_schedule.json", schedule)
    return budget


def audit() -> dict[str, Any]:
    from scripts.f45_analysis import independent_audit

    finish = read(RUN_ROOT / "phase_schedule.json")["audit_finish_at"]
    results = {}
    operations: list[tuple[str, Callable[[], dict[str, Any]]]] = [
        ("independent_numeric_audit", lambda: independent_audit(finish)),
        ("history_audit", lambda: verify_history(heavy=True, finish=finish)),
    ]
    for name, operation in operations:
        verify_source()
        check(finish)
        try:
            value = operation()
        except Exception as error:
            value = dict(
                status="FAIL", error=str(error), traceback=traceback.format_exc(), at=time.time()
            )
        publish(RUN_ROOT / (name + ".json"), value)
        results[name] = value["status"]
    if any(value != "PASS" for value in results.values()):
        raise ValueError("F45 final audit failed")
    return dict(status="PASS", checks=results)


def report(final_status: str, error: str | None = None) -> dict[str, Any]:
    import subprocess

    numbers = [
        int(p.name.split("_", 1)[0])
        for p in (WORKSPACE / "reports").glob("*.md")
        if p.name.split("_", 1)[0].isdigit()
    ]
    path = (
        WORKSPACE
        / "reports"
        / f"{max(numbers, default=0) + 1:02d}_STAGE_F45_AUDIT_REPAIR_CK_PAIRING_REPORT.md"
    )
    receipts = list((RUN_ROOT / "formal").glob("*/receipts/update_*.json"))
    pilots = list((RUN_ROOT / "pilot").glob("*/receipts/update_*.json"))
    stages = {}
    for name in (
        "validation_g1",
        "f44_supplement_numeric_audit",
        "f44_supplement_history_audit",
        "pilot_result",
        "cal_result",
        "budget",
        "formal_result",
        "dev_result",
        "validation_g5",
        "analysis_result",
        "independent_numeric_audit",
        "history_audit",
    ):
        p = RUN_ROOT / (name + ".json")
        stages[name] = (
            dict(
                path=str(p),
                sha256=sha(p),
                status=read(p).get("status", "FROZEN"),
                wall_seconds=read(p).get("wall_seconds"),
            )
            if p.exists()
            else dict(status="NOT_COMPLETED")
        )
    counts = dict(
        pilot_committed_updates=len(pilots),
        pilot_committed_samples=len(pilots) * 2048,
        formal_committed_updates=len(receipts),
        formal_committed_samples=len(receipts) * 2048,
        CAL_committed_games=4
        * len(list((RUN_ROOT / "evaluation/CAL").glob("*/*/seed_*/commit.json"))),
        DEV_committed_games=4
        * len(list((RUN_ROOT / "evaluation/DEV").glob("*/*/seed_*/commit.json"))),
    )
    engineering = {
        str(p.relative_to(ENGINEERING)): read(p)
        for pattern in ("instrument_*/instrument_result.json", "adapter_*/adapter_result.json")
        for p in ENGINEERING.glob(pattern)
    }
    evidence = dict(
        status=final_status,
        engineering_instruments=engineering,
        evaluation_inference_calls={
            k: read(RUN_ROOT / (k + "_result.json"))["model_inference_calls"]
            if (RUN_ROOT / (k + "_result.json")).exists()
            else "INCOMPLETE_OR_NOT_STARTED"
            for k in ("cal", "dev")
        },
        shadow_inference=read(RUN_ROOT / "dev_trace_summary.json")
        if (RUN_ROOT / "dev_trace_summary.json").exists()
        else "NOT_COMPLETED",
        protocol=PROTOCOL,
        error=error,
        counts=counts,
        stages=stages,
        branch=git("branch", "--show-current"),
        source_commit=read(RUN_ROOT / "local_source_admission.json")["local_commit"]
        if (RUN_ROOT / "local_source_admission.json").exists()
        else git("rev-parse", "HEAD"),
        working_tree=git("status", "--short"),
        deadline="2026-10-20T12:00:00+08:00",
        T0=window()["started_at"],
        prompt="prompts/88_STAGE_F45_AUDIT_REPAIR_CK_PAIRING_PROMPT.md",
        recommendation_role="H",
        default_model="F21",
        candidate_status="NOT_SELECTED_BY_DESIGN",
        confirmation_status="NOT_PLANNED",
        promotion_status="NOT_AUTHORIZED",
        historical_F44_failure_unchanged=True,
        safe_to_sleep=False,
    )
    text = (
        "# F45 audit repair and paired C/K experiment\n\n"
        + json.dumps(evidence, ensure_ascii=False, indent=2)
        + "\n\nF44 supplemental evidence does not rewrite the old failure.\n"
        "Model/raw assets are local ignored assets, not GitHub backups.\n"
        "External evidence must prove writer and observer exit. "
        "In-flight work is not inferred as zero.\n"
    )
    if (RUN_ROOT / "analysis_result.json").exists():
        text += (
            "\n## Exploratory results\n"
            + json.dumps(read(RUN_ROOT / "analysis_result.json"), ensure_ascii=False, indent=2)
            + "\n"
        )
    with path.open("x", encoding="utf-8") as f:
        f.write(text)
    if git("diff", "--cached", "--name-only"):
        raise ValueError("preexisting staged changes")
    subprocess.run(
        ["git", "add", "--", path.relative_to(WORKSPACE).as_posix()],
        cwd=WORKSPACE,
        check=True,
        timeout=15,
    )
    subprocess.run(["git", "diff", "--cached", "--check"], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(
        ["git", "commit", "-m", "report: archive F45 audit recovery and paired experiment"],
        cwd=WORKSPACE,
        check=True,
        timeout=30,
    )
    value = dict(
        status=final_status,
        path=str(path),
        sha256=sha(path),
        local_commit=git("rev-parse", "HEAD"),
        backup=push("report"),
        error=error,
        counts=counts,
    )
    publish(RUN_ROOT / "report_receipt.json", value)
    return value


def push(purpose: str) -> dict[str, Any]:
    attempts = list((RUN_ROOT / "push_attempts").glob("[0-9][0-9].json"))
    if len(attempts) >= 2 or time.time() + 45 >= DEADLINE - 900:
        return {"status": "PUSH_PENDING", "reason": "LIMIT_OR_DEADLINE"}
    branch = git("branch", "--show-current")
    remote = git("remote", "get-url", "origin")
    if (
        branch != "codex/stage-f45-audit-repair-ck-pairing"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ValueError("unexpected branch/remote")
    commit = git("rev-parse", "HEAD")
    slot = RUN_ROOT / "push_attempts" / f"{len(attempts) + 1:02d}.json"
    publish(slot, {"purpose": purpose, "commit": commit, "started_at": time.time()})
    import subprocess

    network_finish = time.monotonic() + 30
    try:
        process = subprocess.run(
            ["git", "push", "-u", "origin", branch],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = {"returncode": process.returncode, "output": process.stdout + process.stderr}
        remote_fields = (
            git(
                "ls-remote",
                "origin",
                f"refs/heads/{branch}",
                timeout=max(0.001, network_finish - time.monotonic()),
            ).split()
            if process.returncode == 0
            else []
        )
        verified = remote_fields[0] if remote_fields else None
        value = {
            "status": "SYNCED" if verified == commit else "PUSH_PENDING",
            "remote_verified_commit": verified,
            "commit": commit,
            **output,
        }
    except (subprocess.SubprocessError, OSError) as error:
        value = {"status": "PUSH_PENDING", "commit": commit, "error": str(error)}
    publish(slot.with_name(slot.stem + "_result.json"), value)
    return value


def postcheck() -> dict[str, Any]:
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("postcheck own identity missing")
    finish = min(time.time() + 900, DEADLINE - 300)
    arm_native_deadline(finish)

    # The observer already proved the pre-writer set clear. Writer cannot certify its own descendants.  # noqa: E501
    proof = read(ENGINEERING / "pre_postcheck_native_proof.json")
    if proof["status"] != "PASS":
        raise RuntimeError("missing pre-writer native proof")
    receipt = read(RUN_ROOT / "report_receipt.json")
    if sha(Path(receipt["path"])) != receipt["sha256"]:
        raise ValueError("delivered report changed")
    history = (
        verify_history(heavy=False, finish=finish)
        if (RUN_ROOT / "protected_inventory.json").exists()
        else {"status": "NOT_AVAILABLE_FAILURE_CHECKPOINT"}
    )
    verify_source()
    if (RUN_ROOT / "final.json").exists():
        final = read(RUN_ROOT / "final.json")
        for key, name in (
            ("analysis_result_sha256", "analysis_result.json"),
            ("g1_sha256", "validation_g1.json"),
            ("g5_sha256", "validation_g5.json"),
            ("independent_audit_sha256", "independent_numeric_audit.json"),
            ("history_audit_sha256", "history_audit.json"),
            ("report_receipt_sha256", "report_receipt.json"),
        ):
            if sha(RUN_ROOT / name) != final[key]:
                raise ValueError("terminal evidence SHA differs")
        if final["scientific_evaluation_games"] != 31360:
            raise ValueError("terminal scientific count differs")
    value = {
        "status": "CONTENT_VERIFIED_PENDING_EXIT",
        "report_receipt_sha256": sha(RUN_ROOT / "report_receipt.json"),
        "native_proof": proof,
        "history": history,
        "writer": {"pid": own.pid, "created_ticks": own.created_ticks},
        "safe_to_sleep": False,
        "requires_external_writer_exit": True,
        "deadline_at": finish,
        "at": time.time(),
    }
    publish(RUN_ROOT / "delivery_postcheck.json", value)
    return {"status": "PASS", "writer": value["writer"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=(
            "prepare",
            "preflight",
            "source_gate",
            "supplement",
            "pilot",
            "cal",
            "budget",
            "train",
            "dev",
            "g5",
            "analyze",
            "audit",
            "deliver",
            "postcheck",
        ),
    )
    mode = parser.parse_args().mode
    require_stage(SCOPE, mode)
    os.environ["F45_CONTEXT"] = str(RUN_ROOT / "implementation_window.json")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("native self identity unavailable")
    register(own, mode)
    if mode not in {"prepare", "postcheck"}:
        from scripts.training_runtime_safety import ProcessIdentity

        lock = read(RUN_ROOT / "controller.lock")
        driver = ProcessIdentity(lock["pid"], lock["created_ticks"])
        if native.identity(driver.pid) != driver or native.descendants(driver).get(own.pid) != own:
            raise RuntimeError("stage not owned by unique driver")
    limits = window()
    maximum = (
        limits["engineering_finish_at"]
        if mode in {"prepare", "preflight", "source_gate"}
        else limits["supplement_finish_at"]
        if mode == "supplement"
        else CAL_END
        if mode in {"pilot", "cal", "budget"}
        else COMPUTE_END
        if mode in {"train", "dev", "g5", "analyze"}
        else AUDIT_END
        if mode == "audit"
        else DELIVERY_END
    )
    arm_native_deadline(maximum)
    try:
        if mode != "postcheck":
            agent_configuration()
        if mode not in {"prepare", "postcheck"}:
            verify_source()
        if mode == "prepare":
            result = prepare()
        elif mode == "preflight":
            result = validation("G1")
        elif mode == "source_gate":
            result = admit()
            result["backup"] = push("source")
        elif mode == "supplement":
            from scripts.f45_supplement import audit as supplement

            result = supplement(maximum)
        elif mode == "pilot":
            result = pilot()
        elif mode == "cal":
            from scripts.f45_evaluation import evaluate

            result = evaluate("CAL", read(RUN_ROOT / "pilot_cal_schedule.json")["cal_finish_at"])
        elif mode == "budget":
            result = freeze_budget()
        elif mode == "train":
            from scripts.f45_training import run_phase

            result = run_phase("FORMAL", read(RUN_ROOT / "phase_schedule.json")["train_finish_at"])
        elif mode == "dev":
            from scripts.f45_evaluation import evaluate

            result = evaluate("DEV", read(RUN_ROOT / "phase_schedule.json")["dev_finish_at"])
        elif mode == "g5":
            result = validation("G5")
        elif mode == "analyze":
            from scripts.f45_analysis import analyze

            result = analyze(read(RUN_ROOT / "phase_schedule.json")["numeric_finish_at"])
        elif mode == "audit":
            result = audit()
        elif mode == "deliver":
            result = report("COMPLETE_PENDING_NATIVE_EXIT")
        else:
            result = postcheck()
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except BaseException as error:
        publish(
            ENGINEERING / "failures" / f"{mode}_{time.time_ns()}.json",
            dict(
                mode=mode,
                error_type=type(error).__name__,
                error=str(error),
                traceback=traceback.format_exc(),
                at=time.time(),
            ),
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
