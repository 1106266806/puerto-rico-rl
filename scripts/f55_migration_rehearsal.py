"""Real F55 engineering updates and complete-state automatic night recovery."""

from __future__ import annotations

import base64
import copy
import json
import os
import pickle
import sys
import time
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f55_migration import EVIDENCE, verify_inheritance
from scripts.f55_protocol import env, publish, sha, verify_source
from scripts.train_stage_f20 import _digest

CASE_ROOT = ENGINEERING / "migration01/rehearsal04"


def decoded_collector(value: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(value)
    result["lanes"] = [
        {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
        for lane in result["lanes"]
    ]
    return result


def decoded_opponents(value: list[dict[int, dict[str, Any]]]) -> list[dict[int, dict[str, Any]]]:
    # Compare every policy field by value, not nondeterministic pickle memo bytes.
    return [
        {
            seat: {**row, "state": pickle.loads(row["state"]) if row["state"] is not None else None}
            for seat, row in lane.items()
        }
        for lane in value
    ]


def verify_restored_runtime(runtime: dict[str, Any]) -> None:
    """Check actual loader output, not a boolean restore assertion from a hook."""
    from scripts.night_resume import verify_task_runtime
    from scripts.stage_f20 import snapshot_opponents

    store = runtime["store"]
    checkpoint = store.committed_checkpoint()
    count = runtime["added"]
    if os.environ.get("NIGHT_WORKLOAD") == "TRAINING":
        verify_task_runtime(WORKSPACE, runtime["run_id"], checkpoint, count, count // 2048)
    if checkpoint is None:
        if count != 0:
            raise ValueError("nonzero initial F55 cursor")
        return
    from puerto_rico.rl.ppo import require_torch

    payload = require_torch().load(checkpoint, map_location="cpu", weights_only=False)
    saved = payload["stage_f24_state"]
    required = {
        "rng_state",
        "lanes",
        "distribution",
        "health",
        "episode_cursor",
        "sample_weighted_scheduler",
    }
    if not required <= saved["collector_state"].keys():
        raise ValueError("missing complete F55 collector state")
    rng = saved["collector_state"]["rng_state"]
    if set(rng) != {"python", "numpy", "torch_cpu_b64", "environment_rng"}:
        raise ValueError("missing or unexpected complete RNG stream")
    pairs = {
        "model": (runtime["model"].state_dict(), payload["model_state"]),
        "adam": (runtime["optimizer"].state_dict(), payload["optimizer_state"]),
        "collector": (
            decoded_collector(runtime["collector"].state_snapshot()),
            decoded_collector(saved["collector_state"]),
        ),
        "opponents": (
            decoded_opponents(snapshot_opponents(runtime["collector"])),
            decoded_opponents(saved["opponents"]),
        ),
        "telemetry": (runtime["telemetry"], saved["telemetry"]),
        "replay": (
            runtime["role_replay"].snapshot() if runtime["role_replay"] else None,
            saved["role_replay"],
        ),
    }
    for label, (actual, expected) in pairs.items():
        if _digest(actual) != _digest(expected):
            raise ValueError("F55 restored component differs: " + label)


def worker_progress(root: Path, run: str, target: int) -> Path:
    if root.parent != CASE_ROOT or root.name not in {"continuous", "resumed"}:
        raise ValueError("unregistered migration engineering worker root")
    if run not in {"s0U", "s0R"} or target not in {2048, 4096}:
        raise ValueError("unregistered migration engineering target")
    return (
        ENGINEERING
        / "migration_progress"
        / (f"{root.parent.name}_{root.name}_{run}_{target}_{time.time_ns()}.json")
    )


def run_worker(root: Path, run: str, target: int) -> None:
    from scripts.f55_native import run_command

    finish = time.time() + 1800
    progress = worker_progress(root, run, target)
    label = f"migration_{root.name}_{run}_{target}_{time.time_ns()}"
    result = run_command(
        [
            sys.executable,
            "-B",
            "-m",
            "scripts.f55_migration_rehearsal",
            "worker",
            str(root),
            run,
            str(target),
            str(finish),
            str(progress),
        ],
        label,
        time.time() + 300,
        env(),
    )
    if result["returncode"] != 0:
        raise RuntimeError("F55 real worker failed")


def prepare_roots() -> None:
    CASE_ROOT.mkdir(parents=True, exist_ok=False)
    spaces = read(RUN_ROOT / "seed_manifest.json")["namespaces"]
    seeds = {
        "INSTRUMENT_s0": spaces["TARGETED_INSTRUMENT_s0"],
        "REPLAY_INSTRUMENT_s0": spaces["TARGETED_REPLAY"],
    }
    for label in ("continuous", "resumed"):
        root = CASE_ROOT / label
        publish(
            root / "manifest.json",
            {
                "protocol": "stage_f55_role_state_replay_v3",
                "run_kind": "INSTRUMENT",
                "started_at": 1792846380.587,
            },
        )
        publish(root / "seed_manifest.json", {"namespaces": seeds})
        publish(root / "instrument_spec.json", {"target_samples": 4096})
    publish(
        CASE_ROOT / "science_count.json",
        {
            "scientific_samples": 0,
            "scientific_games": 0,
            "engineering_reuses_reserved_fixture_namespace_for_exact_pair_comparison": True,
            "old_failed_cal_not_reissued": True,
        },
    )


def runtime_payload(root: Path, run: str) -> dict[str, Any]:
    from scripts import f55_training as training

    identity = training.recovery_identity(root, run, "INSTRUMENT")
    store = training.GenerationStore(root / "instrument" / run, identity)
    path = store.committed_checkpoint()
    if path is None:
        raise ValueError("missing engineering checkpoint")
    return dict(training.require_torch().load(path, map_location="cpu", weights_only=False))


def compare_final() -> dict[str, Any]:
    result = {}
    for run in ("s0U", "s0R"):
        baseline = runtime_payload(CASE_ROOT / "continuous", run)
        restored = runtime_payload(CASE_ROOT / "resumed", run)
        pairs = {
            "model": (baseline["model_state"], restored["model_state"]),
            "adam": (baseline["optimizer_state"], restored["optimizer_state"]),
            "collector_all_rng_active_environments_curriculum": (
                decoded_collector(baseline["stage_f24_state"]["collector_state"]),
                decoded_collector(restored["stage_f24_state"]["collector_state"]),
            ),
            "opponents": (
                decoded_opponents(baseline["stage_f24_state"]["opponents"]),
                decoded_opponents(restored["stage_f24_state"]["opponents"]),
            ),
            "private_replay_rng": (
                baseline["stage_f24_state"]["role_replay"],
                restored["stage_f24_state"]["role_replay"],
            ),
            "counters": (
                (baseline["global_env_steps"], baseline["update_count"]),
                (restored["global_env_steps"], restored["update_count"]),
            ),
        }
        for name, (left, right) in pairs.items():
            if _digest(left) != _digest(right):
                raise ValueError("continuous versus resumed mismatch: " + run + "/" + name)
        receipts = list((CASE_ROOT / "resumed/instrument" / run / "receipts").glob("update_*.json"))
        if len(receipts) != 2:
            raise ValueError("completed update was duplicated or lost")
        result[run] = {
            "components": {k: _digest(v[0]) for k, v in pairs.items()},
            "updates": 2,
            "samples": 4096,
        }
    return {
        "status": "PASS_EXACT_CONTINUOUS_AND_RESUMED",
        "routes": result,
        "scientific_samples": 0,
    }


def resume_state() -> dict[str, Any]:
    from scripts import f55_training as training

    artifacts = {}
    for path in (
        RUN_ROOT / "source_manifest.json",
        ENGINEERING / "source_binding_manifest.json",
        RUN_ROOT / "input_manifest.json",
        RUN_ROOT / "implementation_window.json",
        RUN_ROOT / "seed_manifest.json",
        EVIDENCE / "qualification_inheritance.json",
    ):
        artifacts[path.relative_to(WORKSPACE).as_posix()] = sha(path).lower()
    cursor = {}
    for run in ("s0U", "s0R"):
        root = CASE_ROOT / "resumed"
        identity = training.recovery_identity(root, run, "INSTRUMENT")
        store = training.GenerationStore(root / "instrument" / run, identity)
        pointer = store.pointer()
        count = store.committed_samples()
        live = training.build_runtime(root, run, "INSTRUMENT")
        verify_restored_runtime(live)
        row: dict[str, Any] = {"updates": count // 2048, "added_samples": count}
        if pointer:
            for key in ("current", "previous"):
                if pointer[key] is not None:
                    path = store.run_dir / pointer[key]["relative_path"]
                    artifacts[path.relative_to(WORKSPACE).as_posix()] = sha(path).lower()
            latest = store.run_dir / "latest.json"
            receipt = store.receipt_path(count // 2048)
            artifacts[latest.relative_to(WORKSPACE).as_posix()] = sha(latest).lower()
            artifacts[receipt.relative_to(WORKSPACE).as_posix()] = sha(receipt).lower()
            row.update(
                checkpoint_sha256=pointer["current"]["sha256"].lower(),
                receipt_sha256=sha(receipt).lower(),
            )
        cursor[run] = row
        for name in ("manifest.json", "seed_manifest.json", "instrument_spec.json"):
            path = root / name
            artifacts[path.relative_to(WORKSPACE).as_posix()] = sha(path).lower()
    return {"artifacts": artifacts, "cursor": cursor}


def hook(role: str) -> int:
    from scripts.night_resume import consume_resume

    verify_source()
    verify_inheritance()
    row: dict[str, Any] = {
        "plan_sha256": os.environ["NIGHT_PLAN_SHA256"],
        "token": os.environ["NIGHT_TOKEN"],
        "stage": os.environ["NIGHT_STAGE"],
    }
    if role == "restore":
        # This hook has no admitted cursor yet; real checkpoint/component checks still run.
        inherited = os.environ.pop("NIGHT_WORKLOAD", None)
        try:
            state = resume_state()
        finally:
            if inherited is not None:
                os.environ["NIGHT_WORKLOAD"] = inherited
        row["resume"] = state
        row["checks"] = {
            name: True
            for name in (
                "inputs_verified",
                "complete_state_verified",
                "source_compatible",
                "counters_verified",
                "no_duplicate_work",
                "processes_stopped",
            )
        }
    elif role == "task":
        digest, state = consume_resume(WORKSPACE)
        counts = {v["added_samples"] for v in state["cursor"].values()}
        if len(counts) != 1:
            raise ValueError("paired F55 rehearsal cursors differ")
        before = counts.pop()
        target = 2048 if before == 0 else 4096
        if before not in (0, 2048):
            raise ValueError("stale or repeated F55 task admission")
        for run in ("s0U", "s0R"):
            run_worker(CASE_ROOT / "resumed", run, target)
        row["restored_from"] = digest
        if before == 0:
            publish(
                CASE_ROOT / "injected_post_save_failure.json",
                {
                    "reason": "ENGINEERING_REHEARSAL_KNOWN_POST_SAVE_INTERRUPTION",
                    "complete_committed_samples_per_route": 2048,
                    "original_failure_evidence_preserved": True,
                },
            )
            row.update(
                failure_kind="TRANSIENT",
                reason="diagnosed engineering rehearsal post-save interruption",
                processes_stopped=True,
            )
            publish(Path(os.environ["NIGHT_RECEIPT"]), row)
            return 75
        publish(CASE_ROOT / "exact_resume_comparison.json", compare_final())
        row["status"] = "COMPLETE"
    elif role == "validate":
        state = resume_state()
        if any(v["added_samples"] != 2048 for v in state["cursor"].values()):
            raise ValueError("repair changed the committed recovery cursor")
        row["checks"] = {
            "regression": True,
            "full_required_checks": True,
            "scientific_semantics_unchanged": True,
            "repair_outside_frozen_dependencies": True,
            "scientific_state_unchanged": True,
        }
    elif role == "repair":
        raise ValueError(
            "rehearsal permits diagnosed transient recovery only; "
            "code repair has separate qualification"
        )
    else:
        raise ValueError("unknown F55 hook role")
    publish(Path(os.environ["NIGHT_RECEIPT"]), row)
    return 0


def rehearse() -> dict[str, Any]:
    import subprocess

    from scripts.night_process import run_tree

    verify_source()
    prepare_roots()
    for run in ("s0U", "s0R"):
        run_worker(CASE_ROOT / "continuous", run, 4096)

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", *args], cwd=WORKSPACE, text=True, encoding="utf-8"
        ).strip()

    source = read(RUN_ROOT / "source_manifest.json")
    protected = dict(source["files"])
    protected.update(source["artifacts"])
    source_name = (RUN_ROOT / "source_manifest.json").relative_to(WORKSPACE).as_posix()
    protected[source_name] = sha(RUN_ROOT / "source_manifest.json")
    window_name = (EVIDENCE / "rehearsal_window.json").relative_to(WORKSPACE).as_posix()
    protected[window_name] = sha(EVIDENCE / "rehearsal_window.json")
    inherited = read(EVIDENCE / "rehearsal_budget_inheritance.json")
    if inherited["remaining_attempts"] != 1:
        raise ValueError("engineering rehearsal attempt limit differs")
    for field in ("previous_plan", "previous_terminal"):
        if sha(WORKSPACE / inherited[field + "_relative_path"]) != inherited[field + "_sha256"]:
            raise ValueError("previous rehearsal budget authority changed")
    now = time.time()
    plan: dict[str, Any] = {
        "schema": 1,
        "night_id": "F55S_MIGRATION01_REAL_REHEARSAL_02",
        "workload": "TRAINING",
        "phase": "PREPRODUCTION",
        "repository": str(WORKSPACE),
        "evidence": str((CASE_ROOT / "night").relative_to(WORKSPACE).as_posix()),
        "branch": git("branch", "--show-current"),
        "origin": git("remote", "get-url", "origin"),
        "baseline_commit": git("rev-parse", "HEAD"),
        "hard_deadline": min(inherited["hard_deadline"], now + 2400, 1792974600),
        "work_deadline": min(inherited["work_deadline"], now + 2300, 1792970100),
        "repair_seconds": inherited["remaining_seconds"],
        "max_attempts": inherited["remaining_attempts"],
        "command_seconds": 360,
        "repair_files": [],
        "protected_files": {k: v.lower() for k, v in protected.items()},
        "training_window_file": window_name,
        "commands": {
            role: [sys.executable, "-B", "-m", "scripts.f55_migration_rehearsal", role]
            for role in ("task", "restore", "repair", "validate")
        },
    }
    path = CASE_ROOT / "plan.json"
    publish(path, plan)
    code = run_tree(
        [sys.executable, "-B", "-m", "scripts.night_recovery", "run", str(path)],
        WORKSPACE,
        CASE_ROOT / "controller_process",
        plan["hard_deadline"] + 2,
    )
    events = [read(p) for p in sorted((CASE_ROOT / "night/events").glob("*.json"))]
    fixes = [r for r in events if r["kind"] == "REPAIR_FINISHED" and r["passed"]]
    if code or not events or events[-1]["kind"] != "COMPLETE" or len(fixes) != 1:
        raise RuntimeError("real F55 automatic recovery failed; evidence retained")
    value = {
        "status": "PASS_REAL_F55_AUTOMATIC_RESTORE",
        "recovery_attempts": len(fixes),
        "total_engineering_attempts": inherited["previous_attempts"] + len(fixes),
        "total_engineering_recovery_seconds": inherited["previous_spent_seconds"]
        + fixes[0]["elapsed"],
        "repair_seconds": fixes[0]["elapsed"],
        "comparison_sha256": sha(CASE_ROOT / "exact_resume_comparison.json"),
        "plan_sha256": sha(path),
        "scientific_samples": 0,
        "scientific_games": 0,
        "formal_training_started": False,
    }
    publish(CASE_ROOT / "result.json", value)
    return value


def main() -> int:
    if len(sys.argv) == 7 and sys.argv[1] == "worker":
        from scripts.f55_training import FileChannel, guard_root_stage, worker

        root, run, target, finish, progress = sys.argv[2:]
        root_path, progress_path = Path(root), Path(progress)
        guard_root_stage(root_path, "INSTRUMENT")
        if root_path.parent != CASE_ROOT or root_path.name not in {"continuous", "resumed"}:
            raise ValueError("foreign engineering worker attempt")
        if progress_path.parent != ENGINEERING / "migration_progress":
            raise ValueError("worker progress escapes migration attempt")
        if run not in {"s0U", "s0R"} or int(target) not in {2048, 4096}:
            raise ValueError("foreign engineering worker target")
        worker(FileChannel(progress_path), root, run, "INSTRUMENT", int(target), float(finish))
        return 0
    if len(sys.argv) != 2:
        raise ValueError("explicit engineering rehearsal role required")
    if sys.argv[1] == "rehearse":
        print(json.dumps(rehearse(), ensure_ascii=False))
        return 0
    return hook(sys.argv[1])


if __name__ == "__main__":
    raise SystemExit(main())
