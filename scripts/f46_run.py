"""F46 immutable prepare, validation, one admission, analysis and bounded delivery."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f38_native_deadline import arm_native_deadline
from scripts.f46_context import (
    BUDGET_END,
    CAL_END,
    COMPUTE_END,
    DEADLINE,
    DELIVERY_END,
    DEVELOPMENT_END,
    ENGINEERING,
    ENGINEERING_END,
    F45_WORKSPACE,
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
from scripts.f46_native import register, run_command
from scripts.f46_protocol import (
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
        | {p.relative_to(WORKSPACE).as_posix() for p in (WORKSPACE / "scripts").glob("f46_*.py")}
    )
    test_files = [
        "tests/training/test_stage_f36_f38.py",
        "tests/training/test_stage_f39_f41.py",
        "tests/training/test_f41_restart.py",
        "tests/training/test_f42.py",
        "tests/training/test_f46.py",
        "tests/training/test_f46_native.py",
        "tests/training/test_f45.py",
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
            "tests.training.f46_legacy_asset_compat",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(ASSET_ROOT / f"runs/f27_f46_{stage.lower()}_attempt01_pytest_tmp"),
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
            "tests/training/f46_legacy_asset_compat.py",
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
        [py, "-m", "scripts.f46_validation_instrument", "--stage", stage],
        [py, "-m", "scripts.f46_validation_instrument", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def validation(stage: str) -> dict[str, Any]:
    if stage == "G1" and time.time() > DEVELOPMENT_END:
        raise TimeoutError("development deadline passed before G1")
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
        environment["F46_PHASE_FINISH"] = str(finish)
        environment["F42_PHASE_FINISH"] = str(finish)
        environment["F46_VALIDATION_STAGE"] = stage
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
    previous = INPUT_ROOT / "protected_inventory.json"
    old = read(previous)
    files = dict(old["files"])
    if len(files) != 252535:
        raise ValueError("F45 inherited original protection count differs")
    paths: set[Path] = set()
    for directory in (F45_WORKSPACE / "runs", F45_WORKSPACE / "prompts", F45_WORKSPACE / "reports"):
        for folder, _dirs, names in os.walk(directory, onerror=lambda e: (_ for _ in ()).throw(e)):
            paths.update(Path(folder) / name for name in names)
    paths.update(F45_WORKSPACE / n for n in read(INPUT_ROOT / "source_manifest.json")["files"])
    for p in sorted(paths):
        check(ENGINEERING_END)
        if str(p) not in files:
            a = p.stat()
            digest = sha(p)
            b = p.stat()
            if (a.st_size, a.st_mtime_ns) != (b.st_size, b.st_mtime_ns):
                raise ValueError(f"unstable history: {p}")
            files[str(p)] = dict(sha256=digest, size=b.st_size, mtime_ns=b.st_mtime_ns)
    publish(
        RUN_ROOT / "protected_inventory.json",
        dict(
            files=files,
            original_f45_inventory_sha256=sha(previous),
            original_sha_baseline_preserved=True,
            f45_own_files=len(paths),
        ),
    )
    return dict(protected_files=len(files), inherited_original_files=252535)


def verify_history(*, heavy: bool, finish: float) -> dict[str, Any]:
    started = time.time()
    inventory = read(RUN_ROOT / "protected_inventory.json")
    for text, entry in inventory["files"].items():
        check(finish)
        p = Path(text)
        s = p.stat()
        if (s.st_size, s.st_mtime_ns) != (entry["size"], entry["mtime_ns"]):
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
    from scripts.evaluate_stage_f41 import config_path_for_model
    from scripts.f39_assets import H_PATH, H_SHA
    from scripts.f46_protocol import freeze_source
    from scripts.f46_seeds import allocate, allocate_engineering_evaluation
    from scripts.stage_f39_f41 import model_identity

    ExecutionContext().validate()
    check(ENGINEERING_END)
    publish(RUN_ROOT / "agent_admission.json", agent_configuration())
    proof_path = (
        F45_WORKSPACE
        / "runs/engineering_validation/stage_f45_audit_repair_and_ck_pairing/chat_completion_verification_1792402404310049600.json"  # noqa: E501
    )
    if sha(proof_path) != "5C2261335946354850F4C05A54F973D404A3BC8B4E01E22EE7F4AEEF4C159BEC":
        raise ValueError("known F45 external closure changed")
    proof = read(proof_path)
    if proof.get("safe_to_sleep") is not True:
        raise ValueError("F45 external exit incomplete")
    for name in (
        "validation_g1.json",
        "validation_g5.json",
        "independent_numeric_audit.json",
        "history_audit.json",
    ):
        v = read(INPUT_ROOT / name)
        if v["status"] != "PASS":
            raise ValueError(f"F45 {name} not PASS")
    f45source = read(INPUT_ROOT / "source_manifest.json")
    for name, digest in f45source["files"].items():
        if sha(F45_WORKSPACE / name) != digest:
            raise ValueError(f"F45 source differs: {name}")
    for key in (
        "analysis_result_sha256",
        "g1_sha256",
        "g5_sha256",
        "independent_audit_sha256",
        "history_audit_sha256",
        "report_receipt_sha256",
    ):
        name = {
            "analysis_result_sha256": "analysis_result.json",
            "g1_sha256": "validation_g1.json",
            "g5_sha256": "validation_g5.json",
            "independent_audit_sha256": "independent_numeric_audit.json",
            "history_audit_sha256": "history_audit.json",
            "report_receipt_sha256": "report_receipt.json",
        }[key]
        if read(INPUT_ROOT / "final.json")[key] != sha(INPUT_ROOT / name):
            raise ValueError(f"F45 final binding differs: {name}")
    previous = read(INPUT_ROOT / "input_manifest.json")
    sources = {}
    hashes = dict(previous["runtime_asset_hashes"])
    for model in ("H", "s0C", "s1C", "s2C"):
        if model == "H":
            path = H_PATH
            digest = H_SHA
        else:
            folder = INPUT_ROOT / "formal" / model
            current = read(folder / "latest.json")["current"]
            if (current["added_samples"], current["update_count"], current["relative_path"]) != (
                262144,
                128,
                "checkpoints/update_000128.pt",
            ):
                raise ValueError("F45 fixed C endpoint differs")
            path = folder / current["relative_path"]
            digest = current["sha256"]
            for receipt in sorted((folder / "receipts").glob("update_*.json")):
                hashes[str(receipt)] = sha(receipt)
            if len(list((folder / "receipts").glob("update_*.json"))) != 128:
                raise ValueError("C transaction receipt chain incomplete")
            endpoint = read(folder / "receipts/update_000128.json")
            if endpoint["sha256"] != digest:
                raise ValueError("C endpoint receipt differs")
            hashes[str(folder / "latest.json")] = sha(folder / "latest.json")
        config = config_path_for_model(model)
        if sha(path) != digest:
            raise ValueError("model weight SHA differs")
        sources[model] = dict(
            checkpoint_path=str(path),
            checkpoint_sha256=digest,
            config_path=str(config),
            config_sha256=sha(config),
            identity=model_identity(path, config),
        )
        hashes[str(path)] = digest
        hashes[str(config)] = sha(config)
    for text, digest in hashes.items():
        if sha(Path(text)) != digest:
            raise ValueError(f"runtime asset differs: {text}")
    hashes[str(proof_path)] = sha(proof_path)
    for name in ("source_manifest.json", "final.json", "formal_result.json", "report_receipt.json"):
        hashes[str(INPUT_ROOT / name)] = sha(INPUT_ROOT / name)
    inputs = {
        **previous,
        "protocol": PROTOCOL,
        "scope": SCOPE,
        "historical_protocol": previous["protocol"],
        "runtime_asset_hashes": hashes,
        "model_sources": sources,
        "table_order": ["X01", "X02", "M13_EXPERT_TRIPLE", "D01"],
        "source_F45_external_exit_sha256": sha(proof_path),
    }
    publish(RUN_ROOT / "input_manifest.json", inputs)
    context = read(INPUT_ROOT / "runtime_context.json")
    publish(
        RUN_ROOT / "runtime_context.json",
        dict(
            protocol=PROTOCOL,
            parent_config=context["parent_config"],
            parent_updates=context["parent_updates"],
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
        ),
    )
    with (RUN_ROOT / "original_checkout_guard.json").open("xb") as f:
        f.write((INPUT_ROOT / "original_checkout_guard.json").read_bytes())
    publish(
        RUN_ROOT / "manifest.json",
        dict(
            protocol=PROTOCOL,
            run_scope=SCOPE,
            run_kind="FROZEN_POLICY_MECHANISM_EVALUATION",
            deadline_at=DEADLINE,
            T0=window()["started_at"],
            dynamic_status_source="status.json",
            scientific_training_updates=0,
            CAL_games=640,
            formal_games=6400,
            routing_rule="CHOOSE_ROLE_ONLY_V1",
            source_models=sources,
        ),
    )
    from scripts.f39_assets import ASSET_ROOT

    allow = [
        str(ASSET_ROOT / f"runs/f27_f46_{stage.lower()}_attempt01_pytest_tmp")
        for stage in ("G1", "G5")
    ]
    if any(Path(p).exists() for p in allow):
        raise ValueError("historical temporary path exists")
    publish(
        RUN_ROOT / "historical_write_allowlist.json",
        dict(paths=allow, purpose="UNIQUE_ENGINEERING_TEST_DIRECTORIES_ONLY"),
    )
    allocate()
    allocate_engineering_evaluation()
    import numpy as np

    rng = np.random.default_rng(46046)
    with (RUN_ROOT / "bootstrap_draws.npz").open("xb") as f:
        np.savez(
            f,
            seeds_64=rng.integers(0, 64, (10000, 64)),
            seeds_32=rng.integers(0, 32, (10000, 32)),
            repeats=rng.integers(0, 3, (10000, 3)),
        )
    history = history_snapshot()
    frozen = freeze_source()
    state("PREPARED", **history)
    return dict(status="PREPARED", execution_files=len(frozen["files"]), **history)


def resources() -> dict[str, Any]:
    import platform

    from scripts.f46_protocol import runtime_identity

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
        requested + 2100,
        window()["engineering_finish_at"] if stage == "source_gate" else BUDGET_END,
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
    inputs = read(RUN_ROOT / "f45_input_revalidation.json")
    if (
        inputs["status"] != "PASS"
        or inputs["receipt_count"] != 384
        or inputs["input_manifest_sha256"] != sha(RUN_ROOT / "input_manifest.json")
    ):
        raise ValueError("full F45 C receipt chain proof missing")
    for text, digest in inputs["evidence_sha256"].items():
        if sha(Path(text)) != digest:
            raise ValueError(f"anchored F45 input changed: {text}")
    quota = quota_gate("source_gate")
    proof = verify_local_commit()
    proof["quota"] = quota
    publish(RUN_ROOT / "local_source_admission.json", proof)
    resources()
    return proof


def calibration() -> dict[str, Any]:
    from scripts.f46_evaluation import evaluate

    now = time.time()
    g1 = read(RUN_ROOT / "validation_g1.json")["wall_seconds"]
    lower = formal_budget(now, 1, 1, g1)["required_seconds"]
    if now + 900 > CAL_END or now + 900 + lower > COMPUTE_END:
        raise ValueError("CAL_CONSERVATIVE_BUDGET_REFUSED")
    finish = min(now + 900, CAL_END)
    publish(
        RUN_ROOT / "cal_schedule.json",
        dict(started_at=now, finish_at=finish, formal_lower_seconds=lower),
    )
    return evaluate("CAL", finish)


def freeze_budget() -> dict[str, Any]:
    quota = quota_gate("formal_admission")
    cal = read(RUN_ROOT / "cal_result.json")
    g1 = read(RUN_ROOT / "validation_g1.json")
    if (cal["games"], cal["tasks"], cal["resources"]) != (
        640,
        160,
        dict(workers=4, torch_threads=1, device="cpu"),
    ):
        raise ValueError("complete comparable CAL required")
    budget = formal_budget(
        time.time(), cal["wall_seconds"], cal["dev_task_projection_seconds"], g1["wall_seconds"]
    )
    budget["bindings"] = {
        name: sha(RUN_ROOT / name)
        for name in (
            "implementation_window.json",
            "planning_origin.json",
            "source_manifest.json",
            "input_manifest.json",
            "seed_manifest.json",
            "cal_result.json",
            "validation_g1.json",
            "resource_admission.json",
            "bootstrap_draws.npz",
        )
    }
    budget["quota"] = quota
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise ValueError("FORMAL_BUDGET_REFUSED_NO_RESCALE")
    dev = budget["decided_at"] + 1.25 * budget["eval_seconds"] + 900
    g5 = dev + budget["g5_seconds"]
    numeric = g5 + 1800
    audit = numeric + 5400
    publish(
        RUN_ROOT / "phase_schedule.json",
        dict(
            dev_finish_at=dev,
            g5_finish_at=g5,
            numeric_finish_at=numeric,
            audit_finish_at=audit,
            delivery_finish_at=audit + 900,
            budget_sha256=sha(RUN_ROOT / "budget.json"),
        ),
    )
    return budget


def audit() -> dict[str, Any]:
    from scripts.f46_analysis import independent_audit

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
        raise ValueError("F46 final audit failed")
    return dict(status="PASS", checks=results)


def report(final_status: str, error: str | None = None) -> dict[str, Any]:
    numbers = [
        int(p.name.split("_", 1)[0])
        for p in (WORKSPACE / "reports").glob("*.md")
        if p.name.split("_", 1)[0].isdigit()
    ]
    path = (
        WORKSPACE
        / "reports"
        / f"{max(numbers, default=0) + 1:02d}_STAGE_F46_BIDIRECTIONAL_ROLE_SWAP_REPORT.md"
    )
    stages = {}
    for name in (
        "validation_g1",
        "cal_result",
        "budget",
        "dev_result",
        "validation_g5",
        "analysis_result",
        "independent_numeric_audit",
        "history_audit",
    ):
        p = RUN_ROOT / (name + ".json")
        stages[name] = (
            dict(path=str(p), sha256=sha(p), value=read(p))
            if p.exists()
            else dict(status="NOT_COMPLETED")
        )
    counts = {
        split + "_committed_games": 4
        * len(list((RUN_ROOT / "evaluation" / split).glob("*/*/seed_*/commit.json")))
        for split in ("CAL", "DEV")
    }
    counts.update(scientific_training_updates=0, scientific_extra_shadow_inference=0)
    evidence = dict(
        status=final_status,
        error=error,
        protocol=PROTOCOL,
        counts=counts,
        stages=stages,
        engineering_instruments={
            str(p.relative_to(ENGINEERING)): read(p)
            for pattern in ("instrument_*/instrument_result.json", "adapter_*/adapter_result.json")
            for p in ENGINEERING.glob(pattern)
        },
        branch=git("branch", "--show-current"),
        source_commit=read(RUN_ROOT / "local_source_admission.json")["local_commit"]
        if (RUN_ROOT / "local_source_admission.json").exists()
        else git("rev-parse", "HEAD"),
        working_tree=git("status", "--short"),
        T0=window()["started_at"],
        deadline="2026-10-20T12:00:00+08:00",
        prompt="prompts/89_STAGE_F46_BIDIRECTIONAL_ROLE_SWAP_PROMPT.md",
        recommendation_role="H",
        default_model="F21",
        promotion_status="NOT_AUTHORIZED",
        safe_to_sleep=False,
    )
    text = (
        "# F46 双向角色选择替换实验\n\n"
        + json.dumps(evidence, ensure_ascii=False, indent=2)
        + "\n\n固定三个C终点、四张诊断桌；不外推28桌实力，不晋级。\n"
        "模型、原片和轨迹为本地ignored资产。外部凭证另证writer和observer退出。\n"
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
    subprocess.run(["git", "diff", "--cached", "--stat"], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(
        ["git", "commit", "-m", "report: archive F46 bidirectional role intervention"],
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
        counts=counts,
        error=error,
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
        branch != "codex/stage-f46-bidirectional-role-swap"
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
        if final["scientific_evaluation_games"] != 7040:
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
            "cal",
            "budget",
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
    os.environ["F46_CONTEXT"] = str(RUN_ROOT / "implementation_window.json")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("native self unavailable")
    register(own, mode)
    if mode not in {"prepare", "postcheck"}:
        from scripts.training_runtime_safety import ProcessIdentity

        lock = read(RUN_ROOT / "controller.lock")
        driver = ProcessIdentity(lock["pid"], lock["created_ticks"])
        if native.identity(driver.pid) != driver or native.descendants(driver).get(own.pid) != own:
            raise RuntimeError("stage not owned by unique driver")
    maximum = (
        ENGINEERING_END
        if mode in {"prepare", "preflight", "source_gate"}
        else CAL_END
        if mode == "cal"
        else BUDGET_END
        if mode == "budget"
        else COMPUTE_END
        if mode in {"dev", "g5", "analyze", "audit", "deliver"}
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
        elif mode == "cal":
            result = calibration()
        elif mode == "budget":
            result = freeze_budget()
        elif mode == "dev":
            from scripts.f46_evaluation import evaluate

            result = evaluate("DEV", read(RUN_ROOT / "phase_schedule.json")["dev_finish_at"])
        elif mode == "g5":
            result = validation("G5")
        elif mode == "analyze":
            from scripts.f46_analysis import analyze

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
