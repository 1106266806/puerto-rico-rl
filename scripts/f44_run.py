"""F44 engineering validation, immutable inputs/history, delivery and bounded CLI."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from scripts import training_process_safety as native
from scripts.f38_native_deadline import arm_native_deadline
from scripts.f44_context import (
    DEADLINE,
    ENGINEERING,
    F42_INPUT,
    F42_WORKSPACE,
    F43_WORKSPACE,
    INPUT_ROOT,
    MODELS,
    OLD_WORKSPACE,
    PROTOCOL,
    RUN_ROOT,
    SCOPE,
    TABLES,
    WORKSPACE,
    ExecutionContext,
    read,
    require_stage,
)
from scripts.f44_native import register, run_command
from scripts.f44_protocol import (
    agent_configuration,
    check,
    env,
    git,
    publish,
    replication_budget,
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
        | {p.relative_to(WORKSPACE).as_posix() for p in (WORKSPACE / "scripts").glob("f44_*.py")}
    )
    test_files = [
        "tests/training/test_stage_f36_f38.py",
        "tests/training/test_stage_f39_f41.py",
        "tests/training/test_f41_restart.py",
        "tests/training/test_f42.py",
        "tests/training/test_f44.py",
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
            "tests.training.f44_legacy_asset_compat",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(ASSET_ROOT / f"runs/f27_f44_{stage.lower()}_attempt01_pytest_tmp"),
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
            "tests/training/f44_legacy_asset_compat.py",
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
        [py, "-m", "scripts.f44_validation_instrument", "--stage", stage],
        [py, "scripts/validate_stage_f41.py", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def validation(stage: str) -> dict[str, Any]:
    started = time.time()
    agent_configuration()
    window = read(RUN_ROOT / "implementation_window.json")
    finish = (
        window["engineering_finish_at"]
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
        environment["F44_PHASE_FINISH"] = str(finish)
        environment["F42_PHASE_FINISH"] = str(finish)
        environment["F44_VALIDATION_STAGE"] = stage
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


def history_roots() -> list[Path]:
    from scripts import train_stage_f40 as r

    paths = list(r.protected_history_roots())
    paths.extend(
        [
            OLD_WORKSPACE / "runs",
            OLD_WORKSPACE / "reports",
            OLD_WORKSPACE / "prompts",
            F42_WORKSPACE / "runs",
            F42_WORKSPACE / "reports",
            F42_WORKSPACE / "prompts",
            F43_WORKSPACE / "runs",
            F43_WORKSPACE / "reports",
            F43_WORKSPACE / "prompts",
        ]
    )
    return paths


def history_snapshot() -> dict[str, Any]:
    from scripts.f39_inputs import verify_original_checkout

    verify_original_checkout(RUN_ROOT / "original_checkout_guard.json")
    # Preserve the previously audited SHA baseline; unchanged metadata is required now.
    old = read(
        F43_WORKSPACE
        / "runs/evaluation/stage_f43_fresh_seed_retention_replication/protected_inventory.json"
    )["files"]
    files = dict(old)
    for text, item in old.items():
        check(read(RUN_ROOT / "implementation_window.json")["engineering_finish_at"])
        stat = Path(text).stat()
        if (stat.st_size, stat.st_mtime_ns) != (item["size"], item["mtime_ns"]):
            raise ValueError("previously protected history metadata changed")
    for folder in history_roots():
        if not folder.is_dir():
            raise ValueError("protected history directory missing")
        for path in folder.rglob("*"):
            if path.is_file() and str(path) not in files:
                check(read(RUN_ROOT / "implementation_window.json")["engineering_finish_at"])
                before = path.stat()
                digest = sha(path)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError("history changed while recording")
                files[str(path)] = {
                    "sha256": digest,
                    "size": after.st_size,
                    "mtime_ns": after.st_mtime_ns,
                }
    value = {
        "files": files,
        "roots": [str(p) for p in history_roots()],
        "old_inventory_sha256": sha(
            F43_WORKSPACE
            / "runs/evaluation/stage_f43_fresh_seed_retention_replication/protected_inventory.json"
        ),
        "old_known_sha_baseline_preserved": True,
    }
    publish(RUN_ROOT / "protected_inventory.json", value)
    return {"protected_files": len(files)}


def verify_history(*, heavy: bool, finish: float) -> dict[str, Any]:
    from scripts.f39_inputs import verify_original_checkout

    verify_original_checkout(RUN_ROOT / "original_checkout_guard.json")
    inventory = read(RUN_ROOT / "protected_inventory.json")
    current = {str(p) for folder in history_roots() for p in folder.rglob("*") if p.is_file()}
    if current != set(inventory["files"]):
        raise ValueError("protected history file set differs")
    for text, item in inventory["files"].items():
        check(finish)
        stat = Path(text).stat()
        if (stat.st_size, stat.st_mtime_ns) != (item["size"], item["mtime_ns"]):
            raise ValueError("protected history metadata differs")
        if heavy and sha(Path(text)) != item["sha256"]:
            raise ValueError("protected history SHA differs")
    return {
        "status": "PASS",
        "files": len(current),
        "mode": "FULL_SHA_AND_METADATA" if heavy else "FILE_SET_AND_METADATA",
    }


def prepare() -> dict[str, Any]:
    import numpy as np

    from scripts.evaluate_stage_f41 import config_path_for_model
    from scripts.f42_data import input_index
    from scripts.f44_protocol import freeze_source
    from scripts.f44_seeds import allocate
    from scripts.f44_statistics import shared_draws
    from scripts.stage_f39_f41 import model_identity

    ExecutionContext().validate()
    config = agent_configuration()
    publish(RUN_ROOT / "agent_admission.json", config)
    shutil.copy2(
        INPUT_ROOT / "original_checkout_guard.json", RUN_ROOT / "original_checkout_guard.json"
    )
    inputs = input_index(verify_assets=True)
    for name in (
        "final.json",
        "analysis_result.json",
        "independent_numeric_audit.json",
        "history_audit.json",
        "delivery_postcheck.json",
        "report_receipt.json",
        "source_manifest.json",
    ):
        path = F42_INPUT / name
        inputs["hashes"][str(path)] = sha(path)
    if (
        read(F42_INPUT / "final.json")["status"] != "COMPLETE"
        or read(F42_INPUT / "independent_numeric_audit.json")["status"] != "PASS"
    ):
        raise ValueError("F42 final audit missing")
    models = {}
    for model in MODELS:
        old = next(t for t in inputs["tasks"] if t["model_id"] == model)
        path = Path(old["checkpoint_path"])
        configuration = config_path_for_model(model)
        identity = model_identity(path, configuration)
        if (
            sha(path) != old["checkpoint_sha256"]
            or sha(configuration) != old["effective_config_hash"]
        ):
            raise ValueError("frozen endpoint identity differs")
        models[model] = {
            "checkpoint_path": str(path),
            "checkpoint_sha256": sha(path),
            "config_path": str(configuration),
            "config_sha256": sha(configuration),
            "identity": identity,
        }
    publish(
        RUN_ROOT / "input_manifest.json",
        {
            "protocol": PROTOCOL,
            "scope": SCOPE,
            "models": models,
            "hashes": inputs["hashes"],
            "original_tasks_sha256": sha(INPUT_ROOT / "diagnostic_task_manifest.json"),
            "original_rotation_rule": "stage_f20.balanced_assignments",
            "deterministic_policy": True,
            "workers": 4,
            "torch_threads": 1,
            "device": "cpu",
        },
    )
    publish(
        RUN_ROOT / "analysis_spec.json",
        {
            "models": list(MODELS),
            "tables": list(TABLES),
            "seeds": 64,
            "seats": 4,
            "bootstrap": 10000,
            "rng": 44044,
            "confidence": 0.95,
            "quantile": "linear",
            "primary": "X01_FIXED_THREE_C_EQUAL_MEAN_RANK_GAIN_H_MINUS_C",
            "old_and_new_pooled": False,
            "scientific_training_samples": 0,
            "scientific_ppo_updates": 0,
        },
    )
    with (RUN_ROOT / "bootstrap_draws_frozen.npy").open("xb") as stream:
        np.save(stream, shared_draws(), allow_pickle=False)
    seeds = allocate()
    freeze_source()
    from scripts.f44_evaluation import make_tasks

    publish(
        RUN_ROOT / "task_manifest.json",
        {"protocol": PROTOCOL, "tasks": make_tasks(seeds["namespaces"]["REPLICATION"]["values"])},
    )
    result = history_snapshot()
    state("PREPARED", **result)
    return result


def resources() -> dict[str, Any]:
    import platform

    paths = [
        p
        for table in TABLES
        for p in (INPUT_ROOT / "evaluation/DIAGNOSTIC").glob(f"*/{table}/seed_*/shard.json")
    ]
    if len(paths) != 128 or (os.cpu_count() or 0) < 4:
        raise ValueError("resource/history basis missing")
    old_bytes = sum(p.stat().st_size for p in paths)
    required = max(10 * 1024**3, 8 * old_bytes + 2 * 1024**3)
    actual = shutil.disk_usage(WORKSPACE).free
    if actual < required:
        raise ValueError("insufficient raw/replay/engineering disk allowance")
    value = {
        "status": "PASS",
        "workers": 4,
        "torch_threads": 1,
        "device": "cpu",
        "cpu_count": os.cpu_count(),
        "platform": platform.platform(),
        "old_raw_tasks": 128,
        "old_raw_bytes": old_bytes,
        "required_free_bytes": required,
        "actual_free_bytes": actual,
        "recorded_at": time.time(),
    }
    publish(RUN_ROOT / "resource_admission.json", value)
    return value


def admit() -> dict[str, Any]:
    agent_configuration()
    proof = verify_local_commit()
    publish(RUN_ROOT / "local_source_admission.json", proof)
    g1 = read(RUN_ROOT / "validation_g1.json")
    if g1["status"] != "PASS" or len(g1["results"]) != 12:
        raise ValueError("full G1 not complete")
    probe = read(ENGINEERING / "probe_g1/probe_result.json")
    if (probe["status"], probe["games"], probe["replay_games"]) != ("PASS", 64, 64):
        raise ValueError("complete representative timing missing")
    resources()
    now = time.time()
    window = read(RUN_ROOT / "implementation_window.json")
    budget = replication_budget(
        now, window["started_at"], g1["wall_seconds"], probe["wall_seconds"]
    )
    budget["bindings"] = {
        name: sha(RUN_ROOT / name)
        for name in (
            "implementation_window.json",
            "source_manifest.json",
            "input_manifest.json",
            "seed_manifest.json",
            "analysis_spec.json",
            "bootstrap_draws_frozen.npy",
            "task_manifest.json",
            "validation_g1.json",
            "resource_admission.json",
        )
    }
    budget["probe_g1_sha256"] = sha(ENGINEERING / "probe_g1/probe_result.json")
    budget["historical_timing_bindings"] = {
        str(p): sha(p)
        for p in [
            INPUT_ROOT / "diagnostic_result.json",
            *(INPUT_ROOT / "evaluation/DIAGNOSTIC").glob("*/*/seed_*/timing.json"),
        ]
    }
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise RuntimeError("BUDGET_INSUFFICIENT_ENGINEERING_CHECKPOINT")
    dispatch = now + budget["evaluation_seconds"]
    replication_finish = dispatch + 900
    g5_finish = replication_finish + budget["g5_seconds"]
    publish(
        RUN_ROOT / "phase_schedule.json",
        {
            "replication_finish_at": replication_finish,
            "dispatch_stop_at": dispatch,
            "g5_finish_at": g5_finish,
            "numeric_finish_at": g5_finish + 900,
            "audit_finish_at": g5_finish + 900 + 5400,
            "delivery_finish_at": g5_finish + 900 + 6300,
            "budget_sha256": sha(RUN_ROOT / "budget.json"),
        },
    )
    return budget


def push(purpose: str) -> dict[str, Any]:
    attempts = list((RUN_ROOT / "push_attempts").glob("[0-9][0-9].json"))
    if len(attempts) >= 2 or time.time() + 45 >= DEADLINE - 900:
        return {"status": "PUSH_PENDING", "reason": "LIMIT_OR_DEADLINE"}
    branch = git("branch", "--show-current")
    remote = git("remote", "get-url", "origin")
    if (
        branch != "codex/stage-f44-fresh-seed-retention-restart"
        or remote != "https://github.com/1106266806/puerto-rico-rl.git"
    ):
        raise ValueError("unexpected branch/remote")
    commit = git("rev-parse", "HEAD")
    slot = RUN_ROOT / "push_attempts" / f"{len(attempts) + 1:02d}.json"
    publish(slot, {"purpose": purpose, "commit": commit, "started_at": time.time()})
    import subprocess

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
            git("ls-remote", "origin", f"refs/heads/{branch}", timeout=10).split()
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


def audit() -> dict[str, Any]:
    from scripts.f44_audit import audit as numeric

    schedule = read(RUN_ROOT / "phase_schedule.json")
    state("INDEPENDENT_AUDIT")
    value = numeric(schedule["audit_finish_at"])
    heavy = verify_history(heavy=True, finish=schedule["audit_finish_at"])
    publish(RUN_ROOT / "history_audit.json", heavy)
    verify_source()
    return value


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
        / f"{max(numbers, default=0) + 1:02d}_STAGE_F44_FRESH_SEED_RETENTION_REPLICATION_REPORT.md"
    )
    completed = list((RUN_ROOT / "evaluation").glob("*/*/seed_*/commit.json"))
    lines = [
        "# F44 fresh-seed fixed-endpoint replication",
        "",
        f"Status: {final_status}. Protocol: {PROTOCOL}.",
        f"Error: {error or 'none'}.",
        "",
        f"Actual committed scientific tasks/games: {len(completed)} / {len(completed) * 4}.",
        "Scientific training samples/PPO updates: 0. Frozen policy evaluation uses real inference; counts below are actual calls, not zero.",  # noqa: E501
        "H recommended; F21 default; candidate NOT_SELECTED_BY_DESIGN; CONFIRM NOT_PLANNED; promotion NOT_AUTHORIZED.",  # noqa: E501
        "Formal training NOT_RUN; K learning effect NOT_EVALUATED. Two-table fixed-endpoint replication is not overall-strength confirmation.",  # noqa: E501
        "",
        "## Actual stages",
    ]
    for name in (
        "validation_g1.json",
        "replication_result.json",
        "validation_g5.json",
        "analysis_result.json",
        "independent_numeric_audit.json",
        "history_audit.json",
        "budget.json",
    ):
        p = RUN_ROOT / name
        if p.exists():
            v = read(p)
            lines.append(
                f"- {name}: status={v.get('status', 'FROZEN')}, wall_seconds={v.get('wall_seconds', 'not a timed stage')}, SHA256={sha(p)}"  # noqa: E501
            )
        else:
            lines.append(f"- {name}: NOT_COMPLETED")
    if (RUN_ROOT / "replication_result.json").exists():
        v = read(RUN_ROOT / "replication_result.json")
        lines.append(
            f"Actual model inference calls: {v['model_inference_calls']}; focal model calls: {v['focal_model_inference_calls']}; dual replay games: {v['replay_games']}."  # noqa: E501
        )
    if (RUN_ROOT / "analysis_result.json").exists():
        v = read(RUN_ROOT / "analysis_result.json")
        lines += [
            "",
            "## Primary result",
            json.dumps(v["primary"], ensure_ascii=False),
            "",
            "## All endpoints and tables",
            "Rank gain H-C; first gain C-H. Seats averaged before shared64-seed bootstrap10000/RNG44044. Intervals descriptive; no multiple-secondary significance claim.",  # noqa: E501
            "|Table|Endpoint|Rank gain [95% interval]|First-rate gain [interval]|Rank LOO range / flips|",  # noqa: E501
            "|---|---|---|---|---|",
        ]
        a = v["summaries"]["rank_gain"]["table_results"]
        b = v["summaries"]["first_gain"]["table_results"]
        for ti, t in enumerate(TABLES):
            for mi, m in enumerate([*MODELS[1:], "FIXED_C_MEAN"]):
                lines.append(
                    f"|{t}|{m}|{a['point'][mi][ti]:+.6f} [{a['descriptive_95_ci'][0][mi][ti]:+.6f}, {a['descriptive_95_ci'][1][mi][ti]:+.6f}]|{b['point'][mi][ti]:+.6f} [{b['descriptive_95_ci'][0][mi][ti]:+.6f}, {b['descriptive_95_ci'][1][mi][ti]:+.6f}]|[{a['loo_min'][mi][ti]:+.6f}, {a['loo_max'][mi][ti]:+.6f}] / {a['loo_sign_flips'][mi][ti]}|"  # noqa: E501
                )
        lines += [
            "",
            "## Complete seat, seed, leave-one-out and table contrast results",
            json.dumps(v["summaries"], ensure_ascii=False, indent=2),
            "",
            "## Native rank distributions and tied-last group",
            json.dumps(v["rank_distributions"], ensure_ascii=False, indent=2),
            "",
            "## Old16 reference, never pooled with new64",
            json.dumps(v["old_16_seed_reference"], ensure_ascii=False, indent=2),
            "",
            "Effects are associations for four fixed policies. Cross-table differences do not alone prove X01 loss and D01 gain. A nonnegative point or interval crossing zero is not equivalence. No single-action causality and no beta0.20 training effect is evaluated.",  # noqa: E501
        ]
    incomplete = []
    for folder in sorted(ENGINEERING.glob("instrument_*")):
        if folder.is_dir() and not (folder / "instrument_result.json").exists():
            incomplete.append(
                {
                    "path": str(folder),
                    "status": "INCOMPLETE_ENGINEERING_NOT_PRODUCTION",
                    "committed_update_receipts": len(
                        list((folder / "instrument").glob("*/receipts/update_*.json"))
                    ),
                    "evaluation_committed_games": 4
                    * len(list((folder / "evaluation").glob("*/*/*/seed_*/commit.json"))),
                }
            )
    lines += [
        "",
        "## Preserved incomplete engineering instruments",
        json.dumps(incomplete, indent=2),
        "Named instrument counts do not claim a total count of all internal pytest simulations.",
    ]
    raw_rollouts = list((RUN_ROOT / "evaluation").glob("*/*/seed_*/attempts/*/rollout_f*.json"))
    lines.append(
        f"Scientific completed rollout envelopes, including uncommitted tasks if any: {len(raw_rollouts)}. Failed/hard-killed in-flight inference counts may be incomplete; no zero count is inferred."  # noqa: E501
    )
    instruments = []
    for p in sorted(ENGINEERING.glob("instrument_*/instrument_result.json")):
        v = read(p)
        instruments.append(
            {
                "path": str(p),
                "sha256": sha(p),
                **{
                    k: v[k]
                    for k in (
                        "instrument_updates",
                        "recovery_validation_updates",
                        "legacy_reference_updates",
                        "evaluation_games",
                        "recorded_replay_games",
                    )
                },
            }
        )
    for p in sorted(ENGINEERING.glob("probe_*/instrument_result.json")):
        instruments.append({"path": str(p), "sha256": sha(p), **read(p)})
    lines += [
        "",
        "## Engineering-only instruments",
        json.dumps(instruments, indent=2),
        "",
        "## Safety and version",
        "Automatic closure uses content verification followed by held-handle writer/Job exit proof. This report cannot certify its own writer or observer exit.",  # noqa: E501
        f"Branch: {git('branch', '--show-current')}.",
        f"Source commit: {read(RUN_ROOT / 'local_source_admission.json')['local_commit'] if (RUN_ROOT / 'local_source_admission.json').exists() else git('rev-parse', 'HEAD')}.",  # noqa: E501
        "Deadline: 2026-10-18T12:00:00+08:00; earlier leases remain binding. No main merge/tag/deployment. Model/raw assets local ignored, not GitHub model backup.",  # noqa: E501
        "Prompt: prompts/87_STAGE_F44_FRESH_SEED_RETENTION_RESTART_PROMPT.md.",
    ]
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")
    if git("diff", "--cached", "--name-only"):
        raise ValueError("preexisting staged report changes")
    relative = path.relative_to(WORKSPACE).as_posix()
    subprocess.run(["git", "add", "--", relative], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(["git", "diff", "--cached", "--check"], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(
        ["git", "commit", "-m", "report: archive F44 fresh-seed fixed-endpoint replication"],
        cwd=WORKSPACE,
        check=True,
        timeout=30,
    )
    backup = push("report")
    value = {
        "status": final_status,
        "path": str(path),
        "sha256": sha(path),
        "local_commit": git("rev-parse", "HEAD"),
        "backup": backup,
        "error": error,
    }
    publish(RUN_ROOT / "report_receipt.json", value)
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
        if final["scientific_evaluation_games"] != 2048:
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=(
            "prepare",
            "preflight",
            "source_gate",
            "replicate",
            "analyze",
            "g5",
            "audit",
            "deliver",
            "postcheck",
        ),
    )
    args = parser.parse_args()
    if args.mode != "prepare":
        require_stage(SCOPE, args.mode)
    os.environ["F44_CONTEXT"] = str(RUN_ROOT / "implementation_window.json")
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("native identity unavailable")
    register(own, args.mode)
    if args.mode not in {"prepare", "postcheck"}:
        from scripts.training_runtime_safety import ProcessIdentity

        lock = read(RUN_ROOT / "controller.lock")
        expected_driver = ProcessIdentity(lock["pid"], lock["created_ticks"])
        if (
            native.identity(expected_driver.pid) != expected_driver
            or native.descendants(expected_driver).get(own.pid) != own
        ):
            raise RuntimeError("F44 phase is not owned by the unique live driver")
    window = read(RUN_ROOT / "implementation_window.json")
    maximum = {
        "prepare": window["engineering_finish_at"],
        "preflight": window["engineering_finish_at"],
        "source_gate": window["engineering_finish_at"],
        "replicate": window["compute_finish_at"],
        "analyze": window["compute_finish_at"],
        "g5": window["compute_finish_at"],
        "audit": window["audit_finish_at"],
        "deliver": window["postcheck_finish_at"],
        "postcheck": window["postcheck_finish_at"],
    }[args.mode]
    arm_native_deadline(maximum)
    try:
        if args.mode == "prepare":
            result = prepare()
        elif args.mode == "preflight":
            result = validation("G1")
        elif args.mode == "source_gate":
            result = admit()
            result["backup"] = push("source")
        elif args.mode == "replicate":
            from scripts.f44_evaluation import replicate

            agent_configuration()
            verify_source()
            state("REPLICATION")
            result = replicate()
        elif args.mode == "analyze":
            from scripts.f44_analysis import analyze

            agent_configuration()
            verify_source()
            state("FRESH_SEED_ANALYSIS")
            result = analyze(read(RUN_ROOT / "phase_schedule.json")["numeric_finish_at"])
        elif args.mode == "g5":
            result = validation("G5")
        elif args.mode == "audit":
            agent_configuration()
            result = audit()
        elif args.mode == "deliver":
            result = report("COMPLETE_PENDING_NATIVE_EXIT")
        else:
            result = postcheck()
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except BaseException as error:
        failure = {
            "mode": args.mode,
            "error_type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
            "at": time.time(),
        }
        path = ENGINEERING / "failures" / f"{args.mode}_{time.time_ns()}.json"
        publish(path, failure)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
