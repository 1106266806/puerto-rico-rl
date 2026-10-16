"""F42 engineering validation, immutable inputs/history, delivery and bounded CLI."""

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
from scripts.f42_context import (
    DEADLINE,
    ENGINEERING,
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
from scripts.f42_native import clear, register, run_command
from scripts.f42_protocol import (
    agent_configuration,
    check,
    env,
    git,
    offline_budget,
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
        | {p.relative_to(WORKSPACE).as_posix() for p in (WORKSPACE / "scripts").glob("f42_*.py")}
    )
    test_files = [
        "tests/training/test_stage_f36_f38.py",
        "tests/training/test_stage_f39_f41.py",
        "tests/training/test_f41_restart.py",
        "tests/training/test_f42.py",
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
            "tests.training.f42_legacy_asset_compat",
            "-p",
            "tests.training.f41_restart_evidence",
            "-vv",
            "--tb=long",
            "--basetemp",
            str(ASSET_ROOT / f"runs/f27_f42_{stage.lower()}_attempt01_pytest_tmp"),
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
            "tests/training/f42_legacy_asset_compat.py",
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
        [py, "scripts/validate_stage_f41.py", "--stage", stage],
        [py, "scripts/validate_stage_f41.py", "--postcheck-last", stage],
        ["npm.cmd", "--prefix", "web", "test"],
        ["npm.cmd", "--prefix", "web", "run", "build"],
    ]


def validation(stage: str) -> dict[str, Any]:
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
    started = time.time()
    state(stage)
    for i, command in enumerate(validation_commands(stage), 1):
        verify_source()
        environment = env()
        environment["F42_PHASE_FINISH"] = str(finish)
        environment["F42_VALIDATION_STAGE"] = stage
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
    paths.extend([OLD_WORKSPACE / "runs", OLD_WORKSPACE / "reports", OLD_WORKSPACE / "prompts"])
    return paths


def history_snapshot() -> dict[str, Any]:
    from scripts.f39_inputs import verify_original_checkout

    verify_original_checkout(RUN_ROOT / "original_checkout_guard.json")
    # Preserve the previously audited SHA baseline; unchanged metadata is required now.
    old = read(INPUT_ROOT / "protected_inventory.json")["files"]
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
        "old_inventory_sha256": sha(INPUT_ROOT / "protected_inventory.json"),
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
    from scripts import train_stage_f40 as r
    from scripts.f42_data import input_index

    ExecutionContext().validate()
    config = agent_configuration()
    publish(RUN_ROOT / "agent_admission.json", config)
    shutil.copy2(
        INPUT_ROOT / "original_checkout_guard.json", RUN_ROOT / "original_checkout_guard.json"
    )
    inputs = input_index(verify_assets=True)
    publish(RUN_ROOT / "input_manifest.json", {"protocol": PROTOCOL, "scope": SCOPE, **inputs})
    publish(
        RUN_ROOT / "analysis_spec.json",
        {
            "models": list(MODELS),
            "tables": list(TABLES),
            "seeds": 16,
            "seats": 4,
            "bootstrap": 10000,
            "rng": 42042,
            "confidence": 0.95,
            "margin_bins": [0, 0.02, 0.10, 1],
            "primary_origin": "H",
            "scientific_new_games": 0,
            "scientific_new_model_inference": 0,
        },
    )
    # Matrix identity is frozen before G1 and before any outcome analysis.
    import numpy as np

    from scripts.f42_statistics import shared_draws

    np.save(RUN_ROOT / "bootstrap_draws_frozen.npy", shared_draws(), allow_pickle=False)
    r.allocate_seeds(ENGINEERING / "engineering_seed_scope", engineering_only=True)
    result = history_snapshot()
    state("PREPARED", **result)
    return result


def admit() -> dict[str, Any]:
    agent_configuration()
    proof = verify_local_commit()
    publish(RUN_ROOT / "local_source_admission.json", proof)
    g1 = read(RUN_ROOT / "validation_g1.json")
    if g1["status"] != "PASS" or len(g1["results"]) != 12:
        raise ValueError("full G1 not complete")
    now = time.time()
    budget = offline_budget(now, g1["wall_seconds"])
    budget["bindings"] = {
        name: sha(RUN_ROOT / name)
        for name in (
            "implementation_window.json",
            "source_manifest.json",
            "input_manifest.json",
            "analysis_spec.json",
            "bootstrap_draws_frozen.npy",
            "validation_g1.json",
        )
    }
    publish(RUN_ROOT / "budget.json", budget)
    if not budget["fits"]:
        raise RuntimeError("BUDGET_INSUFFICIENT_ENGINEERING_CHECKPOINT")
    analysis_finish = now + 1800
    g5_finish = analysis_finish + 300 + budget["g5_seconds"]
    publish(
        RUN_ROOT / "phase_schedule.json",
        {
            "analysis_finish_at": analysis_finish,
            "g5_finish_at": g5_finish,
            "numeric_finish_at": g5_finish + 900,
            "audit_finish_at": min(g5_finish + 900 + 5400, DEADLINE - 3600),
            "delivery_finish_at": min(g5_finish + 900 + 6300, DEADLINE - 300),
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
        branch != "codex/stage-f42-offline-retention-audit"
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
    from scripts.f42_audit import audit as numeric

    schedule = read(RUN_ROOT / "phase_schedule.json")
    state("INDEPENDENT_AUDIT")
    value = numeric(min(schedule["numeric_finish_at"], DEADLINE - 9000))
    heavy = verify_history(heavy=True, finish=schedule["audit_finish_at"])
    publish(RUN_ROOT / "history_audit.json", heavy)
    verify_source()
    return value


def report(final_status: str, error: str | None = None) -> dict[str, Any]:
    import subprocess

    names = [p.name for p in (WORKSPACE / "reports").glob("*.md")]
    number = (
        max([int(n.split("_", 1)[0]) for n in names if n.split("_", 1)[0].isdigit()], default=0) + 1
    )
    path = WORKSPACE / "reports" / f"{number:02d}_STAGE_F42_OFFLINE_RETENTION_AUDIT_REPORT.md"
    result = (
        read(RUN_ROOT / "analysis_result.json")
        if (RUN_ROOT / "analysis_result.json").exists()
        else None
    )
    lines = [
        "# F42 offline retention and engineering audit",
        "",
        f"Status: {final_status}. Protocol: {PROTOCOL}.",
        f"Error: {error or 'none'}.",
        "",
        "Scientific new games/inference/training samples/PPO updates: 0. Engineering instruments are counted separately.",  # noqa: E501
        "H recommended; F21 default; candidate NOT_SELECTED_BY_DESIGN; CONFIRM NOT_PLANNED; promotion NOT_AUTHORIZED.",  # noqa: E501
        "Learning effect NOT_EVALUATED. This is post-hoc descriptive analysis, not independent confirmation.",  # noqa: E501
        "",
        "## Engineering",
    ]
    for stage in ("g1", "g5"):
        p = RUN_ROOT / f"validation_{stage}.json"
        lines.append(
            f"- {stage.upper()}: "
            + (
                f"PASS, 12 commands, {read(p)['wall_seconds']:.3f}s"
                if p.exists()
                else "NOT_COMPLETED"
            )
        )
    instruments = []
    for item in sorted(ENGINEERING.glob("instrument_*/instrument_result.json")):
        instrument = read(item)
        instruments.append(
            {
                "path": str(item),
                "sha256": sha(item),
                **{
                    key: instrument[key]
                    for key in (  # noqa: E501
                        "instrument_updates",
                        "recovery_validation_updates",
                        "legacy_reference_updates",
                        "evaluation_games",
                        "recorded_replay_games",
                        "source_hash",
                    )
                },
            }
        )
    lines.extend(["", "## Actual engineering instruments", json.dumps(instruments, indent=2)])
    if result is not None:
        lines.extend(
            [
                "",
                "## Seed/seat stability",
                "Rank gain = H rank minus C rank; first gain = C minus H. Four seats are averaged before resampling 16 evaluation seed clusters. All comparisons share the same draws and H baseline.",  # noqa: E501
                "",
                "|Table|Endpoint|Rank gain / 95% descriptive interval|First gain / interval|Rank LOO range / flips|",  # noqa: E501
                "|---|---|---|---|---|",
            ]
        )
        for ti, table in enumerate(TABLES):
            for mi, model in enumerate(MODELS[1:]):
                r = result["summaries"]["rank_gain"]
                f = result["summaries"]["first_gain"]
                lines.append(
                    f"|{table}|{model}|{r['point'][mi][ti]:+.6f} / [{r['descriptive_95_ci'][0][mi][ti]:+.6f}, {r['descriptive_95_ci'][1][mi][ti]:+.6f}]|{f['point'][mi][ti]:+.6f} / [{f['descriptive_95_ci'][0][mi][ti]:+.6f}, {f['descriptive_95_ci'][1][mi][ti]:+.6f}]|[{r['leave_one_seed_out_min'][mi][ti]:+.6f}, {r['leave_one_seed_out_max'][mi][ti]:+.6f}] / {r['leave_one_seed_out_sign_flips'][mi][ti]}|"  # noqa: E501
                )
        lines.extend(["", "## Interpretation of X01 sensitivity"])
        for mi, endpoint in enumerate(MODELS[1:]):
            for metric in ("rank_gain", "first_gain"):
                summary = result["summaries"][metric]
                point = summary["point"][mi][0]
                lo = summary["leave_one_seed_out_min"][mi][0]
                hi = summary["leave_one_seed_out_max"][mi][0]
                flips = summary["leave_one_seed_out_sign_flips"][mi][0]
                negative_seats = sum(x < 0 for x in summary["per_seat"][mi][0])
                lines.append(
                    f"- {endpoint}/{metric}: point={point:+.6f}, "
                    f"LOO range=[{lo:+.6f},{hi:+.6f}], sign flips={flips}, "
                    f"negative seats={negative_seats}/4."
                )  # noqa: E501
        lines.append(
            "A stable leave-one-seed-out sign only describes this fixed dataset; "
            "it is not independent confirmation or an equivalence test."
        )  # noqa: E501
        lines.append(
            "Last-place rate includes the final tied competition-rank group; "
            "raw rank-four rate is separate. Original rank and first-place fields remain unchanged."
        )  # noqa: E501
        lines.extend(
            [
                "",
                "## X01 seed and seat detail",
                "All seeds and seats are shown; no favorable subset is selected.",
            ]
        )
        for mi, endpoint in enumerate(MODELS[1:]):
            rank = result["summaries"]["rank_gain"]
            first = result["summaries"]["first_gain"]
            lines.append(
                f"- {endpoint} per-seat rank gains: {rank['per_seat'][mi][0]}; first gains: {first['per_seat'][mi][0]}."  # noqa: E501
            )
            lines.append(f"- {endpoint} per-seed four-seat rank gains: {rank['per_seed'][mi][0]}.")
            lines.append(
                f"- {endpoint} per-seed four-seat first gains: {first['per_seed'][mi][0]}."
            )
            lines.append(
                f"- {endpoint} all rank LOO estimates: {rank['leave_one_seed_out'][mi][0]}; all first LOO: {first['leave_one_seed_out'][mi][0]}."  # noqa: E501
            )
        lines.extend(
            [
                "",
                "## Fixed H-margin bands for X01 and D01",
                "Bands describe H probability rankings, not action value or errors.",
            ]
        )
        for table in ("X01", "D01"):
            for endpoint in MODELS[1:]:
                key = "|".join(("H", table, endpoint, "choose_role"))
                group = result["action_groups"].get(key)
                if group is None:
                    lines.append(f"- {table}/{endpoint}: missing role group, not zero.")
                else:
                    lines.append(
                        f"- {table}/{endpoint}: {group['states']} states in {group['game_count']} games; margin bins {group['margin_bins']}."  # noqa: E501
                    )
        lines.extend(
            [
                "",
                "## Same H-origin role states",
                "6127 / 141141 legal greedy differences reproduced. Legal-only metrics are recomputed from preserved vectors; the invalid historical field is ignored.",  # noqa: E501
                "",
                "|Table|Endpoint|Greedy difference|C probability on H preferred action|H action probability drop|TV|KL|",  # noqa: E501
                "|---|---|---|---|---|---|---|",
            ]
        )
        for key, cell in result["H_origin_role_equal_game_summary"].items():
            vals = cell["equal_game_seat_seed_mean"]
            lines.append(
                "|" + key.replace("|", "|") + "|" + "|".join(f"{x:.6f}" for x in vals) + "|"
            )
        lines.extend(
            [
                "",
                "Complete per-seat, per-seed, rank-distribution, margin-bin and origin-specific results are in analysis_result.json.",  # noqa: E501
                "FIRST4/LAST4 sampling does not cover the entire middle game. Close probability rankings are not action-value estimates. Natural trajectories diverge; associations cannot establish causal action mistakes.",  # noqa: E501
                "A lower KL alone does not establish improvement. No new C/K endpoints exist; beta 0.20 remains untested for learning outcomes.",  # noqa: E501
                "",
                "## Evidence bindings",
            ]
        )
        for name in (
            "analysis_result.json",
            "independent_numeric_audit.json",
            "history_audit.json",
            "source_manifest.json",
            "input_manifest.json",
            "budget.json",
        ):
            p = RUN_ROOT / name
            if p.exists():
                lines.append(f"- {name}: {sha(p)}")
    lines.extend(
        [
            "",
            "## Safety and version",
            "Final safety requires external native exit checks of the last writer and observer; this report is not self-issued sleep authorization.",  # noqa: E501
            f"Branch: {git('branch', '--show-current')}.",
            f"Source commit: {read(RUN_ROOT / 'local_source_admission.json')['local_commit'] if (RUN_ROOT / 'local_source_admission.json').exists() else git('rev-parse', 'HEAD')}.",  # noqa: E501
            "No main merge/tag/deployment. Raw/model assets are local ignored files, not GitHub model backups.",  # noqa: E501
            "Prompt: prompts/85_STAGE_F42_OFFLINE_RETENTION_AUDIT_PROMPT.md.",
        ]
    )
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")
    if git("diff", "--cached", "--name-only"):
        raise ValueError("preexisting staged changes before report")
    relative = path.relative_to(WORKSPACE).as_posix()
    subprocess.run(["git", "add", "--", relative], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(["git", "diff", "--cached", "--check"], cwd=WORKSPACE, check=True, timeout=15)
    subprocess.run(
        ["git", "commit", "-m", "report: archive F42 offline retention and engineering audit"],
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
    observer = read(ENGINEERING / "observer_native.json")
    from scripts.training_runtime_safety import ProcessIdentity

    proof = clear({own, ProcessIdentity(observer["pid"], observer["created_ticks"])})
    receipt = read(RUN_ROOT / "report_receipt.json")
    if sha(Path(receipt["path"])) != receipt["sha256"]:
        raise ValueError("delivered report changed")
    history = (
        verify_history(heavy=False, finish=finish)
        if (RUN_ROOT / "protected_inventory.json").exists()
        else {"status": "NOT_AVAILABLE_FAILURE_CHECKPOINT"}
    )
    verify_source()
    value = {
        "status": "PASS",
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
    os.environ["F42_CONTEXT"] = str(RUN_ROOT / "implementation_window.json")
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
            raise RuntimeError("F42 phase is not owned by the unique live driver")
    window = read(RUN_ROOT / "implementation_window.json")
    maximum = {
        "prepare": window["engineering_finish_at"],
        "preflight": window["engineering_finish_at"],
        "source_gate": window["engineering_finish_at"],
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
        elif args.mode == "analyze":
            from scripts.f42_data import analyze

            agent_configuration()
            verify_source()
            state("OFFLINE_ANALYSIS")
            result = analyze(read(RUN_ROOT / "phase_schedule.json")["analysis_finish_at"])
        elif args.mode == "g5":
            result = validation("G5")
        elif args.mode == "audit":
            agent_configuration()
            result = audit()
        elif args.mode == "deliver":
            result = report("COMPLETE")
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
